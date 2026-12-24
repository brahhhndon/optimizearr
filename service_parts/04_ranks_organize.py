# ================================================================= Ranks → Legacy labels (1.0.6, package H)
# Where each legacy label (LEGACY264, LEGACY265 …) sits on a library's ladder, and a placement picker that stages the
# existing score override (Service.stage, kind "score": the same path as Changes → Score override). No new write.
# The preset "Prefer legacy files over low ranks" places these labels just above x265 Tier 7 (the docs' mid tier:
# Large x264 sits above it so a big encode isn't swapped for a mid-tier x265), and only ever raises a score
LEGACY_PRESET_KEYS = ("legacy264", "legacy264hq", "legacy265")
LEGACY_PRESET_AT = "mid"
# labels whose score is the point of the label (LEGACYREPLACE: below every rank, so the upgrade search replaces the
# file): shown with their place in words, never a placement control or the preset
LEGACY_FIXED_KEYS = ("legacyreplace",)
LEGACY_FIXED_WORDS = "marked for replacement: any ranked release replaces it"
LEGACY_PLACE_RX = re.compile(r"^(?:never|default|(?:above|below):[a-z0-9_]{1,40})\Z")
LEGACY_POST = "/changes/legacy"
# Organize's Up and Down for a legacy label (review4-updown, the owner's decision of 2026-12-18): one place up or down
# from where the label sits NOW, with the changes staged so far (Service.stage_legacy_step), as your own ranks' Up and
# Down are. Its own exact-shape gate: exactly these three fields (1.1.3: and shown), each checked by a pattern ending in \Z; it only
# stages (the same score override LEGACY_POST's Place stages), never an arr
LEGACY_STEP_POST = "/changes/legacy-step"
LEGACY_STEP_FIELDS = frozenset({"do", "instance", "key"})
# 1.1.3 (U5-03): the score the page showed beside ▲ and ▼ (the Ladder sends it): a rank another tab moved since is
# refused, never moved a second place, as Unstage refuses a list that changed (its digest). Left out: not checked
SHOWN_RX = re.compile(r"^-?\d{1,6}\Z")


def refuse_moved_step(name, shown, cur):
    """ValueError when an Up or Down was pressed on a page that shows another score than the rank has now"""
    if shown not in (None, "") and isinstance(cur, int) and int(shown) != cur:
        raise ValueError(f"{name} is at {fmt_n(cur)} now, not {fmt_n(int(shown))} as the page showed: it was "
                         "moved since (in another tab, or by the press before this one). Nothing was staged. Look at the "
                         "ladder, then press again.")
LEGACY_KEY_RX = re.compile(r"^[a-z0-9_]{1,40}\Z")


# 1.1.1 (backlog 40): Organize's Up, Down and Place for this version's x265 ranks, in one library only. It stages
# that library's rank_places entry (a place, never a number: arrtool works the score out, Builder._place_ranks) into
# the pending instances.json, never an arr. Its own exact-shape gate: do, instance, key, and place only with
# do=place, each checked by a pattern ending in \Z. Up and Down step from where the rank sits now (staged changes
# included), worked out by the server
RANK_PLACE_POST = "/changes/rank-place"
RANK_PLACE_DO = ("up", "down", "place")
RANK_PLACE_VALUE_RX = re.compile(r"^(?:top|default|(?:with|slot):[a-z0-9_]{1,40})\Z")
# 1.1.2 (51): the Place list's last choice, "your own score…": the rank keeps the score it has now as a score override
# (staged) and its place comes off, in one step, then Changes → Score override opens with it picked to type the
# number. A form token only: never a rank_places value (RANK_PLACE_VALUE_RX)
RANK_PLACE_OWN = "own"
RANK_PLACE_OWN_WORDS = "your own score…"
# 1.1.2 (the owner's decision 2 of 2026-12-21): "above:<rank>" and "below:<rank>", the Ladder's just above or just
# below a named rank: form tokens only, worked out by the server into the "slot:" places that reorder the ladder's
# levels (ladder_reorder), never a tie
RANK_PLACE_FORM_RX = re.compile(r"^(?:top|default|own|(?:with|above|below):[a-z0-9_]{1,40})\Z")


# 1.1.2 (the owner's decisions 2 and 12 of 2026-12-21): the Ladder's group move and "In every Managed library": the
# ticked ranks of one library just above or just below a rank (or one rank to a place of its list), in that library
# or, with every=1, in every Managed library where the ranks are. It stages rank_places entries into the pending
# instances.json in one step, all or none, never an arr (Service.stage_rank_order). Its own exact-shape gate: instance,
# keys (rank keys, comma-separated), to, from=ladder, and every=1 only when ticked, each checked by a pattern ending
# in \Z. A form a person submits after the Ladder's preview: not a page-script route (not in JS_POSTS)
RANK_ORDER_POST = "/changes/rank-order"
RANK_ORDER_KEYS_RX = re.compile(r"^[a-z0-9_]{1,40}(?:,[a-z0-9_]{1,40}){0,11}\Z")
RANK_ORDER_TO_RX = re.compile(r"^(?:top|default|(?:with|above|below):[a-z0-9_]{1,40})\Z")


def rank_order_refusal(f):
    """why RANK_ORDER_POST may not take this form ("" when it may)"""
    f = f if isinstance(f, dict) else {}
    base = {"instance", "keys", "to", "from"}
    if set(f) not in (base, base | {"every"}):
        return "only the fields the Ladder's move sends (instance, keys, to, from; every when ticked)"
    if f.get("from") != "ladder":
        return "only from the Ladder (from=ladder)"
    if "every" in f and f.get("every") != "1":
        return "every is 1 or left out"
    if not arrtool.INSTANCE_NAME_RX.match(str(f.get("instance") or "")):
        return "one library"
    if not RANK_ORDER_KEYS_RX.match(str(f.get("keys") or "")):
        return "one to twelve ranks"
    to = str(f.get("to") or "")
    if not RANK_ORDER_TO_RX.match(to):
        return "one place from the list"
    if "," in str(f["keys"]) and not re.match(r"^(?:above|below):", to):
        return "several ranks go just above or just below a rank"
    return ""


def rank_place_refusal(f):
    """why RANK_PLACE_POST may not take this form ("" when it may)"""
    f = f if isinstance(f, dict) else {}
    do = f.get("do")
    if do not in RANK_PLACE_DO:
        return "only Up, Down or Place"
    keys = set(f) - {"from"}                     # from=preferences: Preferences' own Place returns there (a token)
    if do != "place" and "shown" in f:
        if not SHOWN_RX.match(str(f["shown"])):
            return "shown is the score the page showed"
        keys -= {"shown"}
    if f.get("from", "preferences") not in ("preferences", "ladder"):
        # no from (Organize, the default), from=preferences or (1.1.2 preview) from=ladder: the words say which
        return "only back to Preferences (from=preferences), the Ladder (from=ladder), or to Organize with no from"
    if keys != ({"do", "instance", "key", "place"} if do == "place" else {"do", "instance", "key"}):
        return "only the fields Up, Down and Place send (do, instance, key; place with Place)"
    if not arrtool.INSTANCE_NAME_RX.match(str(f.get("instance") or "")):
        return "one library"
    if not LEGACY_KEY_RX.match(str(f.get("key") or "")):
        return "one rank"
    if do == "place" and not RANK_PLACE_FORM_RX.match(str(f.get("place") or "")):
        return "one place from the list"
    return ""


def rank_place_options(model, lib, key):
    """[(place token, words, score)] the places shipped x265 rank `key` may take in Managed library lib, best first:
    at the top (over every rank, never under the until score), with each other rank (one per score; a rank that is
    placed itself can't be a target), and this version's own score ("default"). [] when the rank can't be placed
    there: not an x265 rank of its ladder, a score of the owner's own (score_overrides), or another rank placed with it"""
    b = arrtool.Builder(model, lib)
    cfg = b.cfg
    lad = arrtool.placeable_ranks(b.d, b.ladder())
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    places = arrtool.rank_places_of(cfg)
    if key not in lad or key in ov or any(v == "with:" + key for k, v in places.items() if k != key):
        return []
    s = b.scores()
    default = (b.d.get("scores") or {}).get(key)
    trial = dict(cfg, rank_places=dict({k: v for k, v in places.items() if k != key}, **{key: arrtool.RANK_PLACE_TOP}))
    top = arrtool.Builder(model, lib, cfg=trial).scores().get(key)
    out = [(arrtool.RANK_PLACE_TOP, "top, never replaced", top)]
    seen = {default, top}
    for t in lad:
        # 1.1.2: a rank in another's slot (slot:) keeps a score of its own, so it can be a "with" target
        if t == key or (t in places and not str(places[t]).startswith("slot:")) or s.get(t) in seen \
                or not isinstance(s.get(t), int):
            continue
        seen.add(s[t])
        # 1.1.2 (R05-07): the rank's whole level name, as a legacy label's list says it ("with x265 Tier 7 (all
        # three rows)"), so a cut name never stands for several ranks
        out.append((f"with:{t}", "with " + rank_level_name(b.d, t), s[t]))
    if isinstance(default, int) and default != top:
        # 1.1.2 (R21-04): one entry a score: its default place only where it isn't the top already
        out.append(("default", "its default place", default))
    out = [o for o in out if isinstance(o[2], int) and not isinstance(o[2], bool)]
    out.sort(key=lambda o: -o[2])
    # round 2 (S03-06): "top" is over every other rank, which can be under where this rank sits now (a rank level
    # with the best one): said by its effect, and left out where it changes nothing
    cur = s.get(key)
    if isinstance(cur, int) and isinstance(top, int) and top <= cur:
        rest = [o for o in out if o[0] != arrtool.RANK_PLACE_TOP]
        if top == cur and rest:
            out = rest
        elif top < cur:
            out = [(t, "top, lower than now", v) if t == arrtool.RANK_PLACE_TOP else (t, w, v) for t, w, v in out]
    # 1.1.2 (the owner's decision 2 of 2026-12-21): just above or just below each other level, no tie (ladder_reorder)
    return out + ladder_order_options(model, lib, key)


def rank_place_staged_words(key, lib, was, now, place=None, plan=None):
    """1.1.2 (R05-09): the flash after Up, Down or Place on an x265 rank, in plain words: 'Staged: x265 QxR goes from
    3,700 to 4,200 (level with x265 Sartre), radarr only. Nothing changes until you plan and Apply on Changes.'
    plan: round 2 (S02-R2-03), what the plan the press queued does (staged_plan_words), said instead"""
    p = str(place or "")
    where = (" (at the top)" if p == arrtool.RANK_PLACE_TOP else " (its default place)" if p == "default" else
             f" (level with {rank_level_name(tiers_data(), p[5:])})" if p.startswith("with:") else "")
    nxt = plan or "Nothing changes until you plan and Apply on Changes."
    return (f"Staged: {tier_word(key)} goes from {fmt_n(was)} to {fmt_n(now)}{where}, {lib} only. {nxt} The plan "
            "lists any file that would score lower.")


def rank_inplace_reply(svc, f, key, was=None, now=None):
    """round 2 (S04-R2-02): what an in-place Up, Down or Place answers besides its words, so the page shows the truth
    without a reload (dialog-inplace.mjs writes it as text): the staged count, the moved row's id on the page it came
    from, and its score as 'was → now staged'. Plain text and numbers only"""
    f = f if isinstance(f, dict) else {}
    k = str(key or "")
    row = pref_row_id(k) if f.get("from") == "preferences" else ladder_row_id(k)   # 1.1.2: Organize is the Ladder
    out = {"staged": staged_count(svc.pending_edits()), "row": row}
    num = (lambda x: isinstance(x, int) and not isinstance(x, bool))
    if num(now):
        out["score"] = (f"{fmt_n(was)} → {fmt_n(now)} staged" if num(was) and was != now else
                        f"{fmt_n(now)} staged")
    return out


def pref_row_id(key):
    """1.1.2 (F3-16): the id of a Preferences ladder row (pr-, then its key)"""
    return "pr-" + re.sub(r"[^a-z0-9_-]+", "-", str(key or "").lower())[:60]


def rank_place_step(opts, score, up):
    """the place one step up (or down) from a score among rank_place_options -> (token, score) or None"""
    return organizer_step(opts, score, up)


def legacy_step_refusal(f):
    """why LEGACY_STEP_POST may not take this form ("" when it may): do up or down, one library, one label key, the
    score the page showed (or none), and no other field"""
    f = f if isinstance(f, dict) else {}
    # 1.1.2 preview: the Ladder's Up and Down add back=ladder (that word only), to land back there
    if "shown" in f and not SHOWN_RX.match(str(f["shown"])):
        return "shown is the score the page showed"
    keys = set(f) - {"shown"}
    if keys != LEGACY_STEP_FIELDS and not (keys == LEGACY_STEP_FIELDS | {"back"} and f.get("back") == "ladder"):
        return "only the fields Up and Down send (do, instance, key; back=ladder from the Ladder)"
    if f.get("do") not in ("up", "down"):
        return "only Up or Down"
    if not arrtool.INSTANCE_NAME_RX.match(str(f.get("instance") or "")):
        return "one library"
    if not LEGACY_KEY_RX.match(str(f.get("key") or "")):
        return "one legacy label"
    return ""


def legacy_label_keys(d):
    """{score key: (format name, group tag)} for each legacy label the rank data names (legacy_labels) that has a
    score, in the data's order. From the data, so a label added there shows on Ranks without a code change"""
    ll = d.get("legacy_labels") if isinstance(d, dict) else None
    sc = (d.get("scores") or {}) if isinstance(d, dict) else {}
    out = collections.OrderedDict()
    for k, v in (ll.items() if isinstance(ll, dict) else ()):
        if isinstance(v, (list, tuple)) and len(v) >= 2 and isinstance(sc.get(k), int) \
                and not isinstance(sc.get(k), bool):
            out[str(k)] = (str(v[0]), str(v[1]))
    return out


def legacy_label_word(d, k):
    """'legacy265' -> 'Legacy import x265 (LEGACY265)'; None for a key that isn't a legacy label"""
    v = legacy_label_keys(d).get(k)
    if not v:
        return None
    return f"{v[0][:-1]}, {v[1]})" if v[0].endswith(")") else f"{v[0]} ({v[1]})"


# 1.0.9: Large x264 (other group) is file-only (a release gets the unknown-group lift instead), so the level is
# the files the owner keeps, not releases
LARGE264_LEVEL_NAME = "Large x264 files (a size rule)"


def rank_level_name(d, key, cf=None):
    """a rank as the ladder table, What if and the Legacy labels block all name it (S5): the ladder row's own name
    ('x265 Prof', 'x265 Tier 7 WEB (PiRaTeS, Sartre)', 'x264 Tier 2'); a score that isn't a ladder row says so
    ('Large x264 files (a size rule)')"""
    dd = d or {}
    t = (dd.get("x265_tiers") or {}).get(key)
    if isinstance(t, dict):
        return str(t.get("cf") or cf or key)
    if key in ("t1", "t2", "t3"):
        return str((dd.get("x264_tier_cf") or {}).get(key) or TIER_LABELS[key])
    if key == "large264":
        return LARGE264_LEVEL_NAME
    if key == "hevc_webdl_untouched":
        return "Untouched H.265 WEB-DL"
    return str(cf or key)


def _level_name(names):
    """one ladder level's name from its ranks' names: several rows of one x265 tier (three x265 Tier 7 rows scored
    alike) are named once, with how many rows ("x265 Tier 7 (all three rows)"), never as a bare "Tier 7" that could
    be any of them"""
    base = [re.match(r"^x265 Tier \d+\b", n) for n in names]
    count = collections.Counter(m.group(0) for m in base if m)
    out = []
    for n, m in zip(names, base):
        if m and count[m.group(0)] > 1:
            k = count[m.group(0)]
            w = f"{m.group(0)} ({'both rows' if k == 2 else 'all three rows' if k == 3 else f'all {k} rows'})"
            if w not in out:
                out.append(w)
        elif n not in out:
            out.append(n)
    return " / ".join(out)


# the x264 tiers are spaced under one upgrade step on purpose (1800 / 1750 / 1700: tier alone never swaps one listed
# x264 file for another, data/tiers.json 2026.12.17), so they stay one level each, as they are one row each
LEGACY_OWN_LEVEL_KEYS = frozenset(("t1", "t2", "t3"))


def legacy_levels(raw, gap):
    """[(score, rank key, name)] -> the ladder's levels, best first: [{hi, lo, keys, name}]. Ranks with the same
    score are one level, and so are ranks closer than the upgrade gap (MeGusta 650 and Tier 8 600): no release of one
    replaces a file of the other, so for a placement they are the same step. The x264 tiers are the exception: each
    stays its own level however close (LEGACY_OWN_LEVEL_KEYS), and a place between two of them is still a score one
    replaces and the other doesn't (legacy_place_score)"""
    out = []
    for s, k, nm in sorted(raw, key=lambda r: -r[0]):
        own = k in LEGACY_OWN_LEVEL_KEYS and bool(out) and bool(set(out[-1]["keys"]) & LEGACY_OWN_LEVEL_KEYS)
        if out and out[-1]["lo"] - s < gap and not own:
            lv = out[-1]
            lv["lo"] = s
            lv["keys"].append(k)
            if nm not in lv["names"]:
                lv["names"].append(nm)
        else:
            out.append({"hi": s, "lo": s, "keys": [k], "names": [nm]})
    for lv in out:
        lv["name"] = _level_name(lv.pop("names"))
    return out


def _legacy_level_of(levels, key):
    return next((i for i, lv in enumerate(levels) if key in lv["keys"]), None)


