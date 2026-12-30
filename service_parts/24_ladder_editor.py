# ================================================================= Ladder (1.1.2): one library's ladder on one page, the rank editor
# The owner's ask: organize ranks, scores and profiles from a single pane. One Managed library's whole ladder on one
# screen: every rank best first with its score now, its staged score and where the score comes from; the cutoff lines;
# each scored profile's until score, minimum and upgrade step; the formats that add to a rank's score; and every staged
# change (all libraries) with its own Unstage. Every control here is an existing staging route (RANK_PLACE_POST,
# LEGACY_STEP_POST, LEGACY_POST, CTIER_POST, /changes/score, FMTKEEP_POST, /changes/remove): staging writes only
# Optimizearr's own pending file, never an app, and Changes → plan → Apply stays the only way anything gets there.
# Speed: the page never scores files. Its file counts are Organize's (organizer_view): worked out in the file-count
# worker once per audit snapshot and config, shown once "Count files" asks or Organize has them already.
#
# The data hooks (1.1.5). What the page says is on its elements as data attributes, so the page script
# (ui/js/lib/ladder-edit.mjs), tools/numbers_table.py and the tests (tests/ladder_facts.py) read facts, never a class,
# a tag, the order of the cells or the words. A redraw keeps every one of these; what is drawn around them is free.
# - The ladder: data-oa=ladder. In it, best first, one element a row and one a line where upgrades stop.
# - A row: id (ladder_row_id), data-key (the rank's or label's key, your rank's name; a row with none: its format's
#   name), data-kind (rank: an x265 rank, x264, large: Large x264, legacy: a legacy label, own: a rank of yours, none:
#   no rank, lq), data-name, data-score (with the staged changes), data-src (where the score comes from: a key of
#   LADDER_SRC_WORDS, "with", "slot" or "place"). An x265 rank that can move: data-lvl, the key of its level's first
#   rank, so ranks with one data-lvl share a level. Ranks drawn as one level still each have an element with these,
#   inside the level's one row, which has data-level, data-lvl, data-name and data-score but no data-kind. Every drawn
#   row is a <tr> with data-score and one fold (details.lfold) with its controls; a LQ row (data-lq) only reads.
# - A zone's heading: data-zone (keep, up, last, never), between the rows; counted: data-zone-files, the files that stand
#   there by their own profile's line and whole score (1.1.8), so not always its rows' files added up.
#   Staged: data-staged (empty, "new" or "gone") on every row a pending change touches, data-now (its score today) when
#   the score differs. Counted files: data-files, data-files-after (with the staged changes, when that differs), and
#   data-files-wait (now, after) while one is counted. The files no row counts: data-files-other, on a last row.
# - A row's controls are inside its element: ▲ and ▼ (hidden do=up, do=down), the Move list (select name=place), the
#   score (input name=value), the group-move tick (name=k). Their fields are what script_form_refusal checks.
# - A line where upgrades stop: data-cut (its score), data-profiles (names joined by " | "); data-count-after when it is
#   the line the next Apply draws; data-line: main (the zones split at it, and it holds Move line) or mark; counted: data-below, data-below-after (files that score under it), data-under (the
#   Files cells under it added up) and data-below-wait (now, after) while one is counted.
# - A profile (in #lband), on one element of its row (its min cell today): data-profile, data-until, data-until-now
#   (today's, when it differs), data-min, data-step, data-copy, data-never (it never upgrades), data-staged.
# - The tabs (LADDER_TABS, tab=), the first of the Ladder's row of tabs (HUB_TABS, which page() draws): each tool below is on one of them (LADDER_TAB_OF); on the Ladder tab an old link's id
#   for a tool of another tab is a line with a link there, which the script follows.
# - The tools, by id, which old links use too: lband (the fold in the card When upgrades stop), lprev (a move's preview), lgroup (the group move),
#   lmove (Move a release group), lgroups (Release groups by rank), suggested-ranks, ranks-in-use, own, ladd (your
#   formats), legacy (Legacy labels), lpreset, convert; lscores (each rank's score per profile) is there only with
#   scores=1. With no id:
#   data-ladder=staged (the Staged list; each press data-change=<library>, empty for several) and
#   data-ladder=files (what the file counts are).
# - The preview: a rank data-key, data-score, data-now, data-moved; a library data-lib with data-ranks (how many take a
#   new place) or data-skip.
# - The result of a press at its row: data-flash=<the row's id> (lband: in that card's fold), around flash_html's id=msg.
LADDER_PATH = "/ladder"
LADDER_TITLE = "Ladder"
# the token a Ladder form sends so its press lands back on the Ladder (back=ladder; from=ladder on RANK_PLACE_POST,
# whose own field is "from"). Only this word: the library and the row come from the form's own checked fields
LADDER_BACK = "ladder"
# where a row's score comes from, in a word or two (the "from" column)
LADDER_SRC_WORDS = {"shipped": "default", "own": "your score", "top": "placed at the top",
                    "rank": "your rank", "label": "legacy label", "size": "size rule", "none": "no rank",
                    "lq": "LQ format"}
# ranks-2 (1.1.2): the LQ rows at the bottom of the Ladder only read; what each does, in words
LADDER_LQ_WORDS = {"block": "Blocked: never grabbed (LQ = low quality).",
                   "soft": "Last resort: grabbed only when nothing else is."}


def ladder_lq_rows(R):
    """ranks-2 (1.1.2): one read-only row a LQ format the library builds (LQ, blocked; LQ groups and titles, last
    resort), so the Ladder shows the whole ladder down to its bottom: [{cf, name, kind: lq, lq, key: None, score}]"""
    out = []
    for cf, sc in (R.get("scores") or {}).items():
        if isinstance(cf, str) and cf.startswith("LQ") and isinstance(sc, int) and not isinstance(sc, bool):
            out.append({"cf": cf, "name": cf, "kind": "lq", "key": None, "score": sc,
                        "lq": "block" if sc <= -1000 else "soft"})
    return out


# 1.1.2 (the owner's ask of 2026-12-21: "show some kind of 'staged' icon until it has been applied"): the one Staged
# badge (the staged pill, no new color) on every row, profile and section a pending change touches. It goes once the
# change is no longer pending (Apply, Unstage or Discard)
LADDER_STAGED_WORDS = "Staged: it waits for plan and Apply on Changes"


def ladder_staged_pill(what=""):
    """the Staged badge; what: what is staged, in a word ("+PixelForge")"""
    said = LADDER_STAGED_WORDS + (f" ({what})" if what else "")
    what = f": {what}" if what else ""
    return f"<span class='pill p-run lstg' title='{_e(said)}' aria-label='{_e(said)}'>Staged{_e(what)}</span>"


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
    if not k and ("choice" in f or "preset" in f):
        # Keep or Stop scoring one of your formats, or the legacy labels' preset: back to that tab
        return page_url(LADDER_PATH, lib=inst if arrtool.INSTANCE_NAME_RX.match(inst) else None, tab="own")
    # round 2 (S03-15): row= names the row, so the press's result (a refusal too) shows at that row
    return ladder_row_url(inst, k)


LADDER_ROW_RX = re.compile(r"^[a-z0-9_-]{1,60}\Z")


def ladder_row_url(lib, key=None):
    """the Ladder for a library (a checked name, else the first one) with one row's fold open: where a press on a rank or
    label that names no page of its own lands, its result in that row"""
    k = str(key or "")
    return page_url(LADDER_PATH, lib=lib if arrtool.INSTANCE_NAME_RX.match(str(lib or "")) else None,
                    row=ladder_row_id(k)[3:] if k else None) + ("#" + ladder_row_id(k) if k else "")


def ladder_unstage_dest(f, referer, host):
    """where an Unstage without script lands: the Ladder's tab it was pressed on, read from the request's own Referer (this
    host's Ladder only, and only one of LADDER_TABS), since the form's fields say the library and nothing else. None when
    the form isn't the Ladder's"""
    dest = ladder_dest(f, key="")
    came = changes_came_from(referer, host, LADDER_PATH) if dest else None
    if not came:
        return dest
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(came).query))
    lib = str(f.get("lib") or "")
    tab = ladder_tab(q)
    return page_url(LADDER_PATH, lib=lib if arrtool.INSTANCE_NAME_RX.match(lib) else None,
                    tab=tab if tab != LADDER_TABS[0][0] else None)


# ---- 1.1.2 (the owner's decisions 2 and 12 of 2026-12-21): just above or just below a rank, group moves, every library
# A library's x265 ranks stand in levels (one score each, best first). "Just above X" takes the moved ranks out of
# their levels and puts them, one level each as they stood, right above X's level; every level then takes, best first,
# the scores the levels had (this version's default scores), so nothing ties that didn't and the gaps stay. Each rank
# that lands on a score other than its own default is placed "slot:<the rank whose default that is>" (rank_places):
# a place, never a number. Staged only (Service.stage_rank_order): Changes → plan → Apply makes it real.
LADDER_ORDER_WHERE = ("above", "below")
LADDER_ORDER_RX = re.compile(r"^(?:above|below):[a-z0-9_]{1,40}\Z")
LADDER_GROUP_MAX = 12                     # ranks one group move takes (a library has fewer x265 ranks)


def ladder_levels(model, lib):
    """the x265 levels of Managed library lib, best first, on its scores now (staged changes included when model is
    the staged one): {levels: [[rank key]], scores: [score of each level], fixed: {rank: score} (placed at the top,
    or with a rank at the top: they keep their place), own: {ranks with a score of the owner's}, places, dflt, lad,
    cur: {rank: score now}, d}"""
    b = arrtool.Builder(model, lib)
    cfg, d = b.cfg, b.d
    lad = arrtool.placeable_ranks(d, b.ladder())
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    places = arrtool.rank_places_of(cfg)
    s = b.scores()
    dflt = {k: (d.get("scores") or {}).get(k) for k in lad}

    def free(k):
        p = str(places.get(k) or "")
        return k in lad and k not in ov and p != arrtool.RANK_PLACE_TOP and isinstance(s.get(k), int) \
            and isinstance(dflt.get(k), int)
    lv = [k for k in lad if free(k) and (not str(places.get(k) or "").startswith("with:")
                                         or free(str(places[k])[5:]))]
    by = collections.OrderedDict()
    for k in sorted(lv, key=lambda k: (-s[k], lad.index(k))):
        by.setdefault(s[k], []).append(k)
    fixed = {k: s[k] for k in lad if k not in lv and k not in ov and isinstance(s.get(k), int)}
    return {"levels": list(by.values()), "scores": list(by.keys()), "fixed": fixed, "own": set(ov) & set(lad),
            "places": places, "dflt": dflt, "lad": lad, "cur": {k: s[k] for k in lad if isinstance(s.get(k), int)},
            "d": d}


def ladder_reorder(info, moved, where, target):
    """the scores every levelled rank takes once the ranks `moved` (in their order now, one level each as they stand)
    go just above (where="above") or just below target's level -> {rank: score}. ValueError (plain words) when it
    can't be done without a tie: a target that isn't one of the levels, or a rank that leaves a level it shares and
    no free default score for a level of its own"""
    moved = [k for k in dict.fromkeys(moved)]
    levels, scores = info["levels"], list(info["scores"])
    flat = [k for lv in levels for k in lv]
    if where not in LADDER_ORDER_WHERE or target in moved or target not in flat:
        raise ValueError("Pick a rank that stays where it is as the place to move to. Nothing was staged.")
    for k in moved:
        if k not in flat and k not in info["fixed"]:
            raise ValueError(f"{tier_word(k)} can't be moved here: it has a score of your own (blank its score box "
                             "first) or isn't one of this library's x265 ranks. Nothing was staged.")
    cur = info["cur"]
    mv = collections.OrderedDict()
    for k in sorted(moved, key=lambda k: -cur.get(k, 0)):
        mv.setdefault(cur.get(k), []).append(k)
    rest = [[k for k in lv if k not in moved] for lv in levels]
    rest = [lv for lv in rest if lv]
    at = next(i for i, lv in enumerate(rest) if target in lv) + (0 if where == "above" else 1)
    new = rest[:at] + list(mv.values()) + rest[at:]
    need = len(new) - len(scores)
    if need > 0:
        used = set(scores) | set(info["fixed"].values())
        own_defaults = {info["dflt"].get(k) for k in moved}
        tgt = cur.get(target, 0)
        cands = sorted({v for v in info["dflt"].values() if isinstance(v, int)} - used,
                       key=lambda v: (v not in own_defaults, abs(v - tgt), -v))
        if len(cands) < need:
            share = next((lv for lv in levels for k in moved if k in lv and len(lv) > 1), None)
            mates = [x for x in share or () if x not in moved]
            raise ValueError(
                (f"{tier_word(moved[0])} shares its level with {', '.join(tier_word(x) for x in mates[:3])}: "
                 if mates else "") + "there is no free place for a level of its own without a tie. Move the whole "
                "level (tick each rank in it), or pick “same level as …”. Nothing was staged.")
        scores = scores + cands[:need]
    scores = sorted(scores, reverse=True)
    return {k: scores[i] for i, lv in enumerate(new) for k in lv}


def ladder_order_places(info, final):
    """{rank: place token or None (its default place)} for every rank whose place must change for `final`
    (ladder_reorder's scores): None where the score is its own default, "with:" kept where it still holds, else
    "slot:<the first rank whose default it is>". ValueError when a score is no rank's default"""
    out = {}
    places, dflt, lad = info["places"], info["dflt"], info["lad"]
    for k, sc in final.items():
        p = places.get(k)
        if sc == dflt.get(k):
            want = None
        elif isinstance(p, str) and p.startswith("with:") and final.get(p[5:], info["cur"].get(p[5:])) == sc:
            want = p
        else:
            t = next((x for x in lad if x != k and dflt.get(x) == sc), None)
            if t is None:
                raise ValueError("That order can't be set with this version's places. Nothing was staged.")
            want = "slot:" + t
        if want != p:
            out[k] = want
    return out


def ladder_level_name(info, k):
    """the level rank k stands in, by name: its rank's whole level name"""
    return rank_level_name(info["d"], k)


def ladder_order_options(model, lib, key):
    """[(token, words, score)] Place's just above and just below choices for x265 rank `key` (best first): one per
    other level, each the score `key` would take; a choice that changes nothing, or would need a tie, is left out"""
    try:
        info = ladder_levels(model, lib)
    except (arrtool.Abort, KeyError, TypeError, ValueError):
        return []
    if key not in info["cur"] or key in info["own"]:
        return []
    out = []
    for lv in info["levels"]:
        t = next((x for x in lv if x != key), None)
        if t is None or key in lv and len(lv) == 1:
            continue
        for where in LADDER_ORDER_WHERE:
            try:
                fin = ladder_reorder(info, [key], where, t)
            except ValueError:
                continue
            if all(fin.get(k) == info["cur"].get(k) for k in fin) and key not in info["fixed"]:
                continue                                  # it stands there already
            out.append((f"{where}:{t}", f"just {where} {ladder_level_name(info, t)}", fin[key]))
    return out


class _TrialBuilder(arrtool.Builder):
    """a Builder for the Ladder's many trial builds of one library's rank data (memo: a dict they share): the group
    lists and their regexes, most of a build's time, are the same whatever place a rank has, so each is put together once"""

    def __init__(self, model, lib, memo):
        super().__init__(model, lib)
        self.memo = self.kept = memo

    def _once(self, fn, names, *a):
        key = (fn, names if isinstance(names, (str, frozenset)) else tuple(names)) + a
        if key not in self.memo:
            self.memo[key] = getattr(arrtool.Builder, fn)(self, names, *a)
        return self.memo[key]

    def name_regex(self, n):
        return self._once("name_regex", n)

    def names_regex(self, names, compact=False):
        return self._once("names_regex", names, compact)

    def utr_repost_regex(self, names):
        return self._once("utr_repost_regex", names)

    def utr_exclusion_regex(self, names, compact=False, own=None):
        return self._once("utr_exclusion_regex", names, compact, None if own is None else tuple(own))

    def group_regex(self, g):
        return self._once("group_regex", g)

    def group_alt(self, names):
        return self._once("group_alt", frozenset(names))

    def group_lists(self):
        if "group_lists" not in self.memo:
            self.memo["group_lists"] = super().group_lists()
        return {t: list(x) for t, x in self.memo["group_lists"].items()}

    def _specs_once(self, key, make):
        """a list of conditions, put together once; every caller gets its own copy (a build may change one)"""
        return [dict(x, fields=[dict(f) for f in x["fields"]]) for x in self._keep(key, make)]

    def group_tier_specs(self, kind, groups, not_x265=False, x264_text=False):
        groups = tuple(groups)
        return self._specs_once(("group_tier_specs", kind, groups, not_x265, x264_text),
                                lambda: arrtool.Builder.group_tier_specs(self, kind, groups, not_x265, x264_text))

    def tier_specs(self, names, season_pack=False, exclude=(), source=None, require_text=None, not_source=None,
                   compact=False, utr_form=True, utr_names=None):
        a = (tuple(names or ()), season_pack, tuple(exclude), source, require_text, not_source, compact, utr_form,
             None if utr_names is None else tuple(utr_names))
        return self._specs_once(("tier_specs",) + a, lambda: arrtool.Builder.tier_specs(self, *a))


def ladder_broken(model, lib, memo):
    """the ladder's promises (tiered_score_invariants) that lib's ladder breaks under this model"""
    return set(arrtool.tiered_score_invariants(model, lib, _TrialBuilder(model, lib, memo).build()))


def ladder_order_ok(model, lib, places, memo=None):
    """True when the ladder of lib with these rank_places changes ({rank: token or None}) keeps the ladder's
    promises (tiered_score_invariants) it keeps now: the swap ▲ and ▼ offer is checked so, so a button that would
    only be refused isn't drawn (staging checks every change again). memo: a dict shared by the checks of one model's
    ladder, so what they have in common is worked out once"""
    memo = {} if memo is None else memo
    try:
        cur = dict(model.inst(lib) or {})
        rp = dict(arrtool.rank_places_of(cur))
        for k, v in places.items():
            if v is None:
                rp.pop(k, None)
            else:
                rp[k] = v
        trial = copy.copy(model)
        trial.c = dict(model.c, instances=dict(model.c["instances"], **{lib: dict(cur, rank_places=rp)}))
        if "now" not in memo:
            memo["now"] = ladder_broken(model, lib, memo)
        return not (ladder_broken(trial, lib, memo) - memo["now"])
    except (arrtool.Abort, KeyError, TypeError, ValueError, AttributeError):
        return False


LADDER_PLACES_OK = collections.OrderedDict()      # {fingerprint of the library's config and rank data: {places: ok}}
LADDER_PLACES_OK_MAX = 8


def ladder_places_kept(model, lib, opts_by_key, memo=None):
    """{rank: its places without the ones staging always refuses} for the Ladder's Place lists: a place that breaks one
    of the ladder's promises (ladder_order_ok) is left out. The default place stays (it takes a place back off).
    Worked out once per config and rank data: every place is a build of the ladder"""
    try:
        info = ladder_levels(model, lib)
        fp = hashlib.sha256(json.dumps([lib, model.c, model.d_for(lib)], sort_keys=True, default=str).encode()).hexdigest()
    except (arrtool.Abort, KeyError, TypeError, ValueError):
        return opts_by_key
    memo = {} if memo is None else memo
    known = LADDER_PLACES_OK.get(fp)
    if known is None:
        known = LADDER_PLACES_OK[fp] = {}
        while len(LADDER_PLACES_OK) > LADDER_PLACES_OK_MAX:
            try:
                LADDER_PLACES_OK.popitem(last=False)
            except KeyError:                       # another page thread took the last one
                break

    def ok(k, tok):
        if tok == "default":
            return True
        places = {k: tok}
        if LADDER_ORDER_RX.match(tok):
            where, t = tok.split(":", 1)
            try:
                places = ladder_order_places(info, ladder_reorder(info, [k], where, t))
            except ValueError:
                return False
        at = tuple(sorted((x, str(y)) for x, y in places.items()))
        if at not in known:
            known[at] = ladder_order_ok(model, lib, places, memo)
        return known[at]
    return {k: [o for o in opts if ok(k, o[0])] for k, opts in opts_by_key.items()}


def ladder_steps(model, lib, opts_by_key, memo=None):
    """{rank: (▲ place or None, ▼ place or None)}: each x265 rank's swap with the level above and below it, only
    where the swap keeps the ladder's promises (ladder_order_ok)"""
    try:
        info = ladder_levels(model, lib)
    except (arrtool.Abort, KeyError, TypeError, ValueError):
        return {}
    memo = {} if memo is None else memo
    out = {}
    for k, opts in opts_by_key.items():
        pair = []
        for up in (True, False):
            st = ladder_step_token(opts, info, k, up)
            if st and LADDER_ORDER_RX.match(st[0]):
                where, t = st[0].split(":", 1)
                try:
                    ok = ladder_order_ok(model, lib, ladder_order_places(info, ladder_reorder(info, [k], where, t)), memo)
                except ValueError:
                    ok = False
                st = st if ok else None
            pair.append(st)
        out[k] = tuple(pair)
    return out


def ladder_step_token(opts, info, key, up):
    """▲ (up) or ▼: the place that swaps `key`'s level with the level above (or below) it, from Place's own list
    (opts), or None (the top or the bottom already, or a level it shares: no swap without a tie)"""
    lv = info["levels"]
    i = next((n for n, x in enumerate(lv) if key in x), None)
    if i is None or len(lv[i]) != 1:
        return None
    j = i - 1 if up else i + 1
    if j < 0 or j >= len(lv):
        return None
    tok = f"{'above' if up else 'below'}:{lv[j][0]}"
    return next(((t, sc) for t, _, sc in opts if t == tok), None)


def ladder_order_plan(model, lib, keys, to):
    """what one move stages in one library: (edits [{kind: place, instance, key, value}], final {rank: score} or {},
    words for a refusal or ""). to: "above:<rank>", "below:<rank>" (any number of keys), or for one rank its own
    Place token ("top", "with:<rank>", "default")"""
    try:
        info = ladder_levels(model, lib)
    except (arrtool.Abort, KeyError, TypeError, ValueError) as e:
        return [], {}, f"its ladder can't be read ({arrtool.redact(e)})"
    keys = [k for k in keys if isinstance(k, str)]
    miss = [k for k in keys if k not in info["cur"]]
    if miss:
        return [], {}, f"no {tier_word(miss[0])} rank"
    own = [k for k in keys if k in info["own"]]
    if own:
        return [], {}, f"{tier_word(own[0])} has a score of your own"
    to = str(to or "")
    if LADDER_ORDER_RX.match(to):
        where, t = to.split(":", 1)
        if t not in info["cur"]:
            return [], {}, f"no {tier_word(t)} rank"
        try:
            final = ladder_reorder(info, keys, where, t)
            places = ladder_order_places(info, final)
        except ValueError as e:
            return [], {}, arrtool.redact(e).replace(" Nothing was staged.", "")
        return ([{"kind": "place", "instance": lib, "key": k, "value": v} for k, v in places.items()], final, "")
    if len(keys) != 1:
        return [], {}, "several ranks move only just above or just below a rank"
    opts = rank_place_options(model, lib, keys[0])
    st = next(((t, sc) for t, _, sc in opts if t == to), None)
    if st is None:
        return [], {}, "that place isn't in its list here"
    if info["places"].get(keys[0]) == (None if to == "default" else to):
        return [], {}, "it stands there already"
    return ([{"kind": "place", "instance": lib, "key": keys[0], "value": None if to == "default" else to}],
            {keys[0]: st[1]}, "")