def legacy_place_score(levels, place, cutoff, gap):
    """The score a legacy label needs to sit where `place` says on one library's ladder. -> int, or None for
    "default" (the override comes out). ValueError for a rank that isn't on this ladder or another word.

    The arr replaces a file only when a release scores at least the gap (minUpgradeFormatScore, 100) more than the
    file, and never once the file reaches the cutoff (cutoffFormatScore, 3700 from 1.1.1). levels: legacy_levels, best first;
    each level's top score is hi and its bottom lo, and the level above starts at least gap above this one's hi.

    - never: the cutoff. A file at the cutoff is never upgraded, whatever comes.
    - above:K (level K, the level U above it; above the top rank the cutoff stands in for U, or four steps over the
      top rank where the cutoff is lower, 1.1.1): U.lo - gap. A plain U
      release scores exactly gap more, so it replaces the file; a K release scores at most K.hi, less than gap more
      than the file, so it doesn't, nor does one with the small bonuses, which keep it under U (docs/tiers.md:
      a bonus never lifts a release into the rank above). Where levels are at least gap apart the score sits at or
      over K's band and under U's: it never crosses into another rank's band. The x264 tiers are closer than gap on
      purpose (legacy_levels keeps them apart): there "above" sits under K's own score, still too close for a plain K
      release to replace it.
    - below:K: K.lo - gap. Every K release scores at least gap more (it replaces the file); the level under K tops
      out under K.lo - gap + gap (it doesn't). It is the same score as "above" the level under K.
    1.1.1: the cutoff (3700, QxR) sits inside the ladder, so a place over it is kept as its own score, not pulled
    down to the cutoff: a file there is never replaced either way, and a rank of the owner's there still outranks the
    ranks under it when a release is grabbed. Where the cutoff is over every rank (5600 before 1.1.1) nothing changes.

    The default ladder (gap 100, cutoff 3700): above Tier 1 5500, Tier 2 5100, Tier 3 4600, Tier 4 4100, Tier 5
    3600, Tier 6 3100, Large x264 2600, Tier 7 2350, x264 Tier 1 2100, x264 Tier 2 1700, x264 Tier 3 1650, MeGusta /
    Tier 8 1600; below each is the score above the next rank down (below Tier 7 2100), below the last 500."""
    if place == "default":
        return None
    if place == "never":
        return int(cutoff)
    m = re.match(r"^(above|below):([a-z0-9_]{1,40})\Z", str(place or ""))
    if not m:
        raise ValueError("Place: pick one of the places in the list.")
    i = _legacy_level_of(levels, m.group(2))
    if i is None:
        raise ValueError("that rank isn't on this library's ladder: pick another")
    lv = levels[i]
    if m.group(1) == "below":
        return lv["lo"] - gap
    # over the top rank: the cutoff, or where the cutoff sat before 1.1.1 (four steps over the top rank: above Prof
    # stays 5,500) when it is lower now
    up = levels[i - 1]["lo"] if i > 0 else max(int(cutoff), lv["hi"] + 4 * gap)
    if i > 0 and lv["hi"] > up - gap and set(lv["keys"]) & LEGACY_OWN_LEVEL_KEYS and \
            set(levels[i - 1]["keys"]) & LEGACY_OWN_LEVEL_KEYS:
        return up - gap                            # two x264 tiers closer than gap: under K, K still doesn't replace it
    return max(lv["hi"], up - gap)


def legacy_where_words(score, levels, cutoff, gap):
    """where a score sits on a ladder, in words: which ranks' releases replace a file with that score"""
    if not isinstance(score, int) or isinstance(score, bool):
        return "not used on this library"
    if isinstance(cutoff, int) and score >= cutoff:
        return ("never replaced: it is at the cutoff, where Radarr/Sonarr stops upgrading" if score == cutoff else
                "never replaced: it is over the cutoff, where Radarr/Sonarr stops upgrading")
    rep = [lv for lv in levels if lv["hi"] >= score + gap]
    peer = [lv for lv in levels if lv["hi"] < score + gap]
    if not rep:
        return "above every rank: no ranked release replaces it"
    if not peer:
        return f"below every rank: a release ranked {rep[-1]['name']} or higher replaces it"
    return (f"sits above {peer[0]['name']}: a release ranked {rep[-1]['name']} or higher replaces it; "
            f"{peer[0]['name']} doesn't")


def legacy_place_words(d, place):
    """a staged placement token in words, for the staged-change line: 'ranks just above Tier 7'"""
    if place == "never":
        return "is never replaced"
    m = re.match(r"^(above|below):([a-z0-9_]{1,40})\Z", str(place or ""))
    if not m:
        return None
    name = rank_level_name(d, m.group(2))
    if (m.group(1), m.group(2)) in (("above", "t2"), ("above", "t3")):
        # 1.1.3 (D-02): the x264 tiers sit closer than the upgrade step, so this place scores under the tier it names
        return f"ranks where {name} doesn't replace it and the rank above does"
    if (m.group(1), m.group(2)) in (("below", "t1"), ("below", "t2")):
        return f"ranks where {name} replaces it and the rank below doesn't"
    return f"ranks just {m.group(1)} {name}"


def legacy_ladder(model, lib):
    """one Managed library's ladder for the Legacy labels block, offline (arrtool's Builder, no arr call):
    {levels, cutoff, gap, scores: {label key: score, None where the label's format isn't built}, large}"""
    b = arrtool.Builder(model, lib)
    R = b.build()
    S, d = R["scores"], model.d
    th = R.get("thresholds") or {}
    cutoff = th.get("cutoffFormatScore", (d.get("thresholds") or {}).get("cutoffFormatScore", 3700))
    gap = th.get("minUpgradeFormatScore", 1)
    gap = gap if isinstance(gap, int) and not isinstance(gap, bool) and gap > 0 else 1
    raw = [(S[cf], t, rank_level_name(d, t, cf)) for t, cf in R["tier_cf"].items() if cf in S]
    raw += [(S[d["x264_tier_cf"][t]], t, rank_level_name(d, t)) for t in ("t1", "t2", "t3")
            if d["x264_tier_cf"][t] in S]
    if "Large x264 (other group)" in S:
        raw.append((S["Large x264 (other group)"], "large264", LARGE264_LEVEL_NAME))
    raw = [r for r in raw if isinstance(r[0], int) and not isinstance(r[0], bool) and r[0] > 0]
    levels = legacy_levels(raw, gap)
    # two levels with one name (Tier 8's two formats scored apart): each says its groups, as its format does
    names = [lv["name"] for lv in levels]
    for lv in levels:
        if names.count(lv["name"]) > 1:
            lv["name"] = " / ".join(dict.fromkeys(
                str(R["tier_cf"].get(k) or rank_level_name(d, k)) for k in lv["keys"]))
    return {"levels": levels, "cutoff": cutoff, "gap": gap,
            "scores": {k: S.get(cf) for k, (cf, _) in legacy_label_keys(d).items()},
            "large": S.get("Large x264 (other group)") if "Large x264 (legacy import)" in S else None}


def legacy_labels_html(v, flash=None):
    """Ranks → Legacy labels: each label in words, its score in each Managed library, where it sits on the shown
    library's ladder, a Rank it like picker (stages a score override, LEGACY_POST) and the Prefer legacy files over
    low ranks preset with what it would stage. v: Service.legacy_view; flash: (note, error) of the last press here"""
    if not v or not v.get("labels"):
        return ""
    lib, libs = v["library"], v["libraries"]
    # 1.1.2 (F1-05, F3-14): folded to one line with its count; open only when a press here came back to it
    # (at=legacy). Each label is placed on the Ladder too, a link on its row
    out = [f"<section id=legacy class='legacy fold'><details{' open' if flash is not None else ''}><summary><h2>"
           f"Legacy labels <span class=mut>· {_e(plural(len(v['labels']), 'label'))} · placed on the "
           f"Ladder</span></h2></summary>"]
    if flash and (flash[0] or flash[1]):
        out.append(flash_html(*flash))
    out.append(help_list(
        [Html("Files imported before you had ranks carry a label in place of a release group (LEGACY264, "
              "LEGACY265 …), so they score as the kind of file they are."),
         Html("Here is where each label sits on <b>" + _e(lib) + "</b>'s ladder. Move one on the <a href='"
              + _e(page_url(LADDER_PATH, lib=lib)) + "'>Ladder</a> (Edit on Ladder), where the Prefer legacy files "
              "over low ranks preset is too: this page only reads.")],
        more=[f"A release replaces a file only when it scores at least {fmt_n(v['gap'])} more. A file at "
              f"{fmt_n(v['cutoff'])} (the cutoff) is never replaced.",
              "Just above a rank: that rank's releases don't replace the file, the next rank up's do. Just below: "
              "that rank's releases replace it, the rank under it doesn't. The default: this version's own score."]
        + ([f"A LEGACY264 file over the Large x264 size scores as Large x264 ({fmt_n(v['large'])}), whatever "
            "LEGACY264's score."] if v.get("large") else [])
        + ([f"Not listed: {', '.join(v['others'])}. Read only and Language guards only libraries keep their own "
            "scores."] if v.get("others") else [])))

    out.append(f"<table><tr><th>label</th><th>score (points)</th><th>where it sits on {_e(lib)}</th></tr>")
    for r in v["labels"]:
        cells = []
        for n, x in r["libs"].items():
            sc = x["score"]
            how = "not used" if sc is None else "your override" if x["override"] else "default"
            st = ""
            if x["staged"]:
                st = (" <span class='pill p-run'>staged: default</span>" if x["staged_value"] is None else
                      f" <span class='pill p-run'>staged: {_e(fmt_n(x['staged_value']))}</span>")
            line = ("" if sc is None else f"{_e(fmt_n(sc))} ") + f"<span class=mut>{_e(how)}</span>{st}"
            who = f"<b>{_e(n)}</b>" if n == lib else _e(n)
            cells.append(line if len(libs) == 1 else f"<span class=nw>{who} {line}</span>")
        # round 2 (S11-07): the link only where the label is on this library's ladder (the Ladder has its row)
        used = r["libs"].get(lib, {}).get("score") is not None
        edl = (f" <a class='small edl nw' href='{_e(page_url(LADDER_PATH, lib=lib))}#{_e(ladder_row_id(r['key']))}'>"
               "Edit on Ladder →</a>" if used else f" <span class='mut nw'>not on {_e(lib)}'s ladder</span>")
        name = (f"<b>{_e(r['name'])}</b> <span class=mut>({_e(r['tag'])})</span>"
                f"<br><span class=mut>default {_e(fmt_n(r['default']))}</span>{edl}")
        # 1.1.2 (the owner's decision 1 of 2026-12-21): Ranks only reads; the label is placed on the Ladder
        out.append(f"<tr><td>{name}</td><td><div class=lgsc>{'<br>'.join(cells)}</div></td>"
                   # 1.0.10 (36): where it sits, what replaces it and what doesn't: a line each
                   f"<td>{ln_html(_e(x) for x in re.split(r'(?<=:) |; ', str(r['where']), maxsplit=2))}</td></tr>")
    out.append("</table>")
    pre, at = v.get("preset") or [], v.get("preset_at")
    if at:
        lines = "".join(f"<li>{_e(n)}: {_e(score_key_word(k))} {_e(fmt_n(a))} → {_e(fmt_n(b))}</li>"
                        for n, k, a, b in pre)
        # 1.1.2: read only here; each library's Stage is on its Ladder
        btns = ("<p class=mut>Stage it on the Ladder:</p><ul class=help>" + "".join(
            f"<li><a href='{_e(page_url(LADDER_PATH, lib=n, tab='own'))}#lpreset'>for {_e(n)}</a></li>"
            for n in dict.fromkeys(x[0] for x in pre)) + "</ul>") if pre else ""
        out.append("<div class=lgpre><h3>Prefer legacy files over low ranks</h3><p class=mut>Keeps LEGACY264, "
                   f"LEGACY264HQ and LEGACY265 files against {_e(at)} and every lower rank.</p><p class=mut>Each of "
                   "those labels that scores less is staged just above that rank, so only a release ranked higher "
                   "replaces the file. A label already higher stays as it is. Low-bitrate files (LEGACY264LO) are still replaced as "
                   "today.</p>"
                   + (f"<p>It would stage:</p><ul>{lines}</ul>{btns}" if pre else
                      "<p class='mut emptyl'>Nothing to stage: each of those labels already ranks above "
                      f"{_e(at)}.</p>") + "</div>")
    out.append("</details></section>")
    return "".join(out)


# ------------------------------------------- Organize (/tiers/organize, the Ladder since 1.1.2) and its gate
ORGANIZE_PATH = "/tiers/organize"
# Organize's own Run the library audit comes back to Organize with its library still picked (/jobs/run's back)
ORGANIZE_BACK_RX = re.compile(r"/tiers/organize(?:\?lib=" + arrtool.INSTANCE_NAME_RX.pattern[:-2] + r")?\Z")
CTIER_POST = "/changes/custom-tier"
CTIER_DO = ("add", "edit", "remove", "up", "down", "place")
# add, edit and remove show a confirm page first; up, down and place stage at once (only the rank's score changes),
# like Legacy labels' Rank it like
CTIER_CONFIRM_DO = ("add", "edit", "remove")
CTIER_DO_WORDS = {"add": "Add", "edit": "Change", "remove": "Remove", "up": "Move up", "down": "Move down",
                  "place": "Place"}
ORGANIZE_KIND_WORDS = {"rank": "x265 rank", "x264": "x264 rank", "large": "a size rule",
                       "legacy": "legacy label", "own": "your rank", "none": "no rank"}
CTIER_CODEC_WORDS = {"any": "any codec", "x265": "x265 releases only", "x264": "x264 releases only (not x265)"}


def materialize_ctier(ic, e):
    """one staged own-rank change into a library's config (in place): the entry whose name is e["key"] replaced by
    e["value"], added when there is none, taken out when the value is None"""
    cts = [ct for ct in ic.get("custom_tiers") or [] if isinstance(ct, dict)] \
        if isinstance(ic.get("custom_tiers"), list) else []
    i = next((n for n, ct in enumerate(cts) if str(ct.get("name") or "").lower() == str(e.get("key") or "")), None)
    if e.get("value") is None:
        if i is not None:
            cts.pop(i)
    elif i is None:
        cts.append(collections.OrderedDict(e["value"]))
    else:
        cts[i] = collections.OrderedDict(e["value"])
    if cts:
        ic["custom_tiers"] = cts
    else:
        ic.pop("custom_tiers", None)


def slot_words(levels, score, said, over=None, under=None):
    """1.1.3 (D-02): a place named by where its score really lands. said: the usual words ("just above X", "between X
    and Y"), kept while the score sits under every level the words put over it (over: a level name) and over the one they
    put under it (under). Levels closer than the upgrade step (the x264 tiers, 50 apart) or ranks set close together
    break that: then the words say what it is level with, or what it sits just below, and that a release of it doesn't
    replace the file"""
    if not all(isinstance(lv.get(k), int) for lv in levels for k in ("hi", "lo")) or not isinstance(score, int):
        return said
    tie = next((lv for lv in levels if lv["lo"] <= score <= lv["hi"]), None)
    if tie:
        return f"level with {tie['name']}: its releases don't replace it"
    up = [lv for lv in levels if lv["lo"] > score]
    down = [lv for lv in levels if lv["hi"] < score]
    if (over is None or up and up[-1]["name"] == over) and (under is None or down and down[0]["name"] == under):
        return said
    return f"just below {up[-1]['name']}: its releases don't replace it" if up else said


def organizer_places(L):
    """[(place token, words, score)] one library's ladder offers a row of the owner's (legacy_place_score's places):
    the cutoff, just above and just below each rank, best first (the order the ladder reads in)"""
    out = [("never", "at the cutoff: never replaced", L["cutoff"])]
    by = collections.OrderedDict()           # score -> {"above": (token, level name), "below": ...}
    for side in ("above", "below"):
        for lv in L["levels"]:
            t = f"{side}:{lv['keys'][0]}"
            sc = legacy_place_score(L["levels"], t, L["cutoff"], L["gap"])
            by.setdefault(sc, {}).setdefault(side, (t, lv["name"]))
    # 1.1.2 (R21-04): one slot a score. "just above SEV" and "just below Prof" scoring the same are one place,
    # named once: between Prof and SEV
    for sc, sides in by.items():
        if sc == L["cutoff"]:
            continue                         # the cutoff's own entry says it
        if "above" in sides and "below" in sides:
            a_, b_ = sides["below"][1], sides["above"][1]
            out.append((sides["above"][0], slot_words(L["levels"], sc, f"between {a_} and {b_}", a_, b_), sc))
        else:
            side, (t, name) = next(iter(sides.items()))
            out.append((t, slot_words(L["levels"], sc, f"just {side} {name}", **{"under" if side == "above" else "over":
                                                                                name}), sc))
    out.sort(key=lambda x: -x[2] if isinstance(x[2], int) else 0)
    return out


def organizer_step(places, score, up):
    """the place one step up (or down) from a score: the nearest place scoring more (less) -> (token, score) or None"""
    if not isinstance(score, int) or isinstance(score, bool):
        return None
    c = sorted(((v, t) for t, _, v in places if (v > score if up else v < score)), key=lambda x: x[0])
    if not c:
        return None
    v, t = c[0] if up else c[-1]
    return t, v


# rows with one score stand in this order, whatever moved: the order organizer_rows adds them in (ladder_order)
LADDER_KIND_ORDER = {"rank": 0, "x264": 1, "large": 2, "legacy": 3, "own": 4, "none": 5, "lq": 6}


def ladder_order(r, score):
    """the sort key of a Ladder row at `score`, best first; at one score by its kind, so a label that moves away and
    back stands where it stood"""
    return -score, LADDER_KIND_ORDER.get(r.get("kind"), 9), r.get("ord") or 0