def ladder_order_libraries(svc, model, lib, keys, to, every):
    """the libraries one move stages in: [(library, edits, final, refusal words)]. One library (lib) unless every:
    then every Managed library where the ranks are, lib first; a Read only, Language guards only or rename-only
    library is listed as skipped, with why"""
    insts = model.c["instances"]
    names = [lib] + [n for n in insts if n != lib] if every else [lib]
    rol = set()
    qr = model.c.get("quality_repair") if isinstance(model.c.get("quality_repair"), dict) else {}
    if isinstance(qr.get("rename_only_libraries"), list):
        rol = {str(x) for x in qr["rename_only_libraries"]}
    out = []
    for n in names:
        c = insts.get(n) or {}
        if c.get("mode") != "tiered":
            if every and n != lib:
                why = ("Read only" if c.get("mode") == "protect" else
                       "Language guards only" if c.get("mode") == "addon" else "not Managed") + \
                    (", rename only" if n in rol or c.get("rename") else "")
                out.append((n, [], {}, f"skipped: {why}"))
            elif n == lib:
                out.append((n, [], {}, "not a Managed library"))
            continue
        if n in rol:
            out.append((n, [], {}, "skipped: rename only"))
            continue
        ed, fin, why = ladder_order_plan(model, n, keys, to)
        if not ed and not why:
            why = "it stands there already"
        out.append((n, ed, fin, ("skipped: " + why) if why and n != lib else why))
    return out


def _ladder_source(r, cfg, d):
    """(word key, words) for where a row's score comes from in a library config: a place, a score of the owner's own,
    their own rank, a legacy label, the size rule, or this version's"""
    k, kind = r.get("key"), r.get("kind")
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    if kind == "own":
        return "rank", LADDER_SRC_WORDS["rank"]
    if kind == "none":
        return "none", LADDER_SRC_WORDS["none"]
    if kind == "lq":
        return "lq", LADDER_SRC_WORDS["lq"]
    if isinstance(k, str) and k in ov:
        return "own", LADDER_SRC_WORDS["own"]
    places = arrtool.rank_places_of(cfg)
    if kind == "rank" and isinstance(k, str) and k in places:
        p = str(places[k])
        if p == arrtool.RANK_PLACE_TOP:
            return "top", LADDER_SRC_WORDS["top"]
        if p.startswith("with:"):
            return "with", "level with " + rank_level_name(d, p[5:]).split(" (")[0]
        if p.startswith("slot:"):
            # 1.1.2: moved just above or below a rank: it holds that rank's default score
            return "slot", "moved: " + rank_level_name(d, p[5:]).split(" (")[0] + "'s place"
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
    rows.sort(key=lambda r: ladder_order(r, r["after"] if r.get("after") is not None else
                                         r["score"] if r["score"] is not None else -10 ** 9))
    return rows


def _ladder_live_profiles(fleet, lib):
    """the quality profiles the last Apps check read for lib: [{name, until_score, upgrades}] ([] when none were read)"""
    inst = ((fleet or {}).get("instances") or {}).get(lib) if isinstance((fleet or {}).get("instances"), dict) else None
    live = (((inst or {}).get("profiles") or {}).get("quality") or []) if isinstance(inst, dict) else []
    return [p for p in live if isinstance(p, dict) and isinstance(p.get("name"), str)] if isinstance(live, list) else []


def _ladder_profiles(R, b, d, cfg, live=None, most=16):
    """each profile the library scores, with the until score, minimum and upgrade step the next Apply sets there:
    [{name, base, copy, keep, never, until, min, step}]. ranks-3 (1.1.2): one entry a real profile name, never a copy
    of a copy ("1080p · Efficient · Efficient" when score_profiles names "1080p · Efficient" itself): the profiles the
    last Apps check read that the plan scores (ladder_plan_scores), else the config's names and a copy of each plain one
    per Keep, Efficient, Lossless or style the library lists. base and copy apart, so a name that holds " · " itself
    can't be read as a profile and its copy. never: a profile Apply leaves with Upgrades Allowed off (a Keep copy, or
    one off today that Apply won't turn on): it has no line where upgrades stop"""
    sp = [x for x in cfg.get("score_profiles") or [] if isinstance(x, str)] \
        if isinstance(cfg.get("score_profiles"), list) else []
    feats = cfg.get("features") if isinstance(cfg.get("features"), dict) else {}
    copies = [v for v in feats.get("variants") or [] if v in ("Keep", "Efficient", "Lossless")] \
        if isinstance(feats.get("variants"), list) else []
    styles = list(arrtool.styles_of(cfg))
    live = [p for p in live or () if ladder_plan_scores(p, sp)]
    up_off = {p["name"] for p in live if p.get("upgrades") is False}
    names = [p["name"] for p in live]
    if not names:
        for base in sp or ["every profile it scores"]:
            names.append(base)
            if arrtool.variant_of(base) is None:
                names += [f"{base}{arrtool.SEP}{v}" for v in copies + styles]
    out = []
    for name in dict.fromkeys(names):
        v = arrtool.variant_of(name)
        th = profile_apply_thresholds(R.get("thresholds"), d.get("variants"), name)
        if v in styles:
            try:
                th.update(b.variant_scores(R, v)[1] or {})
            except (arrtool.Abort, KeyError, TypeError, ValueError):
                pass
        keep = v == "Keep"
        never = keep or (name in up_off and not arrtool.plan_turns_upgrades_on(R, name))
        out.append({"name": name, "base": arrtool.base_of(name) if v else name, "copy": v, "keep": keep,
                    "never": never, "until": th.get("cutoffFormatScore"), "min": th.get("minFormatScore"),
                    "step": th.get("minUpgradeFormatScore")})
    return out[:most]


def _ladder_ends(profiles):
    """1.1.8: {profile: (it never upgrades, its until score, its minimum)} for every profile the library scores, "" for a
    file whose profile isn't known (the library's own first one), None for any profile when the config names none"""
    out = {p["name"]: (bool(p.get("never") or p.get("keep")), p.get("until"), p.get("min")) for p in profiles or ()}
    own = next((p["name"] for p in profiles or () if not p.get("copy")), None)
    if own is not None:
        out[""] = out[own]
        if own == "every profile it scores":
            out[None] = out[own]
    return out


def _ladder_cut_merge(cuts, profiles):
    """ranks-4 (1.1.2): one line a score where upgrades stop, naming every profile that stops there: the cutoff lines
    (organizer_cutoffs) at one score and with one score after Apply join, and a profile the summary lists that no line
    names (one the Apps check hasn't read: from the config) gets the line at its until score (a new one when none is
    there). Best first"""
    by, unread = collections.OrderedDict(), {}
    for c in cuts or ():
        k = (c.get("arr"), c.get("apply"))
        if not c.get("read") and not c.get("stale"):      # 1.2.10: whose score is the config's, for the card's words
            unread.setdefault(k, []).extend(c.get("profiles") or ())
        if k in by:
            x = by[k]
            x["profiles"] = list(x["profiles"]) + [n for n in c.get("profiles") or () if n not in x["profiles"]]
            x["read"] = bool(x.get("read") or c.get("read"))
            x["stale"] = bool(x.get("stale") and c.get("stale"))
        else:
            by[k] = dict(c, profiles=list(c.get("profiles") or ()))
    named = {n for c in by.values() for n in c["profiles"]}
    for p in profiles or ():
        u = p.get("until")
        if p.get("never") or p["name"] in named or not isinstance(u, int) or isinstance(u, bool) \
                or p["name"] == "every profile it scores":
            continue
        x = by.get((u, u))
        if x is None:
            x = by[(u, u)] = {"arr": u, "apply": u, "read": False, "differs": False, "after": u, "stale": False,
                              "profiles": [], "config": True}
        x["profiles"].append(p["name"])
        unread.setdefault((u, u), []).append(p["name"])
        named.add(p["name"])
    for k, ns in unread.items():
        by[k]["unread"] = ns
    return sorted(by.values(), key=lambda c: -c["arr"])


def _ladder_cut_staged(cuts, profiles):
    """1.1.5 (CHG-3): the lines (_ladder_cut_merge) with a staged until score as what the next Apply sets: apply is the
    staged score for each profile it changes, so the line's place after Apply is drawn too (staged=True). A line of
    several profiles splits where only some of them move"""
    to = {p["name"]: p["until"] for p in profiles or () if p.get("staged") and not p.get("never")
          and isinstance(p.get("until"), int)}
    out = []
    for c in cuts:
        by = collections.OrderedDict()
        for n in c["profiles"] or ["every profile it scores"]:
            by.setdefault(to.get(n, c["apply"]), []).append(n)
        for ap, names in by.items():
            x = dict(c, profiles=names if c["profiles"] else [])
            out.append(x if ap == c["apply"] else dict(x, apply=ap, after=ap, differs=ap != c["arr"], staged=True))
    return _ladder_cut_merge(out, None)


def _ladder_shifts(model, lib, steps):
    """{(x265 rank, ▲ (True) or ▼): {rank: (score now, score after)}}: every rank whose score one press changes, so its
    fold can say which one crosses the line where upgrades stop"""
    out = {}
    try:
        info = ladder_levels(model, lib)
    except (arrtool.Abort, KeyError, TypeError, ValueError):
        return out
    for k, pair in steps.items():
        for up, st in zip((True, False), pair):
            if st and LADDER_ORDER_RX.match(st[0]):
                where, t = st[0].split(":", 1)
                try:
                    fin = ladder_reorder(info, [k], where, t)
                except ValueError:
                    continue
                out[k, up] = {x: (info["cur"].get(x), sc) for x, sc in fin.items() if sc != info["cur"].get(x)}
    return out


def ladder_stop_scores(model, lib, rows, profiles, memo=None):
    """1.1.5: the scores Move line offers: the score of each rank of this ladder that upgrades can stop at, best first,
    without the ones staging would refuse (a promise of the ladder broken, or under the minimum score)"""
    memo = {} if memo is None else memo
    mn = max((p["min"] for p in profiles or () if isinstance(p.get("min"), int)), default=None)
    out = []
    try:
        cur = dict(model.inst(lib) or {})
        if "now" not in memo:
            memo["now"] = ladder_broken(model, lib, memo)
        for sc in sorted({r["score"] for r in rows if r["kind"] in ("rank", "x264", "own") and isinstance(r["score"], int)
                          and r["score"] > 0 and (mn is None or r["score"] >= mn)}, reverse=True):
            trial = copy.copy(model)
            th = dict(cur.get("thresholds") or {}, cutoffFormatScore=sc)
            trial.c = dict(model.c, instances=dict(model.c["instances"], **{lib: dict(cur, thresholds=th)}))
            try:
                if not (ladder_broken(trial, lib, memo) - memo["now"]):
                    out.append(sc)
            except (arrtool.Abort, KeyError, TypeError, ValueError):
                continue
    except (arrtool.Abort, KeyError, TypeError, ValueError, AttributeError):
        return []
    return out


def _ladder_profiles_staged(after, now):
    """1.1.2 (the owner's ask of 2026-12-21: a Staged badge until Apply): each profile whose until score, minimum or
    step a staged change sets differently from the live config gets staged=True"""
    was = {p["name"]: (p.get("until"), p.get("min"), p.get("step")) for p in now or ()}
    for p in after:
        if now is not None and was.get(p["name"], (None, None, None)) != (p.get("until"), p.get("min"), p.get("step")):
            p["staged"] = True
            p["until_staged"] = was.get(p["name"], (None,))[0] != p.get("until")
    return after


def _ladder_copy_cols(R, b, cfg, rows, profiles=()):
    """the profile copies whose score differs from the library's own on at least one row: [(copy, {cf: score})], every
    row's score in that copy (round 2, S10-10: a number in each cell, the same ones muted). A copy that scores every
    row the same needs no column. profiles: the library's scored ones (_ladder_profiles): a copy one of them is by name
    ("1080p · Lossless") counts too, as in the scores table, even with that copy off under Per-title copies (1.1.8)"""
    feats = cfg.get("features") if isinstance(cfg.get("features"), dict) else {}
    copies = [v for v in feats.get("variants") or [] if v in ("Keep", "Efficient", "Lossless")] \
        if isinstance(feats.get("variants"), list) else []
    named = [p["copy"] for p in profiles or () if p.get("copy")]
    out = []
    for v in dict.fromkeys(copies + list(arrtool.styles_of(cfg)) + named):
        try:
            sc = b.variant_scores(R, v)[0] or {}
        except (arrtool.Abort, KeyError, TypeError, ValueError):
            continue
        col = {r["cf"]: sc[r["cf"]] for r in rows if r["cf"] in sc and isinstance(sc[r["cf"]], int)}
        if any(x != R["scores"].get(cf) for cf, x in col.items()):
            out.append((v, col))
    return out[:6]


PAREN_END = r"\s*\([^()]*\)\Z"          # a rank's list of groups at the end of its name


# the staged kinds that set a rank's score: a place, a score of the owner's own, their own rank
LADDER_RANK_EDITS = ("place", "score", "ctier")
# the routes that stage one (each says a rank it takes under the line where upgrades stop)
LADDER_DROP_POSTS = (RANK_PLACE_POST, RANK_ORDER_POST, CTIER_POST, LEGACY_POST, LEGACY_STEP_POST, "/changes/score",
                     "/changes/profile")


def ladder_drops(base, after, lib, live=()):
    """1.1.3 (RANKS-1): the ranks of one Managed library that model `after` scores lower than model `base`, from at or
    above a profile's until score to under it: that profile was done with their files, and now they are upgrade
    targets. Each copy is compared by its own scores and its own until score; a profile that never upgrades has no
    line. A rank that keeps its score counts too when the line went up over it (raised: the line before; else None).
    -> [{lib, cf, key, name, was, now, until, raised, profiles, keeps, tie}], best first. keeps: some of its profiles never
    upgrade; tie: (the rank that now stands at or above it, its name) when that rank can take the same level instead"""
    b, a = arrtool.Builder(base, lib), arrtool.Builder(after, lib)
    R, Ra, d = b.build(), a.build(), base.d_for(lib)
    was_p = {p["name"]: p for p in _ladder_profiles(R, b, d, b.cfg, live, most=None)}
    now_p = _ladder_profiles(Ra, a, after.d_for(lib), a.cfg, live, most=None)
    rows = [r for r in organizer_rows(d, R, b.cfg, None) if r["kind"] != "none"]
    num = (lambda x: isinstance(x, int) and not isinstance(x, bool))
    memo = {}

    def scores(side, bb, RR, copy_):
        if (side, copy_) not in memo:
            # a copy's own scores hold only what it changes: the rest is the library's
            memo[side, copy_] = dict(RR["scores"], **(bb.variant_scores(RR, copy_)[0] or {})) if copy_ else RR["scores"]
        return memo[side, copy_]
    out = collections.OrderedDict()
    for p in now_p:
        q = was_p.get(p["name"]) or {}
        if p.get("never") or q.get("never") or not num(p.get("until")) or not num(q.get("until")):
            continue
        s0, s1 = scores(0, b, R, p.get("copy")), scores(1, a, Ra, p.get("copy"))
        for r in rows:
            x, y = s0.get(r["cf"]), s1.get(r["cf"])
            if num(x) and num(y) and x >= q["until"] and y < p["until"]:
                raised = q["until"] if y >= x else None
                out.setdefault((r["cf"], x, y, p["until"], raised), dict(
                    lib=lib, cf=r["cf"], key=r["key"], name=re.sub(r"\s*\([^()]*\)\Z", "", r["name"]) or r["name"],
                    was=x, now=y, until=p["until"], raised=raised, profiles=[], keeps=any(z.get("never") for z in now_p),
                    tie=None))["profiles"].append(p["name"])
    for x in out.values():
        if x["key"] not in R["tier_cf"] or x["raised"] is not None:
            continue
        for r in rows:
            up = Ra["scores"].get(r["cf"])
            if r["kind"] == "rank" and r["cf"] != x["cf"] and num(up) and r["score"] < R["scores"][x["cf"]] <= up and any(
                    t.startswith("with:") and sc == R["scores"][x["cf"]]
                    for t, _, sc in rank_place_options(base, lib, r["key"])):
                x["tie"] = (r["key"], re.sub(r"\s*\([^()]*\)\Z", "", r["name"]) or r["name"])
                break
    return sorted(out.values(), key=lambda x: -x["was"])


def ladder_group_drops(svc, model, staged, lib, fleet=None):
    """1.1.9 (P3-5): the staged group moves that take a group from a rank at or over a profile's line to a place under it:
    no rank's score changes, so ladder_drops can't see one. Every Managed library a move reaches, the one shown (lib) first
    and by itself; others where the move is the same share a row. -> [{lib, libs, groups, cf, to, name, to_name, was, now,
    until, profiles}], a row for each pair of ranks; to None: no rank is left. lib None: not the library shown"""
    moves, rows = [e for e in svc.pending_edits() if isinstance(e, dict) and e.get("kind") == "move" and e.get("group")], []
    libs = [n for n in model.c["instances"] if all((m.inst(n) or {}).get("mode") == "tiered" for m in (model, staged))]
    for n in sorted(libs, key=lambda n: n != lib):
        d, da = model.d_for(n), staged.d_for(n)
        groups = [g for g in dict.fromkeys(str(e["group"]) for e in moves if e.get("instance") in (None, "", n))
                  if arrtool.group_position(d, g) != arrtool.group_position(da, g)]
        try:
            got = _ladder_group_rows(model, staged, n, groups, _ladder_live_profiles(fleet, n)) if groups else []
        except (arrtool.Abort, OSError, KeyError, TypeError, ValueError, AttributeError):
            continue                              # the count of the files (_ladder_rest_html) still says how many fall
        for x in got:
            same = next((y for y in rows if n != lib and y["lib"] is None
                         and all(x[k] == y[k] for k in x if k not in ("lib", "libs"))), None)
            if same:
                same["libs"].append(n)
            else:
                rows.append(dict(x, lib=n if n == lib else None, libs=[n]))
    return rows


def _ladder_group_rows(model, staged, lib, groups, live):
    """ladder_group_drops's rows of one library"""
    out = collections.OrderedDict()
    b, a = arrtool.Builder(model, lib), arrtool.Builder(staged, lib)
    R, Ra, d, da = b.build(), a.build(), model.d_for(lib), staged.d_for(lib)
    was_p, now_p = (_ladder_ends(_ladder_profiles(r_, b_, d_, b_.cfg, live, most=None))
                    for r_, b_, d_ in ((R, b, d), (Ra, a, da)))
    at = {}
    for r in [r for d_, RR, bb in ((d, R, b), (da, Ra, a)) for r in organizer_rows(d_, RR, bb.cfg, None) + ladder_lq_rows(RR)]:
        k = LADDER_LQ_LISTS.get(r["cf"]) or (r.get("key") if r["kind"] in ("rank", "x264") else None)
        if k:
            at.setdefault(next((f"x264 list {lst}" for t, lst in arrtool.WHATIF_X264.items() if t == k), k), r)
    kind = (lambda k: "LQ" if k in LADDER_LQ_LISTS.values() else "x264" if k.startswith("x264") else "x265")
    was_t, now_t = ({str(x).lower() for x in y.trusted265_groups()} if "trusted265" in at else () for y in (b, a))

    def score(bb, RR, prof, cf):
        v = arrtool.variant_of(prof)
        return dict(RR["scores"], **((bb.variant_scores(RR, v)[0] or {}) if v else {})).get(cf) if cf else 0
    for g in groups:
        p0, p1 = ([k for k in arrtool.group_position(x, g) if k in at] for x in (d, da))
        # an x264 group's x265 files stand (or land) on that rank, though it names no group
        p0, p1 = p0 + ["trusted265"] * (g.lower() in was_t), p1 + ["trusted265"] * (g.lower() in now_t)
        for k in p0:
            if k in p1 or kind(k) == "LQ":
                continue
            to = next((x for x in p1 if kind(x) == "LQ"), None) or next((x for x in p1 if kind(x) == kind(k)), None)
            r, t = at[k], at.get(to)
            for prof, (never, until, _) in now_p.items():
                w = was_p.get(prof)
                if not prof or never or not w or w[0] or not isinstance(until, int) or not isinstance(w[1], int):
                    continue
                x, y = score(b, R, prof, r["cf"]), score(a, Ra, prof, t["cf"] if t else None)
                if isinstance(x, int) and isinstance(y, int) and x >= w[1] and y < until:
                    z = out.setdefault((r["cf"], t and t["cf"], x, y, until), {
                        "groups": [], "cf": r["cf"], "to": t and t["cf"], "name": r["name"],
                        "to_name": t["name"] if t else "no rank", "was": x, "now": y, "until": until, "profiles": []})
                    z["groups"] += [g] * (g not in z["groups"])
                    z["profiles"] += [prof] * (prof not in z["profiles"])
    return sorted(out.values(), key=lambda x: -x["was"])


def ladder_staged_drops(svc, model, edits):
    """ladder_drops of every library with a staged rank score or upgrade line, the live config against the staged one ([] when either
    doesn't build: the page says so on its own)"""
    libs = [n for n in dict.fromkeys(e.get("instance") for e in edits or () if isinstance(e, dict)
                                     and (e.get("kind") in LADDER_RANK_EDITS or
                                          e.get("kind") == "profile" and e.get("section") == THRESHOLD_SECTION))
            if (model.c["instances"].get(n) or {}).get("mode") == "tiered"]
    if not libs:
        return []
    out = []
    try:
        after, fl = svc._staged_model(edits), svc.report("fleet")
        for n in libs:
            out += ladder_drops(model, after, n, _ladder_live_profiles(fl, n))
    except (arrtool.Abort, OSError, KeyError, TypeError, ValueError, AttributeError):
        return out
    return out


def ladder_staged_ties(svc, model, edits):
    """1.1.8 (X4-1, X4-2, X4-3): the x265 ranks the staged changes leave on one score, that don't share it in the live
    config and that no "same level as" explains: [(library, score, (rank names))]. Half of a swap taken back, or a place on
    the score another rank has taken, is one"""
    libs = [n for n in dict.fromkeys(e.get("instance") for e in edits or () if isinstance(e, dict)
                                     and e.get("kind") in LADDER_RANK_EDITS)
            if (model.c["instances"].get(n) or {}).get("mode") == "tiered"]
    out = []
    try:
        after = svc._staged_model(edits) if libs else None
        for n in libs:
            a, live = arrtool.Builder(after, n), arrtool.Builder(model, n).scores()
            s, places, by = a.scores(), arrtool.rank_places_of(a.cfg), collections.OrderedDict()
            for k in arrtool.placeable_ranks(a.d, a.ladder()):
                if isinstance(s.get(k), int):
                    by.setdefault(s[k], []).append(k)
            for sc, ks in by.items():
                sets = []                        # the ranks that share this score on purpose, together
                for k in ks:
                    mine = {k} | {x for x in ks if places.get(k) == "with:" + x or places.get(x) == "with:" + k
                                  or live.get(k) is not None and live.get(k) == live.get(x)}
                    for old in [x for x in sets if x & mine]:
                        sets.remove(old)
                        mine |= old
                    sets.append(mine)
                if len(sets) > 1:
                    out.append((n, sc, tuple(sorted(tier_word(min(x, key=ks.index)) for x in sets))))
    except (arrtool.Abort, OSError, KeyError, TypeError, ValueError, AttributeError):
        return out
    return out