def ladder_row_steps(rows, r, places, line, home=()):
    """1.1.5 (CHG-2): where ▲ and ▼ take row r (a legacy label or a rank of the owner's), over the rows as the Ladder
    draws them -> ((place token or None, score) or None for ▲, the same for ▼).
    Each spot between two drawn rows (the line where upgrades stop counts as one) has one score: one of `home` that
    lies in it (the score the row has in the live config, then its default), else the best place of its list (`places`)
    there. A press goes to the next spot that has one, so it always passes a row, and the press back returns: both
    read the same spots. A spot no place reaches (between x264 tiers, closer than the upgrade step) is passed over"""
    cur = r["score"]
    num = (lambda x: isinstance(x, int) and not isinstance(x, bool))
    others = sorted(ladder_order(x, x["score"]) for x in rows
                    if num(x.get("score")) and (x.get("kind"), x.get("key"), x.get("cf")) != (r["kind"], r.get("key"), r.get("cf")))

    def spot(sc):
        me = ladder_order(r, sc)
        return sum(1 for o in others if o <= me) + (1 if num(line) and sc < line else 0)
    best = {}
    for sc in home:
        if num(sc):
            best.setdefault(spot(sc), (None, sc))
    for t, _, sc in sorted((p for p in places if num(p[2])), key=lambda p: -p[2]):
        best.setdefault(spot(sc), (t, sc))
    here = spot(cur)
    up, down = [i for i in best if i < here], [i for i in best if i > here]
    return best[max(up)] if up else None, best[min(down)] if down else None


def ladder_label_step(live, m, lib, kind, key, up):
    """ladder_row_steps for one legacy label (kind "legacy") or rank of the owner's (kind "own") of library lib, on
    the ladder with the staged changes (model m; live: the config as it is) -> (place token or None, score) or None"""
    b = arrtool.Builder(m, lib)
    R, L = b.build(), legacy_ladder(m, lib)
    rows = organizer_rows(m.d_for(lib), R, b.cfg, L) + ladder_lq_rows(R)
    r = next((x for x in rows if x["kind"] == kind and str(x.get("key") or "").lower() == str(key).lower()), None)
    if r is None:
        return None
    return ladder_row_steps(rows, r, organizer_places(L), L["cutoff"], ladder_home_scores(live, lib, kind, key))[0 if up else 1]


def ladder_home_scores(live, lib, kind, key):
    """the scores a row goes back to: the one it has in the live config, then (a legacy label) its default"""
    if kind == "own":
        ct = live_custom_tier(live, lib, key)
        return [ct.get("score")] if ct else []
    try:
        s = arrtool.Builder(live, lib).scores().get(key)
    except (arrtool.Abort, KeyError, TypeError, ValueError):
        s = None
    return [s, (live.d.get("scores") or {}).get(key)]


def live_custom_tier(live, lib, key):
    """the owner's own rank `key` (its name, any case) as the live config of library lib has it; None when it hasn't"""
    cts = (live.inst(lib) or {}).get("custom_tiers")
    return next((ct for ct in cts if isinstance(ct, dict) and str(ct.get("name") or "").lower() == str(key).lower()),
                None) if isinstance(cts, list) else None


def custom_tier_same(a, b):
    """whether two entries of custom_tiers are one: the same name, groups, codec and score"""
    def norm(ct):
        return (str(ct.get("name") or ""), [str(g) for g in ct.get("groups") or []], ct.get("score"),
                ct.get("codec") or "any")
    return isinstance(a, dict) and isinstance(b, dict) and norm(a) == norm(b)


def organizer_rows(d, R, cfg, L):
    """one library's ladder rows, offline from its built formats: [{cf, name, kind, key, score, groups, tag, codec}]
    for each rank this version builds there, the x264 ranks, Large x264, each legacy label it builds, each of the
    owner's own ranks, and "(no rank)" (score 0)"""
    S = R["scores"]
    rows = []

    def add(cf, name, kind, key=None, **kw):
        sc = S.get(cf)
        if isinstance(sc, int) and not isinstance(sc, bool):
            rows.append(dict({"cf": cf, "name": name, "kind": kind, "key": key, "score": sc, "ord": len(rows)}, **kw))
    b_names = {}
    for t, cf in R["tier_cf"].items():
        td = (d.get("x265_tiers") or {}).get(t) or {}
        b_names[cf] = len([n for n in td.get("names") or [] if isinstance(n, str)])
        add(cf, rank_level_name(d, t, cf), "rank", t, groups=b_names[cf])
    for t in ("t1", "t2", "t3"):
        cf = (d.get("x264_tier_cf") or {}).get(t)
        if cf:
            add(cf, rank_level_name(d, t), "x264", t)
    add("Large x264 (other group)", LARGE264_LEVEL_NAME, "large",
        "large264")
    for k, (cf, tag) in legacy_label_keys(d).items():
        if cf in R["cfs"]:
            add(cf, legacy_label_word(d, k) or cf, "legacy", k, tag=tag, fixed=k in LEGACY_FIXED_KEYS)
    own = {str(ct.get("name")): ct for ct in (cfg.get("custom_tiers") or []) if isinstance(ct, dict)} \
        if isinstance(cfg.get("custom_tiers"), list) else {}
    for cf in R.get("custom_cf") or []:
        nm = cf[len(arrtool.CUSTOM_TIER_PREFIX):]
        ct = own.get(nm) or {}
        add(cf, nm, "own", nm, groups=list(ct.get("groups") or []), codec=ct.get("codec", "any"))
    rows.append({"cf": "(no rank)", "name": "No rank (a group no list knows)", "kind": "none", "key": None,
                 "score": 0})
    rows.sort(key=lambda r: ladder_order(r, r["score"]))
    return rows


def organizer_own(R, cts):
    """the owner's own ranks as the Organize page's forms show them: [{name, groups, codec, score}]"""
    S = R["scores"] if R else {}
    return [{"name": str(ct.get("name")), "groups": list(ct.get("groups") or []), "codec": ct.get("codec", "any"),
             "score": S.get(arrtool.custom_tier_cf(str(ct.get("name"))), ct.get("score"))} for ct in cts]


# the score thresholds Apply sets in every scored profile: (the arr's key, the Apps check's key, the page's words)
APPLY_THRESHOLDS = (("minFormatScore", "min_score", "Min score"),
                    ("cutoffFormatScore", "until_score", "Upgrade until score"),
                    ("minUpgradeFormatScore", "min_upgrade", "Min upgrade step"))


def profile_apply_thresholds(th, variants, name):
    """review 6 (F1-1): the score thresholds the next Apply sets in the scored profile name, as arrtool's
    profile_target works them out: the library's own (R["thresholds"]), a Keep, Efficient or Lossless copy's over
    them (the data's variants). Organize's cutoff lines and Profiles' "Settings Optimizearr sets" both read it, so
    the two pages say one number. -> {arr key: value}"""
    out = dict(th) if isinstance(th, dict) else {}
    v = arrtool.variant_of(name)
    vd = (variants or {}).get(v) if v and isinstance(variants, dict) else None
    vt = vd.get("thresholds") if isinstance(vd, dict) else None
    if isinstance(vt, dict):
        out.update(vt)
    return out


def organizer_cutoffs(fleet, lib, cfg, R, d, before_apply=False):
    """the cutoff lines across one library's ladder: [{arr, apply, profiles, read, differs}], best first. arr: the
    score the arr stops upgrading at (cutoffFormatScore, from the last Apps check; the config's own when it hasn't
    read the profile); apply: what Apply sets there (a Keep or Efficient copy its own). Profiles with the same two
    numbers share one line. before_apply: the Apps check read the profiles before the last Apply that passed, so its
    numbers are old: each line is the one that Apply set (stale), never "the next Apply sets" (1.1.1)"""
    th = (R.get("thresholds") or {}).get("cutoffFormatScore")
    sp = [x for x in cfg.get("score_profiles") or [] if isinstance(x, str)] \
        if isinstance(cfg.get("score_profiles"), list) else []
    inst = ((fleet or {}).get("instances") or {}).get(lib) if isinstance((fleet or {}).get("instances"), dict) else None
    live = (((inst or {}).get("profiles") or {}).get("quality") or []) if isinstance(inst, dict) else []
    live = [p for p in live if isinstance(p, dict) and isinstance(p.get("name"), str)]

    def apply_of(name):
        return profile_apply_thresholds(R.get("thresholds"), d.get("variants"), name).get("cutoffFormatScore", th)
    matched = [p for p in live if arrtool.base_of(p["name"]) in sp]
    # a Keep copy never upgrades (Apply keeps its Upgrades Allowed off), nor does a profile with it off that Apply
    # won't turn on (the owner's own upgrade_allowed): no cutoff line, and its files are no upgrade candidates. A
    # scored profile with it off today that the next Apply turns on keeps its line (final review 1.0.9 L3)
    picked = [p for p in matched if arrtool.variant_of(p["name"]) != "Keep"
              and (p.get("upgrades") is not False or arrtool.plan_turns_upgrades_on(R, p["name"]))]
    lines = collections.OrderedDict()
    if matched:
        for p in picked:
            a = p.get("until_score")
            a = a if isinstance(a, int) and not isinstance(a, bool) and not before_apply else None
            ap = apply_of(p["name"])
            lines.setdefault((a if a is not None else ap, ap, a is not None), []).append(p["name"])
    else:
        for n in sp:
            lines.setdefault((th, th, False), []).append(n)
        if not sp:                         # no profile named yet: the cutoff Apply sets in every scored profile
            lines[(th, th, False)] = []
    out = [{"arr": k[0], "apply": k[1], "read": k[2], "profiles": v, "differs": k[0] != k[1], "after": k[1],
            "stale": bool(before_apply and matched)}
           for k, v in lines.items() if isinstance(k[0], int)]
    out.sort(key=lambda c: -c["arr"])
    return out


def _org_score_cell(r):
    if r.get("new"):
        return f"<span class='pill p-run'>new</span> {_e(fmt_n(r['after']))}"
    if r.get("gone"):
        return f"<s>{_e(fmt_n(r['score']))}</s> <span class='pill p-run'>goes</span>"
    if r.get("after") is not None and r["after"] != r["score"]:
        return f"{_e(fmt_n(r['score']))} → <b>{_e(fmt_n(r['after']))}</b> <span class='pill p-run'>staged</span>"
    return _e(fmt_n(r["score"]))


def _org_files_cell(r, counting=False, now_pending=False):
    """the files on a row, now and with the staged changes; the word (file or files, by the last count) shows only on
    a phone's card, where no column heading names it. Round 2 (S04-R2-03): while the staged counts are worked out
    (counting) the live count stays and only the after side waits ("208 → …"); while the live ones are (now_pending,
    no earlier count to show) the cell is just "…"."""
    if now_pending:
        return "<span class=mut title='Counting the files'>…</span>"
    n, a = r.get("files"), r.get("files_after")
    last = n or 0 if a is None or a == n else a
    word = f"<span class=fwd> {'file' if last == 1 else 'files'}</span>"
    if a is None and counting:
        return (f"{_e(fmt_n(n or 0))} → <span class=mut title='Counting the files after the staged changes'>…</span>"
                + word)
    if a is None or a == n:
        return _e(fmt_n(n or 0)) + word
    return f"{_e(fmt_n(n or 0))} → <b>{_e(fmt_n(a))}</b>{word}"


def _org_place_select(places, name, aria, current=None, own=None):
    # data-score: the place's score, for the page script's drag to rank (power-rank.mjs); the words say it too.
    # own: an x265 rank's score now, for its last choice "your own score…" (1.1.2, 51)
    opts = "".join(f"<option value='{_e(t)}' data-score={_int(v)}>{_e(w)} · {_e(fmt_n(v))}</option>"
                   for t, w, v in places)
    if isinstance(own, int) and not isinstance(own, bool):
        opts += (f"<option value='{RANK_PLACE_OWN}' data-score={_int(own)}>{_e(RANK_PLACE_OWN_WORDS)} "
                 f"(from {_e(fmt_n(own))})</option>")
    first = ("<option value='' selected>keep its place</option>" if current is not None else
             "<option value='' selected disabled>pick a place…</option>")
    return f"<select name={name} aria-label='{_e(aria)}'{'' if current is not None else ' required'}>{first}{opts}</select>"


def _org_actions(r, v):
    """a row's buttons: Up, Down and Place for the owner's rows (their own ranks: the custom-tier gate; legacy labels:
    the Rank it like staging); none for this tool's ranks (their name is the link to their groups)"""
    lib, places = v["library"], v["places"]
    if r["kind"] == "own" and not r.get("gone"):
        sc = r["after"] if r.get("after") is not None else r["score"]
        out = []
        for up in (True, False):
            out.append(_org_slot(up, organizer_step(places, sc, up) and
                                 post_form(CTIER_POST, {"do": "up" if up else "down", "instance": lib, "key": r["key"]},
                                           "Up" if up else "Down", "small",
                                           aria=f"Move your rank {r['key']} {'up' if up else 'down'} one place")))
        # the hidden fields in post_form's quoted shape: script_form_refusal reads them, so Place goes in place too
        # (the owner's decision 9 of 2026-12-18), as a legacy label's does
        out.append(f"<form class='inline lgpick' method=post action='{CTIER_POST}'><input type=hidden name='do' "
                   f"value='place'><input type=hidden name='instance' value='{_e(lib)}'><input type=hidden name='key' "
                   f"value='{_e(r['key'])}'>{_org_place_select(places, 'place', 'place ' + r['key'])}"
                   f"<button class=small aria-label='Stage the place of {_e(r['key'])}'>Place</button></form>")
        # a jump down the page to that rank's own fold, opened (?open=, as Apps' "details ↓"): no confirm ellipsis
        out.append(f"<a class=small href='{_e(organizer_own_href(lib, r['key']))}'>Edit ↓</a>")
        return "<div class=btnrow>" + "".join(out) + "</div>"
    if r["kind"] == "legacy" and not r.get("fixed"):
        sc = r["after"] if r.get("after") is not None else r["score"]
        out = []
        for up in (True, False):
            # relative, like your own ranks' Up and Down: the server steps from where the label sits when it is
            # pressed (LEGACY_STEP_POST), so a second press in place moves it again. Drawn only where a step exists
            out.append(_org_slot(up, organizer_step(places, sc, up) and
                                 post_form(LEGACY_STEP_POST, {"do": "up" if up else "down", "instance": lib,
                                                              "key": r["key"]}, "Up" if up else "Down", "small",
                                           aria=f"Move {r.get('tag') or r['key']} {'up' if up else 'down'} one place")))
        # the hidden fields in post_form's quoted shape, so PR 7's in-place gate (script_form_refusal: Place on
        # Organize) reads them and a Place a drag picked (power-rank.mjs) is sent in place when the owner presses it
        out.append(f"<form class='inline lgpick' method=post action='{LEGACY_POST}'><input type=hidden name='key' "
                   f"value='{_e(r['key'])}'><input type=hidden name='instance' value='{_e(lib)}'>"
                   "<input type=hidden name='back' value='organize'>"
                   f"{_org_place_select(places, 'place', 'place ' + str(r.get('tag') or r['key']))}"
                   f"<button class=small aria-label='Stage the place of {_e(r.get('tag') or r['key'])}'>Place</button>"
                   "</form>")
        return "<div class=btnrow>" + "".join(out) + "</div>"
    opts = (v.get("rank_opts") or {}).get(r.get("key")) if r["kind"] == "rank" else None
    if opts:
        # 1.1.1 (backlog 40): this version's x265 rank, placed in this library only (rank_places): Up, Down and Place
        # stage a place, never a number. No drag (no data-move): the form works the same with or without script
        sc = r["after"] if r.get("after") is not None else r["score"]
        out = []
        for up in (True, False):
            out.append(_org_slot(up, rank_place_step(opts, sc, up) and
                                 post_form(RANK_PLACE_POST, {"do": "up" if up else "down", "instance": lib,
                                                             "key": r["key"]}, "Up" if up else "Down", "small",
                                           aria=f"Move {r['name']} {'up' if up else 'down'} one place in {lib}")))
        # 1.1.2 (48): the same form shape as a legacy label's and your own rank's (lgpick: with script, one "Place ▾"
        # button that opens the list, power-rank.mjs), rkplace for its own rules
        out.append(f"<form class='inline lgpick rkplace' method=post action='{RANK_PLACE_POST}'><input type=hidden "
                   f"name='do' value='place'><input type=hidden name='instance' value='{_e(lib)}'><input type=hidden "
                   f"name='key' value='{_e(r['key'])}'>{_org_place_select(opts, 'place', 'place ' + r['name'], own=sc)}"
                   f"<button class=small aria-label='Stage the place of {_e(r['name'])} in {_e(lib)}'>Place</button>"
                   "</form>")
        return "<div class=btnrow>" + "".join(out) + "</div>"
    # a row with no button of its own says why in a short line (1.1.2, 48: QxR had none and nothing said so). A rank's
    # name is still the link to its groups on Ranks (B13, 1.1.0 review)
    why = organizer_no_buttons_words(r, v)
    if not why:
        return ""
    # 1.1.2 (R21-06, F3-07): a pointer names the one place it means, with a link and the library
    href = organizer_why_href(r, v)
    if href:
        return (f"<span class='mut nobtn'>{_e(why)} <a class=nw href='{_e(href)}'>"
                f"{'Ladder' if href.startswith(LADDER_PATH) else 'What if'} ({_e(lib)}) →</a></span>")
    return f"<span class='mut nobtn'>{_e(why)}</span>"


def organizer_why_href(r, v):
    """where a row with no button of its own is changed: a rank with your own score at its score box on the Ladder,
    an x264 rank or No rank on What if for this library (a group moves between ranks there)"""
    lib = v["library"]
    k = r.get("kind")
    if k == "rank" and r.get("key") in (v.get("own_scores") or ()) or \
            k == "rank" and "Your own score" in str((v.get("rank_why") or {}).get(r.get("key")) or ""):
        return page_url(LADDER_PATH, lib=lib, row=ladder_row_id(r.get("key"))[3:]) + "#" + ladder_row_id(r.get("key"))
    if k in ("x264", "none"):
        return page_url("/what-if", lib=lib)
    return ""