def ladder_tie_words(t):
    """one ladder_staged_ties row in plain words"""
    lib, sc, names = t
    return (f"{names_words(names)} now have the same score in {lib} ({fmt_n(sc)}), so neither replaces the other. To undo the "
            "tie, give one of them another place, or unstage the change that brought it there.")


def ladder_ties_said(svc, before):
    """after a stage or an Unstage: "\\nCareful: …" for each tie it (and nothing staged earlier: before) made; "" for none"""
    new = [t for t in ladder_staged_ties(svc, svc.load_model(), svc.pending_edits()) if t not in before]
    return "".join("\nCareful: " + ladder_tie_words(t) for t in new[:3])


def ladder_stay_words(n, least=""):
    """1.3.0 (F10-2): files a change takes under the config's line that the app replaces today already, as its own line is
    higher until the next Apply: they were upgrade targets, and they stay so"""
    one = n == 1
    return (f"{least}{plural(n, 'file')} {'stays an upgrade target' if one else 'stay upgrade targets'}: the line in the app "
            f"today is over {'it' if one else 'them'} already.")


def ladder_drop_words(x, files=None, of=None, cut=False, elsewhere=False, stay=0):
    """one ladder_drops row in plain words. files: how many files on that rank fall under their line, when they are
    counted. of: every file on the rank (1.1.8: the others are in a copy with another line, or that never upgrades).
    cut: the count stopped at LADDER_FILES_MAX files; elsewhere: another warning counts files of this rank that fall;
    stay: files that were upgrade targets already (ladder_stay_words)"""
    who = ", ".join(p if p.startswith("every profile") else f"“{p}”" for p in x["profiles"][:3]) + (f" and {len(x['profiles']) - 3} more"
                                                            if len(x["profiles"]) > 3 else "")
    has = isinstance(files, int) and not isinstance(files, bool)
    what = (sentence(ladder_stay_words(stay, "at least " if cut else "")) if files == 0 and has and stay else
            "Its files that fall under the line are counted in another Careful line here." if files == 0 and has and elsewhere else
            f"None of its {plural(of, 'counted file')} becomes an upgrade target after Apply, but not every file is counted."
            if files == 0 and has and of and cut else
            "No counted file stands on it now, but not every file is counted." if files == 0 and has and cut else
            f"After Apply at least {fmt_n(files)} of its files {'becomes an upgrade target' if files == 1 else 'become upgrade targets'}: "
            f"{'it' if files == 1 else 'they'} can be searched for and downloaded again." if has and cut and files else
            f"None of its {plural(of, 'file')} becomes an upgrade target after Apply, but one that comes later can be one."
            if files == 0 and has and of else
            "No file stands on it now, but one that does later is an upgrade target." if files == 0 and has else
            f"After Apply {fmt_n(files)} of its {plural(of, 'file')} {'becomes an upgrade target' if files == 1 else 'become upgrade targets'}: "
            f"{'it' if files == 1 else 'they'} can be searched for and downloaded again." if has and of and files < of else
            f"After Apply its {plural(files, 'file')} {'is an upgrade target' if files == 1 else 'are upgrade targets'}: "
            f"{'it' if files == 1 else 'they'} can be searched for and downloaded again." if has else
            "After Apply its files are upgrade targets: they can be searched for and downloaded again.")
    said = (f"{x['name']} drops from {fmt_n(x['was'])} to {fmt_n(x['now'])} in {x['lib']}, under the line where upgrades "
            f"stop ({fmt_n(x['until'])} in {who})." if x.get("raised") is None else
            f"In {x['lib']} the line where upgrades stop goes up from {fmt_n(x['raised'])} to {fmt_n(x['until'])} in "
            f"{who}, over {x['name']} ({fmt_n(x['now'])}).")
    return (f"{said} {what}" + (f" {sentence(ladder_stay_words(stay, 'at least ' if cut else ''))}" if stay and files else "")
            + (" Files in a profile that never upgrades stay." if x.get("keeps") and files != 0 else "")
            + (f" To avoid it, unstage this move and pick “same level as {x['name']}” in {x['tie'][1]}'s move to… list: "
               "both then have the same score, and neither replaces the other." if x.get("tie") else ""))


def ladder_drops_said(svc, before):
    """after a stage press: "\\nCareful: …" for each rank it (and nothing staged earlier: before) took under a line
    where upgrades stop, at most three; "" for none. A warning only: the change is staged"""
    got = ladder_staged_drops(svc, svc.load_model(), svc.pending_edits())
    new = [x for x in got if x not in before]
    return "".join("\nCareful: " + ladder_drop_words(x) for x in new[:3]) + (
        f"\nCareful: {plural(len(new) - 3, 'more rank')} the same way: the Ladder's Staged list names each." if len(new) > 3 else "")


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
    rows = organizer_rows(d, R, b.cfg, L) + ladder_lq_rows(R)
    if staged is not None:
        bs = arrtool.Builder(staged, lib)
        Rs, Ls = bs.build(), legacy_ladder(staged, lib)
        rows = _ladder_merge(rows, organizer_rows(staged.d_for(lib), Rs, bs.cfg, Ls) + ladder_lq_rows(Rs))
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
    live_p = _ladder_live_profiles(fl_, lib)
    profs = _ladder_profiles_staged(_ladder_profiles(Rs, bs, d, bs.cfg, live_p),
                                    _ladder_profiles(R, b, d, b.cfg, live_p) if staged is not None else None)
    cuts = _ladder_cut_merge(cuts, _ladder_profiles(R, b, d, b.cfg, live_p))
    if staged is not None:
        cuts = _ladder_cut_staged(cuts, profs)
    ov_s = bs.cfg.get("score_overrides") if isinstance(bs.cfg.get("score_overrides"), dict) else {}
    try:
        lv = ladder_levels(m_, lib)["levels"]
    except (arrtool.Abort, KeyError, TypeError, ValueError):
        lv = []
    try:                                     # 1.3.0 (S14-7): what Config check notes about the order, as this page shows it
        order_notes = [x[len(lib) + 2:] for x in arrtool.rank_notes(m_, lib, Rs)]
    except Exception:                        # noqa: BLE001  a note can't stop the page it stands on
        order_notes = None
    memo = {}
    steps = ladder_steps(m_, lib, {k: o for k, o in rank_opts.items() if o}, memo)
    rank_opts = ladder_places_kept(m_, lib, {k: o for k, o in rank_opts.items() if o}, memo)
    own_add = svc._organizer_own_add(model, lib)
    # ▲ and ▼ of the legacy labels and the owner's own ranks, over the rows of the ladder with the staged changes
    here = [dict(r, score=r["after"] if r.get("after") is not None else r["score"]) for r in rows if not r.get("gone")]
    pl, edits_ = organizer_places(Ls), svc.pending_edits() if staged is not None else ()
    row_steps = {(r["kind"], r["key"]): ladder_row_steps(here, r, pl, Ls["cutoff"], ladder_home_scores(model, lib, r["kind"], r["key"], edits_))
                 for r in here if r["kind"] == "own" or r["kind"] == "legacy" and not r.get("fixed")}
    return {"steps": steps, "row_steps": row_steps, "shifts": _ladder_shifts(m_, lib, steps),
            "stops": ladder_stop_scores(m_, lib, here, profs, memo),
            "order_notes": order_notes, "levels": lv, "level_of": {k: x[0] for x in lv for k in x}, "own": organizer_own(Rs, bs.custom_tiers()),
            "rows": rows, "cutoffs": cuts, "places": pl, "gap": L["gap"],
            "rank_opts": {k: o for k, o in rank_opts.items() if o},
            "rank_why": {r["key"]: rank_place_why(m_, lib, r["key"]) for r in rows
                         if r.get("kind") == "rank" and not r.get("gone") and isinstance(r.get("key"), str)
                         and not rank_opts.get(r["key"])},
            "score_keys": sorted(arrtool.score_override_keys(model.d, b.cfg) or ()),
            "own_scores": sorted(k for k in ov_s if isinstance(k, str)),
            "profiles": profs,
            # ranks-15: the config or a staged change sets the thresholds, so the form offers "back to the defaults"
            "th_set": any(k in (profile_entry(c_, THRESHOLD_SECTION, "") or {}) for c_ in (b.cfg, bs.cfg)
                          for k in THRESHOLD_KEYS),
            "copies": _ladder_copy_cols(Rs, bs, bs.cfg, rows, profs),
            "ends": _ladder_ends(_ladder_profiles(Rs, bs, d, bs.cfg, live_p, most=None)),
            "ends_was": _ladder_ends(_ladder_profiles(R, b, d, b.cfg, live_p, most=None)),
            # F10-2 (1.3.0): the lines the app has now, which can differ from the config's until the next Apply
            "ends_app": {p["name"]: p["until_score"] for p in live_p or () if p.get("upgrades") is not False
                         and isinstance(p.get("until_score"), int)},
            "own_add": own_add, "add_badges": ladder_add_badges(d, own_add),
            "staged": staged is not None, "stage_error": stage_err,
            "drops": ladder_staged_drops(svc, model, svc.pending_edits()) if staged is not None else [],
            "group_drops": ladder_group_drops(svc, model, staged, lib, fl_) if staged is not None else [],
            # titles staged for another copy change their profile: no count here follows them (the plan's does)
            "retitled": staged is not None and any(isinstance(e, dict) and e.get("kind") == "overlay" and e.get(
                "instance") == lib for e in svc.pending_edits()),
            "ties": ladder_staged_ties(svc, model, svc.pending_edits()) if staged is not None else [],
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
    # 1.1.8: every label's files, so the Ladder's LQ rows, which Organize has none of, show theirs
    by, by_s = ov.get("files_by") or {}, ov.get("files_by_after")
    now, then = collections.Counter(), collections.Counter()
    for c, d in ((now, by), (then, by_s or {})):
        for (cf, _, _), n in d.items():
            c[cf] += n
    after = {r["cf"]: r.get("files_after") for r in rows}
    after.update({cf: then[cf] if by_s is not None else None for cf in set(now) | set(then)})
    return {"labels": dict({r["cf"]: r.get("files") or 0 for r in rows}, **now),
            "after": after if ov.get("staged") else {},
            "by": by_s if ov.get("staged") else by, "of": ov.get("files_of"),
            "change": ov.get("files_change") if ov.get("staged") else None,          # ladder_change (1.1.9)
            "cuts": {(c.get("arr"), tuple(c.get("profiles") or ())): (c.get("below"), c.get("below_after"))
                     for c in ov.get("cutoffs") or () if isinstance(c, dict)},
            # ranks-4: Organize's lines one by one, so a Ladder line that joins several (one a score) adds theirs up
            "cut_parts": [(c.get("arr"), frozenset(c.get("profiles") or ()), c.get("below"), c.get("below_after"))
                          for c in ov.get("cutoffs") or () if isinstance(c, dict)],
            "total": ov.get("files_total") or 0, "at": ov.get("files_at"), "staged": bool(ov.get("staged")),
            "counting": bool(ov.get("counting")), "now_counting": bool(ov.get("now_counting")),
            "now_stale": bool(ov.get("now_stale")), "count_error": ov.get("count_error"),
            "own_missing": [str(x[0]) for x in ov.get("own_missing") or ()]}


def ladder_preview(svc, lib, keys, to, every=False):
    """1.1.2 (the owner's decisions 2 and 12 of 2026-12-21): what a group move (or one rank's move in every Managed
    library) would stage, before it stages: {keys, to, every, libs: [(library, ranks that take a new place, refusal or
    "skipped: …")], order: [(rank key, name, score now, score after, moved)] for the shown library, error}. Read only:
    nothing is staged until the owner presses Stage this move (RANK_ORDER_POST)"""
    keys = [k for k in dict.fromkeys(keys or ()) if isinstance(k, str) and LEGACY_KEY_RX.match(k)][:LADDER_GROUP_MAX]
    to = str(to or "")
    out = {"keys": keys, "to": to, "every": bool(every), "libs": [], "order": [], "error": ""}
    if not keys or not RANK_ORDER_TO_RX.match(to) or (len(keys) > 1 and not LADDER_ORDER_RX.match(to)):
        out["error"] = ("Tick one or more ranks and pick a place just above or just below a rank, then press Preview."
                        if keys else "Tick the ranks to move first, then press Preview.")
        return out
    model = svc.load_model()
    edits = svc.pending_edits()
    m = svc._staged_model(edits) if edits else model
    plan = ladder_order_libraries(svc, m, lib, keys, to, every)
    out["libs"] = [(n, len(ed), why) for n, ed, _, why in plan]
    # 1.1.3 (RANKS-1): said before it is staged too
    new = [e for _, ed, _, _ in plan for e in ed]
    if new:
        try:
            ks = {svc._edit_key(e) for e in new}
            after = svc._staged_model([e for e in edits if svc._edit_key(e) not in ks] + new)
            fl = svc.report("fleet")
            out["drops"] = [x for n, ed, _, _ in plan if ed for x in ladder_drops(m, after, n, _ladder_live_profiles(fl, n))]
        except (arrtool.Abort, OSError, KeyError, TypeError, ValueError):
            pass                                  # staging checks it again and says why
    fin = next((f for n, ed, f, _ in plan if n == lib and ed), {})
    if fin:
        info = ladder_levels(m, lib)
        cur = info["cur"]
        allk = [k for k in info["lad"] if k in cur]
        after = dict(cur, **fin)
        for k in sorted(allk, key=lambda k: (-after[k], info["lad"].index(k))):
            out["order"].append((k, rank_level_name(info["d"], k), cur.get(k), after.get(k), k in keys))
    else:
        out["error"] = next((w for n, _, _, w in plan if n == lib and w), "") or "Nothing to move."
    return out


def _ladder_cached(svc, model, lib):
    """_ladder_compute for one library, through the ladder pages' one cache, keyed by the files it reads"""
    pf = str((svc.plan_result or {}).get("file") or "")        # the formats that add come from the last plan
    stamp = tuple(os.path.getmtime(x) if x and os.path.exists(x) else 0 for x in
                  (model.data_path, svc.config_path, svc.overlay_path, svc.moves_path,
                   os.path.join(svc.pending_dir, "pending.json"), os.path.join(svc.state_dir, REPORTS["fleet"]), pf))
    # round 2 (S03-01): the ladder pages' one cache (per-kind LRU, single flight), never a clear-everything dict
    return svc._view_cached("ladder", lib, (stamp, pf), lambda: _ladder_compute(svc, model, lib))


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
           # (index, library ("": every library, or a move staged in several), words, digest, its libraries): the digest rides with Unstage (overnight review 11)
           # 1.1.3 (Q-01): one row a move, however many ranks it shifts
           "edits": [(i, es[0].get("instance") if isinstance(es[0].get("instance"), str)
                      and len({e.get("instance") for e in es}) == 1 else "", describe_row(es),
                      edit_digest(es[0]), sorted({str(e.get("instance") or "") for e in es}))
                     for i, es in staged_rows(edits)],
           # 1.1.2 (R21-03): the groups a staged move sends to a rank here (a move for every library or for this one)
           "moves": [(str(e.get("group")), str(e.get("tier"))) for e in edits if isinstance(e, dict)
                     and e.get("kind") == "move" and e.get("instance") in (None, "", lib) and e.get("group")
                     and e.get("tier") and e.get("tier") != arrtool.RANK_SHIPPED],
           # 1.1.8: the groups staged to go back, and where (Ranks in use says so on their rows)
           "moves_back": {(str(e.get("group")).lower(), str(e.get("instance") or "")) for e in edits
                          if isinstance(e, dict) and e.get("kind") == "move" and e.get("tier") == arrtool.RANK_SHIPPED}}
    if not edits:
        # recheck (ranks-13): the step Changes' badge names when nothing is staged (None: no step)
        try:
            badge = svc.changes_badge()
        except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):   # the panel only loses its note
            badge = None
        out["pending_step"] = badge[2] if badge and len(badge) > 2 else None
    else:
        # 1.1.3 (B5): where the plan of these stands, read as Changes reads it (None: only Run plan is offered)
        try:
            out["plan_state"] = changes_plan_state(svc.changes_status())
        except Exception:                        # noqa: BLE001  an odd plan file or report only loses the state
            out["plan_state"] = None
    # 1.1.2 (the owner's ask of 2026-12-21): the old tiers copy's conversion, staged or not (None: no copy in use)
    out["conversion"] = svc.conversion_view(edits)
    out["conversion_edit"] = next(((i, edit_digest(e)) for i, e in enumerate(edits)
                                   if isinstance(e, dict) and e.get("kind") == "convert"), None)
    if lib is None:
        return out
    # the ranks a staged move takes a group out of (the live data's ranks of each moved group), so that row shows
    # Staged too
    # (and, for a move back to this version's rank, the rank that takes it back), so those rows show Staged too
    try:
        d_ = model.d_for(lib)
        sh_ = None
        touched = set()
        for e in edits:
            if not (isinstance(e, dict) and e.get("kind") == "move" and e.get("instance") in (None, "", lib)
                    and e.get("group")):
                continue
            touched.update(arrtool.rank_positions(d_, str(e["group"])))
            if e.get("tier") == arrtool.RANK_SHIPPED:
                sh_ = svc._read_json(IMAGE_TIERS) if sh_ is None else sh_
                touched.update(arrtool.rank_positions(sh_, str(e["group"])))
        # 1.1.8: the x264 ranks (by their row's key) and the LQ lists too, not only the x265 ranks
        x264 = {f"x264 list {lst}": k for k, lst in arrtool.WHATIF_X264.items()}
        out["moves_from"] = sorted({x264.get(p, p) for p in touched if p in x264 or p in ("lq_groups", "lq_soft")
                                    or p in (d_.get("x265_tiers") or {})})
    except (arrtool.Abort, OSError, KeyError, TypeError, ValueError, AttributeError):
        out["moves_from"] = []
    got = _ladder_cached(svc, model, lib)
    try:
        # the "Prefer legacy files over low ranks" preset (1.1.2)
        lg = svc.legacy_view(lib)
        preset = {"rows": [x for x in lg.get("preset") or () if x[0] == lib], "at": lg.get("preset_at"),
                  "cfs": {x["key"]: x["name"] for x in lg.get("labels") or ()}}
    except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
        preset = {}
    return dict(out, **got, files=ladder_files(svc, lib, count), preset=preset)


# ---- the page
def _ladder_chips(v):
    """the library switcher: one link a library, with its staged count"""
    by = collections.Counter(n for x in v.get("edits") or () for n in (x[4] if len(x) > 4 else [x[1]]))
    tab = v.get("tab") if v.get("tab") != LADDER_TABS[0][0] else None
    out = []
    for n in v.get("libraries") or ():
        cur = n == v.get("library")
        badge = f" <span class=lbadge title='staged changes'>{by[n]}</span>" if by.get(n) else ""
        out.append(f"<a class='lchip{' on' if cur else ''}' href='{_e(page_url(LADDER_PATH, lib=n, tab=tab))}'"
                   f"{' aria-current=page' if cur else ''}>{_e(n)}{badge}</a>")
    return (f"<div class=lchips role=navigation aria-label='Library'>{''.join(out)}</div>" if len(out) > 1
            else "")


def _ladder_hook(**hooks):
    """data attributes of the contract at the top of this file: a value escaped, True an empty one, None or False none"""
    return "".join(f" data-{k.replace('_', '-')}='{'' if x is True else _e(x)}'" for k, x in hooks.items()
                   if x is not None and x is not False)


def _ladder_profile_hooks(p, until_now):
    never = bool(p.get("never") or p.get("keep"))
    return _ladder_hook(profile=p["name"], until=None if never else p.get("until"), until_now=until_now,
                        min=p.get("min"), step=p.get("step"), copy=p.get("copy") or None, never=never,
                        staged=bool(p.get("staged")))


LADDER_STOP_WORDS = "When upgrades stop"


def _ladder_stop_lines(stops, never):
    """1.2.10: the card's sentences. stops: {(today's score, the score, conf): [profiles]}, today's None when it is the same and
    "" when it wasn't read and a change is staged; conf: nobody read today's, it is the config's; never: the profiles that
    keep their file"""
    def pts(now, u, conf):
        src = " <span class=mut>(from your config)</span>" if conf else ""
        return (f"<b>{_e(fmt_n(u))}</b> points" + (" after the next Apply" if now == "" else src) if not isinstance(now, int) else
                f"<b>{_e(fmt_n(now))}</b> points today{src}, <b>{_e(fmt_n(u))}</b> after the next Apply")

    def who(ns):
        return "every profile it scores" if ns == ["every profile it scores"] else _e(quoted_names(ns, 3))
    keep = f"{who(never)} never upgrade{'s' if len(never) == 1 else ''}: the file you have stays." if never else ""
    if not stops:
        return f"<p>{keep}</p>" if keep else ""
    if len(stops) == 1:
        k, ns = next(iter(stops.items()))
        named = f" In {who(ns)}." if never or len(ns) > 1 else ""
        return (f"<p>Upgrades stop once a file has {pts(*k)}, and the quality its profile asks for.{named}"
                + (f" {keep}" if keep else "") + "</p>")
    return ("<p>Upgrades stop once a file has the quality its profile asks for, and this score:</p><ul>"
            + "".join(f"<li>{pts(*k)} <span class=mut>in {who(ns)}</span></li>" for k, ns in stops.items())
            + (f"<li>{keep}</li>" if keep else "") + "</ul>")


def _ladder_band(v):
    """1.2.10 (the owner's ask of 2026-12-28): When upgrades stop, a card of its own over the table: today's scores in
    plain words, and under Change these scores (th=1 opens it) the profiles' thresholds (ranks-3, 1.1.2): a small table,
    one row a profile: its name in Radarr/Sonarr in quotes, the copy in its own column, where upgrades stop, the minimum
    and the step; and the form that stages them (a viewer gets the table only). Until 1.2.9 all of it was one folded line
    under the table"""
    profs = list(v.get("profiles") or ())
    if not profs:
        return ""
    rows, stops, never = [], collections.OrderedDict(), []
    for p in profs:
        until_now = None
        cp = (f"<span class='pill p-mut'>{_e(p['copy'])} copy</span>" if p.get("copy") else
              "<span class=mut>its own</span>")
        if p.get("never") or p.get("keep"):
            stop = "<span class=mut>never upgrades: keeps the file</span>"
            never.append(p["name"])
        else:
            # round 2 (S04-R2-09): the number the arr has today beside the one the next Apply sets, when they differ
            today = next((c["arr"] for c in v.get("cutoffs") or () if p["name"] in (c.get("profiles") or ())
                          and (c.get("staged") or c.get("read") and not c.get("stale")) and c.get("differs")
                          and isinstance(c.get("arr"), int) and c.get("arr") != p.get("until")), None)
            stop = (f"<b>{_e(fmt_n(today))}</b> today → <b>{_e(fmt_n(p['until']))}</b> after Apply"
                    if today is not None and isinstance(p.get("until"), int) else
                    f"<b>{_e(fmt_n(p['until']))}</b>" if isinstance(p.get("until"), int) else "")
            until_now = today if today is not None and isinstance(p.get("until"), int) else None
            if isinstance(p.get("until"), int):
                line = next((c for c in v.get("cutoffs") or () if p["name"] in (c.get("profiles") or ())), None)
                conf = p["name"] == "every profile it scores" if line is None else p["name"] in line["unread"] if \
                    line.get("unread") else not line.get("read") and not line.get("stale")
                was = "" if until_now is None and p.get("until_staged") and (line is None or conf) else until_now
                stops.setdefault((was, p["until"], conf and was != ""), []).append(p["name"])
        rows.append(f"<tr><td>“{_e(p['name'])}”"
                    + (" " + ladder_staged_pill() if p.get("staged") else "") + f"</td><td>{cp}</td>"
                    f"<td class=num data-label='upgrades stop at'>{stop}</td>"
                    f"<td class=num{_ladder_profile_hooks(p, until_now)} data-label=min>{_e(fmt_n(p['min'])) if isinstance(p.get('min'), int) else ''}</td>"
                    f"<td class=num data-label=step>{_e(fmt_n(p['step'])) if isinstance(p.get('step'), int) else ''}"
                    "</td></tr>")
    staged = any(p.get("staged") for p in profs)
    # ranks-15 (1.1.2): the one place score thresholds are staged; Profiles' and Preferences' links open it (th=1)
    return (f"<div class='lcard lstopc' role=region aria-labelledby=lstoph><h2 id=lstoph>{LADDER_STOP_WORDS}"
            + (" " + ladder_staged_pill() if staged else "") + f"</h2>{_ladder_stop_lines(stops, never)}"
            f"<details id=lband class=lband{' open' if v.get('th_open') else ''}><summary>"
            + ("Each profile's scores" if v.get("viewer") else "Change these scores") + "</summary>"
            + (f"<div{_ladder_hook(flash='lband')}>{v['flash_band']}</div>" if v.get("flash_band") else "")
            + ("" if v.get("viewer") else threshold_quick_form(v.get("library"), bool(v.get("th_set")))) +
            "<div class=lprofw><table class=lprof><thead><tr><th>profile in " + _e(arr_word(v.get("library") or "")) + "</th><th>copy</th>"
            "<th class=num>upgrades stop at</th><th class=num>min score</th><th class=num>min upgrade step</th></tr>"
            f"</thead><tbody>{''.join(rows)}</tbody></table></div>"
            f"<p><a href='{_e(page_url(LADDER_PATH, lib=v.get('library'), scores=1))}#{LADDER_SCORES_ID}'>Show each rank's score "
            "per profile →</a></p></details></div>")


# round 2 (S03-05): a whole number from -20000 to 20000 (stage()'s range), or blank
# 1.3.0 (F10-5): or as the page itself writes it, with a comma (typed_score)
LADDER_SCORE_PATTERN = "-?(?:[0-9]{1,4}|1[0-9]{4}|20000|1?[0-9],[0-9]{3}|20,000)?"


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
            f"value='{LADDER_BACK}'><input name=value pattern='{LADDER_SCORE_PATTERN}' maxlength=7 size=6 "
            f"value='{_int(sc) if isinstance(sc, int) else ''}' aria-label='Score of {_e(r['name'])}' title='{hint}'>"
            f"<button class=small aria-label='Stage this score for {_e(r['name'])}'>Set</button></form>")


def ladder_place_list(opts):
    """1.3.0 (F10-6): a Move list's choices as they are shown -> (the places, the ties), each best first. "just above
    SEV" and "just below Prof" at one score are one place, named once: "between Prof and SEV", as a label's list says it"""
    ties = [(t, re.sub(r"^with ", "same level as ", w), s) for t, w, s in opts if t.startswith("with:")]
    ends = {side: {s: (t, w[len(f"just {side} "):]) for t, w, s in opts
                   if t.startswith(side + ":") and w.startswith(f"just {side} ")} for side in ("above", "below")}
    out = []
    for t, w, s in opts:
        if t.startswith("with:") or (t == ends["below"].get(s, (None,))[0] and s in ends["above"]):
            continue
        if t == ends["above"].get(s, (None,))[0] and s in ends["below"]:
            w = f"between {ends['below'][s][1]} and {ends['above'][s][1]}"
        out.append((t, w, s))
    return sorted(out, key=lambda x: -_int(x[2])), ties


def _ladder_place_form(action, fields, opts, r, name="place", every=False, line=None):
    """a row's Place list and button (the shape Organize sends); data-score on each choice for the page script's drag.
    1.3.0: one list of places, then the ties in a group of their own (ladder_place_list).
    every: its own button, "Every library…", a GET to the Ladder's preview of the same place in every Managed library
    (the owner's decision 12 of 2026-12-21); it stages nothing. line: the score where upgrades stop (_ladder_main_line): a place on its other side says so"""
    sc = r["after"] if r.get("after") is not None else r.get("score")
    hidden = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(x)}'>" for k, x in fields.items())

    def one(t, w, s_):
        over = "" if line is None or not isinstance(sc, int) or (s_ >= line) == (sc >= line) else \
            " · over the line" if s_ >= line else " · under the line"
        return f"<option value='{_e(t)}' data-score={_int(s_)}>{_e(w)} · {_e(fmt_n(s_))}{over}</option>"
    places, ties = ladder_place_list(opts)
    o = "".join(one(*x) for x in places)
    if ties:
        # ranks-11 (1.1.2): each choice says its relation itself ("same level as x265 Sartre · 4,200")
        o += "<optgroup label='Same level as (a tie)'>" + "".join(one(*x) for x in ties) + "</optgroup>"
    ev = (f"<button class='small lever' formaction='{LADDER_PATH}' formmethod=get name=every value=1 "
          f"aria-label='Preview this place for {_e(r['name'])} in every Managed library'>Every library…</button>"
          if every else "")
    return (f"<form class='inline lplace' method=post action='{action}'>{hidden}<select name={name} required "
            f"aria-label='New place for {_e(r['name'])}'><option value='' selected disabled>move to…</option>{o}"
            f"</select><button class=small aria-label='Stage the place of {_e(r['name'])}'>Move</button>{ev}</form>")


def _ladder_copy_words(r, v):
    """a rank in the library's profile copies (its Keep, Efficient and Lossless copies, its styles): the score it has
    there, where one differs from its own"""
    own = r["after"] if r.get("after") is not None else r["score"]
    out = []
    for c, col in v.get("copies") or ():
        x = col.get(r["cf"])
        if isinstance(x, int):
            out.append(f"<li><b>{_e(c)}</b>: " + ("same score" if x == own else _e(fmt_n(x)) + (
                " (no points: a file that style keeps isn't replaced by this rank)" if x == 0 and isinstance(own, int)
                and own > 0 else "")) + "</li>")
    return f"<div class=lcp><b class=lph>In other styles</b><ul>{''.join(out)}</ul></div>" if out else ""


def _ladder_step(action, fields, up, r):
    sc = r["after"] if r.get("after") is not None else r.get("score")
    if isinstance(sc, int) and not isinstance(sc, bool):
        fields = dict(fields, shown=sc)          # 1.1.3: a page another tab's move made old is refused
    return post_form(action, dict(fields, do="up" if up else "down"), "▲ Up one" if up else "▼ Down one", "small lstep",
                     aria=f"Move {r['name']} {'up' if up else 'down'} one place (swap with the rank "
                          f"{'above' if up else 'below'})")


def _ladder_row_step(v, r, up):
    """where ▲ or ▼ takes a legacy label or a rank of the owner's (_ladder_compute's row_steps): (place, score) or None"""
    return ((v.get("row_steps") or {}).get((r["kind"], r.get("key"))) or (None, None))[0 if up else 1]


def _ladder_controls(r, v):
    """a row's controls: Up and Down, a Place list (the drag's choices), and its own score; each an existing staging
    route with back=ladder. A row with none says why in a few words"""
    lib, sc = v["library"], (r["after"] if r.get("after") is not None else r["score"])
    out, why = [], ""
    k = r.get("key")
    line = (_ladder_main_line(v) or {}).get("at")
    if r["kind"] == "rank" and (v.get("rank_opts") or {}).get(k):
        opts = v["rank_opts"][k]
        f = {"instance": lib, "key": k, "from": LADDER_BACK}
        st = (v.get("steps") or {}).get(k) or (None, None)
        for i, up in enumerate((True, False)):
            # 1.1.2 (the owner's decision 2 of 2026-12-21): ▲ and ▼ swap with the level above or below, never a tie;
            # drawn only where the swap keeps the ladder's promises (ladder_steps)
            out.append(_ladder_step(RANK_PLACE_POST, f, up, r) if st[i] else "")
        # Organize's last choice, "your own score…" (1.1.2, 51): the rank keeps its score as yours, its place off
        opts = list(opts) + ([(RANK_PLACE_OWN, RANK_PLACE_OWN_WORDS, sc)] if isinstance(sc, int) else [])
        out.append(_ladder_place_form(RANK_PLACE_POST, dict(f, do="place"), opts, r,
                                      every=len(v.get("libraries") or ()) > 1, line=line))
    elif r["kind"] == "legacy" and not r.get("fixed") and not r.get("gone"):
        f = {"instance": lib, "key": k, "back": LADDER_BACK}
        for up in (True, False):
            out.append(_ladder_step(LEGACY_STEP_POST, f, up, r) if _ladder_row_step(v, r, up) else "")
        # "never replaced" is where the line is: a label over the line is never replaced already, so it isn't offered
        out.append(_ladder_place_form(LEGACY_POST, f, [p for p in v["places"] if p[0] != "never" or not (
            isinstance(sc, int) and isinstance(p[2], int) and sc > p[2])], r, line=line))
    elif r["kind"] == "own" and not r.get("gone"):
        f = {"instance": lib, "key": k, "back": LADDER_BACK}
        for up in (True, False):
            out.append(_ladder_step(CTIER_POST, f, up, r) if _ladder_row_step(v, r, up) else "")
        out.append(_ladder_place_form(CTIER_POST, dict(f, do="place"), v["places"], r, line=line))
        out.append(f"<a class=small href='{_e(organizer_own_href(lib, k))}'>Change or remove it →</a>")
    elif r["kind"] == "rank":
        why = (v.get("rank_why") or {}).get(k) or ""
    elif r["kind"] in ("x264", "none"):
        # ranks-2 (1.1.2): on this page: an x264 rank's groups (each fills in Move a release group), and for no rank
        # the Move a release group form itself; What if stays a read-only look from there
        if r["kind"] == "x264" and k in {t for t, _, _ in ((v.get("move") or {}).get("groups") or ())}:
            return (f"<span class='mut lwhy'>x264 ranks keep their order. <a class=nw href='"
                    f"{_e(page_url(LADDER_PATH, lib=lib, tab='groups', groups=1))}#{_e(ladder_groups_id(k))}'>Move one of "
                    "its groups →</a></span>")
        if v.get("move"):
            return (f"<span class='mut lwhy'>{'x264 ranks keep their order.' if r['kind'] == 'x264' else 'Scores 0.'} "
                    f"<a class=nw href='{_e(page_url(LADDER_PATH, lib=lib, tab='groups'))}#{LADDER_MOVE_ID}'>Give a "
                    "group a rank →</a> · "
                    f"<a class=nw href='"
                    f"{_e(organizer_why_href(r, v))}'>What if →</a></span>")
        why = organizer_no_buttons_words(r, v)
        return (f"<span class='mut lwhy'>{_e(why)} <a class=nw href='{_e(organizer_why_href(r, v))}'>What if "
                f"({_e(lib)}) →</a></span>")
    elif r["kind"] == "lq":
        return f"<span class='mut lwhy'>{_e(LADDER_LQ_WORDS.get(r.get('lq'), ''))}</span>"
    if r["kind"] == "rank" and k in (v.get("own_scores") or ()):
        # ranks-14 (1.1.2): what the box does, said whole (its own score is the control)
        why = f"Your own score ({fmt_n(sc)}). Clear the box (Advanced) and press Set to use its default place and moves again."
    elif r["kind"] == "rank" and out and not any(out[:2]) and list((v.get("level_of") or {}).values()).count(
            (v.get("level_of") or {}).get(k)) > 1:
        # PIC-10: why it has no Up and Down
        return "".join(out) + "<span class='mut lwhy'>Shares its level: move the level, or pick a place.</span>"
    elif why and r["kind"] == "rank":
        why = "held by a rank placed with it" if "placed with it" in why else "no place to move to"
    note = f"<span class='mut lwhy'>{_e(why)}</span>" if why and not out else ""
    return "".join(out) + note


def _ladder_files_hooks(r, v):
    """what _ladder_files_cell shows, as data attributes"""
    fl = v.get("files")
    if not fl:
        return ""
    if fl.get("now_counting") and not fl.get("now_stale"):
        return _ladder_hook(files_wait="now")
    n = (fl.get("labels") or {}).get(r["cf"], 0)
    if not fl.get("staged") or r["cf"] not in (fl.get("after") or {}):
        return _ladder_hook(files=n)
    a = fl["after"][r["cf"]]
    return _ladder_hook(files=n, files_after=a if a != n else None,
                        files_wait="after" if a is None and fl.get("counting") else None)


def _ladder_files_cell(r, v):
    return _ladder_files_sum([r], v)


def _ladder_files_sum(rs, v):
    """the files of one row (its rank, or the ranks of its level added up) now, and with the staged changes ("208 →
    190"; "208 → …" while they are counted; "…" while the live ones are, round 2 S03-02)"""
    fl = v.get("files")
    if not fl:
        return ""
    if fl.get("now_counting") and not fl.get("now_stale"):
        return "<span class=mut title='Counting the files'>…</span>"
    labels, after = fl.get("labels") or {}, fl.get("after") or {}
    n = sum(labels.get(r["cf"], 0) for r in rs)
    now = _e(fmt_n(n)) if n else "<span class=mut>0</span>"
    if not fl.get("staged") or not any(r["cf"] in after for r in rs):
        return now
    a = [after.get(r["cf"], labels.get(r["cf"], 0)) for r in rs]
    if None in a:
        return now + (" → <span class=mut title='Counting the files after the staged changes'>…</span>"
                      if fl.get("counting") else "")
    return now if sum(a) == n else f"{now} → <b>{_e(fmt_n(sum(a)))}</b>"


LADDER_CUT_COUNT_WORDS = ("Files in the profiles this line names whose whole score (the rank plus your formats) is "
                          "below it. The Files column counts every profile, by rank.")


LADDER_ZONE_COUNT_WORDS = ("Each file by its own profile's line and its whole score (the rank plus your formats). The "
                           "Files column counts by rank, so its rows can add up to another number.")


def own_missing_words(names):
    """the owner's formats a file count leaves out: "the points of your format 1080" """
    names = [str(x) for x in names]
    return ("the points of your format" + ("" if len(names) == 1 else "s") + " " + ", ".join(names[:3])
            + (f" and {len(names) - 3} more" if len(names) > 3 else ""))


def _ladder_cut_counts(c, fl):
    """(files below the line today, with the staged changes) for one Ladder line: Organize's lines at its score whose
    profiles it names, added up (ranks-4: one Ladder line can join several). A profile only the config names has no
    files in the arr yet: 0. (None, None) when nothing is counted"""
    got = (fl.get("cuts") or {}).get((c.get("arr"), tuple(c.get("profiles") or ())))
    if got is not None:
        return (got[0], got[0]) if c.get("staged") else got
    names = set(c.get("profiles") or ())
    parts = [x for x in fl.get("cut_parts") or () if x[0] == c.get("arr") and x[1] and x[1] <= names]
    if not parts:
        if any(x[0] == c.get("arr") and x[1] & names for x in fl.get("cut_parts") or ()):
            return None, None              # a staged until score splits the counted line: nothing counted for this part
        return (0, 0 if fl.get("staged") else None) if c.get("config") or names else (None, None)
    n = sum(x[2] for x in parts if isinstance(x[2], int))
    if c.get("staged"):
        return n, n                        # counted against the line where it is today, not where the staged one goes
    a = sum(x[3] for x in parts if isinstance(x[3], int)) if all(isinstance(x[3], int) for x in parts) else None
    return n, a


def _ladder_score(r):
    """a row's score with the staged changes"""
    return r["after"] if r.get("after") is not None else r["score"]


def _ladder_counted(v):
    """{format: files} once the files are counted, else None"""
    fl = v.get("files") or {}
    return fl.get("labels") or {} if fl.get("total") and not fl.get("count_error") and (
        not fl.get("now_counting") or fl.get("now_stale")) else None


def _ladder_end(ends, prof):
    """(its profile upgrades, the score where they stop), as arrtool.change_row takes them; None: a profile this library
    doesn't score. ends: _ladder_ends"""
    e = (ends or {}).get(prof or "") or (ends or {}).get(None)
    return None if e is None else (not e[0] and isinstance(e[1], int), e[1])


def _ladder_in(v, prof, names):
    """is this file's profile one of `names` (a line's, or a warning's)? None or "every profile it scores": every one"""
    own = next((p["name"] for p in v.get("profiles") or () if not p.get("copy")), "")
    return not names or (prof or own) in names or any(str(n).startswith("every profile") for n in names)


def _ladder_effect(v):
    """1.1.9 (P3-1): what the staged changes do to the files, by arrtool.change_row: {(rank now, rank after, profile,
    row): files}. None while that isn't counted or nothing is staged. 1.3.0 (F10-2): "stay" for a file that falls under
    the config's line while the app's own line, higher until the next Apply, is over it already"""
    ch = (v.get("files") or {}).get("change")
    if ch is None or _ladder_counted(v) is None:
        return None
    kept = v.get("_effect")                       # one page asks for each line and warning: worked out once
    if kept and kept[0] is ch and kept[1] is v.get("ends") and kept[2] is v.get("ends_was"):
        return kept[3]
    out = collections.Counter()
    for (l0, s0, l1, s1, prof), n in ch.items():
        e0, e1 = _ladder_end(v.get("ends_was"), prof), _ladder_end(v.get("ends"), prof)
        if e0 and e1:
            row = arrtool.change_row((e0[0], s0, e0[1]), (e1[0], s1, e1[1]))
            out[l0, l1, prof, "stay" if row == "start" and s0 < (v.get("ends_app") or {}).get(prof, s0) else row] += n
    v["_effect"] = (ch, v.get("ends"), v.get("ends_was"), out)
    return out


def _ladder_turn(v, moves=None, stop=None, names=None):
    """the same for a press that isn't staged yet, on top of what is: {(rank, profile, row): files}. moves: {rank: the points
    it gains} (only their files are in the answer); stop: (a line, where it goes: only the files between the two); names:
    only these profiles. A copy with a score of its own for a rank
    doesn't move with it, unless names picks it. None while the files aren't counted"""
    by = (v.get("files") or {}).get("by")
    if by is None or _ladder_counted(v) is None:
        return None
    moves, out = moves or {}, collections.Counter()
    copy_ = {p["name"]: p.get("copy") for p in v.get("profiles") or ()}
    cols = dict(v.get("copies") or ())
    base = {r["cf"]: _ladder_score(r) for r in v.get("rows") or ()}
    lo, hi = (min(stop), max(stop)) if stop else (0, 0)
    for (cf, prof, sc), n in by.items():
        if cf not in moves and not lo <= sc < hi:                   # it can't cross
            continue
        e = _ladder_end(v.get("ends"), prof)
        if e is None or not _ladder_in(v, prof, names):
            continue
        gain = moves.get(cf, 0)
        if gain and names is None:
            col = cols.get(copy_.get(prof) or arrtool.variant_of(prof or "")) or {}
            gain = gain if col.get(cf, base.get(cf)) == base.get(cf) else 0
        to = stop[1] if stop and e[1] == stop[0] else e[1]
        out[cf, prof, arrtool.change_row((e[0], sc, e[1]), (e[0], sc + gain, to))] += n
    return out


def _ladder_rank_files(v, cf):
    """every file on one rank, in every profile, with the staged changes"""
    return sum(n for (c, _, _), n in ((v.get("files") or {}).get("by") or {}).items() if c == cf)


def _ladder_files_between(v, lo, hi):
    """the Files cells of the rows that score from lo up to under hi, added up (recheck, ranks-7: a new row has no
    files yet)"""
    labels = (v.get("files") or {}).get("labels") or {}
    return sum(labels.get(r.get("cf"), 0) for r in v.get("rows") or () if not r.get("new")
               and isinstance(_ladder_score(r), int) and lo <= _ladder_score(r) < hi)


def _ladder_main_line(v):
    """1.1.5: the one line the zones of the ladder split at: where upgrades stop in the library's own profiles (not a
    copy's) once the staged changes are applied. None: no profile here has one"""
    lines = [c for c in _org_cut_lines(v.get("cutoffs") or []) if c.get("ghost") or not (
        c.get("differs") and (c.get("read") or c.get("staged")))]
    copies = {p["name"] for p in v.get("profiles") or () if p.get("copy")}
    return next((c for c in lines if not c.get("profiles") or set(c["profiles"]) - copies), lines[0] if lines else None)


# the zones of the ladder, best first: what happens to a file that stands there. 1.1.8: Radarr and Sonarr compare quality
# before score, so a kept file under its profile's quality can still be replaced, and the words say so
LADDER_ZONES = collections.OrderedDict([
    ("keep", ("Kept", "Nothing replaces a file here once it also has the quality its profile asks for.")),
    ("up", ("Replaced when better shows up", "A better release has to score at least {gap} more.")),
    ("last", ("Only when nothing else is on offer", "Unknown groups and low quality (LQ) names.")),
    ("never", ("Never grabbed", ""))])
LADDER_KEPT_THEN = ("After the next Apply nothing replaces a file here once it also has the quality its profile "
                    "asks for.")                                             # while today's line keeps other ranks (PIC-1)


def _ladder_zone(r, line, least):
    """the zone a row stands in: line: where upgrades stop (None: they never do), least: the minimum score"""
    sc = _ladder_score(r)
    if r.get("lq") == "block" or not isinstance(sc, int) or (isinstance(least, int) and sc < least):
        return "never"
    if line is not None and sc >= line or line is None and sc > 0:
        return "keep"
    return "up" if sc > 0 else "last"


def _ladder_zone_files(v):
    """1.1.8: (files by zone, files in profiles this library doesn't score), each file by its own profile's line and its
    whole score: a copy that never upgrades keeps every file, one with a line of its own goes by that. With the staged
    changes, as the rows are placed. (None, 0) while that isn't counted"""
    by, ends = (v.get("files") or {}).get("by"), v.get("ends") or {}
    if _ladder_counted(v) is None or by is None:
        return None, 0
    out, other = collections.Counter(), 0
    for (_, prof, sc), n in by.items():
        end = ends.get(prof or "") or ends.get(None)
        if end is None:
            other += n
            continue
        never, until, least = end
        out["keep" if never else "never" if isinstance(least, int) and sc < least else
            "keep" if isinstance(until, int) and sc >= until else "up" if sc > 0 else "last"] += n
    return out, other


def _ladder_who_names(c, v, cf):
    """the profiles of line c that score this rank as the library does (a copy with a score of its own for it is left
    out)"""
    own = {p["name"]: p.get("copy") for p in v.get("profiles") or ()}
    cols = dict(v.get("copies") or ())
    base = next((_ladder_score(r) for r in v.get("rows") or () if r["cf"] == cf), None)
    return [n for n in c.get("profiles") or () if cols.get(own.get(n), {}).get(cf, base) == base]