def organizer_moves_html(r, v):
    """round 2 (S04-R2-14): the staged group moves on a rank row, as the Ladder shows them: "+Tigole (staged)" on the
    rank it goes to, "−Tigole (staged)" on the one it leaves (at most four each, then a count)"""
    if r.get("kind") not in ("rank", "x264") or not r.get("key") or r.get("gone"):
        return ""
    out = []
    for sign, gs in (("+", (v.get("moves_in") or {}).get(r["key"]) or []),
                     ("−", (v.get("moves_out") or {}).get(r["key"]) or [])):
        out += [f" <span class='pill p-run'>{sign}{_e(g)} (staged)</span>" for g in gs[:4]]
        if len(gs) > 4:
            out.append(f" <span class=mut>{sign}{len(gs) - 4} more</span>")
    return "".join(out)


def organizer_row_id(key):
    """1.1.2 (F3-16, R02-2): the id of an Organize row (or-, then its key), so a press without script lands back on
    the row it moved"""
    return "or-" + re.sub(r"[^a-z0-9_-]+", "-", str(key or "").lower())[:60]


def _org_slot(up, html):
    """1.1.2 (48): Up or Down in its own fixed column: an empty slot where the step doesn't exist, so the buttons
    line up from row to row"""
    cls = "bs-up" if up else "bs-down"
    return f"<span class='bslot {cls}'>{html or ''}</span>"


def organizer_no_buttons_words(r, v):
    """why an Organize row has no Up, Down or Place, in a short line (1.1.2, 48)"""
    k = r.get("kind")
    if k == "rank":
        return (v.get("rank_why") or {}).get(r.get("key")) or ""
    if k == "x264":
        return "x264 ranks keep their default order. Move one of their groups on"
    if k == "large":
        return "A size rule, not a rank: it has no place to pick."
    if k == "legacy" and r.get("fixed"):
        return LEGACY_FIXED_WORDS[:1].upper() + LEGACY_FIXED_WORDS[1:] + "."
    if k == "none":
        return "A group no list knows scores 0. Give it a rank on"
    return ""


def rank_place_why(model, lib, key):
    """why one of this version's x265 ranks has no place to pick in library lib (rank_place_options is empty), in
    words: a score of the owner's own, a rank placed with it, or not a rank a place may move"""
    b = arrtool.Builder(model, lib)
    cfg = b.cfg
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    if key in ov:
        return (f"Your own score ({fmt_n(ov.get(key))}), so it has no place to move. Leave its score blank on the "
                "Ladder to place it again.")
    places = arrtool.rank_places_of(cfg)
    by = [k for k, v_ in places.items() if v_ == "with:" + key and k != key]
    if by:
        names = ", ".join(str(((b.d.get("x265_tiers") or {}).get(k) or {}).get("cf") or k) for k in by)
        return (f"{names} {'is' if len(by) == 1 else 'are'} placed with it, so it keeps its place. Move "
                f"{'that rank' if len(by) == 1 else 'those ranks'} first to move this one.")
    if key == "fallback":
        return "It scores x265 releases from groups no rank names. It has no place of its own to pick."
    return "No place to pick for it in this library."


# round 2 (S10-03): one heading for the owner's formats on Organize and on the Ladder (they add or take points)
OWN_ADD_HEADING = "Your formats that change a release's score"
# mobile-18 (1.1.2): Keep scoring and Stop scoring are on the Ladder, beside each format: the words don't send the
# owner to Changes for them
ORGANIZE_OWN_ADD_FROM = {"config": "made in your config", "kept": "yours, kept scoring",
                         "later": "yours, not decided yet: Keep scoring or Stop scoring"}


def signed_n(v):
    """a score as a bonus or a penalty: +300, -500, 0"""
    return ("+" if isinstance(v, int) and v > 0 else "") + fmt_n(v)


def organizer_own_add_html(rows, lib):
    """1.1.2 (49): under the ladder, the owner's formats that add to a release's rank score (Bravo's own "1080":
    +300 on a 1080p release, on top of its rank), with their score in each profile. "" when there are none"""
    rows = [r for r in rows or [] if isinstance(r, dict) and r.get("name")]
    if not rows:
        return ""
    trs = []
    for r in rows:
        ps = [p for p in r.get("profiles") or [] if isinstance(p, (list, tuple)) and len(p) == 2]
        # one score in every profile reads once; else each profile's on its own line
        same = len({p[1] for p in ps}) == 1
        sc = (f"{_e(signed_n(ps[0][1]))} <span class=mut>in {_e(', '.join(str(p[0]) for p in ps))}</span>" if same
              else "<br>".join(f"{_e(signed_n(p[1]))} <span class=mut>in {_e(p[0])}</span>" for p in ps))
        trs.append(f"<tr><td><b>{_e(r['name'])}</b></td><td class=num>{sc}</td>"
                   f"<td class=mut>{_e(ORGANIZE_OWN_ADD_FROM.get(r.get('from'), ''))}</td></tr>")
    return (f"<section class=ownadd id=own-add><h2>{OWN_ADD_HEADING}</h2>"
            f"<p class=mut>A release that matches one of these scores its rank plus or minus these points in "
            f"{_e(lib)}'s profiles, so it can land above or below the rank it has here.</p><p class=mut>Keep or stop one on "
            "<a href='/changes#formats'>Changes</a>. Its score is set in Radarr/Sonarr: Optimizearr doesn't change "
            "formats it didn't build.</p><table><tr><th>format</th><th class=num>points</th><th>where it is set</th></tr>"
            + "".join(trs) + "</table></section>")


def organize_to_ladder(q):
    """1.1.2 (the owner's decision 1 of 2026-12-21): where an old Organize address goes: the Ladder, with its library
    (a checked name), the rank of yours it opened, and the result of a press (msg, error: the flash keys)"""
    q = q if isinstance(q, dict) else {}
    lib = str(q.get("lib") or "")
    op = str(q.get("open") or "")[:40]
    keep = {k: str(q[k]) for k in ("msg", "error") if re.match(r"^[A-Za-z0-9_-]{1,64}\Z", str(q.get(k) or ""))}
    url = page_url(LADDER_PATH, lib=lib if arrtool.INSTANCE_NAME_RX.match(lib) else None,
                   open=op if op and re.match(r"^[^\x00-\x1f<>'\"&]{1,40}\Z", op) else None, **keep)
    return url + ("#" + organizer_own_id(op) if op and "open=" in url else "")


def organizer_own_href(lib, name):
    """Organize → a rank of the owner's "Edit ↓": ?open= unfolds its fold on Your own ranks and #own-… scrolls to
    it"""
    return page_url(LADDER_PATH, lib=lib, tab="own", open=str(name)) + "#" + organizer_own_id(name)


def organizer_own_id(name):
    """the id of a rank of the owner's fold on Organize: own- and its name, lowercased, a space or other mark a dash"""
    return "own-" + re.sub(r"[^a-z0-9_.-]+", "-", str(name).lower())


def _org_who(c):
    """the profiles a cutoff line is for, each name in quotes: a name holds " · " itself ("1080p · Lossless"), so a
    bare comma list read as one more part of the line (review 7, 4: "1080p, 1080p · Lossless")"""
    names = [f"“{n}”" for n in c["profiles"][:4]]
    more = len(c["profiles"]) - 4
    if not names:
        return "every profile this library scores"
    if more > 0:
        return "profiles " + ", ".join(names) + f" and {more} more"
    if len(names) == 1:
        return "profile " + names[0]
    return "profiles " + ", ".join(names[:-1]) + " and " + names[-1]


def _org_who_html(c):
    """_org_who, escaped, with each name's own " · " held to its words (review 8, 4: on a phone "“1080p ·" ended a
    line and "Efficient”" began the next, so the dot read as the line's separator again)"""
    return _e(_org_who(c)).replace(" · ", "&nbsp;·&nbsp;")


def _org_cut_row(c, total_cols=5, lib="", counting=False, now_pending=False):
    """one cutoff line across the ladder: where the arr stops upgrading, for which profiles, and how many files sit
    under it (upgrade candidates) now and with the staged changes"""
    # review 5 (B6): its "today" pill sits right after the score, where the ghost line's "after Apply" one does
    today = " <span class='pill p-mut'>today</span>" if c.get("read") and c.get("differs") else ""
    head = (f"<span class=cutl><b>Upgrades stop at {_e(fmt_n(c['arr']))}</b></span>{today}"
            f"<span class=cutl> · {_org_who_html(c)}</span>")
    lines = []
    if c.get("stale"):
        # 1.1.1: the Apps check read the profile before the last Apply, which set this number
        lines.append(f"Set by the last Apply. The Apps check reads {arr_word(lib)} again a few minutes after an "
                     "Apply.")
    elif not c.get("read"):
        lines.append("From your config: the Apps check hasn't read this profile yet.")
    elif c.get("differs"):
        # review 7 (9): the library's own app, not "Radarr/Sonarr", on one library's ladder
        lines.append(f"{arr_word(lib)} has {fmt_n(c['arr'])} today. The next Apply sets {fmt_n(c['apply'])}.")
    if now_pending:
        # round 2 (S12-O1): the live counts are worked out in the background; the page updates by itself
        lines.append(f"Counting the files below the score where upgrades stop ({fmt_n(c['arr'])})…")
    elif c.get("files"):
        b, a = c.get("below") or 0, c.get("below_after")
        # review 6 (F1-14): what it counts, by name: the score cutoff, not Trends' quality cutoff (Cutoff unmet)
        # round 2 (S10-11): one name for it, with its number: never "cutoff" alone (Wanted's is the quality one)
        w = (f"{fmt_n(b)} of {plural(c['files'], 'file')} {'is' if b == 1 else 'are'} below the score where "
             f"upgrades stop ({fmt_n(c['arr'])}) now")
        if a is None and counting:
            # round 2 (S12-R3): the staged count is still being worked out, said rather than left out
            lines.append(w + ".")
            w = "With the staged changes: counting…"
        elif a is not None and a != b:
            lines.append(w + ".")
            w = f"With the staged changes applied: {fmt_n(a)}"
        lines.append(w if w.endswith("…") else w + ".")
    sub = "".join(f"<br><span class=mut>{_e(x)}</span>" for x in lines)
    # data-cut / data-below: the line's score and the files under it, for the drag preview (power-rank.mjs)
    below = c.get("below_after") if c.get("below_after") is not None else c.get("below")
    # review 4 (B10): a line the next Apply moves wears a gray "today" pill, the pair of its ghost line's amber
    # "after Apply" one (in head, after the score)
    return (f"<tr class=cutrow data-cut={_int(c['arr'])} data-below={_int(below)} "
            f"data-profiles='{_e(' | '.join(c['profiles']))}'><td colspan={total_cols}>"
            f"{head}{sub}</td></tr>")


def _org_ghost_row(c, total_cols=5, lib=""):
    """a faint line where a cutoff will be once the next Apply sets it (the arr has another number today)"""
    # review 2 (2): drawn like the other cutoff lines (a dashed rule, no pattern behind the words), with an "after
    # Apply" pill as Profiles marks a setting the next Apply changes
    # review 6 (F1-1): the score Apply sets and the profiles it sets it in, for tools/numbers_table.py (Profiles'
    # "Upgrade until score" cell says the same number)
    return (f"<tr class='cutrow ghost'{data_counts(after=c['apply'])} data-profiles='{_e(' | '.join(c['profiles']))}'>"
            f"<td colspan={total_cols}><span class=cutl><b>Upgrades stop at "
            f"{_e(fmt_n(c['apply']))}</b></span> <span class='pill p-warn'>after Apply</span> · {_org_who_html(c)}<br>"
            f"<span class=mut>{_e(arr_word(lib))} has {_e(fmt_n(c['arr']))} today.</span></td></tr>")


def _org_cut_lines(cuts):
    """the cutoff lines and, where the next Apply moves one, a ghost line at its new score; best first. 1.1.5 (CHG-3):
    a staged until score moves its line too, read from the arr or not (c["staged"], _ladder_cut_staged)"""
    out = [dict(c, at=c["arr"]) for c in cuts]
    out += [dict(c, at=c["apply"], ghost=True) for c in cuts
            if (c.get("read") or c.get("staged")) and c.get("differs") and isinstance(c.get("apply"), int)]
    out.sort(key=lambda c: (-c["at"], bool(c.get("ghost"))))
    return out


def _org_cut_html(c, lib="", counting=False, now_pending=False):
    return _org_ghost_row(c, lib=lib) if c.get("ghost") else _org_cut_row(c, lib=lib, counting=counting,
                                                                         now_pending=now_pending)


def staged_run_plan_html(back_words="Changes", state=None):
    """1.1.2 (R02-8, R13-F3): Run plan right where the change was staged: a plain form posting the existing
    /changes/plan (it only reads Radarr and Sonarr and writes a plan file), landing on Changes' plan step. No script
    needed, no new route. 1.1.3 (B5): state (changes_plan_state) says what is next: the plan running, or done and
    waiting for Apply (a link to Changes, where Apply… has its own confirm); Run plan only when one is needed"""
    step, n = (state or {}).get("step"), _int((state or {}).get("n"))
    if step == "planning":
        return ("<span class=mut role=status><b>Planning…</b> It only reads Radarr and Sonarr. This page shows the next "
                "step when it is done.</span>")
    if step == "applying":
        return "<span class=mut role=status><b>Applying…</b> <a href='/changes'>Changes shows how far it is →</a></span>"
    if step == "apply":
        many = f" ({plural(n, 'change')})" if n else ""
        return (f"<a class='btn pri' href='/changes'>Review and Apply{many} →</a>"
                " <span class=mut>The plan is done: read it on Changes, then apply it there.</span>")
    return (f"<form class='inline runplan' method=post action='/changes/plan'><button class=pri>Run plan</button>"
            f"</form> <span class=mut>then read it and Apply on <a href='/changes?at=plan#plan'>{_e(back_words)}</a>."
            "</span>")


def organize_staged_html(lib, n, here, arrows=True, counting=False):
    """Organize's staged note (review 4, A1): how many changes are staged in all, and which of them change this
    ladder, so "2 changes staged" never sits over a list of one. n: every staged change; here: the ones for this
    library or every library that move a rank or a score (describe_edit's words)"""
    here = [str(x) for x in here or []]
    k = len(here)
    # round 2 (S04-R2-02): stgn, the count an in-place press rewrites (dialog-inplace.mjs, text only)
    lines = [f"<p><b><span class=stgn>{_e(plural(n, 'change'))}</span> staged.</b></p>"]
    items = "<ul>" + "".join(f"<li>{_e(x)}</li>" for x in here[:12]) + "</ul>"
    if k and k >= n:
        lines.append(f"<p>{'It changes' if k == 1 else 'They change'} {_e(lib)}'s ladder:</p>" + items)
    elif k:
        lines.append(f"<p>{k} of them {'changes' if k == 1 else 'change'} {_e(lib)}'s ladder:</p>" + items)
        lines.append("<p>The other one is for another library or another setting.</p>" if n - k == 1 else
                     f"<p>The other {n - k} are for other libraries or other settings.</p>")
    else:
        lines.append(f"<p>None of them changes {_e(lib)}'s ladder.</p>")
    if counting:
        # batch A's contract (organizer_view counting=True): the files after the staged changes are still counted.
        # Round 2 (S04-R2-03): said plainly, and the page reloads itself meanwhile (render_organizer)
        lines.append(f"<p class=mut>{_e(ORGANIZE_COUNTING_WORDS)}</p>")
    elif k and arrows == "files":
        # round 2 (S04-R2-04): only the files column has arrows
        lines.append("<p>No score changes. The files column shows where files land once you apply (old → new).</p>")
    elif k and arrows == "both":
        lines.append("<p>Below, scores and file counts show as old → new.</p>")
    elif k and arrows:
        lines.append("<p>Below, each staged move shows as its old score → its new score.</p>")
    elif k:
        # review 6 (F1-11): a group joining a rank changes no score, so no row has an arrow: said, never promised
        lines.append("<p>No score on this ladder changes, so no row shows an arrow. A moved group's files count on "
                     "its new rank once you apply it.</p>")
    return (f"<section class=note{data_counts(staged=n, ladder=k)}>" + "".join(lines)
            + f"<div class=orun>{staged_run_plan_html()} <a href='{_e(page_url(LADDER_PATH, lib=lib))}'>Unstage or "
              "edit on the Ladder →</a></div></section>")


ORGANIZE_COUNTING_WORDS = ("Counting the files after the staged changes (a few seconds). This page updates by "
                           "itself.")
ORGANIZE_NOW_COUNTING_WORDS = "Counting the files on each rank (a few seconds). This page updates by itself."
ORGANIZE_STALE_WORDS = ("The file counts below are from the last count. The new ones follow in a few seconds: this "
                        "page updates by itself.")
ORGANIZE_REFRESH_S = 5           # seconds between reloads while the counts are worked out (?norefresh=1 stops it)


def organize_counting_html(v):
    """round 2 (S12-O1, S11-08): what the files column shows while the worker counts, or that it failed, above the
    ladder. "" when the counts are there"""
    if v.get("count_error"):
        return (f"<section class=warn><p>File counts failed: {_e(v['count_error'])}. The ladder below is right; "
                "only its file counts are missing. They are tried again on a later visit.</p></section>")
    if v.get("now_counting"):
        return f"<p class='mut ocount'>{_e(organize_now_counting_words(v.get('now_stale')))}</p>"
    return ""