def _ladder_who(c, v, cf):
    """_ladder_who_names in words"""
    names = _ladder_who_names(c, v, cf)
    return " in " + " and ".join([", ".join(f"“{n}”" for n in names[:3][:-1]), f"“{names[:3][-1]}”"][len(names) < 2:]) \
        if names and not any(n.startswith("every profile") for n in names) else ""


def _ladder_cross_html(r, v):
    """before the press: what ▲ or ▼ takes over or under the line where upgrades stop, itself or the rank it swaps
    with, and how many files (once they are counted) that makes upgrade targets"""
    line = _ladder_main_line(v)
    if not line or r.get("gone"):
        return ""
    ends, least = v.get("ends") or {}, _ladder_least_words(v)
    at, by = line["at"], {x.get("key"): x for x in v.get("rows") or () if x.get("key")}
    out = []
    for up in (True, False):
        k = r.get("key")
        if r["kind"] == "rank":
            moves = (v.get("shifts") or {}).get((k, up)) or {}
        else:
            st = _ladder_row_step(v, r, up)
            moves = {k: (_ladder_score(r), st[1])} if st else {}
        press = "Up one" if up else "Down one"
        turn = _ladder_turn(v, {by[x]["cf"]: b - a for x, (a, b) in moves.items() if x in by and isinstance(a, int)})
        for x, (a, b) in moves.items():
            y = by.get(x)
            if not y or not isinstance(a, int):
                continue
            it = "it" if x == k else re.sub(r"\s*\([^()]*\)\Z", "", y["name"])
            # 1.1.8: the files that cross the line with it, by their whole score, in the profiles this names
            names = _ladder_who_names(line, v, y["cf"])
            of = _ladder_rank_files(v, y["cf"])
            here = (lambda prof: _ladder_in(v, prof, names) and (_ladder_end(ends, prof) or (0, 0))[1] == at)   # noqa: B023
            cross = (a >= at) != (b >= at)
            n = None if turn is None else sum(k for (cf, prof, row), k in turn.items() if cf == y["cf"] and here(prof)
                                              and row == ("start" if a >= at else "stop"))
            # 1.1.9: the files this takes under a line that the sentence below doesn't count: another profile's line, or a
            # rank that stays on its side while a file's whole score doesn't
            more = collections.Counter()
            for (cf, prof, row), c in (turn or {}).items():
                if cf == y["cf"] and row == "start" and not (cross and a >= at and here(prof)):
                    more[prof or next((p["name"] for p in v.get("profiles") or () if not p.get("copy")), "?")] += c
            if more:
                c = sum(more.values())
                out.append(f"<p><b>{press} {'also ' if cross and a >= at else ''}puts {least}{_e(plural(c, 'file'))} of "
                           f"{_e('this rank' if x == k else re.sub(PAREN_END, '', y['name']))} under the line</b> in "
                           f"{_e(quoted_names(list(more), 3))}, by {'its' if c == 1 else 'their'} whole score: "
                           f"{'it' if c == 1 else 'they'} can be replaced by a better release after Apply.</p>")
            if not cross:
                continue
            its = "its files" if n is None else f"{least}{fmt_n(n)} of its files" if least else f"its {plural(n, 'file')}" if n == of else \
                f"{fmt_n(n)} of its {plural(of, 'file')}"
            if a >= at:
                out.append(f"<p><b>{press} puts {_e(it)} under the line.</b> "
                           + ("It has no files now, but one that comes can be replaced" if n == 0 and not of and not least else
                              f"None of its {_e(plural(of, 'counted file' if least else 'file'))} can be replaced then, but one that comes later can"
                              if n == 0 else
                              f"After Apply {_e(its)} can be replaced by a better release") + _e(_ladder_who(line, v, y["cf"]))
                           + ". To keep them, move the line too" + (", or pick “same level as”" if r["kind"] == "rank" else "")
                           + ".</p>")
            elif x == k:
                out.append(f"<p>{press} puts it over the line: {_e(its)} {'is' if n == 1 else 'are'} kept once "
                           f"{'it also has' if n == 1 else 'they also have'} the quality the profile asks for.</p>")
    return f"<div class=ltell>{''.join(out)}</div>" if out else ""


def _ladder_line_form(v, line):
    """Move line (1.1.5): stop at a rank of this ladder, by name: the until score's own form (threshold_quick_form's
    fields, one of them picked from a list), staged for every profile the library scores"""
    lib, at, by = v["library"], line["at"], collections.OrderedDict()
    for r in v.get("rows") or ():
        if r["kind"] in ("rank", "x264", "own") and not r.get("gone"):
            by.setdefault(_ladder_score(r), []).append(re.sub(r"\s*\([^()]*\)\Z", "", r["name"]))
    o, least = "", _ladder_least_words(v)
    for sc in v.get("stops") or ():
        if sc == at or sc not in by:
            continue
        n = sum(k for (_, _, row), k in (_ladder_turn(v, stop=(at, sc)) or {}).items()
                if row == ("start" if sc > at else "stop"))
        o += (f"<option value={_int(sc)}>stop at {_e(_ladder_level_words(by[sc]))} · {_e(fmt_n(sc))}"
              + (f" · {least}{_e(plural(n, 'more file'))} can be replaced" if n and sc > at else
                 f" · {least}{_e(plural(n, 'more file'))} kept" if n else "") + "</option>")
    if not o:
        return ""
    blank = "".join(f"<input type=hidden name={fld} value=''>" for _, fld, _w in THRESHOLD_FIELDS if fld != "until_score")
    return (f"<form class='inline lstop' method=post action='/changes/profile'><input type=hidden name=instance "
            f"value='{_e(lib)}'><input type=hidden name=section value=thresholds><input type=hidden name=back "
            f"value={LADDER_BACK}>{blank}<select name=until_score required aria-label='Where upgrades stop in {_e(lib)}'>"
            f"<option value='' selected disabled>stop at…</option>{o}</select><button class=small>Move line</button></form>")


def _ladder_level_words(names):
    """the ranks of one level in a few words: the start their names share ("x265 Tier 7"), else the names"""
    names = list(dict.fromkeys(re.sub(r"\s*\([^()]*\)\Z", "", n) for n in names))
    if len(names) == 1:
        return names[0]
    same = os.path.commonprefix([n.split() for n in names])
    return " ".join(same) if len(same) > 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _ladder_line_row(c, v, main=False):
    """one line across the ladder: where upgrades stop, for which profiles, and (with counted files) how many files sit
    under it today and with the staged changes. main: the line the zones split at, with Move line; every other line (a
    copy's, or today's where a change moves it) is a thin mark. When the line's own count differs from the Files column
    under it, its fold says that sum and why the two differ (recheck, ranks-7)"""
    score = c["at"]
    fl = v.get("files")
    below, more, hooks = "", "", ""
    if fl and not c.get("ghost"):
        n, a = _ladder_cut_counts(c, fl)
        starts = stops = 0
        # F10-2 (1.3.0): the app's line isn't the config's yet: one count from today to after Apply, and no "more" or "no
        # longer", which are counted from the config's line
        apart = bool(c.get("read") and c.get("differs") and not c.get("staged"))
        if fl.get("staged") and fl.get("change") is not None:
            # 1.1.9: who crosses the line, not only how many stand under it: as many can start as stop
            for (_, _, prof, row), k in (_ladder_effect(v) or {}).items():
                if prof in (c.get("profiles") or (prof,)) and not apart:
                    starts, stops = starts + k * (row == "start"), stops + k * (row == "stop")
            if (c.get("staged") or apart) and c.get("profiles"):       # a line that moves: against where it goes, and per profile
                n = sum(k for (_, s0, _, _, prof), k in fl["change"].items() if prof in c["profiles"] and s0 < c["arr"])
                a = sum(k for (_, _, _, s1, prof), k in fl["change"].items() if prof in c["profiles"] and s1 < c["apply"])
        if fl.get("now_counting") and not fl.get("now_stale"):
            below, hooks = " · counting the files below it…", _ladder_hook(below_wait="now")
        elif isinstance(n, int):
            under = _ladder_files_between(v, -10 ** 9, score)
            hooks = _ladder_hook(below=n, below_after=a if fl.get("staged") and a != n else None, under=under,
                                 starts=starts or None, stops=stops or None,
                                 below_wait="after" if fl.get("staged") and a is None and fl.get("counting") else None)
            # ranks-7 (1.1.2): what it counts, said: the files in the profiles it names, by each file's whole score
            # (its rank plus your formats), so it isn't the Files column's sum of the rows under it
            one = len(c.get("profiles") or ()) == 1
            below = (f" · <span title='{_e(LADDER_CUT_COUNT_WORDS)}'>{_e(plural(n, 'file'))} in "
                     f"{'this profile' if one else 'these profiles'} score{'s' if n == 1 else ''} below it today</span>")
            if fl.get("own_missing"):
                # 1.1.3 (CHG-2): a format the count can't include is said, never left to look counted (its name: over the table)
                below += " (without some of your formats)"
            if fl.get("staged") and a is None and fl.get("counting"):
                below += " · with the staged changes: counting…"
            elif fl.get("staged") and isinstance(a, int) and (a != n or starts or stops):
                turn = _ladder_least_words(v) + " and ".join([f"{fmt_n(starts)} more can be replaced"] * bool(starts)
                                    + [f"{fmt_n(stops)} no longer"] * bool(stops))
                below += f" · {'after Apply' if apart else 'with the staged changes'}: {_e(fmt_n(a))}{_e(f' ({turn})' if starts or stops else '')}"
            if under != n:
                more = (f"<p class=mut>The Files column adds up to {_e(fmt_n(under))} under the line: it counts every profile, "
                        "by rank. The line counts its own profiles, by a file's whole score (the rank plus your "
                        "formats).</p>")
    after = c.get("ghost")
    today = c.get("differs") and (c.get("read") or c.get("staged"))
    tag = (" <span class=lcuta>after Apply</span>" if after else " today" if today else "")
    if c.get("staged") and after:
        tag += " " + ladder_staged_pill()
    form = _ladder_line_form(v, c) if main else ""
    fold = (f"<td class=lact role=cell><details class=lfold><summary aria-label='Move line: where upgrades stop'><span class=lmv>Move line"
            f"</span></summary><div class=lpan><div class=lcm><b class=lph>Where upgrades stop</b>"
            f"<div class=lctl>{form}</div>"
            f"<p class=mut>One line for every profile {_e(v['library'])} scores (a copy with a line of its own keeps it). It "
            "joins the Staged list."
            + f" <a class=nw href='{_e(page_url(LADDER_PATH, lib=v['library'], th=1))}#lband'>A score of your own, the "
              f"minimum and the step →</a></p></div>{more}{_ladder_adds_note(v)}</div></details></td>") if form else ""
    # data-profiles, and on a line the next Apply draws its data-count-after: what tools/numbers_table.py compares with
    # Profiles' "Upgrade until score" cell (Organize's cutoff lines carried them before it was retired)
    return (f"<tr role=row class='lcut{' ghost' if after else ''}' data-cut={_int(score)}"
            f"{data_counts(after=score) if after else ''} "
            f"data-profiles='{_e(' | '.join(c.get('profiles') or ()))}'{hooks}{_ladder_hook(line='main' if main else 'mark')}>"
            f"<td class=lcc role=cell><span class=lcutl title='{_e(', '.join(c.get('profiles') or ()))}'><b>Upgrades stop at "
            f"{_e(fmt_n(score))}</b>{tag}</span> <span class=lcutw>{_org_who_html(c)}"
            + (" (from your config)" if c.get("config") else "") + f"{below}</span></td>{fold}</tr>")


def _ladder_units(v):
    """the rows as they are drawn: [[rows]], best first: the x265 ranks of one level together, so are the LQ formats
    that do the same; every other row alone"""
    out, at = [], {}
    for r in v.get("rows") or ():
        k = None
        if r["kind"] == "rank" and not r.get("gone") and (v.get("level_of") or {}).get(r.get("key")):
            k = ("level", v["level_of"][r["key"]])
        elif r["kind"] == "lq":
            k = ("lq", _ladder_score(r))
        if k in at:
            at[k].append(r)
        else:
            out.append([r])
            if k:
                at[k] = out[-1]
    return out


# the group list each LQ row is made from: what a staged group move takes a group out of, or puts it in
LADDER_LQ_LISTS = {"LQ groups (block)": "lq_groups", "LQ groups (last resort)": "lq_soft"}


def _ladder_touched(r, v):
    """whether a pending change touches a row: its score, place or order, a group moved in or out, or your own rank
    added or going; and the groups a staged move brings"""
    k = LADDER_LQ_LISTS.get(r["cf"]) if r["kind"] == "lq" else r.get("key")
    changed = r.get("new") or r.get("gone") or (r.get("after") is not None and r["after"] != r["score"])
    moved = r.get("src_was") and r.get("src_was") != r.get("src")
    gin = [g for g, t in v.get("moves") or () if k and t == {"lq_groups": "lq"}.get(k, k)
           and r["kind"] in ("rank", "x264", "lq")]
    return bool(changed or moved or gin or (r["kind"] in ("rank", "x264", "lq") and not r.get("gone")
                                            and k in (v.get("moves_from") or ()))), bool(changed), gin


def _ladder_row_hooks(r, v):
    """the attributes of one rank's, label's or format's element (the contract at the top of this file)"""
    touched, changed, _ = _ladder_touched(r, v)
    lk = (v.get("level_of") or {}).get(r.get("key")) if r["kind"] == "rank" and not r.get("gone") else None
    return (f" id='{_e(ladder_row_id(r.get('key') or r['cf']))}' data-score={_int(_ladder_score(r))} "
            f"data-name='{_e(r['name'])}'" + (f" data-lvl='{_e(lk)}'" if lk else "")
            + _ladder_hook(key=r.get("key") or r["cf"], kind=r["kind"], src=(r.get("src") or ("",))[0] or None,
                           staged=("new" if r.get("new") else "gone" if r.get("gone") else True) if touched else None,
                           now=r["score"] if changed and not r.get("new") and not r.get("gone") else None)
            + _ladder_files_hooks(r, v))


def _ladder_score_cell(rs):
    """the score of a row, today's before it where a staged change gives another"""
    r = rs[0]
    if r.get("gone"):
        return f"<s>{_e(fmt_n(r['score']))}</s> <span class='pill p-run'>goes</span>"
    sc, was = _e(fmt_n(_ladder_score(r))), {x["score"] for x in rs}
    if r.get("new"):
        return f"<span class=lnow>new</span> <b>{sc}</b>"
    if len(was) == 1 and r.get("after") is not None and r["after"] != r["score"]:
        return f"<span class=lnow title='Its score today'>{_e(fmt_n(r['score']))} →</span> <b>{sc}</b>"
    return sc


def _ladder_name_html(name, gs=()):
    """a rank's name, then in small what tells it apart: the groups its name lists in brackets and how many more it
    has, or its first groups"""
    m = re.match(r"(.*\S)\s*(\([^()]*\))\Z", name)
    head, tail = m.groups() if m else (name, "")
    if tail:
        listed = [x.strip() for x in tail[1:-1].split(",")]
        n = len(gs) - len(listed) if gs and all(x in gs for x in listed) else 0
        small = tail
    else:
        n = len(gs) - 4
        small = " · ".join(gs[:4]) if list(gs) != [head.split(" ")[-1]] else ""
    # the count by itself: the names may be cut, it never is
    return f"<b>{_e(head)}</b>" + (f" <span class=lgs><span>{_e(small)}</span>{f' <span>+{n}</span>' if n > 0 else ''}</span>"
                                   if small else "")


def _ladder_groups_part(r, v, gs):
    """a rank's groups in its fold: each fills in Move a release group (a GET), the link to its line on the Groups tab and
    Explain for a sample release of the rank"""
    if r["kind"] not in ("rank", "x264"):
        return ""
    lib = v["library"]
    chips = "".join(f"<a class=chip href='{_e(ladder_move_href(g, lib=lib))}' title='Move {_e(g)} to another rank'>{_e(g)}</a>"
                    for g in gs[:LADDER_FOLD_GROUPS])
    n = len(gs) or r.get("groups") or 0
    return (f"<div class=lcg><b class=lph>{_e('Its ' + (plural(n, 'group') if n else 'groups'))}</b>"
            + (f"<div class=lgdl>{chips}" + (f" <span class=mut>and {_e(plural(len(gs) - LADDER_FOLD_GROUPS, 'more group'))}</span>"
                                             if len(gs) > LADDER_FOLD_GROUPS else "")
               + "</div><p class=mut>Pick one to move it to another rank.</p>" if chips else "")
            + f"<a class=nw href='{_e(page_url(LADDER_PATH, lib=lib, tab='groups', q=r['cf']))}#{LADDER_GROUPS_ID}'>All its "
              "groups →</a>" + _ladder_explain(v, r["cf"], " · ") + "</div>")


def _ladder_explain(v, cf, before=""):
    """the link that explains a sample release of a format, "" when this version has no sample for it"""
    sample = ((v.get("move") or {}).get("samples") or {}).get(str(cf))
    return (f"{before}<a class=nw href='{_e(page_url('/explain', title=sample, instance=v['library']))}' "
            f"title='{_e('a sample release: ' + sample)}' aria-label='{_e('Explain a sample release of ' + str(cf))}'>"
            "Explain a sample</a>") if sample else ""


def _ladder_panel(r, v, gs):
    """what a row's fold holds for one rank or label: its moves, its groups, its score elsewhere and where it comes
    from, a score of your own, and what a press takes across the line where upgrades stop"""
    lib, k = v["library"], r.get("key")
    _, _, gin = _ladder_touched(r, v)
    out = []
    fr = v.get("flash_row")
    if fr and fr[0] == ladder_row_id(k or r["cf"]):
        # round 2 (S03-15): the result of a press on this row, first in its fold
        out.append(f"<div class=lflash{_ladder_hook(flash=fr[0])}>{fr[1]}</div>")
    tick = ""
    if r["kind"] == "rank" and not r.get("gone") and (v.get("level_of") or {}).get(k) and len(v.get("levels") or ()) > 1:
        # 1.1.2 (the owner's decision 2 of 2026-12-21): tick ranks for a group move (the form under the table)
        tick = (f"<label class=ltk><input type=checkbox class=ltick name=k value='{_e(k)}' form=lgroup aria-label='Tick "
                f"{_e(r['name'])} for a group move'{' checked' if k in (v.get('ticked') or ()) else ''}> Tick to move it "
                "with others</label>")
    ctl = _ladder_controls(r, v)
    out.append(f"<div class=lcm><b class=lph>{'Move' if '<form' in ctl or tick else 'Its place'}</b>"
               f"<div class=lctl>{ctl}</div>{tick}</div>" if ctl or tick else "")
    if r["kind"] == "own":
        # Organize's line under your own rank: its groups and codec
        out.append(f"<div class=lcg><b class=lph>Its groups</b><p class=lowng>{_e(', '.join(r.get('groups') or [])[:200])} · "
                   f"{_e(CTIER_CODEC_WORDS.get(r.get('codec'), r.get('codec')))}</p></div>")
    out.append(_ladder_groups_part(r, v, gs))
    sc = _ladder_score(r)
    form = _ladder_score_form(r, v, sc)
    said = [f"{_e(fmt_n(sc))}: {_e((r.get('src') or ('', ''))[1])}"]
    said += [f"<span class='pill p-find ladb'>{_e(signed_n(pts))} {_e(ladder_add_short(fname))}</span> for a release that "
             f"matches your format {_e(fname)}" for fname, pts in ((v.get("add_badges") or {}).get(k) or [])[:2]
             if r["kind"] == "rank"]
    # 1.1.2 (R21-03): a staged group move shows on the rank that receives it
    said += [f"<span class='pill p-run'>+{_e(g)} (staged)</span>" for g in gin[:4]]
    said += [f"and {len(gin) - 4} more staged groups"] if len(gin) > 4 else []
    out.append(f"<div class=lcs><b class=lph>Score</b><p class=lsrc>{' · '.join(said)}</p>"
               + (f"<p class=mut>Format in {_e(arr_word(lib))}: “{_e(r['cf'])}”</p>" if r["kind"] != "none" else "")
               + (f"<details class=ladv{' open' if k in (v.get('own_scores') or ()) else ''}><summary>Advanced: a score of "
                  f"your own</summary>{form}<p class=mut>It takes the place off. Blank puts it back.</p></details>" if form else "")
               + _ladder_copy_words(r, v) + "</div>")
    out.append(_ladder_cross_html(r, v))
    return "".join(out)


def _ladder_unit_html(rs, v, place, tie, gmap):
    """one row of the ladder as it is drawn: its place, name, files and score, and the one fold that holds every
    control. Several ranks at one level are one row: its fold lists each with its own controls, and the link that
    ticks them all for one move"""
    r, lib = rs[0], v["library"]
    gs = {x.get("key"): (gmap.get(x.get("key")) or list(x.get("groups") or ()) if x["kind"] != "rank" else
                         gmap.get(x.get("key")) or []) for x in rs}
    many, lq = len(rs) > 1, r["kind"] == "lq"
    mine = r["kind"] in ("legacy", "large")
    touched = [x for x in rs if _ladder_touched(x, v)[0]]
    fid = (v.get("flash_row") or ("",))[0] or v.get("open_row")
    here = any(ladder_row_id(x.get("key") or x["cf"]) == fid for x in rs)
    if lq:
        # ranks-2 (1.1.2): the LQ rows only read; each says what it does
        name = " <span class=mut>and</span> ".join(
            f"<span{_ladder_row_hooks(x, v)}><b>{_e(x['name'])}</b><span class=sr> {_e(fmt_n(_ladder_score(x)))}</span></span>"
            for x in rs) + f" <span class=lgs>{_e(LADDER_LQ_WORDS.get(r.get('lq'), ''))}</span>"
    elif many:
        name = (f"<b>{_e(_ladder_level_words([x['name'] for x in rs]))}</b> <span class=lgs>{len(rs)} ranks, one level</span>")
    else:
        name = _ladder_name_html(r["name"], gs[r.get("key")])
    if mine:
        name += " <span class='pill p-mut lfo'>your files only</span>"
    if tie:
        name += " <span class='mut llvl' title='Neither replaces the other'>same score as above</span>"
    if touched:
        gin = _ladder_touched(r, v)[2] if not many else []
        name += " " + ladder_staged_pill("+" + gin[0] if len(gin) == 1 else f"+{len(gin)} groups" if gin else "")
    n = _ladder_files_sum(rs, v)
    fl = f"<td class='num lfl' role=cell>{n}<span class=lfw> {'file' if n == '1' else 'files'}</span></td>" if n else ""
    zone = _ladder_zone(r, (_ladder_main_line(v) or {}).get("at"), v.get("least"))
    cls = " ".join(["lrow", "z-" + zone] + ["lslim"] * (mine or lq or r["kind"] == "none") + ["lmine"] * mine + ["lstaged"] * bool(touched))
    if lq:
        hooks, fold = f" data-lq={len(rs)}", ""
    else:
        if many:
            label = _ladder_level_words([x["name"] for x in rs])
            ks = "&".join(f"k={urllib.parse.quote(str(x['key']), safe='')}" for x in rs)
            hooks = (f" data-level={len(rs)} data-score={_int(_ladder_score(r))} data-lvl='{_e(v['level_of'][r['key']])}' "
                     f"data-name='{_e(label)}'")
            body = (f"<p class=lvlp>{len(rs)} ranks share this level: they have one score, so none replaces another. <a class=nw "
                    f"href='{_e(page_url(LADDER_PATH, lib=lib) + '&' + ks)}#lgroup'>Move the whole level →</a></p>") + "".join(
                f"<div class=lrk{_ladder_row_hooks(x, v)}><p class=lrkn>{_ladder_name_html(x['name'], gs[x.get('key')])}"
                + (f" <span class=mut>· {_ladder_files_cell(x, v)} files</span>" if v.get("files") else "")
                + (" " + ladder_staged_pill() if x in touched else "")
                + (f" <span class=lnow>{_ladder_score_cell([x])}</span>" if x in touched and len({y['score'] for y in rs}) > 1 else "")
                + f"</p><div class=lpan>{_ladder_panel(x, v, gs[x.get('key')])}</div></div>" for x in rs)
        else:
            label, hooks = r["name"], _ladder_row_hooks(r, v)
            body = f"<div class=lpan>{_ladder_panel(r, v, gs[r.get('key')])}</div>"
        still = not many and r["kind"] == "rank" and not (v.get("rank_opts") or {}).get(r.get("key"))
        word = "Move" if r["kind"] in ("rank", "own") and not still or r["kind"] == "legacy" and not r.get("fixed") else "More"
        fold = (f"<td class=lact role=cell><details class=lfold{' open' if here else ''}><summary aria-label='{word}: {_e(label)}'>"
                f"<span class=lmv>{word}</span></summary>{body}</details></td>")
    return (f"<tr role=row class='{cls}'{hooks}><td class=lpos role=cell>{place or ''}</td><td class=lname role=cell>{name}</td>"
            f"{fl}<td class='num lsc' role=cell>{_ladder_score_cell(rs)}</td>{fold}</tr>")


def _ladder_least(v):
    """the minimum score of the library's own profiles (not a copy's), which the zones go by"""
    return next((p["min"] for p in v.get("profiles") or () if not p.get("copy") and isinstance(p.get("min"), int)), None)


def _ladder_table(v):
    """the ladder: one plain row a level, best first, in zones split by the line where upgrades stop"""
    cuts, main = _org_cut_lines(v.get("cutoffs") or []), _ladder_main_line(v)
    v = dict(v, least=_ladder_least(v))
    gmap = {t: gs for t, _, gs in ((v.get("move") or {}).get("groups") or ())}
    line, (sums, _) = (main or {}).get("at"), _ladder_zone_files(v)
    todo = list(LADDER_ZONES)
    out = [f"<div class=lscroll><table class='lgrid{' lcnt' if v.get('files') else ''}' data-oa=ladder role=table "
           f"aria-label='The ranks of {_e(v['library'])}, best first'><!--nofold--><tbody role=rowgroup>"
           "<tr role=row class=lhd><td role=columnheader></td><td role=columnheader>Rank</td>"
           + ("<td class=num role=columnheader title='Files in every profile, by the rank each matches'>Files</td>"
              if v.get("files") else "") + "<td class=num role=columnheader>Score</td></tr>"]
    zone, prev, place = None, None, 0

    def lines(sc):
        while cuts and (sc is None or isinstance(sc, int) and sc < cuts[0]["at"]):
            c = cuts.pop(0)
            out.append(_ladder_line_row(c, v, main=c == main))

    def heading(z):
        name, words = LADDER_ZONES[z]
        words = LADDER_KEPT_THEN if z == "keep" and _ladder_stop_moves(v) else words
        n = (sums or {}).get(z, 0)
        pct = f" · {round(100 * n / sum(sums.values()))}%" if n else ""
        out.append(f"<tr role=row class=lzone data-zone={z}{_ladder_hook(zone_files=n if sums is not None else None)}>"
                   f"<td role=cell><b>{_e(name)}</b> <span class=lzw>{_e(words.format(gap=fmt_n(v.get('gap'))))}</span>"
                   + (f"<span class=lzn title='{_e(LADDER_ZONE_COUNT_WORDS)}'>{_e(plural(n, 'file'))}{pct}</span>"
                      if sums is not None else "") + "</td></tr>")

    def headings(z):
        # 1.1.8: a zone with files but no row on this ladder (a copy's own line keeps them) has its heading too
        while todo:
            x = todo.pop(0)
            if x == z or (sums or {}).get(x):
                heading(x)
            if x == z:
                return
    for rs in _ladder_units(v):
        r, sc = rs[0], _ladder_score(rs[0])
        z = _ladder_zone(r, line, v["least"])
        if zone is None and z != "keep" and (sums or {}).get("keep"):
            heading(todo.pop(0))               # nothing on this ladder reaches the line: over it
        lines(sc)
        if z != zone:
            headings(z)
            zone = z
        num = ""
        if r["kind"] in ("rank", "x264", "own") and not r.get("gone"):
            place += 1
            num = place
        out.append(_ladder_unit_html(rs, v, num, isinstance(sc, int) and sc == prev and not r.get("gone") and r["kind"] != "lq",
                                     gmap))
        prev = prev if r.get("gone") else sc
    lines(None)
    headings(None)
    out.append(_ladder_other_row(v))
    out.append("</tbody></table></div>")
    return "".join(out)


def _ladder_other_row(v):
    """ranks-7 (1.1.2): the files no row counts (two ranks at once, or a rank with a LQ format), as a last row, so the
    Files column adds up to the total over the table"""
    fl = v.get("files")
    if not fl or not fl.get("total") or (fl.get("now_counting") and not fl.get("now_stale")):
        return ""
    shown = sum((fl.get("labels") or {}).get(r["cf"], 0) for r in v.get("rows") or () if not r.get("new"))
    n = int(fl["total"]) - shown
    if n <= 0:
        return ""
    return (f"<tr role=row class='lrow lother'{_ladder_hook(files_other=n)}><td class=lpos role=cell></td><td class=lname role=cell>"
            "<span class=mut>Other files: two ranks at once, or a rank and a LQ format</span></td>"
            f"<td class='num lfl' role=cell>{_e(fmt_n(n))}</td><td class='num lsc' role=cell></td></tr>")


def _ladder_adds_note(v):
    """ranks-8 (1.1.2): one line in Move line's fold when formats of the owner's add points to a release: how many, the
    most they add, and where they are listed"""
    pts = []
    for r in v.get("own_add") or ():
        if isinstance(r, dict):
            ps = [p[1] for p in r.get("profiles") or () if isinstance(p, (list, tuple)) and len(p) == 2
                  and isinstance(p[1], int) and p[1] > 0]
            if ps:
                pts.append(max(ps))
    if not pts:
        return ""
    return (f"<p class='mut laddn'>{_e(plural(len(pts), 'format'))} of yours add{'s' if len(pts) == 1 else ''} "
            f"points to a release that matches {'it' if len(pts) == 1 else 'them'} (up to {_e(signed_n(max(pts)))}), "
            "so such a release can land above a line where upgrades stop: "
            f"<a href='{_e(page_url(LADDER_PATH, lib=v.get('library'), tab='own'))}#ladd'>see Your formats →</a></p>")


def ladder_add_short(name):
    """a format's name short enough for a row's badge: the part after its last " - ", else its first 24 characters"""
    n = str(name or "")
    return (n.rsplit(" - ", 1)[-1] if " - " in n else n)[:24]