def organize_now_counting_words(stale):
    """the words while the live counts are worked out: the last count shown meanwhile (stale), or none"""
    return ORGANIZE_STALE_WORDS if stale else ORGANIZE_NOW_COUNTING_WORDS


def render_organizer(v, note="", err=""):
    """/tiers/organize: one Managed library's ladder, best first, with the owner's own rows movable (Up, Down,
    Place: each a staged change), the cutoff lines and the files on each row, now and once the staged changes are
    applied. Offline; every button stages (Changes → plan → Apply), never an arr call"""
    out = [flash_html(note, err)]
    lib = (v or {}).get("library")
    if not lib:
        out.append(no_managed_html((v or {}).get("packs"), "Organize shows one Managed library's ladder."))
        return page("Organize ranks", "".join(out))
    libs = v.get("libraries") or []
    if len(libs) > 1:
        opts = "".join(f"<option{' selected' if n == lib else ''}>{_e(n)}</option>" for n in libs)
        out.append(f"<form class=filters method=get action='{ORGANIZE_PATH}'><select name=lib aria-label=library>"
                   f"{opts}</select><button>Show</button></form>")
    # round 2 (S04-R2-15): one line on top, the rest under "More", so the ladder starts higher on the page
    out.append(help_list(
        [Html(f"<b>{_e(lib)}</b>'s ladder, best first: this tool's ranks, your legacy labels and your own ranks, "
              "each placed by its score. Up, Down and Place stage a change, and the plan runs by itself.")],
        more=["The line across it is where Radarr/Sonarr stops upgrading. A file at or above it is never "
              "replaced. A file below it can still be replaced by a release that scores more.",
              Html("Move your own rows with Up, Down or Place, and this version's x265 ranks too, in this library "
                   "only. Each press is staged on <a href='/changes'>Changes</a>. Nothing changes in Radarr or Sonarr "
                   "until you Apply there."),
              f"A release replaces a file only when it scores at least {fmt_n(v.get('gap'))} more.",
              "Up and Down go to the next place: just above or just below a rank, or the cutoff.",
              "An x265 rank moves as a whole: to the top (over every rank and never replaced), level with another "
              "rank, or back to its default place. The plan lists any file that would score lower.",
              "A rank's name opens its groups on Ranks. Edit on Ladder opens its row on the Ladder, where you can "
              "type a score of your own.",
              # ranks-18 (re-check): the audit's and the Apps check's times as the other pages say them
              Html("File counts come from the last library audit"
                   + (f" ({when_text(v['files_at'])})" if v.get("files_at") else "") + ". Cutoffs come from the last "
                   "Apps check" + (f" ({when_text(v['fleet_at'])})" if v.get("fleet_at") else "")
                   + ". Nothing here calls Radarr or Sonarr.")]))
    if v.get("stage_error"):
        out.append(f"<section class=warn><p>The staged changes can't be shown: {_e(v['stage_error'])}</p></section>")
    if v.get("staged"):
        rows_ = [r for r in v.get("rows") or [] if isinstance(r, dict)]
        sc_ar = any(r.get("new") or r.get("gone") or (r.get("after") is not None and r["after"] != r.get("score"))
                    for r in rows_)
        fl_ar = any(r.get("files_after") is not None and r["files_after"] != r.get("files") for r in rows_)
        arrows = "both" if sc_ar and fl_ar else "files" if fl_ar else sc_ar
        out.append(organize_staged_html(lib, _int(v.get("staged_count")), v.get("staged_here") or [], arrows,
                                        counting=bool(v.get("counting"))))
    out.append(organize_counting_html(v))
    now_pending = bool(v.get("now_counting") and not v.get("now_stale"))
    counting = bool(v.get("counting"))
    if not v.get("files_total") and not now_pending:
        out.append("<div class=mut>No file counts yet: they come from the library audit. "
                   + post_form("/jobs/run", {"job": "audit", "back": page_url(ORGANIZE_PATH, lib=lib)},
                               "Run the library audit", "small") + "</div>")
    rows, cuts = v.get("rows") or [], _org_cut_lines(v.get("cutoffs") or [])
    out.append("<section class='ladder organize'><table data-oa=organize><tr><th>rank</th><th>kind</th><th class=num>score (points)</th>"
               "<th class=num>files</th><th class=act><span class=sr>Actions</span></th></tr>")
    for r in rows:
        sc = r["after"] if r.get("after") is not None else r["score"]
        while cuts and isinstance(sc, int) and sc < cuts[0]["at"]:
            out.append(_org_cut_html(cuts.pop(0), lib, counting, now_pending))
        extra = ""
        if r["kind"] == "own":
            extra = (f"<br><span class=mut>{_e(', '.join(r.get('groups') or [])[:200])} · "
                     f"{_e(CTIER_CODEC_WORDS.get(r.get('codec'), r.get('codec')))}</span>")
        elif r["kind"] == "rank" and r.get("groups"):
            # 1.1.2 (F6-7): the group count a trailing chip on the name's line, so the row stays one line
            extra = f" <span class='gchip mut'>{_e(plural(r['groups'], 'group'))}</span>"
        extra += organizer_moves_html(r, v)
        if r["kind"] in ("rank", "legacy", "own", "x264") and not r.get("gone") and (r.get("key") or r.get("cf")):
            # 1.1.2 (F4-07, F6-1): the one editor: every rank's row on the Ladder
            extra += (f" <a class='small edl nw' aria-label='Edit on Ladder: {_e(r['name'])}' href='{_e(page_url(LADDER_PATH, lib=lib))}#"
                      f"{_e(ladder_row_id(r.get('key') or r['cf']))}'>Edit on Ladder →</a>")
        kind = ORGANIZE_KIND_WORDS.get(r["kind"], r["kind"])
        cls = " class=own" if r["kind"] in ("own", "legacy") else ""
        # the page script's drag to rank reads these (power-rank.mjs): a row it may move (one with a Place form), its
        # score and its files. Dropping a row only picks its Place; the owner presses Place, as without script
        fl = r.get("files_after") if r.get("files_after") is not None else r.get("files")
        movable = (r["kind"] == "own" and not r.get("gone")) or (r["kind"] == "legacy" and not r.get("fixed"))
        cls += (f" data-score={_int(sc)} data-files={_int(fl)} data-name='{_e(r['name'])}'"
                + (" data-move=1" if movable else ""))
        name = f"<b>{_e(r['name'])}</b>"
        if r["kind"] in ("rank", "x264") and r.get("cf"):
            name = (f"<a class=rkn href='{_e(page_url('/tiers', lib=lib, q=r['cf']))}' title='Its groups on Ranks'>"
                    f"{name}</a>")
        rid = f" id='{_e(organizer_row_id(r.get('key') or r.get('cf') or r['name']))}'"
        out.append(f"<tr{rid}{cls}><td>{name}{extra}</td><td>{_e(kind)}</td>"
                   f"<td class='num osc'>{_org_score_cell(r)}</td>"
                   f"<td class=num>{_org_files_cell(r, counting, now_pending)}</td>"
                   f"<td class=act>{_org_actions(r, v)}</td></tr>")
    for c in cuts:
        out.append(_org_cut_html(c, lib, counting, now_pending))
    out.append("</table></section>")
    out.append(organizer_own_add_html(v.get("own_add"), lib))
    out.append(organizer_own_html(v))
    out.append(f"<p class=mut>See also: <a href='{_e(page_url(LADDER_PATH, lib=lib))}'>Ladder</a> (scores, every staged "
               f"change) · <a href='{_e(page_url('/tiers', lib=lib))}'>Ranks</a> (each rank's groups) · "
               f"<a href='{_e(page_url('/what-if', lib=lib))}'>What if</a> (move one group) · <a href='/changes'>"
               "Changes</a> (plan and Apply).</p>")
    # round 2 (S04-R2-03): while the counts are worked out the page reloads itself (Stop auto-refresh: ?norefresh=1)
    return page("Organize ranks", "".join(out), refresh=ORGANIZE_REFRESH_S if counting else False)


# 1.1.1 (backlog 44): Preferences, the owner's taste in one place. It only reads; its buttons are staging that already
# exists (a rank's Place: RANK_PLACE_POST), so Changes → plan → Apply makes anything real. The guards are shown, never
# switched from here
PREFS_PATH = "/preferences"
PREFS_COPY_WORDS = {
    "Standard": "The library's own ladder. Every title is here unless you put it in another list.",
    "Keep": "Keep this copy: upgrades off, the file you have stays.",
    "Efficient": "Prefers smaller files: a compact x265 encode settles a title.",
    # {top}: lossless_top_words, from the tier data itself (1.1.3, A3: it said x265 never replaces such a file)
    "Lossless": "Movies whose x264 file has lossless audio. Only {top} can replace it. Lower x265 ranks score 0. It "
                "goes by the file, not by a list.",
}


PREFS_GUARD_WORDS = {
    "blocked": "A file that scores as blocked waits until you check it",
    "handpicked": "A file picked by hand (Interactive Search or a manual import) is kept",
    "drift": "A file that scores lower than when it was grabbed waits until you look at it",
    "compact": "A title that is mostly one compact group on the library's own ladder is kept",
}


def lossless_top_words():
    """the x265 ranks a Lossless copy still scores, so they can replace a lossless x264 file: "the top x265 ranks
    (Prof, SEV, Sartre, QxR)", read from the tier data (its variants.Lossless.zero_tiers names the ones at 0)"""
    d = tiers_data()
    zero = (((d.get("variants") or {}).get("Lossless") or {}).get("zero_tiers")) or []
    top = [str(v.get("cf") or k).replace("x265 ", "", 1) for k, v in (d.get("x265_tiers") or {}).items()
           if k not in zero and isinstance(v, dict)]
    return "the top x265 ranks" + (f" ({', '.join(top)})" if top else "")


def prefs_copy_words(c):
    """one per-title copy or style's line: what it does"""
    if c.get("kind") == "style":
        base = ("Built from Efficient: compact x265 settles a title too." if c.get("from") == "Efficient" else
                "Built from the library's own ladder.")
        ch = [str(x) for x in c.get("changes") or []]
        return base + (" Its own choices: " + ", ".join(ch) + "." if ch else "")
    if c.get("kind") == "other_base":
        # 1.1.1: another base profile that holds titles here
        return ("Another quality profile this library scores, like Standard. Its quality cutoff is its own." if
                c.get("scored") else
                "Another quality profile in this library. It isn't in the profiles this library scores, so its "
                "titles keep their own settings.")
    w = PREFS_COPY_WORDS.get(c.get("name"), "").replace("{top}", lossless_top_words())
    if c.get("unlisted"):
        w += (" Not in this library's per-title copies (Settings → Libraries): the plan scores this copy by name but "
              "moves no title in or out of it.")
    return w


def _prefs_ladder(v):
    """the ladder best first, the until line where it falls, each row's own choice in words and (an x265 rank) its
    Place form: the existing rank-place staging"""
    lib, until = v["library"], v.get("until")
    # ranks-9 (1.1.2): the "your choice" column only when some row has a choice (a column of blanks read as empty);
    # when it shows, a default row says "default" in words
    rows_ = v.get("rows") or []
    any_choice = any(r.get("place") or r.get("own_score") or r.get("kind") == "own" or r.get("staged")
                     for r in rows_)
    ncol = 4 if any_choice else 3
    # round 2 (S04-R2-15): the score a column here, not a second table of the same ranks
    out = ["<table class=prefl><tr><th>rank, best first</th><th class=num>points</th>"
           + ("<th>your choice</th>" if any_choice else "") + "<th class=act><span class=sr>Actions</span></th></tr>"]
    line = isinstance(until, int) and not isinstance(until, bool)
    # 1.1.2 (R05-03): the line is where the next Apply puts it; say so when the arr has another number today
    later = any(c.get("differs") and c.get("read") for c in v.get("cutoffs") or ())
    stop = "Upgrades stop here after the next Apply." if later else "Upgrades stop here."
    for r in rows_:
        sc = r.get("score")
        if line and isinstance(sc, int) and sc < until:
            out.append(f"<tr class=prefcut><td colspan={ncol}><b>{_e(stop)}</b> <span class=mut>A file at or above "
                       f"this line ({_e(fmt_n(until))} points) is never replaced.</span></td></tr>")
            line = False
        mine = [w for w in ((f"placed {r['place']}" if r.get("place") else ""),
                            ("your own score" if r.get("own_score") else ""),
                            ("your own rank" if r.get("kind") == "own" else "")) if w]
        # 1.1.2 (F6-10, R05-08): a badge only where there is a choice; ranks-9: a default row says so, muted
        choice = "<span class='pill p-find'>" + "</span> <span class='pill p-find'>".join(_e(w) for w in mine) + \
            "</span>" if mine else "<span class=mut>default</span>"
        act = ""
        if r.get("staged"):
            # round 2 (S04-R2-05): a staged score or place shows here too; it is changed or taken back on the Ladder
            choice += f" <span class='pill p-run'>staged: {_e(r['staged'])}</span>"
            act = (f"<a class='small nw' href='{_e(page_url(LADDER_PATH, lib=lib))}#"
                   f"{_e(ladder_row_id(r.get('key')))}'>Unstage on the Ladder →</a>")
        # 1.1.2 (the owner's decision 1 of 2026-12-21): Preferences only reads its ladder; a rank moves on the Ladder
        # (the Edit on Ladder link), its one rank editor
        edl = (f" <a class='small edl nw' aria-label='Edit on Ladder: {_e(r['name'])}' href='{_e(page_url(LADDER_PATH, lib=lib))}#"
               f"{_e(ladder_row_id(r.get('key') or r.get('cf') or r['name']))}'>Edit on Ladder →</a>"
               if r.get("key") or r.get("cf") else "")
        rid = f" id='{_e(pref_row_id(r['key']))}'" if r.get("key") else ""
        out.append(f"<tr{rid}><td><b>{_e(r['name'])}</b> <span class=mut>{_e(ORGANIZE_KIND_WORDS.get(r['kind'], r['kind']))}"
                   f"</span>{edl}</td><td class='num osc'>{_e(fmt_n(sc))}</td>"
                   + (f"<td>{choice}</td>" if any_choice else "") + f"<td class=act>{act}</td></tr>")
    if line:
        out.append(f"<tr class=prefcut><td colspan={ncol}><b>Upgrades stop here.</b> <span class=mut>"
                   f"({_e(fmt_n(until))} points)</span></td></tr>")
    out.append("</table>")
    return "".join(out)


def prefs_ladder_summary(v, opened=False):
    """recheck (ranks-9): Preferences' ladder as a short summary (how many ranks, the best three, the owner's own
    choices), with the whole read-only table, each row's Edit on Ladder link in it, in a fold. Open while a row is
    staged or a press came back here (its row is the address's #pr- anchor); the Ladder stays the one editor"""
    rows_ = [r for r in v.get("rows") or [] if isinstance(r, dict)]
    top = [str(r.get("name") or "") for r in rows_[:3] if r.get("name")]
    mine = sum(1 for r in rows_ if r.get("place") or r.get("own_score") or r.get("kind") == "own")
    staged = any(r.get("staged") for r in rows_)
    best = (f"{_e(plural(len(rows_), 'rank'))}, best first: {_e(', '.join(top))}"
            + (" …" if len(rows_) > 3 else "."))
    yours = (f"{_e(plural(mine, 'rank'))} {'has' if mine == 1 else 'have'} a place, a score or a rank of yours."
             if mine else "Every rank has its default place and score.")
    return (f"<p class=prefsum><span class=ln>{best}</span> <span class=ln>{yours}</span></p>"
            f"<details class='hfold prefall'{' open' if staged or opened else ''}><summary>Every rank, best first "
            f"<span class=mut>({_e(fmt_n(len(rows_)))})</span></summary>{_prefs_ladder(v)}</details>")


def prefs_until_html(v):
    """1.1.2 (R05-03): where upgrades stop, per profile, today and after the next Apply when the two differ ('Upgrades
    stop at 5,600 today; 3,700 after the next Apply'), from the cutoff lines Organize draws (v["cutoffs"]); the plan's
    one number when there are none. The numbers are staged on the Ladder only (ranks-15, 1.1.2)"""
    cuts = [c for c in v.get("cutoffs") or () if isinstance(c, dict) and isinstance(c.get("arr"), int)]
    gap = f"A release replaces a file only when it scores at least {_e(fmt_n(v.get('gap')))} more."
    # 1.1.2 (owner decision 3): where they are changed, a line of its own (one fact a line)
    # ranks-15 (1.1.2): the Ladder, where the same form sits next to the cutoff line
    where = ("<p class=mut>The upgrade-until score, the minimum and the step are staged on the "
             f"<a href='{_e(threshold_ladder_href(v.get('library') or None))}'>Ladder</a>, next to its cutoff "
             "line, then applied on Changes.</p>")
    if not cuts:
        return (f"<p>Upgrades stop at <b>{_e(fmt_n(v.get('until')))}</b> points: a file at or above it is never "
                f"replaced. {gap}</p>{where}")
    lis = []
    for c in cuts:
        if c.get("read") and c.get("differs"):
            w = (f"Upgrades stop at <b>{_e(fmt_n(c['arr']))}</b> today, <b>{_e(fmt_n(c['apply']))}</b> after the next "
                 "Apply")
        elif c.get("stale"):
            w = f"Upgrades stop at <b>{_e(fmt_n(c['arr']))}</b> <span class=mut>(set by the last Apply)</span>"
        else:
            w = f"Upgrades stop at <b>{_e(fmt_n(c['arr']))}</b>"
        lis.append(f"<li>{w} · {_org_who_html(c)}</li>")
    return (f"<ul class=prefu>{''.join(lis)}</ul><p class=mut>A file at or above its line is never replaced. {gap}</p>"
            + where)


def _prefs_copies(v):
    """the library's lists: Standard, Keep, Efficient, Lossless, the owner's styles: what each does, where upgrades
    stop, how many titles hold it"""
    rows = []
    for c in v.get("copies") or []:
        u = c.get("until")
        stop = ("never: upgrades off" if c.get("name") == "Keep" else
                f"{fmt_n(u)} points" if isinstance(u, int) and not isinstance(u, bool) else
                "its own settings" if c.get("kind") == "other_base" else "")
        n_ = plural(_int(c.get("titles")), "title") if v.get("audited") else "not audited yet"
        lst = f" · {_int(c.get('listed'))} listed in overlay.json" if c.get("listed") else ""
        name = (f"Style {c['name']}" if c.get("kind") == "style" else
                f"Standard ({c['profile']})" if c.get("name") == "Standard" and c.get("profile") else c["name"])
        # 1.1.2 (backlog 45): a list that holds titles links to them on Titles by style
        if v.get("audited") and _int(c.get("titles")) and c.get("kind") != "other_base":
            n_ = (f"<a href='{_e(page_url(STYLES_PATH, lib=v.get('library'), style=c['name']))}'>{_e(n_)}</a>")
        else:
            n_ = _e(n_)
        rows.append(f"<tr><td><b>{_e(name)}</b></td><td>{_e(prefs_copy_words(c))}</td><td>{_e(stop)}</td>"
                    f"<td>{n_}{_e(lst)}</td></tr>")
    return ("<table class=prefc><tr><th>list</th><th>what it does</th><th>upgrades stop at</th><th>titles with a file"
            "</th></tr>"
            + "".join(rows) + "</table>")


def render_preferences(v, note="", err=""):
    """/preferences: the owner's taste in plain words, one Managed library at a time (backlog 44)"""
    out = [flash_html(note, err), help_list(
        ["Your taste in one place: which encodes win, where upgrades stop, and which titles follow a list of their own.",
         Html("Ranks are moved and scored on the <a href='" + _e(page_url(LADDER_PATH, lib=v.get("library")))
              + "'>Ladder</a> (Edit on Ladder on each row). Nothing changes in Radarr or Sonarr until you plan and "
              "Apply on Changes."),
         Html("A title moves to Keep, Efficient or one of your styles from its own page (Stage), from To fix, or "
              f"several at once on <a href='{STYLES_PATH}'>Titles by style</a>.")],
        # ranks-18 (re-check): the audit's time as the other pages say it ("15 h ago", the exact time on hover)
        more=[Html("The file counts come from the last library audit"
                   + (f" ({when_text(v['files_at'])})" if v.get("files_at") else "")
                   + ". Nothing here calls Radarr or Sonarr."),
              "A style is a copy of a quality profile with its own ranks and until score. You add one under the "
              "library's styles in the config file."])]
    if v.get("staged_count"):
        out.append(f"<p class=mut>{_e(plural(_int(v['staged_count']), 'change'))} waiting on "
                   "<a href='/changes'>Changes</a>.</p>")
    lib = v.get("library")
    libs = v.get("libraries") or []
    out.append(v.get("asked_note") or "")
    if len(libs) > 1:
        opts = "".join(f"<option{' selected' if n == lib else ''}>{_e(n)}</option>" for n in libs)
        out.append(f"<form class=filters method=get action='{PREFS_PATH}'><select name=lib aria-label=library>"
                   f"{opts}</select><button>Show</button></form>")
    if lib is None:
        out.append(no_managed_html(v.get("packs"), "Preferences shows a Managed library's taste.",
                                   ", or start with the <a href='/wizard'>Setup wizard</a>"))
    else:
        until = v.get("until")
        out.append(f"<section id=ladder><h2>{_e(lib)}: what wins</h2>"
                   + (prefs_until_html(v) if isinstance(until, int) else "")
                   # ranks-9: this table only reads; the Ladder is where it changes
                   + f"<p class=mut>This table only reads. <a href='{_e(page_url(LADDER_PATH, lib=lib))}'>Change "
                     "ranks, scores and where upgrades stop on the Ladder →</a></p>"
                   + prefs_ladder_summary(v, bool(note or err))
                   + f"<p class=mut>More: <a href='{_e(page_url(LADDER_PATH, lib=lib))}'>Ladder</a> (move ranks, "
                     "your own ranks and legacy labels, with file counts) · <a href='/what-if'>What if</a> (move one "
                     "group) · "
                     "<a href='/tiers'>Ranks</a> (each rank's groups).</p></section>")
        out.append("<section id=lists><h2>Titles with a list of their own</h2>" + _prefs_copies(v)
                   + "<p class=mut>Add a copy (Keep, Efficient) on <a href='/settings?tab=libraries'>Settings → "
                     "Libraries</a>. Profile settings are on <a href='/profiles'>Profiles</a>.</p></section>")
    g = v.get("guards") or []
    if g:
        out.append("<section id=guards><h2>The upgrade search's guards</h2><p class=mut>They hold a file you may have "
                   "chosen, so the upgrade search never replaces it. This page only shows them.</p><ul class=prefg>"
                   + "".join(f"<li><span class='pill {'p-ok' if on else 'p-off'}'>{'on' if on else 'off'}</span> "
                             f"{_e(PREFS_GUARD_WORDS.get(g_) or (w[:1].upper() + w[1:]))} <span class=mut>(sweep.{_e(k)})"
                             "</span></li>" for g_, w, k, on in g) + "</ul></section>")
    others = v.get("others") or []
    if others:
        out.append("<section id=others><h2>Other libraries</h2><ul class=prefg>"
                   + "".join(f"<li><b>{_e(n)}</b>: {_e(w)}</li>" for n, w in others)
                   + "</ul><p class=mut>Their ladders aren't managed here: Settings → Libraries changes a library's "
                     "type.</p></section>")
    return page("Preferences", "".join(out), current=PREFS_PATH)


# 1.1.2 (backlog 45): Titles by style, Preferences' second tab. One Managed library's titles by list (Standard, Keep,
# Efficient, Lossless and its styles) from the last audit, with where each title's choice comes from. Read only: its
# one form is the existing bulk staging (BULK_POST: the pending overlay.json; "Standard" takes a title out of Keep,
# Efficient or a style at the next plan → Apply). Works without script: filters are a GET form, Select all a link
STYLES_PATH = "/styles"
STYLES_PAGE = 50                 # rows a page: Select all on this page ticks at most BULK_MAX (one press stages them)
STYLES_SORTS = ("title", "size", "x264")
STYLES_SORT_WORDS = {"title": "by title", "size": "biggest first", "x264": "most x264 files first"}
STYLES_SOURCES = ("arr", "overlay", "file", "ladder")
STYLES_MOSTLY = ("x264", "x265")
# the bulk staging's way back to this page: its own address with its filters (page_url's percent-encoded values)
STYLES_BACK_RX = re.compile(r"^/styles(?:\?[A-Za-z0-9_.~=&%+-]{1,400})?\Z")


def styles_move_button(v):
    """1.1.2 (F3-09): the bulk bar's button for one list, named for what it does: Move selected to Keep"""
    return (f"<button name=variant value='{_e(v)}' title='At most {BULK_MAX} titles a press; nothing changes in Radarr "
            f"or Sonarr until you plan and Apply on Changes'>Move selected to {_e(v)}</button> ")


def styles_source_words(r, app):
    """where a row's list comes from, in words"""
    arr = APP_NAMES.get(app, "Radarr/Sonarr")
    lst = r.get("listed")
    if r.get("src") == "overlay":
        w = f"overlay.json: {lst}"
        return w + (f" (moves to {lst} at the next Apply)" if lst != r.get("style") else "")
    if r.get("src") == "file":
        # 1.1.2 (F4-15): said from the files the row counts, so the two never disagree
        if _int(r.get("x265")) and not _int(r.get("x264")):
            return "the file: lossless audio"
        return "the file: an x264 file with lossless audio"
    if r.get("src") == "arr":
        return f"picked in {arr} (not in overlay.json)"
    return "the library's own ladder"


def render_styles(v, note="", err="", select_all=False, hide_staged=False):
    """/styles: one Managed library's titles in one list, filtered, each with a tick box for Stage selected.
    select_all: every row not staged yet starts ticked; hide_staged: rows already staged are left out (1.1.2)"""
    lib = v.get("library")
    out = [flash_html(note, err)]
    if lib is None:
        out.append(no_managed_html(v.get("packs"), "Titles by style lists a Managed library's titles by Keep, Efficient "
                                                   "and your styles."))
        return page("Titles by style", "".join(out), current=STYLES_PATH)
    app, style = v.get("app"), v.get("style") or "Standard"
    arr = APP_NAMES.get(app, "Radarr/Sonarr")
    out.append(help_list(
        [f"Every title of {lib} sits in one list: Standard (the library's own ladder), Keep, Efficient, Lossless or "
         "one of your styles. The list is the quality profile the title has in " + arr + ".",
         Html("Tick titles and <b>Stage selected</b> to move them. <b>Standard</b> takes a title out of Keep, Efficient "
              "or a style. Nothing changes in Radarr or Sonarr until you plan and Apply on <a href='/changes'>"
              "Changes</a>.")],
        more=[Html("The titles and file counts come from the last library audit"
                   + (f" ({when_text(v['files_at'])})" if v.get("files_at") else "")
                   + ". Nothing here calls Radarr or Sonarr."),
              f"Picked in {arr}: the title is in that profile in {arr} and overlay.json doesn't name it. The plan "
              "leaves it there until you stage another list for it."]))
    if v.get("staged_count"):
        out.append(f"<p class=mut>{_e(plural(_int(v['staged_count']), 'change'))} waiting on "
                   "<a href='/changes'>Changes</a>.</p>")
    if not v.get("stageable"):
        # 1.1.2 (F4-15): said first, above the filters
        out.append("<p class=warn>Nothing can be staged for this library: give it a Keep or Efficient copy on "
                   "<a href='/settings?tab=libraries'>Settings → Libraries</a> first.</p>")
    keep = {"lib": lib, "style": style}
    links = " · ".join(
        (f"<b aria-current=true>{_e(s_)} ({_e(fmt_n(n_))})</b>" if s_ == style else
         f"<a href='{_e(page_url(STYLES_PATH, lib=lib, style=s_))}'>{_e(s_)} ({_e(fmt_n(n_))})</a>")
        for s_, n_ in v.get("styles") or [])
    libs = v.get("libraries") or []
    pick = ("<label class=sr for=slib>Library</label><select id=slib name=lib>" + "".join(
        f"<option{' selected' if n == lib else ''}>{_e(n)}</option>" for n in libs) + "</select>") \
        if len(libs) > 1 else f"<input type=hidden name=lib value='{_e(lib)}'>"

    def sel(name, label, opts, cur):
        return (f"<label class=sr for=s{_e(name)}>{_e(label)}</label><select id=s{_e(name)} name={_e(name)}>" + "".join(
            f"<option value='{_e(k)}'{' selected' if k == cur else ''}>{_e(w)}</option>" for k, w in opts) + "</select>")
    src_opts = [("", "chosen anywhere"), ("arr", f"picked in {arr}"), ("overlay", "listed in overlay.json")] + \
        ([("file", "by the file (Lossless)")] if app == "radarr" else [])
    out.append(f"<section id=list><h2>{_e(lib)}: {_e(style)}</h2><p class=stylinks>{links}</p>"
               f"<form class=filters method=get action='{STYLES_PATH}'>{pick}"
               f"<input type=hidden name=style value='{_e(style)}'>{q_input(v.get('q'), 'filter by title or year')}"
               + sel("src", "Where the choice comes from", src_opts, v.get("src") or "")
               + sel("mostly", "Files", [("", "any files"), ("x264", "mostly x264"), ("x265", "mostly x265")],
                     v.get("mostly") or "")
               + sel("sort", "Order", [(k, STYLES_SORT_WORDS[k]) for k in STYLES_SORTS], v.get("sort"))
               + sel("staged", "Staged titles", [("", "staged shown"), ("hide", "hide staged")],
                     "hide" if hide_staged else "")
               + "<button>Show</button>"
               + (f" <a href='{_e(page_url(STYLES_PATH, **keep))}'>Clear</a>"
                  if v.get("q") or v.get("src") or v.get("mostly") or hide_staged else "") + "</form>")
    if not v.get("audited"):
        out.append("<p class=mut>No library audit yet: run <b>audit</b> on <a href='/system/tasks'>Tasks</a>, then "
                   "come back.</p></section>")
        return page("Titles by style", "".join(out), current=STYLES_PATH)
    here = page_url(STYLES_PATH, lib=lib, style=style, q=v.get("q"), src=v.get("src"), mostly=v.get("mostly"),
                    sort=v.get("sort") if v.get("sort") != STYLES_SORTS[0] else "",
                    staged="hide" if hide_staged else "",
                    page=v.get("page") if _int(v.get("page")) > 1 else "")
    fid = "bulk-styles"
    ov = {lib: list(v.get("stage") or [])} if v.get("stageable") else {}       # bulk_cb: this library takes one
    rows = v.get("rows") or []
    hidden = 0
    if hide_staged:
        hidden = sum(1 for r in rows if r.get("staged"))
        rows = [r for r in rows if not r.get("staged")]
    # 1.1.2 (R08-5): the bulk bar comes after the table, so its sticky foot follows the ticked rows
    bar = bulk_bar(fid, BULK_POST, here, [styles_move_button(x) for x in v["stage"]],
                   "<span class=mut><span class=tkoff>Tick titles first.</span> Nothing changes in Radarr and "
                   "Sonarr until you plan and Apply on Changes.</span>"
                   + bulk_caps_line([("to stage", BULK_MAX)])
                   + f"<span class=bsall>{select_all_links(here, select_all)}</span>") \
        if v.get("stage") and rows else ""
    if not rows:
        out.append(nothing_matches(v.get("q"), page_url(STYLES_PATH, **keep), f" in {style}") if
                   (v.get("q") or v.get("src") or v.get("mostly")) else
                   f"<p class='mut emptyl'>No title of {_e(lib)} is in {_e(style)}.</p>")
    else:
        body = []
        for r in rows:
            # 1.1.2 (R08-6): Select all leaves a title already staged unticked (it would only use up the cap)
            cb = bulk_cb(fid, ov, lib, r["item"], select_all and not r.get("staged"), r["title"]) \
                if v.get("stage") else ""
            yr = f" <span class=mut>({_e(r['year'])})</span>" if r.get("year") else ""
            prof = f"<div class=mut>{_e(r['profile'])}</div>" if r.get("profile") else ""
            stg = (f"<div><span class='pill p-find'>staged: {_e(variant_words(r['staged']))}</span></div>"
                   if r.get("staged") else "")
            body.append(f"<tr><td>{cb} {title_link(r['title'], lib, r['item'], {lib: {'app': app}})}{yr}"
                        f"{prof}</td><td class=num>{_e(fmt_n(r['files']))}</td><td class=num>{_e(fmt_gb(r['size']))}"
                        f"</td><td class=num>{_e(fmt_n(r['x264']))} / {_e(fmt_n(r['x265']))}</td>"
                        f"<td>{_e(', '.join(r.get('groups') or [])) or '<span class=mut>none named</span>'}</td>"
                        f"<td>{_e(styles_source_words(r, app))}{stg}</td></tr>")
        out.append("<table class=styl><tr><th>title</th><th class=num>files</th><th class=num>size</th>"
                   "<th class=num>x264 / x265</th><th>main groups</th><th>where the choice comes from</th></tr>"
                   + "".join(body) + "</table>" + bar)
        n_, pg, pages = _int(v.get("total")), _int(v.get("page")) or 1, _int(v.get("pages")) or 1
        nav = [f"{_e(plural(n_, 'title'))}"] + ([f"{_e(plural(hidden, 'staged title'))} hidden on this page"]
                                                 if hidden else [])
        if pages > 1:
            nav.append(f"page {pg} of {pages}")

            def at(p_):
                return page_url(STYLES_PATH, lib=lib, style=style, q=v.get("q"), src=v.get("src"),
                                mostly=v.get("mostly"), sort=v.get("sort") if v.get("sort") != STYLES_SORTS[0] else "",
                                staged="hide" if hide_staged else "", page=p_ if p_ > 1 else "")
            if pg > 1:
                nav.append(f"<a href='{_e(at(pg - 1))}'>Previous</a>")
            if pg < pages:
                nav.append(f"<a href='{_e(at(pg + 1))}'>Next</a>")
        out.append("<p class=mut>" + " · ".join(nav) + "</p>")
    out.append("</section>")
    return page("Titles by style", "".join(out), current=STYLES_PATH)