def ladder_add_badges(d, own_add):
    """ranks-8 (1.1.2): {x265 rank key: [(format name, points)]}: a format of the owner's that adds points and names
    one of the rank's groups as a word of its name ("x265 (MeGusta) - Shelf" on x265 MeGusta)"""
    out = {}
    for r in own_add or ():
        if not isinstance(r, dict) or not r.get("name"):
            continue
        ps = [p[1] for p in r.get("profiles") or () if isinstance(p, (list, tuple)) and len(p) == 2
              and isinstance(p[1], int) and p[1] > 0]
        if not ps:
            continue
        words = set(re.findall(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", str(r["name"]).lower()))
        for k, t in (d.get("x265_tiers") or {}).items():
            names = [str(g).lower() for g in (t or {}).get("names") or () if isinstance(g, str) and len(g) >= 3]
            if any(g in words for g in names):
                out.setdefault(k, []).append((str(r["name"]), max(ps)))
    return out


def _ladder_group_bar(v):
    """1.1.2 (the owner's decisions 2 and 12 of 2026-12-21): the group move, a fold under the table: the ranks ticked in
    their folds (form=lgroup), a place just above or just below a rank, and "In every Managed library". Preview is a GET (it
    stages nothing); the preview has the one button that stages"""
    lib, levels = v["library"], v.get("levels") or []
    if len(levels) < 2:
        return ""
    names = {r.get("key"): r["name"] for r in v.get("rows") or () if r.get("kind") == "rank"}
    pv = v.get("preview") or {}
    sel = pv.get("to") or ""

    def opt(tok, w):
        return f"<option value='{_e(tok)}'{' selected' if tok == sel else ''}>{_e(w)}</option>"
    o = "<option value='' disabled{}>pick a place…</option>".format("" if sel else " selected")
    for where, label in (("above", "Just above"), ("below", "Just below")):
        o += f"<optgroup label='{label}'>" + "".join(
            opt(f"{where}:{lv[0]}", (names.get(lv[0]) or tier_word(lv[0]))
                + (f" (and {plural(len(lv) - 1, 'more rank')})" if len(lv) > 1 else ""))
            for lv in levels) + "</optgroup>"
    every = (f"<label class=nw><input type=checkbox name=every value=1{' checked' if pv.get('every') else ''}> In every "
             "Managed library</label>" if len(v.get("libraries") or ()) > 1 else "")
    on = [names.get(k) or tier_word(k) for k in v.get("ticked") or ()]
    return (f"<details class='hfold lgroupf'{' open' if on or pv else ''}><summary>Move several ranks together</summary>"
            f"<p class=lticked{_ladder_hook(ticked=len(on))}>"
            + (f"Ticked: <b>{_e(', '.join(on))}</b>." if on else "Tick each rank in its fold in the table first.")
            + f"</p><form id=lgroup class='lgroup' method=get action='{LADDER_PATH}'><input type=hidden name=lib "
            f"value='{_e(lib)}'><b>Move the ticked ranks</b> <select name=to required aria-label='Where the ticked ranks "
            f"go'>{o}</select> {every} <button class=small>Preview the move</button> <span class=mut>The preview shows the "
            "new order. Nothing is staged until you press Stage there.</span></form></details>")


def _ladder_preview_html(v):
    """the preview of a group move (or one rank's move in every Managed library): the new order of this library's
    x265 ranks, the libraries it stages in and the ones it skips, and the one button that stages it
    (RANK_ORDER_POST). Nothing is staged by showing it"""
    pv = v.get("preview")
    if not pv:
        return ""
    lib = v["library"]
    back = f"<a class=small href='{_e(page_url(LADDER_PATH, lib=lib))}'>Cancel</a>"
    if pv.get("error") and not pv.get("order"):
        return ("<section id=lprev class='lprev warn' aria-label='Move preview'>"
                + "".join(f"<p>{_e(x)}</p>" for x in re.split(r"(?<=\.) (?=[A-Z])", str(pv["error"])))
                + f"<p>{back}</p></section>")
    lis = []
    for k, name, now, after, moved in pv.get("order") or ():
        ch = isinstance(now, int) and isinstance(after, int) and now != after
        lis.append(f"<li{' class=lpmv' if moved else ''}"
                   + _ladder_hook(key=k, score=after, now=now if ch else None, moved=bool(moved))
                   + f">{'<b>' if moved else ''}{_e(name)}{'</b>' if moved else ''} "
                   f"<span class=mut>{_e(fmt_n(after))}"
                   + (f" (now {_e(fmt_n(now))})" if ch else "") + "</span></li>")
    libs = pv.get("libs") or []
    go = [(n, c) for n, c, _ in libs if c]
    skip = [(n, w) for n, c, w in libs if not c and w]
    line = ("<p>It stages in:</p><ul class=help>" + "".join(
        f"<li{_ladder_hook(lib=n, ranks=c)}>{_e(n)}: {_e(plural(c, 'rank'))} take a new place</li>"
        for n, c in go) + "</ul>"
            if go else "<p>It stages in no library.</p>")
    sk = ("<p class=mut>Skipped:</p><ul class=help>" + "".join(
        f"<li{_ladder_hook(lib=n, skip=True)}>{_e(n)}: {_e(w.replace('skipped: ', ''))}</li>"
        for n, w in skip) + "</ul>" if skip else "")
    fields = {"instance": lib, "keys": ",".join(pv["keys"]), "to": pv["to"], "from": LADDER_BACK}
    if pv.get("every"):
        fields["every"] = "1"
    stage = (post_form(RANK_ORDER_POST, fields, "Stage this move", "pri",
                     aria="Stage this move: it joins the Staged list") if go else "")
    drops = pv.get("drops") or []
    return (f"<section id=lprev class=lprev aria-label='Move preview'><h2>Preview: {_e(lib)} after this move</h2>"
            f"<ol class=lplist>{''.join(lis)}</ol>{line}"
            + sk + "".join(_ladder_drop_html(dict(x, tie=None), v, move=True) for x in drops[:6])
            + (f"<p class=mut>And {_e(plural(len(drops) - 6, 'more rank'))} the same way.</p>" if len(drops) > 6 else "")
            + _ladder_preview_rest(pv, v)
            + f"<div class=btnrow>{stage} {back}</div><p class=mut>Staging only: nothing reaches "
              f"{_e(arr_word(lib))} until you plan and Apply on Changes.</p></section>")


def _ladder_preset(v):
    """the "Prefer legacy files over low ranks" preset for this library (LEGACY_POST preset=low, back=ladder)"""
    pre = (v.get("preset") or {})
    rows, at = pre.get("rows") or [], pre.get("at")
    if not at:
        return ""
    lib = v["library"]
    if not rows:
        return ("<section class=lpreset id='lpreset'><h2>Prefer legacy files over low ranks</h2><p class=mut>Nothing to "
                f"stage: LEGACY264, LEGACY264HQ and LEGACY265 already rank above {_e(at)} here.</p></section>")
    # 1.1.3 (CHG-10): with every file counted and none on these labels, staging would do nothing: said, not offered
    fl, cfs = v.get("files") or {}, pre.get("cfs") or {}
    counted = fl.get("total") and not (fl.get("now_counting") or fl.get("now_stale") or fl.get("count_error"))
    if counted and all(cfs.get(k) and not (fl.get("labels") or {}).get(cfs[k]) for _, k, _a, _b in rows):
        return ("<section class=lpreset id='lpreset'><h2>Prefer legacy files over low ranks</h2><p class=mut>No legacy "
                "files here, so there is nothing to stage.</p></section>")
    lines = "".join(f"<li>{_e(score_key_word(k))} {_e(fmt_n(a))} → {_e(fmt_n(b))}</li>" for _, k, a, b in rows)
    return (f"<section class=lpreset id='lpreset'><h2>Prefer legacy files over low ranks</h2><p class=mut>Keeps "
            f"LEGACY264, LEGACY264HQ and LEGACY265 files against {_e(at)} and every lower rank: each label that scores "
            "less is staged just above that rank, and only a release ranked higher replaces the file.</p><p class=mut>Low-bitrate files "
            f"(LEGACY264LO) are still replaced as today. It would stage:</p><ul>{lines}</ul>"
            + post_form(LEGACY_POST, {"preset": "low", "instance": lib, "back": LADDER_BACK}, f"Stage for {lib}",
                        "small", aria=f"Stage the preset for {lib}") + "</section>")


LADDER_ADD_FROM = {"config": "Made in your config.", "kept": "Kept scoring.", "later": "Not decided yet."}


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
        by = collections.OrderedDict()               # PIC-8: equal points once, each name in quotes
        for p in ps:
            by.setdefault(p[1], []).append(str(p[0]))
        pts = ", ".join(f"{signed_n(n)} in {quoted_names(ns)}" for n, ns in by.items())
        btn = ""
        if r.get("from") in ("kept", "later"):
            f = {"instance": lib, "name": r["name"], "back": LADDER_BACK}
            if r.get("from") == "later":
                btn += post_form(FMTKEEP_POST, dict(f, choice="keep"), "Keep scoring", "small",
                                 aria=f"Keep scoring {r['name']} in {lib}")
            btn += post_form(FMTKEEP_POST, dict(f, choice="zero"), "Stop scoring", "small",
                             aria=f"Stop scoring {r['name']} in {lib}")
        lis.append(f"<li><b>{_e(r['name'])}</b> <span class=mut>{_e(pts).replace(' · ', '&nbsp;·&nbsp;')}. "
                   f"{LADDER_ADD_FROM.get(r.get('from'), '')}</span> {btn}</li>")
    # round 2 (S10-03): Organize's heading (one constant), and LQ spelled out once
    lq = any("LQ" in str(r.get("name")) for r in rows)
    return (f"<section class=ladds id=ladd><h2>{OWN_ADD_HEADING}</h2>"
            "<p class=mut>A release that matches one scores its rank plus or minus these points"
            + (" (LQ = low quality)" if lq else "") + f".</p><ul class=ladd>{''.join(lis)}</ul></section>")


def _ladder_drop_html(x, v, move=False):
    """1.1.3 (RANKS-1): one rank a staged change takes under the line where upgrades stop; its files counted only for
    the ladder shown, once they are. 1.1.8: only those in the profiles it names, by their whole score. move: not staged
    yet (the preview), so each file's score is still the one before it"""
    n = of = None
    beside, stay = False, 0
    if x["lib"] == v.get("library") and not (v.get("files") or {}).get("now_counting"):
        if move:
            by = {x["cf"]: x["now"] - x["was"]}
            got = _ladder_turn(v, by, names=x["profiles"])
            n = None if got is None else sum(k for (cf, _, row), k in got.items() if cf == x["cf"] and row == "start")
            of = _ladder_rank_files(v, x["cf"])
            beside = any(cf == x["cf"] and row == "start" for cf, _, row in _ladder_turn(v, by) or ())
        else:
            got = _ladder_effect(v)
            n = None if got is None else sum(k for (l0, _, prof, row), k in got.items() if row == "start" and _ladder_by_drop(
                v, x, l0, prof))
            stay = sum(k for (l0, _, prof, row), k in (got or {}).items() if row == "stay" and _ladder_by_drop(v, x, l0, prof))
            of = None if got is None else sum(k for (l0, _, _, _, _), k in v["files"]["change"].items() if l0 == x["cf"])
            beside = any(l0 == x["cf"] and row == "start" for l0, _, _, row in got or ())
    return (f"<p class='warn ldrop'{_ladder_hook(starts=n)}><b>Careful:</b> "
            f"{_e(ladder_drop_words(x, n, of, _ladder_least_words(v) != '', beside, stay))}</p>")


def _ladder_cut_said(v):
    """"the first 50,000 of 103,011 files" when the counts here stopped there (LADDER_FILES_MAX), else "" """
    fl = v.get("files") or {}
    n, of = _int(fl.get("total")), _int(fl.get("of"))
    return arrtool.ladder_counted_words(n, of) if of > n else ""


def _ladder_least_words(v):
    """"at least " before a number that such a cut count gives, else "" """
    return "at least " if _ladder_cut_said(v) else ""


def _ladder_preview_rest(pv, v):
    """1.1.9: the files of the shown library a previewed move takes under their line by their whole score, on ranks that
    don't cross it themselves (the warnings above name those that do); "" for none"""
    cfs = {r["key"]: r["cf"] for r in v.get("rows") or () if r["kind"] == "rank"}
    drops = [x for x in pv.get("drops") or () if x["lib"] == v.get("library")]
    got = None if (v.get("files") or {}).get("now_counting") else _ladder_turn(v, {
        cfs[k]: b - a for k, _, a, b, _ in pv.get("order") or () if k in cfs and isinstance(a, int) and isinstance(b, int)})
    n = sum(k for (cf, prof, row), k in (got or {}).items() if row == "start" and not any(
        _ladder_by_drop(v, x, cf, prof) for x in drops))
    return (f"<p class='warn ldrop'{_ladder_hook(starts=n)}><b>Careful:</b> {_ladder_least_words(v)}{_e(plural(n, ('more ' if drops else '') + 'file'))} "
            f"{'falls' if n == 1 else 'fall'} under the line where upgrades stop by {'its' if n == 1 else 'their'} whole score, "
            f"though {'its' if n == 1 else 'their'} rank doesn't cross it. After Apply {'it' if n == 1 else 'they'} can be "
            "searched for and downloaded again.</p>") if n else ""


def _ladder_by_drop(v, x, label, prof):
    """does warning x (a ladder_drops row) speak for a file on rank `label` in this profile?"""
    return label == x["cf"] and _ladder_in(v, prof, x["profiles"])


def _ladder_shares(v, got):
    """1.1.9: which warning counts each file that falls, one warning a file: a rank's own first, then the group move that
    leads to the same rank, then a group move to no rank, else the rest. got: _ladder_effect's answer -> ([{"starts",
    "stays", "moved"}] for each row of group_drops, {(rank now, rank after): files that no other warning counts})"""
    drops, ways = [x for x in v.get("drops") or () if x["lib"] == v.get("library")], v.get("group_drops") or ()
    order = sorted((i for i, x in enumerate(ways) if x.get("lib") == v.get("library")), key=lambda i: not ways[i]["to"])
    shares, rest = [{"starts": 0, "stays": 0, "moved": 0} for _ in ways], collections.Counter()
    for (l0, l1, prof, row), k in got.items():
        if any(_ladder_by_drop(v, x, l0, prof) for x in drops):
            continue
        i = next((i for i in order if l0 == ways[i]["cf"] and (l1 == ways[i]["to"] if ways[i]["to"] else l1 != l0)
                  and _ladder_in(v, prof, ways[i]["profiles"])), None)
        if i is not None:
            shares[i]["moved"] += k
            shares[i]["starts"] += k * (row == "start")
            shares[i]["stays"] += k * (row == "stay")
        elif row == "start":
            rest[l0, l1] += k
    return shares, rest


def _ladder_group_drop_html(x, v, share=None, more=False):
    """1.1.9 (P3-5): one ladder_group_drops row: a group that a staged move takes under the line where upgrades stop.
    share: its part of _ladder_shares, None while it isn't counted (or in another library); more: other files fall too"""
    n, of = (share["starts"], share["moved"]) if share else (None, None)
    stay = (share or {}).get("stays", 0)
    short = (lambda w: re.sub(PAREN_END, "", w) or w)
    one, least = len(x["groups"]) == 1, _ladder_least_words(v)
    said = (f"{names_words(x['groups'][:5])}{' and ' + str(len(x['groups']) - 5) + ' more' if len(x['groups']) > 5 else ''} "
            f"{'moves' if one else 'move'} from {short(x['name'])} ({fmt_n(x['was'])}) to {short(x['to_name'])} "
            f"({fmt_n(x['now'])}) in {names_words(x['libs'])}, under the line where upgrades stop ({fmt_n(x['until'])} in "
            f"{quoted_names(x['profiles'], 3)}).")
    what = (f"After Apply {'its' if one else 'their'} files there are upgrade targets: they can be searched for and "
            "downloaded again." if n is None else
            sentence(ladder_stay_words(stay, least)) if not n and stay else
            "The files that fall under the line are counted in another Careful line here." if not n and more else
            "No counted file falls under it now, but not every file is counted." if not n and least else
            "No file on disk falls under it now, but one that comes later is an upgrade target." if not n else
            f"After Apply {least}{plural(n, 'file')}{f' of the {fmt_n(of)} that move' if of > n and not least else ''} "
            f"{'becomes an upgrade target: it' if n == 1 else 'become upgrade targets: they'} can be searched for and "
            "downloaded again." + (" Other files that fall are counted in another Careful line here." if more else ""))
    what += " " + sentence(ladder_stay_words(stay, least)) if n and stay else ""
    return f"<p class='warn ldrop'{_ladder_hook(starts=n)}><b>Careful:</b> {_e(said)} {_e(what)}</p>"


def _ladder_rest_html(v):
    """1.1.9: the files the staged changes take under their line that no other warning here counts (a format of the
    owner's, a place that is no rank's, a score just over the line): never left unsaid. "" for none, or not counted"""
    got = None if (v.get("files") or {}).get("now_counting") else _ladder_effect(v)
    if got is None:
        return ""
    _, rest = _ladder_shares(v, got)
    n = sum(rest.values())
    if not n:
        return ""
    short = (lambda w: re.sub(PAREN_END, "", w) or w)
    said = ", ".join((f"{fmt_n(k)} on {short(a)}" if a == b else f"{fmt_n(k)} from {short(a)} to {short(b)}")
                     for (a, b), k in rest.most_common(4)) + (f" and {len(rest) - 4} more ways" if len(rest) > 4 else "")
    more = "more " if n < sum(k for (_, _, _, row), k in got.items() if row == "start") else ""
    return (f"<p class='warn ldrop'{_ladder_hook(starts=n)}><b>Careful:</b> the staged changes take {_ladder_least_words(v)}{_e(plural(n, more + 'file'))} "
            f"in {_e(v['library'])} under the line where their profile's upgrades stop, by their whole score: {_e(said)}. After "
            f"Apply {'it is an upgrade target: it' if n == 1 else 'they are upgrade targets: they'} can be searched for and "
            "downloaded again.</p>")


def order_note_id(lib, note):
    """what "This is on purpose" is kept under: the note's own words, so another release or score is a new note"""
    return f"{ORDER_NOTE_ID}{lib}:{hashlib.sha256(note.encode()).hexdigest()[:16]}"


def _ladder_order_notes(v, flash=""):
    """1.3.0 (S14-7): Config check's notes about the order of this library's ranks, folded, no badge: they never fail
    anything. Each has This is on purpose (kept with To fix's hidden rows, state only); those are listed below the rest"""
    lib, notes = v["library"], v.get("order_notes")
    if notes is None:
        return "<p class='mut lnote' id=lorder>The order of the ranks could not be looked at.</p>"
    if not notes:
        return f"<div id=lorder>{flash}</div>" if flash else ""
    noted = [n for n in notes if order_note_id(lib, n) in (v.get("noted") or ())]
    new = [n for n in notes if n not in noted]

    def row(n, days, label):
        act = "" if v.get("viewer") else "<div class=pline>" + post_form(
            "/fix/ignore", {"id": order_note_id(lib, n), "days": days, "back": f"/ladder?lib={lib}&at=order#lorder"}, label,
            "small", aria=f"{label}: {n[:120]}") + "</div>"
        return f"<li>{_e(sentence(n))}.{act}</li>"
    out = "<ul>" + "".join(row(n, "forever", "This is on purpose") for n in new) + "</ul>" if new else ""
    if noted:
        out += "<p><b>You said these are on purpose:</b></p><ul>" + "".join(row(n, "0", "Show it as a note again") for n in noted) + "</ul>"
    title = plural(len(new), "note") + " about the order of these ranks" if new else \
        f"The order of these ranks: {plural(len(noted), 'note')}, all on purpose"
    return (f"<details id=lorder class=lband{' open' if flash else ''}><summary>{title}</summary>{flash}<p class=mut>Measured on "
            "made-up releases, with your staged changes in it. A note stops nothing and sends no alert.</p>" + out + "</details>")


def _ladder_careful(v):
    """1.1.3 (RANKS-1): the ranks a staged change takes under a line where upgrades stop, over the ladder and never
    folded away. 1.1.8: and the ties the staged changes make"""
    got = None if (v.get("files") or {}).get("now_counting") else _ladder_effect(v)
    ways = v.get("group_drops") or ()
    shares = _ladder_shares(v, got)[0] if got is not None else [None] * len(ways)
    # the files of each group row's own rank and profiles that fall: more than its share are in another line
    fall = [sum(k for (l0, _, prof, row), k in (got or {}).items()
                if row == "start" and l0 == x["cf"] and _ladder_in(v, prof, x["profiles"])) for x in ways]
    notes = []
    if got is not None and _ladder_cut_said(v):
        notes.append(f"Only {_ladder_cut_said(v)} are counted here: more can fall under a line. Run plan counts every file.")
    if v.get("retitled"):
        notes.append("Titles staged for another copy are not in these counts: Changes counts their files after Run plan.")
    return "".join(_ladder_drop_html(x, v) for x in v.get("drops") or ()) + "".join(
        _ladder_group_drop_html(x, v, s if x["lib"] == v.get("library") else None, bool(s) and n > s["starts"])
        for x, s, n in zip(ways, shares, fall)) + _ladder_rest_html(v) + "".join(
        f"<p class='mut lnote'>{_e(w)}</p>" for w in notes) + "".join(
        f"<p class='warn ldrop'><b>Careful:</b> {_e(ladder_tie_words(t))}</p>" for t in v.get("ties") or ())


def ladder_staged_short(w):
    """a staged change in the bar's one line, which may be cut at its end: the score first ("sonarr: 800 for x265 Tier 8
    compact"), so a cut never makes another number of it. The whole words are in the list"""
    m = re.match(r"((?:[^:]{1,60}: )?)set (.+?)(?: \([^()]*\))? to (-?[0-9][0-9,]*)\Z", w)
    return f"{m.group(1)}{m.group(3)} for {m.group(2)}" if m else w


def _ladder_staged(v):
    """the staged changes, every library, this one first: one bar at the bottom of the window (1.1.5) that says how many
    and what the first is, its list a fold with an Unstage for each (/changes/remove, back here), and the next step
    beside it. One line at the end of the page while nothing is staged"""
    lib = v.get("library")
    edits = v.get("edits") or []
    if not edits:
        # recheck (ranks-13): nothing staged, but Changes still has a step (the plan out of date, a plan not applied,
        # an update's Apply): the sidebar's badge words, so the "!" there is explained here
        step = v.get("pending_step")
        more = (f"<p class=lspend><a href='/changes'>Changes to apply</a>: {_e(str(step).rstrip('.'))}.</p>"
                if step else "")
        return ("<aside class='lstagedp lsempty' aria-label='Staged changes' data-ladder=staged>"
                "<h2>Staged</h2><p class=mut>Nothing staged yet. Each move or score you set here waits in a list until you plan and "
                f"Apply it on Changes.</p>{more}</aside>")
    groups, said = collections.OrderedDict(), []
    for x in sorted(edits, key=lambda x: (x[1] != lib, x[1] or "~", x[0])):
        # (index, library, words[, digest]): an older view without the digest still unstages by index
        w = re.sub(r" \((?:[a-z_, ]*)?(?:instances|overlay|rank-moves)\.json\)\s*\Z", "", str(x[2]))
        said.append(w)
        groups.setdefault(x[1] or "", []).append((x[0], w, x[3] if len(x) > 3 else ""))
    # data-count-staged: the count tools/numbers_table.py compares with Changes and the side menu (Organize's note did)
    out = [f"<aside class=lstagedp aria-label='Staged changes'{data_counts(staged=len(edits))} data-ladder=staged>"
           f"<details class=lsd><summary><h2>Staged <span class=lbadge>{len(edits)}</span></h2> <span class='mut lsw'>"
           f"{_e(ladder_staged_short(said[0]))}</span>"
           + (f" <span class='mut lsm'>and {len(said) - 1} more</span>" if len(said) > 1 else "") + "</summary><div class=lsl>"]
    for inst, items in groups.items():
        out.append(f"<h3>{_e(inst or ('several libraries' if len(v.get('libraries') or ()) > 1 else 'every library'))}</h3><ul>")
        for i, w, dg in items:
            if inst and w.startswith(inst + ": "):
                w = w[len(inst) + 2:]
            out.append(f"<li{_ladder_hook(change=inst)}><span>{_e(w)}</span>"
                       + post_form("/changes/remove", dict({"index": i, "back": LADDER_BACK, "lib": lib or ""},
                                                           **({"digest": dg} if dg else {})), "Unstage",
                                   "small", aria=f"Unstage: {w[:80]}") + "</li>")
        out.append("</ul>")
    out.append("<p class=mut>Nothing reaches Radarr or Sonarr until you plan and Apply on Changes.</p></div></details>"
               f"<div class=lrun>{staged_run_plan_html(state=v.get('plan_state'))}</div></aside>")
    return "".join(out)


# 1.1.5: the page's own tabs (tab=): the ladder, and the tools that were under its table. One more is one more line here, its
# sections in _ladder_tab_html and its line in HUB_TABS (05_nav_style_script.py), which holds the whole row of tabs
LADDER_TABS = (("ladder", "Ladder"), ("groups", "Groups"), ("own", "Your ranks and formats"))
# the ids old links go to (/ladder?lib=...#own) and the tab each is on now
LADDER_TAB_OF = {"lmove": "groups", "suggested-ranks": "groups", "ranks-in-use": "groups", "own": "own", "ladd": "own",
                 "lpreset": "own", "legacy": "own"}


def ladder_tab(q):
    """the tab an address opens: tab=, else the one that holds what an older link asks for (Ranks' own too, /tiers: q,
    its search, and at=legacy)"""
    if q.get("tab") in dict(LADDER_TABS):
        return q["tab"]
    if q.get("at") == "move" or q.get("groups") == "1" or q.get("sug") or q.get("group") or q.get("tier") or q.get("q"):
        return "groups"
    return "own" if q.get("open") or q.get("at") == "legacy" else LADDER_TABS[0][0]


def ladder_tab_path(tab):
    """a tab's address with no library, as HUB_TABS holds it"""
    return LADDER_PATH + (f"?tab={tab}" if tab in dict(LADDER_TABS) and tab != LADDER_TABS[0][0] else "")


def _ladder_old_anchors(v):
    """an old link's place (#suggested-ranks, with no tab in the address) is on another tab now: a line that shows only
    when the address names it, with the way there (the page script goes on by itself)"""
    return "".join(f"<p class=lgo id={i}><a href='{_e(page_url(LADDER_PATH, lib=v['library'], tab=t))}#{i}'>This is under "
                   f"{_e(dict(LADDER_TABS)[t])} now →</a></p>" for i, t in LADDER_TAB_OF.items())


def _ladder_stop_rank(v, line, now=False):
    """the lowest rank a file of which is kept, in words, at the line where upgrades stop: with the staged changes and the
    next Apply (now=False), or with the scores and the line the app has today; "" when no rank reaches it"""
    at = line["arr"] if now and isinstance(line.get("arr"), int) else line["at"]
    kept = [(r["score"] if now else _ladder_score(r), r["name"]) for r in v.get("rows") or ()
            if r["kind"] in ("rank", "x264", "own") and not r.get("new" if now else "gone")]
    kept = [x for x in kept if isinstance(x[0], int) and x[0] >= at]
    low = min((sc for sc, _ in kept), default=None)
    return _ladder_level_words([n for sc, n in kept if sc == low]) if kept else ""


def _ladder_stop_moves(v):
    """1.1.5 (PIC-1): what the app still goes by today, in words, when the next Apply changes which files are kept
    ("x265 Prof or better", "5,600 points"); "" when today's rule and the next Apply's are one"""
    line = _ladder_main_line(v)
    if not line:
        return ""
    today, then = _ladder_stop_rank(v, line, now=True), _ladder_stop_rank(v, line)
    if today == then and (today or line.get("arr") == line["at"]):
        return ""
    return f"{today} or better" if today else f"{fmt_n(line['arr'])} points"


def _ladder_sentence(v):
    """what this library does, in two or three sentences, from its ladder with the staged changes; when the next Apply
    changes where upgrades stop, it says so and what holds today"""
    lib, line, rows = v["library"], _ladder_main_line(v), v.get("rows") or ()
    ranks = [r for r in rows if r["kind"] in ("rank", "x264", "own") and not r.get("gone")]
    first = f", {ranks[0]['name'].split(' ')[0]} first" if ranks and re.match(r"x26[45] ", ranks[0]["name"]) else ""
    out = [f"<b>{_e(lib)}</b> grabs the best quality on offer, then the highest rank{_e(first)}."]
    today = _ladder_stop_moves(v)
    if line:
        low = _ladder_stop_rank(v, line)
        then, was = ("After the next Apply it", f" (today: {_e(today)})") if today else ("It", "")
        if low:
            out.append(f"{then} stops replacing a file once it is <b>{_e(low)}</b> or better{was} and has the "
                       "quality its profile asks for.")
        else:
            out.append(("After the next Apply no" if today else "No") + " rank reaches the line where upgrades stop "
                       f"({_e(fmt_n(line['at']))}), so any file can be replaced{was}.")
    else:
        out.append("It never replaces a file it has: no profile here upgrades.")
    return " ".join(out) + (" <span class=mut>With the staged changes.</span>" if not today and v.get("edits") and any(
        r.get("after") is not None and r["after"] != r["score"] or r.get("new") or r.get("gone") for r in rows)
        or line and line.get("staged") else "")


def _ladder_files_line(v):
    """what the Files column counts, or the way to count it"""
    fl, lib = v.get("files"), v["library"]
    if fl is None:
        return (f"<p class='mut lfiles' data-ladder=files><a href='{_e(page_url(LADDER_PATH, lib=lib, files=1))}'>"
                "Count files</a> on each rank: it reads the last library audit once, in the background.</p>")
    if fl.get("count_error"):
        return (f"<p class='warn lfiles' data-ladder=files>File counts failed: {_e(fl['count_error'])}. They are "
                "tried again on a later visit.</p>")
    if fl.get("now_counting"):
        return f"<p class='mut lfiles' data-ladder=files>{_e(organize_now_counting_words(fl.get('now_stale')))}</p>"
    if fl.get("counting"):
        return f"<p class='mut lfiles' data-ladder=files>{_e(ORGANIZE_COUNTING_WORDS)}</p>"
    if not fl.get("total"):
        return ("<p class='mut lfiles' data-ladder=files>No file counts: the last library audit has no files "
                "for this library.</p>")
    # ranks-18, mobile-18 (1.1.2): the audit's time as the other pages say it ("11 h ago", the exact time on hover)
    n, of = fl["total"], _int(fl.get("of"))
    # 1.1.8: a count that was cut says so; and why a zone's total isn't its rows added up, only where it isn't
    sums, other = _ladder_zone_files(v)
    line, least = (_ladder_main_line(v) or {}).get("at"), _ladder_least(v)
    rows = collections.Counter()
    for r in v.get("rows") or ():
        rows[_ladder_zone(r, line, least)] += (fl.get("labels") or {}).get(r["cf"], 0)
    more = ""
    if sums is not None and any(sums[z] != rows[z] for z in LADDER_ZONES):
        more = (" A part's total goes by each file's own profile and whole score, so its rows can add up to another "
                "number.")
    if other:
        more += (f" {plural(other, 'file')} {'is' if other == 1 else 'are'} in profiles this library doesn't score: "
                 "in no part.")
    return ("<p class='mut lfiles' data-ladder=files>"
            + _e(arrtool.ladder_counted_words(n, of)[0].upper() + arrtool.ladder_counted_words(n, of)[1:]) +
            " counted from the last library audit"
            + (f" ({when_text(fl['at'])})" if fl.get("at") else "") + ", scored as today." + _e(more)
            + (f" The counts at the lines leave out {_e(own_missing_words(fl['own_missing']))}." if fl.get("own_missing")
               else "") + "</p>")


LADDER_SCORES_ID = "lscores"


def _ladder_scores(v):
    """scores=1 (1.1.5, from Ranks): each rank's score in the library's own profiles and in each per-title copy, side by
    side, with what each copy changes. It only reads; the link is in the When upgrades stop card, and nothing of it is on the
    page without scores=1"""
    d = v.get("scores")
    if not d or not d.get("rows"):
        return ""
    lib, profs = v["library"], [p for p in d.get("profiles") or [] if isinstance(p, str)]
    vs = [x for x in d.get("variants") or [] if x in (d.get("own") or ())]
    notes = d.get("notes") or {}
    names = {x: ladder_variant_names(x, profs) for x in vs}

    def head(x, ns):
        return "<th class=num" + (f" title='{_e(', '.join(ns))}'" if ns else "") + f">{_e(x)}</th>"
    trs = []
    for r in d["rows"]:
        sc = r.get("scores") or {}
        std = sc.get("Standard")
        trs.append(f"<tr><td>{_e(LQ_ROW_WORDS.get(r.get('tier')) or r.get('cf'))}</td><td class=num>{_e(fmt_n(std))}</td>"
                   + "".join(f"<td class=num>{f'<b>{_e(fmt_n(sc.get(x)))}</b>' if sc.get(x) != std else _e(fmt_n(sc.get(x)))}"
                             "</td>" for x in vs) + "</tr>")
    says = [f"{x} is for titles on {', '.join(names[x][:2]) or 'its ' + x + ' copy'}"
            + (f": {str(notes[x]).rstrip('.')}." if notes.get(x) else ".") for x in vs]
    return (f"<section id={LADDER_SCORES_ID} class=lscores><h2>Each rank's score per profile</h2>{tiers_lead(d, lib, vs)}"
            f"<table><thead><tr><th>rank</th>{head('Standard', profs)}{''.join(head(x, names[x]) for x in vs)}</tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table>"
            + help_list(says + (["A bold score differs from Standard's. A bold 0 gives no points for that rank."] if vs else [])
                        + ["As your config is now: staged changes aren't in it."])
            + f"<p><a href='{_e(page_url(LADDER_PATH, lib=lib))}'>Hide this table</a></p></section>")


def _ladder_tab_html(v, flash_move="", flash_legacy=None, flash_order=""):
    """the shown tab's sections"""
    tab = v.get("tab") or LADDER_TABS[0][0]
    if tab == "groups":
        move, by_rank = _ladder_move(v, flash_move), _ladder_by_rank(v)
        # a search's answer comes first
        return (by_rank + move if (v.get("move") or {}).get("q") else move + by_rank) + _ladder_suggest_and_moves(v)
    if tab == "own":
        # Organize's "Your own ranks" (add, change, remove: each through its confirm page), here since 1.1.2, and Ranks'
        # Legacy labels (1.1.5)
        return (organizer_own_html(v) + _ladder_adds(v) + legacy_labels_html(v.get("legacy"), flash_legacy)
                + _ladder_preset(v))
    lib = v["library"]
    return "".join([
        _ladder_preview_html(v), f"<div class=lcard><p class=llead>{_ladder_sentence(v)}</p>{_ladder_files_line(v)}</div>",
        _ladder_band(v), _ladder_careful(v), _ladder_table(v), _ladder_scores(v), _ladder_order_notes(v, flash_order),
        _ladder_old_anchors(v),
        "<div class=ltools>", _ladder_group_bar(v), help_list([], more=[
            f"A release of the same quality replaces a file only when it scores at least {fmt_n(v.get('gap'))} more, and "
            "only below the line where upgrades stop.",
            "Quality comes before score: a better quality (1080p over 720p) replaces a file under the quality its profile "
            "asks for, whatever the two score.",
            "Up one and Down one pass the next row of the ladder. Move to… puts a rank just above or just below any "
            "rank (the ranks between move one place), or on the same level as one (a tie) when you pick that. With page "
            "script on, drag the grip (⠿) in a row's fold, or focus it and use Space and the arrow keys. Alt and an "
            "arrow key move the row the focus is in.",
            "Several ranks: tick each in its fold, then Move several ranks together shows the new order first. Stage there "
            "stages it as one change. Every library… stages the same place in each library that has the rank (Read only "
            "and rename-only libraries are skipped).",
            "A score of your own takes a rank's place off. Leave it blank to put the rank back in its place.",
            "“Your files only” marks a label for files you already have: no release on offer gets it.",
            "Move line sets the until score at a rank. Any number, the minimum and the step are in " + LADDER_STOP_WORDS + ", over the ladder.",
            f"Each press waits in the Staged list. Nothing reaches {arr_word(lib)} until you plan and Apply on Changes."]), "</div>"])


LADDER_CONVERT_ID = "convert"


def _ladder_conversion(v, flash=""):
    """1.1.2 (the owner's decision of 2026-12-21): the old full copy's conversion, moved here from Changes, shown only
    while an old /config/tiers.json is in use. Not staged: what it does, the differences no single move makes, and
    Stage the conversion (the same CONVERT_POST, back=ladder and lib only say where the press lands). Staged: the
    Staged badge until Apply, with its own Unstage (/changes/remove, the digest of the change shown)"""
    cv = v.get("conversion")
    if not cv:
        return ""
    lib = v.get("library") or ""
    if cv.get("staged"):
        ce = v.get("conversion_edit")
        un = post_form("/changes/remove", {"index": ce[0], "digest": ce[1], "back": LADDER_BACK, "lib": lib},
                       "Unstage", "small", aria="Unstage the conversion of your old tiers copy") if ce else ""
        return (f"<section id={LADDER_CONVERT_ID} class=lconv aria-label='Converting your old tiers copy'><h2>"
                f"Converting your old tiers copy {ladder_staged_pill()}</h2>{flash}<p>The conversion is staged: "
                f"{plural(cv.get('from_copy') or 0, 'rank move')} from <code>/config/tiers.json</code> are in the "
                "Staged list, each marked <i>from your old tiers copy</i>, and each rank they change shows "
                "<b>Staged</b> below. It waits for plan and Apply on <a href='/changes'>Changes</a>. Unstage a line "
                "to give that group this version's rank. On Apply only your moves are saved, in "
                "<code>/config/rank-moves.json</code>, and the old copy is kept in state/config-backups and no longer "
                "read. Until then it is still the rank data in use.</p>" + conversion_note_html(cv)
                + (f"<div class=pline>{un}</div>" if un else "") + "</section>")
    return (f"<section id={LADDER_CONVERT_ID} class='lconv warn'><h2>Your rank moves are in an old full copy</h2>{flash}"
            "<p><code>/config/tiers.json</code> replaces this version's rank data whole, so tier, regex and score "
            "fixes in newer versions don't reach you. Converting keeps only your moves "
            f"({plural(cv.get('moves') or 0, 'group')}) in <code>/config/rank-moves.json</code>, on top of this "
            "tool's ranks. It is staged like any change: each move joins the Staged list, then Run plan and Apply on "
            "Changes. Nothing is dropped: the copy stays in use until you Apply, then it is kept in "
            "state/config-backups.</p>" + conversion_note_html(cv)
            + "<div class=pline>" + post_form(CONVERT_POST, {"back": LADDER_BACK, "lib": lib}, "Stage the conversion",
                                              "pri") + "</div></section>")


def render_ladder(v, note="", err="", row=None, at=None):
    """/ladder (1.1.2): one Managed library's whole ladder on one page, the one rank editor, in tabs (LADDER_TABS), with
    its staged changes in a bar at the bottom. row: the row a press came back to (ladder_dest's row=): its fold is open
    with the result in it, else the result is at the top. at="move": a
    press of Move a release group (or a suggested rank's or a rank move's Stage): its result shows in that section"""
    lib = (v or {}).get("library")
    v = dict(v or {}, tab=(v or {}).get("tab") or LADDER_TABS[0][0])
    first = v["tab"] == LADDER_TABS[0][0]
    rid = "lr-" + row if isinstance(row, str) and LADDER_ROW_RX.match(row) else ""
    at_row = bool(first and rid and (note or err) and any(ladder_row_id(r.get("key") or r.get("cf")) == rid
                                                for r in (v or {}).get("rows") or () if isinstance(r, dict)))
    at_move = v["tab"] == "groups" and at == "move" and bool(lib and (v or {}).get("move") and (note or err)) and not at_row
    # a press of Stage the conversion (or its Unstage): its result in that section
    at_conv = at == LADDER_CONVERT_ID and bool((v or {}).get("conversion") and (note or err)) and not at_row
    # at=legacy (Ranks' own link, 1.1.5): the Legacy labels fold open, a press's result in it
    at_legacy = v["tab"] == "own" and at == "legacy" and bool((v.get("legacy") or {}).get("labels"))
    # 1.1.5: a press of the thresholds' form (th=1#lband): its result in the When upgrades stop card the address goes to
    at_band = bool(first and lib and v.get("th_open") and v.get("profiles") and (note or err)) and not (at_row or at_conv)
    at_order = bool(first and lib and at == "order" and (note or err)) and not (at_row or at_conv or at_band)
    out = [] if at_row or at_move or at_conv or at_band or at_legacy or at_order else [flash_html(note, err)]
    conv = _ladder_conversion(v or {}, flash_html(note, err) if at_conv else "")
    v["open_row"] = rid                      # row=: that row's fold is open, with the press's result in it
    if at_row:
        v = dict(v, flash_row=(rid, flash_html(note, err)))
    out.append((v or {}).get("asked_note") or "")
    if not lib:
        out.append(_ladder_chips(v or {}))
        out.append(no_managed_html((v or {}).get("packs"), "The ladder shows one Managed library."))
        out.append(conv)
        return page(LADDER_TITLE, "".join(out), current=LADDER_PATH)
    if at_band:
        v = dict(v, flash_band=flash_html(note, err))
    out.append(_ladder_chips(v))
    if v.get("stage_error"):
        out.append(f"<section class=warn><p>The staged changes can't be shown: {_e(v['stage_error'])}</p></section>")
    fl = v.get("files")
    main = (conv + _ladder_tab_html(v, flash_html(note, err) if at_move else "", (note, err) if at_legacy else None,
                                    flash_html(note, err) if at_order else "")
            + _ladder_staged(v))
    out.append(f"<div class=ledit><div class=lmain>{main}</div></div>")
    counting = bool(fl and fl.get("counting") and not fl.get("count_error"))
    # 1.1.3 (B5): "Planning…" gives way to Review and Apply by itself, as Changes does
    planning = (v.get("plan_state") or {}).get("step") in ("planning", "applying")
    if planning:
        out.append(f"<div hidden data-busy='{'plan' if v['plan_state']['step'] == 'planning' else 'apply'}'></div>")
    return page(LADDER_TITLE, "".join(out), current=ladder_tab_path(v["tab"]),
                refresh=ORGANIZE_REFRESH_S if counting or planning else False)


def ladder_get(handler, q):
    """GET /ladder: the page of one library's ladder. handler: the request's Handler; q: the address's fields, whole
    (one value a name). It only reads: a press posts to a staging route and comes back here"""
    # one library's whole ladder on one page; offline, and it scores files only on "Count files" (files=1), once per audit snapshot and config
    svc = handler.service
    # 1.1.2 (decisions 2 and 12): a group move's preview (k= ticked ranks, to=), or a row's "Every
    # library…" (its Move form's fields as a GET: instance, key, place, every=1). Read only
    lib_ = q.get("lib") or q.get("instance") or q.get("library") or None
    ticked = urllib.parse.parse_qs(urllib.parse.urlparse(handler.path).query).get("k") or []
    if q.get("every") == "1" and q.get("key") and "to" not in q:
        ticked, to_ = [q["key"]], q.get("place") or ""
    else:
        to_ = q.get("to") or ""
    ticked = [k for k in dict.fromkeys(ticked) if LEGACY_KEY_RX.match(k)][:LADDER_GROUP_MAX]
    try:
        v = dict(ladder_view(svc, lib_, q.get("files") == "1"), tab=ladder_tab(q), ticked=ticked)
        # k= alone (Move the whole level) only ticks: the preview comes once a place is picked
        if v.get("library") and ("to" in q or q.get("every") == "1"):
            v = dict(v, preview=ladder_preview(svc, v["library"], ticked, to_, q.get("every") == "1"))
        v = dict(v, open=str(q.get("open") or "")[:40], th_open=q.get("th") == "1", viewer=handler._viewer,
                 noted=frozenset(svc.ignored or ()))
        if v.get("library"):
            # 1.1.2: Move a release group, the suggested ranks and the rank moves in use (the one place a
            # rank change is staged); group=, tier=, library= fill the form in, a GET that stages nothing
            v = dict(v, move=ladder_move_view(svc, q, v["library"], v.get("rows")))
            PAGE_PREFS.lib = v["library"]        # the tabs and the sidebar keep the library this page shows (lib_href)
            v = dict(v, **ladder_tab_view(svc, q, v))
    except (arrtool.Abort, OSError, ValueError, KeyError, TypeError) as e:
        return handler._send(200, page(LADDER_TITLE, f"<section class=warn><p>Can't build the ladder: "
                                       f"{_e(arrtool.redact(e))}</p></section>", current=LADDER_PATH),
                             "text/html; charset=utf-8")
    if not v.get("library"):
        v = dict(v, packs=pack_ladders(svc))
    asked = q.get("lib") or q.get("instance")
    if asked and asked != v.get("library"):
        # an anime or 4K library: its own score table, never another library's ladder in its place
        mine = [p for p in v.get("packs") or pack_ladders(svc) if p["library"] == asked]
        v = dict(v, library=None, packs=mine) if mine else \
            dict(v, asked_note=no_ladder_words((svc.cfg or {}).get("instances"), asked, v.get("library")))
    return handler._send(200, render_ladder(v, svc.flash.get(q.get("msg", ""), ""),
                                            svc.flash.get(q.get("error", ""), ""), row=q.get("row"),
                                            at=q.get("at")),
                         "text/html; charset=utf-8")


# ---- 1.1.2 (the owner's decision of 2026-12-21): the Ladder is the only place a rank change is staged
# A release group's rank (the same POST /changes/move, its one shape: group, tier, library; back=ladder and lib only say
# where the press lands), the suggested ranks and taking a move of yours out ("this version's rank") are all here now.
# Styles, What if, Changes, To fix, TRaSH and Dictionarry only read: each links here, the move filled in by
# a GET (ladder_move_href), and nothing is staged until the owner presses Stage on the Ladder.
LADDER_MOVE_ID = "lmove"
LADDER_GROUPS_ID = "lgroups"
LADDER_FOLD_GROUPS = 16                   # groups a rank's fold shows; all of them are on the Groups tab
LADDER_EVERY = "*"                        # library=* in the Ladder's address: the move form starts on every library
LADDER_SHIPPED_WORDS = "this version's rank (takes your move out)"


def ladder_move_href(group=None, tier=None, lib=None, library=None):
    """the Ladder's Move a release group form, filled in: group, the rank to move it to (a What if rank, or
    RANK_SHIPPED to take a move of yours out), lib (the ladder shown) and library (the move for that library only,
    LADDER_EVERY for every library; none: the ladder shown, 1.1.3 RANKS-6, and with no ladder named either, every
    library). A GET: it stages nothing"""
    own = library if library != LADDER_EVERY else None
    return page_url(LADDER_PATH, lib=lib or own or None, tab=None if group or tier else "groups", group=group or None, tier=tier or None,
                    library=library or None) + "#" + LADDER_MOVE_ID


def ladder_move_ranks(tiers, rows):
    """ranks-2 (1.1.2): the What if ranks this Ladder has a row for (an x265 rank, an x264 rank, LQ, blocked when the
    library builds it, and no rank), best first: the Move a release group list then names only ranks the owner sees
    on this page. rows None (not known): every rank, as before"""
    if rows is None:
        return list(tiers)
    here = {r.get("key") for r in rows if isinstance(r, dict) and r.get("kind") in ("rank", "x264")
            and not r.get("gone") and isinstance(r.get("key"), str)}
    if any(isinstance(r, dict) and r.get("kind") == "lq" and r.get("lq") == "block" for r in rows):
        here.add("lq")
    here.add("none")                       # the Ladder's No rank row is always there
    return [t for t in tiers if t in here]


def ladder_move_view(svc, q, lib, rows=None):
    """the Move a release group section's data: the What if ranks (ranks-2: only the ones this Ladder's rows show,
    rows given), the libraries a move can be made for alone, the prefill from the GET (each value checked, else left
    out), each rank's groups, the suggested ranks and the rank moves in use"""
    q = q if isinstance(q, dict) else {}
    every = rank_order(svc.whatif_tiers())
    tiers = ladder_move_ranks(every, rows)
    libs = svc.whatif_libs()
    g = str(q.get("group") or "").strip()
    g = g if WHATIF_GROUP_RX.match(g) else ""
    t = str(q.get("tier") or "").strip().lower()
    t = t if t in every or t == arrtool.RANK_SHIPPED else ""
    if t and t in every and t not in tiers:
        tiers = rank_order(tiers + [t])    # a link that names another library's rank keeps it picked
    # 1.1.3 (RANKS-6): the form starts on this page's library, as every control on its rows does; "every library" is a
    # choice, kept in the address after a stage. A link that names a group but no ladder means every library
    one = str(q.get("library") or (LADDER_EVERY if (g or t) and not q.get("lib") else lib) or "")
    one = one if one in libs else "" if one == LADDER_EVERY or lib not in libs else lib
    try:
        td = svc.tier_ladder(lib) or {}
    except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
        td = {}
    rows = [r for r in td.get("rows") or [] if isinstance(r, dict)]
    groups = [(str(r.get("tier") or ""), str(r.get("cf") or r.get("tier") or ""),
               [str(x) for x in r.get("groups") or () if WHATIF_GROUP_RX.match(str(x))])
              for r in rows if r.get("groups")]
    # 1.1.5 (from Ranks): a sample release of each format, for its Explain link
    app = (((getattr(svc, "cfg", None) or {}).get("instances") or {}).get(lib) or {}).get("app")
    return {"tiers": tiers, "libs": libs, "group": g, "tier": t, "one": one,
            "now": svc.whatif_now(g, one or None) if g else "", "groups": [x for x in groups if x[2]],
            "suggest": svc.rank_suggestions(), "sug_all": q.get("sug") == "all", "moves": svc.rank_moves_view(),
            "source": svc.tiers_source(), "show_groups": q.get("groups") == "1", "ladder": td,
            "samples": tier_samples(app) if app else {}, "q": str(q.get("q") or "").strip()[:60]}


def ladder_staged_groups(svc, lib):
    """1.3.0 (F10-3): the groups a staged move takes to another list of library lib: {the group in small letters: (the
    group, {lists it is on today}, {lists it goes to})}, each list by its tier_ladder_rows key; {} when none, or when the
    staged changes don't load"""
    moves = [str(e["group"]) for e in svc.pending_edits() if isinstance(e, dict) and e.get("kind") == "move"
             and e.get("group") and e.get("instance") in (None, "", lib)]
    if not moves:
        return {}
    try:
        after = svc._organizer_staged()[0]
        lists = [{r["tier"]: {str(g).lower() for g in r["groups"]} for r in rows} for rows in (
            tier_ladder_rows(svc.load_model(), lib), tier_ladder_rows(after, lib))] if after is not None else [{}, {}]
    except (arrtool.Abort, OSError, KeyError, TypeError, ValueError, AttributeError):
        return {}
    got = {g.lower(): (g, *({t for t, gs in side.items() if g.lower() in gs} for side in lists)) for g in moves}
    return {k: x for k, x in got.items() if x[1] != x[2]}


def ladder_tab_view(svc, q, v):
    """what only one tab shows, read only when it is the one shown (1.1.5, Ranks and its pieces): Groups: an old full
    copy's differences and the groups a staged move takes along; Your ranks and formats: the legacy labels;
    the Ladder with scores=1: each rank's score per profile"""
    lib, m = v["library"], v["move"]
    out = {}
    try:
        if v["tab"] == "groups":
            out = {"copy_diff": svc.tiers_diff(),
                   "copy_cmds": svc.upstream_commands() if svc.tiers_legacy() else None, "copy_conv": svc.conversion_view(),
                   "staged_groups": ladder_staged_groups(svc, lib)}
        elif v["tab"] == "own":
            out = {"legacy": svc.legacy_view(lib)}
        elif q.get("scores") == "1":
            out = {"scores": m["ladder"]}
    except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
        pass                                     # that piece is left out, as Ranks did
    return out


def ladder_groups_id(tier):
    return "lg-" + re.sub(r"[^a-z0-9_-]+", "-", str(tier or "").lower())[:40]


def _ladder_move(v, flash=""):
    """the Move a release group section: one form (F10-6, 1.3.0) with two buttons. Stage move: POST /changes/move,
    back=ladder. What would change, the first, so Enter presses it: a GET of What if, which only reads; the page script
    answers it in place (power-whatif.mjs)"""
    m = v.get("move")
    lib = v.get("library")
    if not m or not lib:
        return ""
    shipped = m["tier"] == arrtool.RANK_SHIPPED
    # ranks-2 (1.1.2): one list, best first, of the ranks on this Ladder (no per-ladder groups: they are this one's)
    opts = whatif_options(m["tiers"], "" if shipped else m["tier"], m["now"])
    if shipped:
        opts = opts.replace("<option value='' selected disabled>", "<option value='' disabled>", 1)
    opts += (f"<optgroup label='Take a move of yours out'><option value='{_e(arrtool.RANK_SHIPPED)}'"
             f"{' selected' if shipped else ''}>{_e(LADDER_SHIPPED_WORDS)}</option></optgroup>")
    form = ("<form class=frow method=post action='/changes/move'>"
            f"<input type=hidden name=back value='{LADDER_BACK}'><input type=hidden name=lib value='{_e(lib)}'>"
            "<b>Move a group</b><span class=ctl><input name=group required maxlength=40 pattern='[A-Za-z0-9._+\\-]+' "
            f"placeholder='release group' aria-label='release group' list=lmgroups value='{_e(m['group'])}'>"
            f"<datalist id=lmgroups>{''.join(f'<option value={chr(39)}{_e(g)}{chr(39)}>' for g in known_groups())}</datalist><label class=lmto>"
            f"<span class=mut>to</span><select name=tier required aria-label='rank (best first)'>{opts}</select></label>"
            f"{whatif_lib_select(m['libs'], m['one'], name='library', here=lib)}</span>"
            "<span class=lmgo><button class=sec formaction='/what-if' formmethod=get>What would change</button>"
            "<button class=pri aria-label='Stage the group move'>Stage move</button></span></form>")
    out = [f"<section id={LADDER_MOVE_ID} class=lmove data-oa=whatif aria-label='Move a release group'><h2>Move a release group</h2>",
           flash,
           f"<p class=mut>Gives one release group a new rank: in {_e(lib)} only, or in every library (one "
           "library's own move wins there).</p><p class=mut><b>What would change</b> only reads: it scores your files and recent grabs "
           "with the group moved. <b>Stage move</b> adds it to the Staged list. Nothing reaches the apps until you plan "
           "and Apply.</p>", form, "<div class=wipo aria-live=polite></div>"]
    out.append("</section>")
    return "".join(out)


def _ladder_by_rank(v):
    """Release groups by rank (1.1.5: Ranks' own list): every group of every rank this library uses, best first, none cut
    off, with a search over groups, ranks and formats (q=, a GET). A group fills in Move a release group; an entry that is
    a pattern only shows; the only group of a rank goes to that rank's row, since it can't be moved. Folded until a
    search, groups=1 or the owner opens it. 1.3.0 (F10-3): a group a staged move takes away says so in its old rank, and
    shows in its new one too"""
    m, lib = v.get("move"), v.get("library")
    d = (m or {}).get("ladder") or {}
    rows = [r for r in d.get("rows") or [] if isinstance(r, dict)]
    if not lib or not rows:
        return ""
    q, sole = m.get("q") or "", d.get("sole") or {}
    low, going = q.lower(), v.get("staged_groups") or {}
    short = {str(r.get("tier") or ""): LQ_ROW_WORDS.get(str(r.get("tier") or "")) or re.sub(
        PAREN_END, "", str(r.get("cf") or r.get("tier") or "")) for r in rows}

    def chip(g, tier):
        x = going.get(g.lower())
        if x and tier in x[1] - x[2]:
            to = names_words([short.get(t, t) for t in sorted(x[2])]) or "no rank"
            return f"<span class=nw>{plain(g, tier)} <span class=mut>to {_e(to)}, staged</span></span>"
        return plain(g, tier)

    def plain(g, tier):
        on = " on" if low and low in g.lower() else ""
        if not WHATIF_GROUP_RX.match(g):
            return f"<span class='chip{on}' title='Matched by a pattern, not a group name: only a name can be moved'>{_e(g)}</span>"
        if g.lower() in sole:
            why = f"{g} is the only group in {sole[g.lower()]}, so it can't be moved. Move that rank or set its score"
            if tier and tier not in LQ_ROW_WORDS:
                return (f"<a class='chip{on}' href='{_e(page_url(LADDER_PATH, lib=lib, row=ladder_row_id(tier)[3:]))}#"
                        f"{_e(ladder_row_id(tier))}' title='{_e(why)}'>{_e(g)}</a>")
            return f"<span class='chip{on}' title='{_e(why)}'>{_e(g)}</span>"
        return (f"<a class='chip{on}' href='{_e(ladder_move_href(g, lib=lib, library=m['one'] or LADDER_EVERY))}' "
                f"title='Move {_e(g)} to another rank'>{_e(g)}</a>")
    items, total = [], 0
    for r in rows:
        tier, cf, gs = str(r.get("tier") or ""), str(r.get("cf") or r.get("tier") or ""), [str(g) for g in r.get("groups") or ()]
        total += len(gs)
        out_ = [x for x in going.values() if tier in x[1] - x[2]]
        new = [x[0] for x in going.values() if tier in x[2] - x[1]]
        turn = " · ".join([f"-{plural(len(out_), 'group')}"] * bool(out_) + [f"+{plural(len(new), 'group')}"] * bool(new))
        gs += new
        hit = [g for g in gs if low and low in g.lower()]
        if low and not hit and low not in tier.lower() and low not in cf.lower():
            continue
        name = LQ_ROW_WORDS.get(tier)
        name = f"<b title='format: {_e(cf)}'>{_e(name)}</b>" if name else f"<b>{_e(cf)}</b>"
        name += f" <span class=mut>{_e(turn)} after Apply</span>" if turn else ""
        chips = "".join(chip(g, tier) + (" <span class=mut>staged</span>" if g in new else "") for g in hit + [g for g in gs if g not in hit]) or "<span class=mut>no groups</span>"
        items.append(f"<li id='{_e(ladder_groups_id(tier))}'>{name} {chips}{_ladder_explain(v, cf, ' ')}</li>")
    find = ("<form class=filters method=get action='/ladder'>"
            f"<input type=hidden name=lib value='{_e(lib)}'><input type=hidden name=tab value=groups>"
            f"<input type=search name=q maxlength=60 value='{_e(q)}' placeholder='find a group, rank or format' "
            "aria-label='find a group, rank or format'><button>Find</button>"
            + (f" <a href='{_e(page_url(LADDER_PATH, lib=lib, tab='groups'))}'>Clear</a>" if q else "") + "</form>")
    body = (f"<ul class=lgroups>{''.join(items)}</ul>" if items else f"<p class='mut emptyl'>Nothing matches “{_e(q)}”.</p>")
    return (f"<section id={LADDER_GROUPS_ID} aria-label='Release groups by rank'><h2>Release groups by rank</h2>{LADDER_NOTE_HERE}"
            f"{find}<details class=hfold{' open' if low or m.get('show_groups') else ''}><summary>"
            + _e(f"{len(items)} of {len(rows)} ranks match “{q}”" if low else
                 # PIC-18: a level's ranks and the LQ lists each by itself, so more than the Ladder numbers
                 f"{plural(total, 'group')} in {plural(len(rows), 'list')} of {lib} (each rank, and LQ)")
            + "</summary><p class=mut>A group fills in Move a release group on this page: pick its new rank there and press Stage "
              f"move.</p>{body}{help_list([], more=tiers_notes(d, []))}</details></section>")


def _ladder_suggest_and_moves(v):
    """the suggested ranks (Stage: /changes/move for every library, back=ladder) and the rank moves in use (Stage:
    this version's rank), with how an old full copy differs. The search over the groups narrows the suggestions too"""
    m = v.get("move")
    lib = v.get("library")
    if not m or not lib:
        return ""
    sug = suggested_ranks_html(m["suggest"], m["sug_all"], m.get("q") or "", lib)
    if sug:
        # ranks-19 (1.1.2): one copy (Ranks links here), folded to its heading and count; open after Show all
        n, low = len(m["suggest"] or ()), (m.get("q") or "").lower()
        hit = low and any(low in str(r.get("group") or "").lower() for r in m["suggest"])
        sug = (f"<details class='hfold lsug'{' open' if m['sug_all'] or hit else ''}><summary>Suggested ranks "
               f"<span class=mut>({_e(fmt_n(n))}: groups your ranks don't place)</span></summary>{sug}</details>")
    return sug + ranks_in_use_html(m["source"], v.get("copy_diff"), v.get("copy_cmds"), m["moves"], v.get("copy_conv"),
                                   lib, len(v.get("moves") or ()), v.get("moves_back") or ())


def ladder_stage_link(group, tier, label, cls="small"):
    """a page that only reads: its Stage for a group's rank as a link to the Ladder's Move a release group, filled in
    (TRaSH, Dictionarry). It stages nothing"""
    return (f"<a class='btn {_e(cls)}' href='{_e(ladder_move_href(group, tier))}' aria-label='{_e(label)} for "
            f"{_e(group)} on the Ladder'>{_e(label)} on the Ladder →</a>")


def ladder_rank_keys(d=None):
    """the score keys that are a rank's (each x265 rank, x264 Tier 1 to 3) or a legacy label's: their score is set on
    the Ladder only (1.1.2, the owner's decision of 2026-12-21), so Changes' Score override leaves them out"""
    d = d if isinstance(d, dict) else tiers_data()
    return set((d.get("x265_tiers") or {})) | {"t1", "t2", "t3"} | set(legacy_label_keys(d))