def organizer_own_html(v):
    """Organize → Your own ranks: what one is, a form to add one, and each one's Change… and Remove… (each goes to a
    confirm page, then stages on Changes)"""
    lib, places = v["library"], v["places"]
    own = v.get("own") or []
    out = ["<section id=own><h2>Your own ranks</h2>", help_list(
        ["A rank of your own puts release groups you pick at a score you pick, in this library only.",
         "A group in it leaves the rank it had here (a rank move for this library), so a file never scores two "
         "ranks at once.",
         "Each rank becomes one format in Radarr/Sonarr, named “" + arrtool.CUSTOM_TIER_PREFIX + "…”, "
         "after you plan and Apply on Changes."],
        more=[f"Up to {arrtool.CUSTOM_TIERS_MAX} ranks a library, {arrtool.CUSTOM_TIER_GROUPS_MAX} groups a rank.",
              "Taken out later, its format stops scoring at the next Apply. Its groups stay out of their old ranks "
              "until you put them back (Ranks → Ranks in use).",
              "Older versions of Optimizearr can't read a config with ranks of your own: to go back, roll the config "
              "back on Settings → General → Config backups."])]
    codecs = "".join(f"<option value='{k}'>{_e(w)}</option>" for k, w in CTIER_CODEC_WORDS.items())

    def fields(ct=None):
        nm, gs = (ct or {}).get("name", ""), ", ".join((ct or {}).get("groups") or [])
        cd = "".join(f"<option value='{k}'{' selected' if ct and ct.get('codec', 'any') == k else ''}>{_e(w)}</option>"
                     for k, w in CTIER_CODEC_WORDS.items()) if ct else codecs
        return (f"<label>Name <input name=name maxlength=40 required value='{_e(nm)}'></label>"
                f"<label>Release groups <input name=groups maxlength=1700 required value='{_e(gs)}' "
                "placeholder='e.g. GroupA, GroupB'></label>"
                f"<label>Codec <select name=codec>{cd}</select></label>"
                f"<label>Place {_org_place_select(places, 'place', 'place', current=(ct or {}).get('score') if ct else None)}"
                "</label>")
    op = str(v.get("open") or "").lower()
    for ct in own:
        nm = str(ct["name"])
        out.append(f"<details class=fold id='{_e(organizer_own_id(nm))}'{' open' if op and op == nm.lower() else ''}>"
                   f"<summary>{_e(ct['name'])} · score {_e(fmt_n(ct['score']))} · "
                   f"{_e(plural(len(ct['groups']), 'group'))}</summary>"
                   f"<form class=ctform method=post action='{CTIER_POST}'><input type=hidden name=do value=edit>"
                   f"<input type=hidden name=instance value='{_e(lib)}'><input type=hidden name=key "
                   f"value='{_e(ct['name'])}'>{fields(ct)}<button>Change…</button></form>"
                   + post_form(CTIER_POST, {"do": "remove", "instance": lib, "key": ct["name"]}, "Remove…", "small",
                               aria=f"Remove your rank {ct['name']}") + "</details>")
    if len(own) < arrtool.CUSTOM_TIERS_MAX:
        out.append(f"<h3>Add a rank of your own</h3><form class=ctform method=post action='{CTIER_POST}'>"
                   f"<input type=hidden name=do value=add><input type=hidden name=instance value='{_e(lib)}'>"
                   f"{fields()}<button class=pri>Add…</button></form>")
    out.append("</section>")
    return "".join(out)


def ctier_confirm_text(req):
    """the confirm page for adding, changing or removing one of the owner's own ranks: what is staged (the rank, the
    groups that leave their rank in this library), what stays, the undo"""
    lib, val, old = req["instance"], req.get("value"), req.get("old") or {}
    if req["do"] == "remove":
        gs = [str(g) for g in old.get("groups") or []]
        body = (f"<h2>Remove your rank {_e(req['key'])} from {_e(lib)}?</h2>"
                + (f"<p><b>Its groups stay on “no rank” in {_e(lib)}:</b> {_e(', '.join(gs))}.</p>"
                   "<p>Removing the rank doesn't move them back. Until you do, their files get no rank score.</p>"
                   "<p>Move each back with What if, or Stage: every library's rank on Ranks → Ranks in use.</p>"
                   if gs else ""))
        does = (f"Stages taking <b>{_e(req['key'])}</b> out of {_e(lib)}'s config on Changes. At the next plan and "
                f"Apply its format (“{_e(arrtool.custom_tier_cf(req['key']))}”) scores 0 in every profile.")
        keeps = ("Its groups' rank moves to “no rank” (they stay). Every other library, rank and score. Nothing "
                 "reaches Radarr or Sonarr until you Apply.")
        detail = f"<p>Groups: {_e(', '.join(old.get('groups') or []))}. Score now: {_e(fmt_n(old.get('score')))}.</p>"
    else:
        what = "Add" if req["do"] == "add" else "Change"
        body = (f"<h2>{what} your rank {_e(val['name'])} in {_e(lib)}?</h2>"
                f"<p><b>Score {_e(fmt_n(val['score']))}</b>: {_e(req.get('where') or '')}.</p>"
                f"<p>Groups: {_e(', '.join(val['groups']))} · {_e(CTIER_CODEC_WORDS.get(val['codec'], val['codec']))}"
                "</p>")
        if req["do"] == "edit" and old and old.get("name") != val["name"]:
            body += f"<p>Renamed from {_e(old.get('name'))}: the old format stops scoring at the next Apply.</p>"
        dropped = [str(g) for g in old.get("groups") or []
                   if str(g).lower() not in {str(x).lower() for x in val["groups"]}] if req["do"] == "edit" else []
        if dropped:
            body += (f"<p><b>Taken out, they stay on “no rank” in {_e(lib)}:</b> {_e(', '.join(dropped))}. Changing "
                     "the rank doesn't move them back: move each back with What if, or Stage: every library's rank "
                     "on Ranks → Ranks in use.</p>")
        if req.get("moves"):
            body += ("<p>These groups leave the rank they have in " + _e(lib) + " (a rank move for this library "
                     "only, staged with it):</p><ul>"
                     + "".join(f"<li>{_e(g)}: from {_e(w)}</li>" for g, w in req["moves"]) + "</ul>")
        does = (f"Stages the rank on Changes ({_e(lib)}'s <code>custom_tiers</code> in instances.json"
                + (f", and {_e(plural(len(req['moves']), 'rank move'))}" if req.get("moves") else "")
                + "). Plan and Apply there put it in Radarr/Sonarr as one format, "
                f"“{_e(arrtool.custom_tier_cf(val['name']))}”.")
        keeps = "Every other library, rank and score. Nothing reaches Radarr or Sonarr until you Apply."
        detail = (f"<p>Score {_e(str(val['score']))}; groups {_e(', '.join(val['groups']))}; codec "
                  f"{_e(val['codec'])}.</p>")
    undo = ("before Apply, Remove the line on Changes (or Discard). After Apply, Remove… here stages taking it out, "
            "or Settings → General → Config backups → Roll back.")
    return confirm_text(body, does=does, keeps=keeps, undo=undo, detail=detail)


THRESHOLD_WORDS = {"cutoffFormatScore": "stops upgrading at score {x}", "minFormatScore": "grabs nothing under score {x}",
                   "minUpgradeFormatScore": "upgrades only for at least {x} more points"}


def variant_notes(d, rows=None):
    """one line per variant profile: what it changes besides scores. rows: one library's ladder (tier_ladder_rows):
    the ranks a variant scores 0 are counted on that ladder only, so the count matches the table"""
    on = {str(r.get("tier")) for r in rows or [] if isinstance(r, dict)} if rows is not None else None
    out = {}
    for v, vd in (d.get("variants") or {}).items():
        bits = []
        if (vd.get("fields") or {}).get("upgradeAllowed") is False:
            bits.append("upgrades off: the file it has stays")
        for k, x in (vd.get("thresholds") or {}).items():
            bits.append(THRESHOLD_WORDS[k].format(x=f"{x:,}" if isinstance(x, int) else x) if k in THRESHOLD_WORDS
                        else f"{key_label(k)} {x}")
        zt = [t for t in vd.get("zero_tiers") or [] if on is None or str(t) in on]
        if zt:
            bits.append(f"{plural(len(zt), 'lower x265 rank')} on this ladder score{'s' if len(zt) == 1 else ''} 0 "
                        "(lossless audio wins)" if on is not None else
                        f"{plural(len(zt), 'lower x265 rank')} score{'s' if len(zt) == 1 else ''} 0 "
                        "(lossless audio wins)")
        out[v] = "; ".join(bits)
    return out


def ladder_profiles(ic):
    """a library's scored base profiles (score_profiles, never a Keep/Efficient/Lossless copy) -> [name]"""
    sp = ic.get("score_profiles") if isinstance(ic, dict) else None
    return [p for p in sp if isinstance(p, str) and p and arrtool.variant_of(p) is None] \
        if isinstance(sp, list) else []


def ladder_own_variants(ic, allv):
    """the variant profiles a library uses (its Per-title copies, features.variants), in the ladder's order"""
    f = ic.get("features") if isinstance(ic, dict) else None
    have = _wiz_variants(f) if isinstance(f, dict) else []
    return [v for v in allv if v in have]


def ladder_scored_copies(ic, allv, live=()):
    """recheck (ranks-3): the copies a library's scored profiles are, by name, whatever Per-title copies says: a
    "1080p · Lossless" that score_profiles names, or that the last Apps check read and arrtool.scored_by_name scores
    (Apply scores it with the Lossless scores: planning.profile_target goes by the name). In the ladder's order"""
    sp = [x for x in ic.get("score_profiles") or [] if isinstance(x, str)] \
        if isinstance(ic, dict) and isinstance(ic.get("score_profiles"), list) else []
    names = sp + [n for n in live or () if isinstance(n, str) and arrtool.scored_by_name(n, sp)]
    have = {arrtool.variant_of(n) for n in names}
    return [v for v in allv if v in have]


def key_label(k):
    """a config key as words: hevc_webdl_untouched -> 'hevc webdl untouched'"""
    return str(k).replace("_", " ").replace("-", " ")


def _merge_into(dst, src):
    """src's keys into dst: maps merge key by key, everything else (lists, numbers) replaces"""
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge_into(dst[k], v)
        else:
            dst[k] = copy.deepcopy(v)


def materialize_import(cfg, e):
    """a staged import into the config: each block merged key by key; per library, each profile or size entry
    replaced whole and keep_formats added to"""
    for b, v in (e.get("blocks") or {}).items():
        if not isinstance(cfg.get(b), dict):
            cfg[b] = collections.OrderedDict()
        _merge_into(cfg[b], v)
    for n, v in (e.get("instances") or {}).items():
        ic = cfg["instances"][n]
        for k in ("quality_profiles", "quality_sizes"):
            if v.get(k):
                d = ic.get(k) if isinstance(ic.get(k), dict) else collections.OrderedDict()
                ic[k] = d
                for name, val in v[k].items():
                    d[name] = copy.deepcopy(val)
        if v.get("keep_formats"):
            cur = ic.get("keep_formats") if isinstance(ic.get("keep_formats"), list) else []
            ic["keep_formats"] = cur + [x for x in v["keep_formats"] if x not in cur]


def moves_by_label(doc):
    """{"GROUP" or "GROUP in LIBRARY": target}: every rank move of a rank-moves document, a library's own named"""
    return {(g if lib is None else f"{g} in {lib}"): t for (g, lib), t in arrtool.rank_moves_flat(doc).items()}


def materialize_cformat(ic, e):
    """one staged TRaSH custom format applied to one instance's config (in place): it replaces the custom_formats
    entry of the same name, or is added last"""
    lst = list(ic.get("custom_formats") or []) if isinstance(ic.get("custom_formats"), list) else []
    at = next((i for i, x in enumerate(lst) if isinstance(x, dict) and x.get("name") == e["value"]["name"]), None)
    if at is None:
        lst.append(e["value"])
    else:
        lst[at] = e["value"]
    ic["custom_formats"] = lst


# a format choice on Changes: (button words, staged words)
FMTKEEP_WORDS = collections.OrderedDict((
    ("keep", ("Keep it scored as it is", "keep {name} scored as it is")),
    ("zero", ("Stop scoring it", "stop scoring {name}: 0 in the profiles it scores")),
    ("later", ("Decide later", "decide later about {name}: the plan leaves it as it is"))))


def materialize_fmtkeep(ic, e):
    """one format choice into a library's config: in keep_formats, in zero_formats, or in neither (later)"""
    for key in ("keep_formats", "zero_formats"):
        cur = [x for x in ic.get(key) or [] if x != e["key"]] if isinstance(ic.get(key), list) else []
        if e["choice"] == {"keep_formats": "keep", "zero_formats": "zero"}[key]:
            cur.append(e["key"])
        if cur:
            ic[key] = cur
        else:
            ic.pop(key, None)


def describe_edit(e):
    """one staged edit in words; an edit with a missing or odd key (a hand edit, another version) is shown as its raw
    JSON, never a page error"""
    try:
        return _describe_edit(e)
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        try:
            raw = json.dumps(e, ensure_ascii=False, sort_keys=True, default=str)
        except (TypeError, ValueError):
            raw = repr(e)
        return f"{e.get('kind') if isinstance(e, dict) else '?'} (not readable by this version): {raw[:200]}"


# 1.1.3 (Q-01): the ranks one move of the Ladder shifts are one staged change each in the list, and one row on the page:
# the same "press" on each says they belong together, so Unstage never takes half a swap back (two ranks tied, one
# lowered). A later move that shifts one of them joins it: neither can be taken back without the other
MOVE_JOINED = "It builds on a move staged before it: they are one line, and Unstage takes both back."


def link_places(before, edits, lib, keys):
    """edits with library lib's places of `keys`, and of every rank linked with one of them in `before`, linked as one
    move: a fingerprint of the places themselves, so a plan of the same places still reads as current. 1.1.5: a move in
    every Managed library is staged a library at a time from one `before`, so a place of another library that `before`
    hasn't came with this press: those are linked with it too, one change to list and to unstage"""
    comp = set(keys)
    linked = collections.defaultdict(set)
    for e in before:
        if e.get("kind") == "place" and e.get("instance") == lib and e.get("press"):
            linked[e["press"]].add(e.get("key"))
    for _ in linked:
        for ks in linked.values():
            if ks & comp:
                comp |= ks
    mem = [i for i, e in enumerate(edits) if e.get("kind") == "place" and e.get("instance") == lib
           and e.get("key") in comp]
    if not mem:
        return list(edits)
    new = [i for i, e in enumerate(edits) if e.get("kind") == "place" and e.get("instance") != lib and e not in before]
    marks = {edits[i]["press"] for i in new if edits[i].get("press")}
    mem = sorted(set(mem) | set(new) | {i for i, e in enumerate(edits) if e.get("kind") == "place"
                                        and e.get("press") in marks})
    libs = {edits[i].get("instance") for i in mem}
    what = [lib] + sorted([str(edits[i].get("key")), str(edits[i].get("value"))] for i in mem) if len(libs) == 1 else \
        sorted([str(edits[i].get(k)) for k in ("instance", "key", "value")] for i in mem)
    pid = hashlib.sha256(json.dumps(what).encode()).hexdigest()[:12] if len(mem) > 1 else None
    out = list(edits)
    for i in mem:
        out[i] = {k: v for k, v in edits[i].items() if k != "press"}
        if pid:
            out[i]["press"] = pid
    return out


def linked_edits(edits, i):
    """the indexes of the staged changes that go with number i (itself, and the rest of the same Ladder move, in every
    library it was staged in)"""
    e = edits[i]
    p = e.get("press") if isinstance(e, dict) and e.get("kind") == "place" else None
    return [j for j, x in enumerate(edits) if j == i or
            (p and isinstance(x, dict) and x.get("kind") == "place" and x.get("press") == p)]


def staged_rows(edits):
    """[(the first one's index, [the changes])]: the staged changes as the page lists and counts them, a Ladder move
    that shifts several ranks as one"""
    out, seen = [], set()
    for i in range(len(edits or ())):
        if i not in seen:
            js = linked_edits(edits, i)
            seen.update(js)
            out.append((i, [edits[j] for j in js]))
    return out


def describe_row(es):
    """one row of staged_rows in words"""
    if len(es) == 1:
        return describe_edit(es[0])
    libs = list(dict.fromkeys(e.get("instance") for e in es))
    if len(libs) > 1:
        # 1.1.5: one press in every Managed library: said once where the libraries take the same places
        each = {n: {str(e.get("key")): e.get("value") for e in es if e.get("instance") == n} for n in libs}
        if all(x == each[libs[0]] for x in each.values()):
            one = describe_row([e for e in es if e.get("instance") == libs[0]])
            one = re.sub(r"^[^:]*: ", "", one).split(", in " + str(libs[0]) + " only")[0]
            said = f"{', '.join(libs[:-1])} and {libs[-1]}: {one}"
        else:
            said = " · ".join(re.sub(r" \(moved together: .*\)\Z", "", describe_row(
                [e for e in es if e.get("instance") == n])) for n in libs)
        return f"{said} (one move in {len(libs)} libraries: Unstage takes back all of it)"
    lib, by = es[0].get("instance"), {str(e.get("key")): e.get("value") for e in es}
    if len(by) == 2 and all(by.get(str(v)[5:]) == "slot:" + k for k, v in by.items()):
        a, b = by
        return f"{lib}: {tier_word(a)} and {tier_word(b)} swap places, in {lib} only"
    each = [tier_word(k) + (" back to its default place" if v is None else
                            " " + arrtool.rank_place_words(tiers_data(), v)) for k, v in by.items()]
    return (f"{lib}: {', '.join(each[:-1])} and {each[-1]}, in {lib} only (moved together: Unstage takes back all "
            f"{len(each)})")


def staged_words(edits):
    return [describe_row(es) for _, es in staged_rows(edits)]


def staged_count(edits):
    """how many staged changes the page says there are (staged_rows)"""
    return len(staged_rows(edits))


def _describe_edit(e):
    if e["kind"] == "import":
        parts = list(e.get("blocks") or {}) + [f"{n}: {', '.join(v)}" for n, v in (e.get("instances") or {}).items()]
        return (f"Import from {arrtool.IMPORT_LABEL.get(e.get('source'), e.get('source'))}: "
                f"{'; '.join(parts)} (instances.json)")
    if e["kind"] == "ctier":
        v = e.get("value")
        if v is None:
            return f"{e['instance']}: remove your rank {e['key']} (instances.json; its format stops scoring)"
        return (f"{e['instance']}: your rank {v['name']} at score {fmt_n(v['score'])}: {', '.join(v['groups'][:8])}"
                f"{' …' if len(v['groups']) > 8 else ''}{'' if v.get('codec', 'any') == 'any' else ', ' + v['codec'] + ' only'}"
                f"{'' if str(e['key']) == str(v['name']).lower() else ' (was ' + str(e['key']) + ')'} (instances.json)")
    if e["kind"] == "cformat":
        v = e.get("value") or {}
        return (f"{e['instance']}: custom format {v.get('name')}, score {v.get('score')} "
                f"({str(v.get('_template') or 'TRaSH').split(' (')[0]}; instances.json)")
    if e["kind"] == "profile" and e.get("section") == THRESHOLD_SECTION:
        # 1.1.2 (owner decision 3): the library's own score thresholds, in the page's words
        if e.get("value") is None:
            return (f"{e['instance']}: score thresholds back to the defaults, in every profile it scores "
                    "(instances.json)")
        sets = ", ".join(f"{THRESHOLD_LABEL.get(k, k)} {fmt_n(v)}" for k, v in e["value"].items()
                         if k in THRESHOLD_LABEL)
        return f"{e['instance']}: score thresholds in every profile it scores: {sets[:300]} (instances.json)"
    if e["kind"] == "profile":
        what = PROFILE_LABEL.get(e["section"], e["section"])
        m = e["match"]
        name = ("default (no tags)" if not m else "tags " + ", ".join(m)) if e["section"] == "delay_profiles" else m
        if e.get("value") is None:
            return f"{e['instance']}: stop managing the {what} {name} (instances.json; Radarr/Sonarr's profile stays)"
        sets = ", ".join(f"{key_label(k)} {json.dumps(v, ensure_ascii=False)}" for k, v in e["value"].items()
                         if k not in ("tags", "name"))
        return f"{e['instance']}: {what} {name}: {sets[:300]} (instances.json)"
    if e["kind"] == "overlay":
        year = f" ({e['year']})" if e.get("year") else ""
        return f"{e['instance']}: {e['title']}{year} to {e['variant']} (overlay.json)"
    if e["kind"] == "convert":
        return ("Use this tool's ranks plus your rank moves (rank-moves.json): the old full copy /config/tiers.json "
                "is kept in state/config-backups on Apply and no longer read")
    if e["kind"] == "move":
        if e.get("instance"):            # a move for one library only (rank-moves.json schema 2)
            if e.get("tier") == arrtool.RANK_SHIPPED:
                return (f"{e['instance']}: move {e['group']} back to the rank every library uses (your move for "
                        f"{e['instance']} only is taken out)")
            return f"{e['instance']}: move {e['group']} to {tier_word(e['tier'])}, in {e['instance']} only"
        if e.get("tier") == arrtool.RANK_SHIPPED:
            return f"move {e['group']} back to this version's rank (your move is taken out)"
        return f"move {e['group']} to {tier_word(e['tier'])}" + (" (from your old tiers copy)" if e.get("from_copy")
                                                                 else "")
    if e["kind"] == "place":
        if e.get("value") is None:
            # round 2 (S04-R2-08): plain words; the plan's own text names the file it changes
            return f"{e['instance']}: {tier_word(e['key'])} back to its default place, in {e['instance']} only"
        return (f"{e['instance']}: {tier_word(e['key'])} {arrtool.rank_place_words(tiers_data(), e['value'])}, in "
                f"{e['instance']} only")
    if e["kind"] == "score":
        where = legacy_place_words(tiers_data(), e.get("place")) if e["value"] is not None else None
        if where:                     # placed on Ranks → Legacy labels: where it now ranks, then the number
            return f"{e['instance']}: {score_key_word(e['key'])} {where} (score {fmt_n(e['value'])})"
        return (f"{e['instance']}: remove the {score_key_word(e['key'])} score override" if e["value"] is None
                else f"{e['instance']}: set {score_key_word(e['key'])} to {e['value']}")
    if e["kind"] == "mode":
        return (f"{e['instance']}: make it Read only (instances.json)" if e["mode"] == "protect" else
                f"{e['instance']}: make it {KIND_WORDS[e['pack']]} (instances.json)" if e.get("pack") in KIND_WORDS
                else f"{e['instance']}: make it Language guards only (instances.json)" if e["mode"] == "addon" else
                f"{e['instance']}: make it Managed, {ladder_words(e.get('ladder'))} group rankings (instances.json)")
    if e["kind"] == "fmtkeep":
        return f"{e['instance']}: {FMTKEEP_WORDS[e['choice']][1].format(name=e['key'])} (instances.json)"
    if e["kind"] == "ack":
        return (f"TRaSH: stop listing {e['key']} (trash_watch.acknowledged, instances.json)" if e["on"] else
                f"TRaSH: list {e['key']} again (out of trash_watch.acknowledged, instances.json)")
    return f"{'Turn on' if e['enabled'] else 'Turn off'}: {decision_word(e['key'])}"


LQ_ROW_WORDS = {"lq": "LQ, blocked", "lq_soft": "LQ, last resort"}
# where the rank data lists a group, for the LQ lists: the same words as the Rank ladder's LQ rows
LQ_POS_WORDS = {"lq_groups": "LQ, blocked (never grabbed)", "lq_soft": "LQ, last resort"}
TIER_LABELS = {"t1": "x264 Tier 1", "t2": "x264 Tier 2", "t3": "x264 Tier 3", "lq": "LQ, blocked (never grabbed)",
               "none": "no rank (take it out)"}
_TIERS_DATA = {}


def tiers_data():
    """data/tiers.json, read once (names and scores for the forms' labels); {} when it can't be read"""
    if not _TIERS_DATA:
        try:
            with open(os.path.join(HERE, "data", "tiers.json"), encoding="utf-8") as fh:
                _TIERS_DATA.update(json.load(fh))
        except (OSError, ValueError):
            pass
    return _TIERS_DATA


def tier_word(t):
    """a tier key as its format is named: 'prof' -> 'x265 Prof', 't1' -> 'x264 Tier 1'"""
    x = (tiers_data().get("x265_tiers") or {}).get(t)
    if isinstance(x, dict) and x.get("cf"):
        return str(x["cf"])
    return TIER_LABELS.get(t) or f"x265 {t}"


STAGED_BACK_WORDS = "back to this version's rank"


def staged_rank_words(t):
    """where a staged move puts a group, for a Staged pill: the rank's name, or (SAME-7) back to this version's own"""
    return STAGED_BACK_WORDS if t == arrtool.RANK_SHIPPED else tier_word(t)


def rank_order(keys):
    """rank keys best first, by their shipped score (one order for every rank list on the page); LQ and no rank last"""
    sc = tiers_data().get("scores") or {}
    keys = list(keys)
    ranked = sorted((t for t in keys if t not in ("lq", "none")),
                    key=lambda t: -sc[t] if isinstance(sc.get(t), (int, float)) and not isinstance(sc.get(t), bool)
                    else 0)
    return ranked + [t for t in ("lq", "none") if t in keys]


def tier_option_rows(tiers):
    """[(rank key, 'x265 Prof · 5,200')] best first: the score is the stable key (the ladder numbers its rows per
    library); LQ and no rank last, with no score"""
    sc = tiers_data().get("scores") or {}
    out = []
    for t in rank_order(tiers):
        score = f" · {sc[t]:,}" if t not in ("lq", "none") and isinstance(sc.get(t), (int, float)) else ""
        out.append((t, f"{tier_word(t)}{score}"))
    return out


def tier_options(tiers, cur="", suggested=""):
    """<option>s for a rank picker, best first: 'x265 Prof · 5,200' (the score is the stable key: the ladder numbers
    its rows per library); LQ, blocked (never grabbed) and no rank last"""
    out = tier_option_rows(tiers)

    def word(t, lbl):
        # the suggested one: "LQ, blocked — suggested", never two brackets in a row (round 26, D5); the row's own
        # words say it is never grabbed, so a phone's select isn't cut short (R14)
        if suggested and t == suggested:
            return lbl.replace(" (never grabbed)", "") + " — suggested"
        return lbl
    return "".join(f"<option value='{_e(t)}'{' selected' if t == cur else ''}>{_e(word(t, lbl))}</option>"
                   for t, lbl in out)


# the Score override list: each format key in words, grouped (anything not listed falls in "Other")
SCORE_KEY_GROUPS = (
    ("Ranks", ("prof", "sev", "sartre", "qxr", "taoe", "tigole", "mid", "midweb", "trusted265", "compact",
               "compact2", "megusta", "fallback", "t1", "t2", "t3")),
    ("Blocks (never grab)", ("lq", "lq_soft", "hdr_block", "threed_block", "ai_upscale", "suspicious_block",
                             "foreign_block", "audio_description", "polish_block", "lang_code_block", "ai_dub_block", "hi10p_block",
                             "remux_block_new", "extras_block", "edition_trap", "obfuscated", "not_original",
                             "dual_extra", "dual_extra_addon", "large264br")),
    ("Streaming and editions", ("streaming", "streaming_top", "streaming_good", "streaming_ma_1080",
                                "streaming_hulu", "hevc_webdl_untouched", "edition", "criterion", "season_pack",
                                "repack", "repack2", "repack3", "dual_english", "av1", "vvc")),
    ("Bitrate and size", ("x264br", "x265br", "x265br_radarr", "large264", "x264_size_small", "x264_size_sweet",
                          "x264_size_big", "x264_size_too_big", "x264_size_far_too_big", "x264_size_pack", "unknown_x264_lift",
                          "unknown_x264_web_lift", "unknown_x264_webrip_lift")),
    # the legacy labels come from the rank data (legacy_labels), each one, then the remux score that goes with them
    ("Legacy labels (older files)", ("legacy_remux",)),
)
SCORE_KEY_WORDS = {
    "lq": "Low quality groups", "lq_soft": "Low quality, soft (small minus)", "hdr_block": "HDR blocked",
    "threed_block": "3D blocked", "ai_upscale": "AI upscales", "suspicious_block": "Suspicious releases",
    "foreign_block": "Foreign-language only", "audio_description": "Audio description track",
    "polish_block": "Polish releases", "lang_code_block": "Language codes in the name",
    "ai_dub_block": "AI dubs and voice-overs",
    "hi10p_block": "Hi10P (10-bit x264)", "remux_block_new": "Remuxes (new grabs)", "extras_block": "Extras only",
    "edition_trap": "Edition traps (wrong cut)", "obfuscated": "Obfuscated names", "not_original": "Not the original "
    "language", "dual_extra": "Dual audio, extra language", "dual_extra_addon": "Dual audio, extra (language guards)",
    "large264br": "Large x264, low bitrate", "streaming": "Streaming service", "streaming_top": "Streaming, top tier",
    "streaming_good": "Streaming, good tier", "streaming_ma_1080": "Movies Anywhere 1080p",
    "streaming_hulu": "Hulu", "hevc_webdl_untouched": "Untouched H.265 WEB-DL", "edition": "Edition named",
    "criterion": "Criterion", "season_pack": "Season pack", "repack": "Repack", "repack2": "Repack 2",
    "repack3": "Repack 3", "dual_english": "Dual audio with English", "av1": "AV1", "vvc": "VVC (H.266)",
    "x264br": "x264 bitrate bonus", "x265br": "x265 bitrate bonus", "x265br_radarr": "x265 bitrate bonus (movies)",
    "large264": "Large x264 file you own (other group)", "legacy_remux": "Legacy import remux",
    "x264_size_small": "x264 Bluray size: a bit small", "x264_size_big": "x264 Bluray size: a bit big",
    "x264_size_sweet": "x264 Bluray size: sweet spot (and x264 files you own)",
    "unknown_x264_lift": "x264 Bluray, other group (release)",
    "x264_size_too_big": "x264 Bluray size: too big", "x264_size_far_too_big": "x264 Bluray size: far too big", "x264_size_pack": "x264 Bluray season pack, 15 to 144 GiB",
    "unknown_x264_web_lift": "x264 WEB-DL, other group (release)",
    "unknown_x264_webrip_lift": "x264 WEBRip, other group (release)",
}


def score_key_word(k):
    """a format key in words: 'legacy264lo' -> 'Legacy import x264 (low bitrate, LEGACY264LO)' (each legacy label
    from the rank data's legacy_labels), 'prof' -> 'x265 Prof'"""
    lw = legacy_label_word(tiers_data(), k)
    if lw:
        return lw
    if k in SCORE_KEY_WORDS:
        return SCORE_KEY_WORDS[k]
    if k in (tiers_data().get("x265_tiers") or {}) or k in TIER_LABELS:
        return tier_word(k)
    return key_label(k).capitalize()


def score_now_words(now):
    """1.1.2 (52): one library's score now and where it comes from, in words: '3,700 now (placed with x265 QxR)'"""
    v, src = now
    return f"{fmt_n(v)} now ({src})" if src else f"{fmt_n(v)} now"


def score_key_options(keys, now=None, sel=None):
    """the Score override <option>s in <optgroup>s, each in words (the value stays the key). now: {key: (score,
    where it comes from)} for a format whose score in the library differs from the shipped default (1.1.2, 52: the
    list said 650 for a MeGusta placed at 3,700), or (None, "varies by library"); sel: the key to preselect"""
    keys, out, seen = set(keys), [], set()
    sc = tiers_data().get("scores") or {}
    now = now if isinstance(now, dict) else {}

    def opt(k):
        v = sc.get(k)
        dflt = f" · {fmt_n(v)}" if isinstance(v, int) and not isinstance(v, bool) else ""
        n = now.get(k)
        if n and n[0] is None:
            dflt = f" · {n[1]}" + (f" · default {fmt_n(v)}" if dflt else "")
        elif n and n[0] != v:
            dflt = f" · {score_now_words(n)}" + (f" · default {fmt_n(v)}" if dflt else "")
        return f"<option value='{_e(k)}'{' selected' if k == sel else ''}>{_e(score_key_word(k))}{_e(dflt)}</option>"
    for grp, ks in SCORE_KEY_GROUPS:
        if grp.startswith("Legacy labels"):
            ks = tuple(legacy_label_keys(tiers_data())) + tuple(ks)
        here = [k for k in ks if k in keys]
        if grp == "Ranks":              # the same order as the rank picker beside it: best first, by score
            here = rank_order(here)
        if here:
            out.append(f"<optgroup label='{_e(grp)}'>" + "".join(opt(k) for k in here) + "</optgroup>")
            seen.update(here)
    rest = sorted(keys - seen)
    if rest:
        out.append("<optgroup label='Other'>" + "".join(opt(k) for k in rest) + "</optgroup>")
    return "".join(out)


X264_NO_SNAPSHOT = "run the audit first to see how many files it affects"


def x264_step_words(unnamed, losses, snapshot):
    """Setup's x264 step: after the naming fix while names lack the codec; with the last audit's count when some x264
    files would lose their rank; safe to turn on when none would; the audit first when there is no file list"""
    if unnamed:
        return "after the naming fix: stage 'Require x264 in the name' on Changes, Run plan, then Apply"
    if not snapshot:
        return X264_NO_SNAPSHOT[:1].upper() + X264_NO_SNAPSHOT[1:] + (
            ", then stage 'Require x264 in the name' on Changes, Run plan, and Apply")
    if not sum(v for v in (losses or {}).values() if isinstance(v, int)):
        return ("Your file names already carry the codec (last audit: no x264 file without x264, h264 or AVC in its "
                "name), so this is safe to turn on: stage 'Require x264 in the name' on Changes, Run plan, then Apply")
    return "stage 'Require x264 in the name' on Changes, Run plan, then Apply" + x264_loss_words(losses)


def x264_loss_words(losses):
    """the Setup line after "stage Require x264 in the name": how many files the last audit says lose their x264 rank"""
    k = sum(v for v in (losses or {}).values() if isinstance(v, int))
    if not k:
        return ""
    return (f". The last audit has {plural(k, 'x264 file')} with no x264, h264 or AVC in the name (" +
            ", ".join(sorted(losses)) + "): they lose their x264 rank once this is on, so rename them on Naming fix "
            "first (Rename the rest)")


# the Decision list: each optional rule in words and one line on what turning it on does
DECISION_WORDS = {
    "require_x264_text": ("Require x264 in the name", "x264 ranks need x264, h264 or AVC in the name. Turn on once "
                          "your file names carry the codec (Setup says whether they do). Files without a codec in the "
                          "name lose their x264 rank (the plan counts them from the last audit)."),
    "hevc_webdl_untouched": ("Rank untouched H.265 WEB-DL", "Gives untouched streaming H.265 WEB-DLs a rank of their "
                             "own, between Tier 6 and Tier 5."),
    "qxr_low_bitrate_penalty": ("Lower QxR's low-bitrate encodes", "Experimental: a small minus for QxR members "
                                "whose encodes run small."),
    "delete_unmanaged_formats": ("Delete formats this tool didn't build (Managed libraries only)",
                                 "In Managed libraries, the plan deletes formats scored 0 everywhere and leftovers of "
                                 "old formats it knows (1080p, NF, IMAX). Off keeps those. Off or on, a format of yours "
                                 "that does the job of one of this tool's (TRaSH's WEB Tier or HD Bluray Tier, LQ, "
                                 "Repack/Proper) is still replaced, rewritten or deleted. The plan names each one before "
                                 "Apply, and Keep mine separate on Changes keeps one the tool would rename or delete. A Language "
                                 "guards only or Read only library's formats are never touched."),
    "size_floor_exact": ("Set the 1080p size floor exactly", "Lowers a stricter minimum to the floor, so small x265 "
                         "Bluray encodes are allowed."),
}


def decision_word(k):
    return (DECISION_WORDS.get(k) or (key_label(k).capitalize(), ""))[0]


def decision_help(keys=None):
    """the Decision form's fold: what each decision does; keys: only the decisions the dropdown offers"""
    return ("<details class=what><summary>What does each decision do?</summary><dl class=gloss>" + "".join(
        f"<dt>{_e(w)}</dt><dd>{_e(t)}</dd>" for k, (w, t) in DECISION_WORDS.items() if keys is None or k in keys)
        + "</dl></details>")


