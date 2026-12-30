# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= custom-format construction (pure)
# custom_formats: formats the owner defines in the config, in the arr's own JSON shape. Created and scored through
# plan -> apply like this tool's own, checked by verify, never deleted by it (taking one out of the config leaves it in
# the arr, unscored by nothing: it keeps its last score until you change it there)
CUSTOM_FORMAT_IMPLS = {"ReleaseTitleSpecification", "ReleaseGroupSpecification", "EditionSpecification",
                       "LanguageSpecification", "IndexerFlagSpecification", "SourceSpecification",
                       "ResolutionSpecification", "QualityModifierSpecification", "SizeSpecification",
                       "ReleaseTypeSpecification", "YearSpecification"}
CUSTOM_FORMAT_REGEX_IMPLS = {"ReleaseTitleSpecification", "ReleaseGroupSpecification", "EditionSpecification"}
CUSTOM_FORMATS_MAX, CUSTOM_FORMAT_SPECS_MAX, CUSTOM_FORMAT_REGEX_MAX = 50, 20, 2000
CUSTOM_FORMAT_SCORE_RANGE = (-10000, 10000)


def custom_format_errors(cfs):
    """what is wrong with an instance's custom_formats (empty when nothing). Strict: every key known, every value
    typed, each regex compiles here (the arrs use .NET regex, close enough to refuse a typo), names unique."""
    if not isinstance(cfs, list):
        return ['must be a list of {"name": ..., "score": ..., "specifications": [...]}']
    errs, seen = [], set()
    if len(cfs) > CUSTOM_FORMATS_MAX:
        errs.append(f"at most {CUSTOM_FORMATS_MAX} formats")
    for i, cf in enumerate(cfs):
        w = f"entry {i + 1}"
        if not isinstance(cf, dict):
            errs.append(f"{w} is not an object")
            continue
        bad = set(cf) - {"name", "score", "specifications", "includeCustomFormatWhenRenaming"} - \
            {k for k in cf if k.startswith("_")}
        if bad:
            errs.append(f"{w} has unknown keys {sorted(bad)}")
        n = cf.get("name")
        if not (isinstance(n, str) and n.strip() == n and 0 < len(n) <= 100 and re.match(r"^[^\x00-\x1f]+\Z", n)):
            errs.append(f"{w}: name is 1 to 100 characters, no leading or trailing space")
            continue
        w = f"'{n}'"
        if n.lower() in seen:
            errs.append(f"{w} is named twice")
        seen.add(n.lower())
        sc = cf.get("score")
        lo, hi = CUSTOM_FORMAT_SCORE_RANGE
        if not (isinstance(sc, int) and not isinstance(sc, bool) and lo <= sc <= hi):   # negatives too
            errs.append(f"{w}: score is a whole number from {lo} to {hi}")
        if "includeCustomFormatWhenRenaming" in cf and not isinstance(cf["includeCustomFormatWhenRenaming"], bool):
            errs.append(f"{w}: includeCustomFormatWhenRenaming is true or false")
        specs = cf.get("specifications")
        if not (isinstance(specs, list) and 0 < len(specs) <= CUSTOM_FORMAT_SPECS_MAX):
            errs.append(f"{w}: specifications is a list of 1 to {CUSTOM_FORMAT_SPECS_MAX} conditions")
            continue
        for j, sp in enumerate(specs):
            sw_ = f"{w} condition {j + 1}"
            if not isinstance(sp, dict):
                errs.append(f"{sw_} is not an object")
                continue
            badk = set(sp) - {"name", "implementation", "negate", "required", "fields"}
            if badk:
                errs.append(f"{sw_} has unknown keys {sorted(badk)}")
            if not (isinstance(sp.get("name"), str) and 0 < len(sp["name"]) <= 100):
                errs.append(f"{sw_}: name is 1 to 100 characters")
            if sp.get("implementation") not in CUSTOM_FORMAT_IMPLS:
                errs.append(f"{sw_}: implementation is one of {sorted(CUSTOM_FORMAT_IMPLS)}")
            for k in ("negate", "required"):
                if not isinstance(sp.get(k), bool):
                    errs.append(f"{sw_}: {k} is true or false")
            fl = sp.get("fields")
            if isinstance(fl, dict):
                fl = [{"name": k, "value": v} for k, v in fl.items()]
            if not (isinstance(fl, list) and fl and all(
                    isinstance(x, dict) and set(x) == {"name", "value"} and isinstance(x["name"], str) and
                    isinstance(x["value"], (str, int, float, bool)) and not isinstance(x["value"], dict)
                    for x in fl)):
                errs.append(f'{sw_}: fields is a list of {{"name": "value", "value": ...}}')
                continue
            if sp.get("implementation") in CUSTOM_FORMAT_REGEX_IMPLS:
                v = next((x["value"] for x in fl if x["name"] == "value"), None)
                if not (isinstance(v, str) and 0 < len(v) <= CUSTOM_FORMAT_REGEX_MAX):
                    errs.append(f"{sw_}: its value is a regex of 1 to {CUSTOM_FORMAT_REGEX_MAX} characters")
                else:
                    try:
                        re.compile(v)
                    except re.error as e:
                        errs.append(f"{sw_}: the regex doesn't compile ({e})")
    return errs


# custom_tiers: ranks of the owner's own in one Managed library (the Organize page stages them; docs/tiers.md, "Your
# own ranks"). Each is one format, "Your rank: NAME", matched by release group, scored like a rank (never a bonus)
CUSTOM_TIER_PREFIX = "Your rank: "
CUSTOM_TIERS_MAX, CUSTOM_TIER_GROUPS_MAX = 12, 40
CUSTOM_TIER_SCORE_RANGE = (0, 10000)
CUSTOM_TIER_CODECS = ("any", "x265", "x264")
CUSTOM_TIER_NAME_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+()-]{0,39}\Z")
CUSTOM_TIER_GROUP_RX = re.compile(r"^[A-Za-z0-9._+-]{1,40}\Z")


def custom_tier_errors(cts):
    """what is wrong with an instance's custom_tiers (empty when nothing): a list of {"name", "groups", "score",
    "codec"}, names unique, a group in one tier only"""
    if not isinstance(cts, list):
        return ['must be a list of {"name": ..., "groups": [...], "score": ..., "codec": "any"}']
    errs, seen, groups = [], set(), {}
    if len(cts) > CUSTOM_TIERS_MAX:
        errs.append(f"at most {CUSTOM_TIERS_MAX} ranks")
    for i, ct in enumerate(cts):
        w = f"entry {i + 1}"
        if not isinstance(ct, dict):
            errs.append(f"{w} is not an object")
            continue
        bad = set(ct) - {"name", "groups", "score", "codec"} - {k for k in ct if k.startswith("_")}
        if bad:
            errs.append(f"{w} has unknown keys {sorted(bad)}")
        n = ct.get("name")
        if not (isinstance(n, str) and CUSTOM_TIER_NAME_RX.match(n) and n.strip() == n):
            errs.append(f"{w}: name is 1 to 40 letters, digits, spaces and . _ + - ( ), starting with a letter or digit")
            continue
        w = f"'{n}'"
        if n.lower() in seen:
            errs.append(f"{w} is named twice")
        seen.add(n.lower())
        sc = ct.get("score")
        lo, hi = CUSTOM_TIER_SCORE_RANGE
        if not (isinstance(sc, int) and not isinstance(sc, bool) and lo <= sc <= hi):
            errs.append(f"{w}: score is a whole number from {lo} to {hi}")
        if ct.get("codec", "any") not in CUSTOM_TIER_CODECS:
            errs.append(f"{w}: codec is one of {', '.join(CUSTOM_TIER_CODECS)}")
        gs = ct.get("groups")
        if not (isinstance(gs, list) and 0 < len(gs) <= CUSTOM_TIER_GROUPS_MAX and
                all(isinstance(g, str) and CUSTOM_TIER_GROUP_RX.match(g) for g in gs)):
            errs.append(f"{w}: groups is a list of 1 to {CUSTOM_TIER_GROUPS_MAX} release group names (letters, digits "
                        "and . _ + - only)")
            continue
        for g in gs:
            if g.lower() in groups and groups[g.lower()] != n.lower():
                errs.append(f"{w}: {g} is in another of your ranks too; a group goes in one")
            groups[g.lower()] = n.lower()
    return errs


def custom_tier_cf(name):
    """the format a custom tier builds"""
    return CUSTOM_TIER_PREFIX + name


def custom_format_body(cf):
    """the arr's body for one custom_formats entry, fields as the arrs' list shape"""
    specs = []
    for sp in cf["specifications"]:
        fl = sp["fields"]
        if isinstance(fl, dict):
            fl = [{"name": k, "value": v} for k, v in fl.items()]
        specs.append({"name": sp["name"], "implementation": sp["implementation"], "negate": sp["negate"],
                      "required": sp["required"], "fields": [dict(x) for x in fl]})
    return {"name": cf["name"], "includeCustomFormatWhenRenaming": bool(cf.get("includeCustomFormatWhenRenaming")),
            "specifications": specs}


def spec(name, impl, value, negate=False, required=False):
    return {"name": name, "implementation": impl, "negate": negate, "required": required,
            "fields": [{"name": "value", "value": value}]}


def size_spec(name, lo, hi, negate=False, required=True):
    return {"name": name, "implementation": "SizeSpecification", "negate": negate, "required": required,
            "fields": [{"name": "min", "value": lo}, {"name": "max", "value": hi}]}


def sval(s):
    f = s.get("fields")
    if isinstance(f, list):
        for x in f:
            if x.get("name") == "value":
                return x.get("value")
    elif isinstance(f, dict):
        return f.get("value")
    return None


def fval(s, name):
    f = s.get("fields")
    if isinstance(f, list):
        for x in f:
            if x.get("name") == name:
                return x.get("value")
    elif isinstance(f, dict):
        return f.get(name)
    return None


SRC = {"radarr": {"webdl": 7, "webrip": 8, "bluray": 9}, "sonarr": {"webdl": 3, "webrip": 4, "bluray": 6}}

# 1.0.9: the file marker and the x264 size rules (Managed libraries only; features.file_marker false builds none).
# FILE_MARKER_CF is a 0-point format every file on disk lists (its name ends in a media extension, a release title
# never does), so a format can tell a file you own from a release. The rollout gate creates it first, alone
# (round 1), and adds the formats in X264_SIZE_RULE_CFS and the file-only condition on LARGE_FILE_ONLY_CFS in round 2.
FILE_MARKER_CF = "File on disk"
X264_SIZE_CF = {"small": "x264 Bluray size: a bit small", "sweet": "x264 Bluray size: sweet spot",
                "big": "x264 Bluray size: a bit big"}
X264_LIFT_CF = "x264 Bluray (other group, release)"
X264_KEPT_CF = "x264 kept (listed group)"
X264_KEPT_WEB_CF = "x264 kept WEB file, no service tag"
# 1.1.0 (owner's calls 23, 24, 26): a lower band past the big one (the one negative band: release ties only), one
# band for a whole x264 Bluray season pack (Sonarr only), and the unknown-group lift for a big x264 WEB-DL (not Hulu)
X264_TOO_BIG_CF = "x264 Bluray size: too big"
X264_PACK_CF = "x264 Bluray season pack"
X264_WEB_LIFT_CF = "x264 WEB-DL (other group, release)"
# 1.1.1 (backlog 23): a one-season pack past what any season of up to 24 episodes could hold at the sweet spot (6 GiB
# an episode) or the big band (9 GiB) gets the big or too-big band instead of the pack band
X264_PACK_BIG_CF = "x264 Bluray season pack: a bit big"
X264_PACK_TOO_BIG_CF = "x264 Bluray season pack: too big"
# 1.1.1 (backlog 24): the WEB-DL lift's shape for an unknown group's big x264 WEBRip, a little lower (a re-encode)
X264_WEBRIP_LIFT_CF = "x264 WEBRip (other group, release)"
# 1.1.1 (backlog 26): a second step past the too-big band, so two very big copies of one tier don't tie either
X264_FAR_TOO_BIG_CF = "x264 Bluray size: far too big"
X264_PACK_CFS = (X264_PACK_CF, X264_PACK_BIG_CF, X264_PACK_TOO_BIG_CF)     # Sonarr only: a movie has no pack
X264_SIZE_RULE_CFS = tuple(X264_SIZE_CF.values()) + (X264_TOO_BIG_CF, X264_FAR_TOO_BIG_CF, X264_PACK_CF, X264_PACK_BIG_CF,
                                                     X264_PACK_TOO_BIG_CF, X264_LIFT_CF, X264_WEB_LIFT_CF,
                                                     X264_WEBRIP_LIFT_CF,
                                                     X264_KEPT_CF, X264_KEPT_WEB_CF)
LARGE_FILE_ONLY_CFS = ("Large x264 Bluray source", "Large x264 (other group)")


def file_marker_on(cfg):
    """instances.<name>.features.file_marker: on unless set to false (a Managed library only builds the marker and
    the size rules when it is on)"""
    return ((cfg or {}).get("features") or {}).get("file_marker", True) is not False


ADDON_LANGUAGE = ["Foreign dub (RU/UA)", "Dual audio (extra language)", "Dual audio (English title)",
                  "Not original language"]
# the four guards above are on unless features.language_guards is false (a library that wants foreign-language or
# multi-audio releases). Off, they aren't built, and a copy already in the arr is scored 0, not deleted
ADDON_LANGUAGE_BLOCKS = ["Polish voice-over (block)", "Language code tag (not original)", "AI dub (block)"]
# opt-in preset packs (data/tiers.json "packs": 4K HDR/DV/Atmos, anime), only on an addon instance that names one
PACK_SRC = {"radarr": {"dvd": 5, "tv": 6, "webdl": 7, "webrip": 8, "bluray": 9},
            "sonarr": {"tv": 1, "webdl": 3, "webrip": 4, "dvd": 5, "bluray": 6, "bluray_raw": 7}}
PACK_IMPL = {"title": "ReleaseTitleSpecification", "group": "ReleaseGroupSpecification", "source": "SourceSpecification",
             "resolution": "ResolutionSpecification", "modifier": "QualityModifierSpecification",
             "language": "LanguageSpecification"}


def pack_spec(app, row):
    """one condition of a pack format: [kind, name, value, negate, required(, extra fields)]"""
    kind, name, v, neg, req = row[:5]
    s = spec(name, PACK_IMPL[kind], PACK_SRC[app][v] if kind == "source" else v, bool(neg), bool(req))
    if kind == "language":       # the arr returns exceptLanguage; without it every plan would see a change
        s["fields"].append({"name": "exceptLanguage", "value": bool((row[5:] or [{}])[0].get("exceptLanguage"))})
    return s


def pack_formats(d, pack, app):
    """-> [(name, specs, base score)] of one pack for one app"""
    out = []
    for e in d["packs"][pack]["formats"]:
        if app not in e.get("apps", [app]):
            continue
        rows = e["specs"] if "specs" in e else e["specs_by_app"][app]
        out.append((e["name"], [pack_spec(app, r) for r in rows],
                    e["score"] if e.get("score") is not None else e["score_by_app"][app]))
    return out


def pack_validate(d, inst, cfg):
    pk, packs = cfg["pack"], d.get("packs") or {}
    if cfg.get("mode") != "addon":
        die(f'config: instance {inst} names pack "{pk}": packs go on a mode "addon" library (it keeps its own '
            'profiles; the tool adds the pack\'s formats and sets their scores)')
    if not isinstance(pk, str) or pk.startswith("_") or pk not in packs:
        die(f"config: instance {inst} names unknown pack {pk!r} ({', '.join(k for k in packs if not k.startswith('_'))})")
    if cfg["app"] not in packs[pk].get("apps", []):
        die(f"config: pack {pk} has no {cfg['app']} formats")
    for name, specs, _ in pack_formats(d, pk, cfg["app"]):
        for s in specs:
            if isinstance(sval(s), str):
                try:
                    re.compile(sval(s), re.I)
                except re.error as e:
                    die(f"tier data: pack {pk} format '{name}' condition '{s['name']}' does not compile: {e}")


# an add-on library's score_overrides may set its language guards' score keys (a pack adds its own format names)
ADDON_SCORE_KEYS = ("foreign_block", "dual_extra", "dual_english", "not_original", "polish_block", "lang_code_block",
                    "ai_dub_block")
# score keys in data/tiers.json that an override can't move, and what to set instead
NOT_OVERRIDABLE = {"hevc_webdl_untouched": "set decisions.hevc_webdl_untouched.score instead",
                   "x265br_radarr": 'a Radarr library takes it as "x265br"',
                   "dual_extra_addon": 'an add-on library takes it as "dual_extra"'}


def score_override_keys(d, cfg):
    """the keys a library's score_overrides may set: the score keys of data/tiers.json "scores" for a tiered library
    (e.g. "tigole", "lq", "repack"), the guard keys plus the pack's format names for an add-on library. None where
    score_overrides is not used (a ladder library sets "scores"; a protected one is never written)"""
    mode = cfg.get("mode")
    if mode == "tiered":
        return sorted(set(d["scores"]) - set(NOT_OVERRIDABLE))
    if mode == "addon":
        keys = list(ADDON_SCORE_KEYS)
        if isinstance(cfg.get("pack"), str) and cfg["pack"] in (d.get("packs") or {}):
            keys += [n for n, _, _ in pack_formats(d, cfg["pack"], cfg["app"])]
        return keys
    return None


# the x265 ranks' own spacing (data/tiers.json: 500 a rank): tiered_score_invariants holds every gap between two x265
# levels to at least this, and a rank place (rank_places) only ever lands on a level's score or this far over the top
X265_TIER_GAP = 500
# 1.1.1 (backlog 40): a shipped x265 rank placed elsewhere in one library (instances.<lib>.rank_places, {rank: place}).
# "top": over every rank and at or over the library's until score (never replaced: a MeGusta-first library);
# "with:<rank>": the same score as that rank (one level with it). The tool works the score out, so the ladder keeps
# its spacing and verify's promises; a rank scored by hand is score_overrides, never both
RANK_PLACE_TOP = "top"
# 1.1.2 (the owner's decision 2 of 2026-12-21): "slot:<rank>": that rank's default score (data/tiers.json), so the
# Ladder's "just above X", "just below X" and its swaps reorder the ladder's levels without a tie and without a
# number of the owner's: the levels keep this version's scores, only which rank holds each one changes
RANK_PLACE_RX = re.compile(r"^(?:top|(?:with|slot):[a-z0-9_]{1,40})\Z")


def rank_places_of(cfg):
    """a library's rank_places without its "_" notes: {rank key: place}"""
    rp = (cfg or {}).get("rank_places")
    return {k: v for k, v in rp.items() if not str(k).startswith("_")} if isinstance(rp, dict) else {}


def placeable_ranks(d, ladder):
    """the rank keys of a ladder a rank place may move, or name in with:: its x265 ranks but the fallback (UTR)"""
    tiers = (d or {}).get("x265_tiers") or {}
    return [t for t in ladder or () if t in tiers and t != "fallback"]


def rank_place_words(d, place):
    """a place in words: 'at the top (never replaced)', 'with x265 QxR'"""
    if place == RANK_PLACE_TOP:
        return "at the top (never replaced)"
    m = re.match(r"^(with|slot):([a-z0-9_]{1,40})\Z", str(place or ""))
    if not m:
        return str(place)
    t = ((d or {}).get("x265_tiers") or {}).get(m.group(2)) or {}
    return ("with " if m.group(1) == "with" else "in the place of ") + str(t.get("cf") or m.group(2))


def both_set_words(d, inst, k, place, score):
    """1.1.2 (53): a rank with a place and a score of the owner's: which is which, and how to keep either one"""
    cf = str((((d or {}).get("x265_tiers") or {}).get(k) or {}).get("cf") or k)
    sc = f" ({score})" if isinstance(score, int) and not isinstance(score, bool) else ""
    return (f"instance {inst} sets {k} in both score_overrides and rank_places: {cf} is placed "
            f"{rank_place_words(d, place)} and has a score of your own{sc}. Keep one. For your own score, take the "
            f"place off: on the Ladder pick \"your own score…\" in {cf}'s Move list, or remove "
            f"rank_places.{k} from instances.{inst} in the config. For the place, take your score off: on the Ladder "
            f"for {inst}, empty {cf}'s score box and press Set, or remove score_overrides.{k} there")


def rank_place_errors(d, inst, cfg, ladder):
    """the config check of instances.<inst>.rank_places: an object of {rank key of this library's ladder: "top" or
    "with:<another rank of it>"}, only on a Managed (tiered) library, never a rank its score_overrides also sets,
    and never "with" a rank that is placed itself"""
    rp = cfg.get("rank_places")
    if rp is None:
        return []
    if cfg.get("mode") != "tiered":
        return [f"instance {inst} rank_places need a Managed (tiered) library; take them out or make it Managed"]
    if not isinstance(rp, dict):
        return [f'instance {inst} rank_places must be {{"rank": "top" or "with:<rank>"}}']
    out = []
    can = placeable_ranks(d, ladder)
    places = rank_places_of(cfg)
    ov = cfg.get("score_overrides") if isinstance(cfg.get("score_overrides"), dict) else {}
    for k, v in places.items():
        if k not in can:
            out.append(f"instance {inst} rank_places.{k}: not an x265 rank of this library's ladder (its ranks: "
                       f"{', '.join(can)})")
            continue
        if not isinstance(v, str) or not RANK_PLACE_RX.match(v):
            out.append(f'instance {inst} rank_places.{k} must be "top", "with:<rank>" or "slot:<rank>", e.g. '
                       '"with:qxr"')
            continue
        if k in ov:
            out.append(both_set_words(d, inst, k, v, ov[k]))
        if v.startswith("slot:"):
            t = v[5:]
            if t == k or t not in can:
                out.append(f"instance {inst} rank_places.{k} {v}: name another x265 rank of this library's ladder "
                           f"({', '.join(x for x in can if x != k)})")
        if v.startswith("with:"):
            t = v[5:]
            if t == k or t not in can:
                out.append(f"instance {inst} rank_places.{k} {v}: name another x265 rank of this library's ladder "
                           f"({', '.join(x for x in can if x != k)})")
            elif t in places and not str(places[t]).startswith("slot:"):
                out.append(f"instance {inst} rank_places.{k} {v}: {t} is placed itself; place {k} with a rank that "
                           "keeps its own score")
    return out


# 1.1.1 (backlog 41): the owner's own styles, per library (instances.<lib>.styles, {"Name": {...}}). A style is one
# more profile copy beside Keep, Efficient and Lossless ("1080p · Cartoons"), built from Standard (the library's own
# ladder) or Efficient, with its own rank places ("places", as rank_places), its own scores ("scores", score keys of
# the library's ranks: its x265 ranks, the x264 tiers and the legacy labels) and its own until score ("until"). Its
# titles are listed in overlay.json under its name (the lists only add, as Keep and Efficient's do). The checks the
# library's own ladder keeps (tiered_score_invariants) run on every style's scores too.
STYLE_NAME_RX = re.compile(r"^[A-Z][A-Za-z0-9]{0,15}(?: [A-Za-z0-9]{1,15}){0,2}\Z")
STYLE_FROM = ("Standard", "Efficient")
STYLE_SPEC_KEYS = ("from", "places", "scores", "until")
STYLE_RESERVED = ("keep", "efficient", "lossless", "standard", "main")
MAX_STYLES = 8
# every style name a config loaded in this process has named: variant_of reads a profile "<base> · <style>" as a copy
# of <base> (a name stays once seen, so a page with a staged style and the live config agree on the copies)
STYLE_NAMES = set()


def styles_of(cfg):
    """{style name: spec} of a Managed library's styles ({} when none or not Managed)"""
    st = (cfg or {}).get("styles")
    if (cfg or {}).get("mode") != "tiered" or not isinstance(st, dict):
        return {}
    return {k: v for k, v in st.items() if isinstance(k, str) and not k.startswith("_") and isinstance(v, dict)}


def style_from(spec):
    return (spec or {}).get("from") or "Standard"


def _style_dict(spec, key):
    v = (spec or {}).get(key)
    return {k: x for k, x in v.items() if not str(k).startswith("_")} if isinstance(v, dict) else {}


def style_score_keys(d, ladder):
    """the score keys a style's "scores" may set: the library's x265 ranks, the x264 tiers and the legacy labels (not
    LEGACYREPLACE: its low score is the point of the label)"""
    tiers = set((d.get("x265_tiers") or {}))
    return [k for k in ladder or () if k in tiers] + [k for k in ("t1", "t2", "t3") if k in (d.get("scores") or {})] + \
        [k for k in (d.get("legacy_labels") or {}) if k != "legacyreplace" and k in (d.get("scores") or {})]


def style_cfg(cfg, spec):
    """the library's config as the style scores it: its places and scores laid on the library's own (a key the style
    sets one way leaves the library's other way), its until score as the library's, no styles of its own"""
    c = copy.deepcopy(cfg)
    c.pop("styles", None)
    places, scores = _style_dict(spec, "places"), _style_dict(spec, "scores")
    ov = {k: v for k, v in (c.get("score_overrides") or {}).items() if k not in places} \
        if isinstance(c.get("score_overrides"), dict) else {}
    rp = {k: v for k, v in (c.get("rank_places") or {}).items() if k not in scores} \
        if isinstance(c.get("rank_places"), dict) else {}
    ov.update(scores)
    rp.update(places)
    c["score_overrides"], c["rank_places"] = ov, rp
    if not rp:
        c.pop("rank_places")
    if isinstance(spec.get("until"), int) and not isinstance(spec.get("until"), bool):
        c["thresholds"] = dict(c.get("thresholds") or {}, cutoffFormatScore=spec["until"])
    return c


def style_errors(d, inst, cfg, ladder):
    """the config check of instances.<inst>.styles"""
    st = cfg.get("styles")
    if st is None:
        return []
    if cfg.get("mode") != "tiered":
        return [f"instance {inst} styles need a Managed (tiered) library; take them out or make it Managed"]
    if not isinstance(st, dict):
        return [f'instance {inst} styles must be {{"Style name": {{"from": "Standard" or "Efficient", "places": '
                f'{{...}}, "scores": {{...}}, "until": score}}}}']
    names = [k for k in st if not str(k).startswith("_")]
    out = []
    if len(names) > MAX_STYLES:
        out.append(f"instance {inst} has {len(names)} styles; at most {MAX_STYLES}")
    seen = set()
    keys = style_score_keys(d, ladder)
    for n in names:
        spec = st[n]
        if not isinstance(n, str) or not STYLE_NAME_RX.match(n) or n.lower() in STYLE_RESERVED:
            out.append(f"instance {inst} style {n!r}: a name of letters and digits starting with a capital, up to "
                       "three words (e.g. \"Cartoons\"), and not Keep, Efficient, Lossless or Standard")
            continue
        if n.lower() in seen:
            out.append(f"instance {inst} names style {n!r} twice")
        seen.add(n.lower())
        if not isinstance(spec, dict):
            out.append(f"instance {inst} style {n} must be an object")
            continue
        bad = sorted(k for k in spec if not str(k).startswith("_") and k not in STYLE_SPEC_KEYS)
        if bad:
            out.append(f"instance {inst} style {n} has unknown keys {bad} (it takes {', '.join(STYLE_SPEC_KEYS)})")
        if style_from(spec) not in STYLE_FROM:
            out.append(f'instance {inst} style {n} "from" must be "Standard" or "Efficient"')
        u = spec.get("until")
        if u is not None and (isinstance(u, bool) or not isinstance(u, int) or not 0 <= u <= 10000):
            out.append(f"instance {inst} style {n} until must be a whole number from 0 to 10000")
        sc = spec.get("scores")
        if sc is not None and not isinstance(sc, dict):
            out.append(f'instance {inst} style {n} scores must be {{"score key": whole number}}')
            sc = {}
        sc = _style_dict(spec, "scores")
        for k, v in sc.items():
            if k not in keys:
                out.append(f"instance {inst} style {n} scores.{k}: not a rank of this library (its ranks: "
                           f"{', '.join(keys)})")
            elif isinstance(v, bool) or not isinstance(v, int) or not -10000 <= v <= 10000:
                out.append(f"instance {inst} style {n} scores.{k} must be a whole number from -10000 to 10000")
        pl = spec.get("places")
        if pl is not None and not isinstance(pl, dict):
            out.append(f'instance {inst} style {n} places must be {{"rank": "top" or "with:<rank>"}}')
        both = sorted(set(sc) & set(_style_dict(spec, "places")))
        if both:
            out.append(f"instance {inst} style {n} sets {both} in both places and scores: keep one")
        elif isinstance(pl, dict):
            out += rank_place_errors(d, f"{inst} style {n}", dict(style_cfg(cfg, spec), mode="tiered"), ladder)
        if not sc and not _style_dict(spec, "places") and u is None:
            out.append(f"instance {inst} style {n} changes nothing: give it places, scores or an until score "
                       f"(a copy that only repeats {style_from(spec)} is {style_from(spec)} itself)")
    return out


def _int32(v):
    return -(1 << 31) <= v < (1 << 31)


def score_override_errors(d, inst, cfg):
    """an unknown score_overrides key (a format name on a tiered library, a typo) is never ignored without a word:
    the config stops loading and names the keys that work"""
    out = []
    if cfg.get("mode") == "ladder":
        sc = cfg.get("scores") or {}
        if not isinstance(sc, dict) or any(isinstance(v, bool) or not isinstance(v, int) or not _int32(v)
                                           for k, v in sc.items() if not str(k).startswith("_")):
            out.append(f'instance {inst} scores must be {{"tier": whole number}}')
        else:
            bad = sorted(k for k in sc if not k.startswith("_") and k not in (cfg.get("tiers") or []))
            if bad:
                out.append(f"instance {inst} scores names {bad}, not tiers of this library "
                           f"({', '.join(cfg.get('tiers') or [])})")
    ov = cfg.get("score_overrides")
    if ov is None or cfg.get("mode") == "protect":
        return out
    if not isinstance(ov, dict):
        return out + [f'instance {inst} score_overrides must be {{"score key": whole number}}']
    ov = {k: v for k, v in ov.items() if not k.startswith("_")}
    out += [f"instance {inst} score_overrides.{k} must be a whole number" for k, v in ov.items()
            if isinstance(v, bool) or not isinstance(v, int)]
    out += [f"instance {inst} score_overrides.{k} {v} is out of range (Radarr/Sonarr stores scores as 32-bit numbers)"
            for k, v in ov.items() if isinstance(v, int) and not isinstance(v, bool) and not _int32(v)]
    keys = score_override_keys(d, cfg)
    if keys is None:
        if ov:
            out.append(f'instance {inst} (mode {cfg.get("mode")}) takes its scores from "scores", not score_overrides')
        return out
    bad = sorted(set(ov) - set(keys))
    if bad:
        why = "".join(f" ({k}: {NOT_OVERRIDABLE[k]})" for k in bad if k in NOT_OVERRIDABLE)
        kind = ('score keys of data/tiers.json "scores", not format names' if cfg["mode"] == "tiered" else
                "language-guard score keys" + (" and the pack's format names" if cfg.get("pack") else ""))
        out.append(f"instance {inst} score_overrides names {bad}, which this library doesn't use{why}. Its keys are "
                   f"the {kind}: {', '.join(keys)}")
    return out


def pack_invariants(model, name, R, profiles):
    """the scoring promises a pack makes (data/tiers.json packs.<pack>.checks), on the effective scores"""
    cfg = model.inst(name)
    pk = model.d["packs"][R["pack"]]
    ch, S, th = pk.get("checks") or {}, R["scores"], R["thresholds"]
    mu, fails = th.get("minUpgradeFormatScore", 1), []
    own = set(cfg.get("score_overrides") or {})
    have = lambda names: [n for n in names if n in S]
    loose = lambda names: bool(own & set(names))          # the owner moved one of these on purpose: no ordering check
    grouped = {n for g in ch.get("exclusive", []) for n in g}
    stack = sum(max([S[n] for n in have(g)] + [0]) for g in ch.get("exclusive", [])) + \
        sum(max(v, 0) for n, v in S.items() if n in R["pack_cfs"] and n not in grouped)
    for e in pk["formats"]:
        n = e["name"]
        if e.get("role") == "block" and n in S and S[n] < 0 and stack + S[n] >= th.get("minFormatScore", 0):
            fails.append(f"{name}: '{n}' {S[n]} no longer blocks: the best bonus stack {stack} lifts it to the minimum score")
    tie = sum(max([S[n] for n in have(g)] + [0]) for g in ch.get("tie_breakers", []))
    tie_names = [n for g in ch.get("tie_breakers", []) for n in g]
    for lad in ch.get("ladders", []):
        lad = have(lad)
        if loose(lad + tie_names):
            continue
        for a, b in zip(lad, lad[1:]):
            if S[a] - S[b] < mu:
                fails.append(f"{name}: '{a}' -> '{b}' gap {S[a] - S[b]} is below minUpgradeFormatScore {mu}")
            if S[a] - S[b] <= tie:
                fails.append(f"{name}: tie-breakers (up to {tie}) can lift '{b}' over '{a}' ({S[a] - S[b]} apart)")
    for n in have(ch.get("below_upgrade", [])):
        if n not in own and S[n] >= mu:
            fails.append(f"{name}: '{n}' {S[n]} would re-download on its own (minUpgradeFormatScore {mu})")
    for n in have(ch.get("at_least_upgrade", [])):
        if n not in own and S[n] < mu:
            fails.append(f"{name}: '{n}' {S[n]} is below minUpgradeFormatScore {mu}, so it would never upgrade")
    for seq in ch.get("increasing", []):
        seq = have(seq)
        if not loose(seq) and any(S[b] - S[a] < mu for a, b in zip(seq, seq[1:])):
            fails.append(f"{name}: {seq} must rise by at least {mu} each step")
    for p in profiles:
        if any(fi["score"] for fi in p["formatItems"]):
            bad = {k: p.get(k) for k, v in th.items() if p.get(k) != v}
            if bad:
                fails.append(f"{name}: '{p['name']}' thresholds {bad} (pack wants {th})")
    return fails


SMALL265_CF = "Small x265 groups (Smallest files)"


def small265_list():
    """the shipped short list of x265 groups, for the page's words (data/tiers.json small265_groups)"""
    with open(os.path.join(TOOL_DIR, "data", "tiers.json"), encoding="utf-8") as fh:
        return json.load(fh)["small265_groups"]


# the one bonus of an x265 Bluray encode, in three formats of which a release has one at most: a tier encoder named anywhere,
# one whose name counts only at the end (1.2.5: one pattern for both lists had no room left), a trusted group
X265_BLURAY_CFS = ("x265 Bluray source", "x265 Bluray source (name at the end)", "x265 Bluray source (trusted group)")

UTR_FORM = r"\).?\[UTR]"        # after an encoder's name: QxR's form of a UTR re-post, "(... Tigole) [UTR]"


def tier_name_regex(d, n, utr=True):
    """the regex a tier's Group condition uses for one name. utr: an end-anchored name may be followed by UTR_FORM"""
    if n in d["risky_names"]:
        core = "(?-i:Kira)" if n == "Kira" else re.escape(n)
        # end of the release title, or of a FILE NAME (extension tolerated), or followed only by a public
        # tracker's tag ("-PiRaTeS[TGx]", "-Ghost[EZTVx.to].mkv", "-PiRaTeS EZTV"): those suffixes are common on
        # 1337x/EZTV/TGx titles and made end-anchored names miss real releases
        return r"(?<=[\s._[(-])" + core + (f"(?:{UTR_FORM})?" if utr else "") + r"[\])\s]*" + d["regex"]["tracker_suffix"] + \
            d["regex"]["ext"] + r"[\])\s.]*$"
    return r"\b" + re.escape(n) + r"\b"


def shipped_thresholds(d, app):
    """the score thresholds a Managed library gets from the tier data when its config sets none (a copy): one set for both
    apps, with Radarr's own laid over it (thresholds_radarr: movies stop between QxR and Sartre, so a QxR file can
    still be replaced by its Bluray, Sartre, SEV or Prof)"""
    th = dict((d or {}).get("thresholds") or {})
    if app == "radarr":
        th.update((d or {}).get("thresholds_radarr") or {})
    return th


class Builder:
    """Builds the desired custom formats, scores and profile settings for one instance. Pure: no I/O."""

    def __init__(self, model, name, cfg=None):
        self.m, self.name = model, name
        self.cfg = cfg if cfg is not None else model.inst(name)
        if self.cfg is None:
            die(f"instance {name} is not in the config")
        self.app = self.cfg["app"]
        # the library's own tier data: the owner's moves for this library only laid on (rank-moves.json schema 2)
        d_for = getattr(model, "d_for", None)
        self.d = d_for(name) if d_for and cfg is None else model.d
        self.kept = {}                   # answers that depend on config and rank data alone (_keep): never change those after

    def _keep(self, key, make):
        """make()'s answer, worked out once in this Builder (1.3.0, P8-2). The caller hands out a copy"""
        if key not in self.kept:
            self.kept[key] = make()
        return self.kept[key]

    def season_pack_types(self):
        """decisions.season_pack_release_types for this library. Sonarr 4 has no release type 4 (multi-season pack,
        added in v5) and its validator refuses a format that names it ("Invalid release type condition value: 4"),
        so a live Sonarr below 5 gets the list without it (apply failed part-way on a fleet of v4 and v5)."""
        types = list(self.m.dec.get("season_pack_release_types", [3]))
        ver = (getattr(self.m, "live_versions", None) or {}).get(self.name)
        try:
            major = int(str(ver or "").split(".")[0])
        except ValueError:
            major = None
        if self.app == "sonarr" and major is not None and major < 5 and 4 in types:
            types = [t for t in types if t != 4] or [3]
        return types

    # -- regex helpers
    def name_regex(self, n):
        return tier_name_regex(self.d, n, n.lower() in self.utr_named())

    def names_regex(self, names, compact=False):
        """one alternation for a tier's names. The end-anchored (risky) names share ONE anchor + tracker-suffix tail,
        instead of one copy each: same matches as per-name alternatives, a fraction of the length (the
        per-name form pushed six Group regexes past the 900-character chunk limit the exports keep for importers).
        compact: the plain names share one pair of word boundaries too, \b(?:A|B)\b (the same matches as \bA\b|\bB\b),
        for the one list that spans every tier (x265 Bluray source)"""
        plain = [r"\b" + re.escape(n) + r"\b" for n in names if n not in self.d["risky_names"]]
        if compact and plain:
            plain = [r"\b(?:" + "|".join(re.escape(n) for n in names if n not in self.d["risky_names"]) + r")\b"]
        risky = [n for n in names if n in self.d["risky_names"]]
        # 1.2.5: "(... Ghost) [UTR]" names its encoder too, for the encoders whose rank keeps such re-posts
        keep = self.utr_named() if risky else ()
        utr, other = [n for n in risky if n.lower() in keep], [n for n in risky if n.lower() not in keep]
        core = "|".join(([self._utr_names(utr) + f"(?:{UTR_FORM})?"] if utr else []) + ([self._utr_names(other)[3:-1]] if other else []))
        alts = plain + ([r"(?<=[\s._[(-])(?:" + core + r")[\])\s]*" + self.d["regex"]["tracker_suffix"] +
                         self.d["regex"]["ext"] + r"[\])\s.]*$"] if risky else [])
        return "(?:" + "|".join(alts) + ")"

    def utr_repost_regex(self, names):
        """a UTR re-post naming one of `names` as its encoder, QxR's way: the name closes the quality brackets and the
        [UTR] tag follows ("21 Jump Street 2012 (1080p Bluray x265 HEVC 10bit AAC 5.1 Tigole) [UTR]")"""
        return r"\b" + self._utr_names(names) + UTR_FORM

    @staticmethod
    def _utr_names(names):
        return "(?:" + "|".join("(?-i:Kira)" if n == "Kira" else re.escape(n) for n in names) + ")"

    def utr_exclusion_regex(self, names, compact=False, own=None):
        """what a tier that keeps encoder re-posts refuses: a title naming one of its encoders with UTR anywhere but in
        the encoder's own "(... Name) [UTR]" form ("REUP ... Tigole-UTR"). The arr tests a title condition against the
        file's scene name and its file name separately, and a renamed file ("21 Jump Street (2012)
        [Bluray-1080p][x265]-UTR.mkv") names no encoder: so the encoder's name must be in the same string as UTR, or
        that file name would refuse the scene name's tier and leave the file with no rank at all.
        own: the whole list when `names` is a part of it, so the encoder's own form counts whichever part its name is in"""
        # 1.1.1: "names one of" in the Group condition's own form, so a risky name that is only a title word ("A Ghost
        # Story", "Kung Fu Panda") is not an encoder: with the list split in parts, that word's part refused the
        # re-post of an encoder in another part ("A Ghost Story ... Tigole) [UTR]" lost x265 Bluray source)
        return r"^(?=.*" + self.names_regex(names, compact) + r")(?!.*" + self.utr_repost_regex(own or names) + r").*\bUTR\b"

    def utr_parts(self, names, compact=False):
        """[(names of one part, the names whose own form lets a title pass there)] for utr_exclusion_regex. Each part refuses
        only a title naming one of its own encoders, and lets the own form of every encoder of the list pass, so the parts
        together refuse the same wherever the list breaks (1.3.0, 129: with two names side by side, "(... Ghost Celdra)
        [UTR]", it depended on the break). In a long list the end-anchored names are parts of their own, with their own
        forms alone: their anchor leaves no room, and a title that ends in such a form is that encoder's re-post"""
        fits = max(850, len(self.utr_exclusion_regex(names[:1], compact, names)) + 250)
        if len(self.utr_exclusion_regex(names, compact)) <= fits:
            return [(names, names)]
        out = []
        plain, risky = self.split_risky(names)
        for some, own in ((plain, names), (risky, risky)):
            cur = []
            for nm in some:
                if cur and len(self.utr_exclusion_regex(cur + [nm], compact, own)) > fits:
                    out.append((cur, own))
                    cur = []
                cur.append(nm)
            if cur:
                out.append((cur, own))
        return out

    def group_regex(self, g):
        # Radarr and Sonarr store "x265-10bit-HDS" as group "10bit-HDS" (checked live with /parse)
        return "^(?:10bit-|8bit-)?(" + self.d["group_aliases"].get(g, re.escape(g)) + ")$"

    def tier_specs(self, names, season_pack=False, exclude=(), source=None, require_text=None, not_source=None,
                   compact=False, utr_form=True, utr_names=None):
        app = self.app
        out = [spec("x265/HEVC", "ReleaseTitleSpecification", self.m.rx("x265"), required=True),
               spec("Not HDR/DV", "ReleaseTitleSpecification", self.m.rx("hdr"), negate=True, required=True),
               spec("Not 2160p", "ResolutionSpecification", 2160, negate=True, required=True)]
        if require_text:
            out.append(spec("x265 encode", "ReleaseTitleSpecification", require_text, required=True))
        if source == "bluray":
            out.append(spec("BLURAY", "SourceSpecification", SRC[app]["bluray"], required=True))
        elif source == "web":
            out += [spec("WEBDL", "SourceSpecification", SRC[app]["webdl"]),
                    spec("WEBRIP", "SourceSpecification", SRC[app]["webrip"])]
        if not_source:
            out.append(spec("Not " + not_source.upper(), "SourceSpecification", SRC[app][not_source],
                            negate=True, required=True))
        if names:
            out.append(spec("Group", "ReleaseTitleSpecification",
                            self.names_regex(names, compact), required=True))
        for x in exclude:
            un = names if utr_names is None else utr_names
            if x == "UTR" and un and utr_form:
                # a UTR re-post that names its encoder the way QxR does, "(... Tigole) [UTR]", is that encoder's
                # file: it scores as the encoder's tier. Any other UTR title ("... Tigole-UTR", a REUP) stays fallback.
                # A long name list (x265 Bluray source) is split so no regex passes the importers' length limit
                chunks = self.utr_parts(list(un), compact)
                for i, (ch, own) in enumerate(chunks):
                    out.append(spec("Not UTR" + (f" ({i + 1})" if len(chunks) > 1 else ""), "ReleaseTitleSpecification",
                                    self.utr_exclusion_regex(ch, compact, own), negate=True, required=True))
                continue
            out.append(spec("Not " + x, "ReleaseTitleSpecification", r"\b" + re.escape(x) + r"\b",
                            negate=True, required=True))
        if season_pack:
            types = self.season_pack_types()
            if len(types) == 1:
                out.append(spec("Season pack", "ReleaseTypeSpecification", types[0], required=True))
            else:
                out += [spec(f"Season pack {t}", "ReleaseTypeSpecification", t) for t in types]
        return out

    def require_x264(self):
        return bool(self.m.decision("require_x264_text"))

    def small265_groups(self):
        """the last-resort groups whose x265 encodes score small265. One the owner moved to a rank or a block has that alone"""
        soft = {g.lower() for g in self.d["lq_soft"]}
        return [g for g in self.d.get("small265_groups") or [] if g.lower() in soft]

    def not_newer_codec(self):
        """1.2.5: what every x264 rank and size rule asks for. x264 needs no text of its own in the name (require_x264), so an
        AV1 or VVC release of a listed x264 group got that group's rank instead of the last-resort score"""
        return [spec(f"Not {word}", "ReleaseTitleSpecification", self.m.rx(k), negate=True, required=True)
                for word, k in (("x265", "x265"), ("AV1", "av1"), ("VVC", "vvc"))]

    def group_tier_specs(self, kind, groups, not_x265=False, x264_text=False):
        src = SRC[self.app]
        if kind == "web":
            out = [spec("WEBDL", "SourceSpecification", src["webdl"]), spec("WEBRIP", "SourceSpecification", src["webrip"])]
        else:
            out = []
        if not_x265:
            out += self.not_newer_codec()
        if x264_text:
            out.append(spec("x264", "ReleaseTitleSpecification", self.m.rx("x264"), required=True))
        seen = set()
        for g in groups:
            if g.lower() in seen:
                continue
            seen.add(g.lower())
            out.append(spec(g, "ReleaseGroupSpecification", self.group_regex(g)))
        return out

    def group_lists(self):
        g = self.d["x264_groups"]
        demoted = {x.lower() for x in g["demoted"]}
        out, seen = {}, set()
        for t in ("t1", "t2", "t3"):
            out[t] = []
            for lst in self.d["x264_tier_build"][self.app][t]:
                for x in g[lst]:
                    if x.lower() not in seen and x.lower() not in demoted:
                        seen.add(x.lower())
                        out[t].append(x)
        return out

    def x265_names(self):
        return {n.lower() for t in self.d["x265_tiers"].values() for n in t["names"]}

    def trusted265_groups(self):
        return list(self._keep("trusted265", self._trusted265_groups))

    def _trusted265_groups(self):
        g = self.d["x264_groups"]
        # extra_t2 (scene Bluray x264 groups) never joined the trusted-HEVC tier: their x265 is unvetted
        no = {x.lower() for k in ("extra_t3", "asian1", "asian2", "asian3", "no_trusted265_extra", "extra_t2")
              for x in g[k]}
        lq = {x.lower() for x in self.d["lq_groups"] + self.d["lq_soft"]}
        named = self.x265_names()
        out = []
        for t, gs in self.group_lists().items():
            out += [x for x in gs if x.lower() not in named and x.lower() not in lq and x.lower() not in no]
        return out

    # -- tiers in use
    def ladder(self):
        if self.cfg["mode"] == "ladder":
            return list(self.cfg["tiers"])
        lad = list(self.m.c["ladders"][self.cfg["ladder"]])
        if self.hevc_untouched() and "tigole" in lad:
            lad.insert(lad.index("tigole") + 1, "hone_bluray")
        return lad

    def hevc_untouched(self):
        return self.cfg["mode"] == "tiered" and bool(self.m.decision("hevc_webdl_untouched"))

    def untouched_title_rx(self):
        """a WEB-DL title that says H.265/HEVC: what the untouched format takes (by title, for the negated spec)"""
        return r"^(?=.*\bWEB(?:[ ._-]?DL)?\b)(?=.*(?:" + self.m.rx("h265_text") + "))"

    def untouched_excluded_names(self):
        """the x265 tier names the untouched format yields to: every ladder tier that can match a WEB-DL (HONE's
        not-WEB-DL tier can't), so "(WEB-DL H.265 Tigole)-NTb" is Tier 6 once, never Tier 6 and untouched"""
        out = []
        for t in self.ladder():
            td = self.tier_def(t)
            if t in ("trusted265", "fallback") or td.get("source") == "bluray" or td.get("not_source") == "webdl":
                continue
            out += self.tier_names_of(t)
        return list(dict.fromkeys(out))

    def tier_def(self, t):
        if self.cfg["mode"] == "ladder":
            return dict(self.d["cartoon_tiers"][t])
        if t == "hone_bluray":
            # with hevc_webdl_untouched on, HONE's WEB-DL HEVC is the untouched format's; any other source stays Tier 6
            return {"cf": "x265 Tier 6 (HONE, not WEB-DL)", "names": ["HONE"], "not_source": "webdl", "exclude": ["UTR"]}
        td = dict(self.d["x265_tiers"][t])
        if t == "tigole" and self.hevc_untouched():
            td["names"] = [n for n in td["names"] if n != "HONE"]
        return td

    def scores(self):
        s = dict(self.d["scores"])
        if self.app == "radarr" and "x265br_radarr" in s:
            s["x265br"] = s["x265br_radarr"]     # movies: a same-tier Bluray encode must upgrade the WEB one
        if self.cfg["mode"] == "ladder":
            s.update(self.cfg.get("scores", {}))
        else:
            s.update(self.cfg.get("score_overrides", {}))
            self._place_ranks(s)
            s["hone_bluray"] = s["tigole"]
            s["hevc_webdl_untouched"] = self.m.decision("hevc_webdl_untouched", "score", s["hevc_webdl_untouched"])
        return s

    def until_score(self):
        """the library's until score (cutoffFormatScore): the data's, or its own thresholds'"""
        th = shipped_thresholds(self.d, self.app) if self.cfg.get("mode") == "tiered" else {}
        th.update(self.cfg.get("thresholds") or {})
        v = th.get("cutoffFormatScore")
        return v if isinstance(v, int) and not isinstance(v, bool) else None

    def _place_ranks(self, s):
        """1.1.1: the library's rank places (rank_places) into its scores s, in place. "slot:K" (1.1.2) takes K's
        default score, first, so a rank placed "with" one in another's slot follows it; "with:K" takes K's score
        (K's own override included); "top" goes over every other x265 rank and the owner's own ranks by the tier gap,
        and never under the until score, so a file of it is never replaced"""
        places = rank_places_of(self.cfg)
        if not places:
            return
        lad = placeable_ranks(self.d, self.ladder())
        dflt = self.d.get("scores") or {}
        for k, v in places.items():
            if v.startswith("slot:") and k in lad and v[5:] in lad and isinstance(dflt.get(v[5:]), int):
                s[k] = dflt[v[5:]]
        for k, v in places.items():
            if v.startswith("with:") and k in lad and v[5:] in s:
                s[k] = s[v[5:]]
        top = [k for k, v in places.items() if v == RANK_PLACE_TOP and k in lad]
        if top:
            others = [s[t] for t in lad if t not in top and isinstance(s.get(t), int)]
            others += [ct.get("score") for ct in self.cfg.get("custom_tiers") or []
                       if isinstance(ct, dict) and isinstance(ct.get("score"), int)]
            v = max(others + [0]) + X265_TIER_GAP
            cut = self.until_score()
            if isinstance(cut, int) and cut > v:
                v = cut
            for k in top:
                s[k] = v

    def tier_names_of(self, t):
        return self.cfg.get("tier_names", {}).get(t, self.tier_def(t)["names"]) + \
            self.cfg.get("extra_names", {}).get(t, [])

    def other_tier_names(self):
        """{tier: names its title must NOT carry}, so a title naming two tiers' groups scores as one tier, not both.
        QxR is a release tag its encoders put next to their own name ("... TAoE QxR", "Tigole [QxR]"): a title that
        also names another tier's encoder scores as that encoder's tier. Between any other two tiers the higher one
        wins. The trusted-HEVC tier is matched by release group, so it takes part through trusted_group_excluders():
        here it only excludes the names above it ("... Tigole)-NTb" is Tier 6). The fallback tier (UTR) keeps its own
        rule: the tiers above exclude UTR, so a UTR re-upload is fallback, unless it names its encoder QxR's way,
        "(... Tigole) [UTR]" (utr_repost_regex): then it scores as that encoder's tier."""
        lad = [t for t in self.ladder() if t != "fallback"]
        names = {t: [] if t == "trusted265" else self.tier_names_of(t) for t in lad}
        out = {}
        for i, t in enumerate(lad):
            own = {n.lower() for n in names[t]}
            pool = lad if t == "qxr" else [u for u in lad[:i] if u != "qxr"]
            ex = []
            for u in pool:
                if u != t:
                    ex += [n for n in names[u] if n.lower() not in own]
            ex = list(dict.fromkeys(ex))
            if ex:
                out[t] = ex
        return out

    def trusted_group_excluders(self):
        """the tiers that must not score a trusted group's release, so it counts once, as Tier 7: QxR (a tag that
        yields to the encoder's own group) and every tier below Tier 7. By release group, never by title words: the
        trusted groups include names like END, DEEP and LAZY."""
        lad = [t for t in self.ladder() if t != "fallback"]
        if "trusted265" not in lad or not self.trusted265_groups():
            return set()
        i = lad.index("trusted265")
        return {t for t in lad[i + 1:]} | ({"qxr"} if "qxr" in lad[:i] else set())

    def group_alt(self, names):
        """one ReleaseGroupSpecification value for a set of group names (aliases kept), case-insensitive"""
        return "^(" + "|".join(self.d["group_aliases"].get(x, re.escape(x))
                               for x in sorted(names, key=lambda x: (x.lower(), x))) + ")$"

    def fallback_excludes(self):
        """the tiers that don't exclude UTR themselves (MeGusta): a "MeGusta-UTR" pack then scores MeGusta once,
        not MeGusta and fallback"""
        fb = {n.lower() for n in self.tier_names_of("fallback")} if "fallback" in self.ladder() else set()
        out = []
        for t in self.ladder():
            if t in ("fallback", "trusted265"):
                continue
            if fb and not fb <= {x.lower() for x in self.tier_def(t).get("exclude", ())}:
                out += [n for n in self.tier_names_of(t) if n.lower() not in fb]
        return list(dict.fromkeys(out))

    def keeps_utr_reposts(self, t):
        """does tier t score its encoders' "(... Name) [UTR]" re-posts? A named tier that excludes UTR and takes any
        source: one bound to a source (Sartre Bluray, PiRaTeS/Sartre WEB, HONE not WEB-DL) would leave a re-post from
        another source with no rank, so its re-posts stay fallback"""
        td = self.tier_def(t)
        return t not in ("fallback", "trusted265") and "UTR" in td.get("exclude", ()) and \
            not td.get("source") and not td.get("not_source")

    def utr_encoder_names(self):
        """the names of the ladder tiers that score an encoder's own "(... Name) [UTR]" re-post (keeps_utr_reposts):
        the fallback format yields to them. A name also in a tier that doesn't (Sartre) is left out"""
        return list(self._keep("utr_encoders", self._utr_encoder_names))

    def _utr_encoder_names(self):
        keep, drop = [], set()
        for t in self.ladder():
            if t == "fallback":
                continue
            if self.keeps_utr_reposts(t):
                keep += self.tier_names_of(t)
            else:
                drop |= {n.lower() for n in self.tier_names_of(t)} if t != "trusted265" else set()
        return [n for n in dict.fromkeys(keep) if n.lower() not in drop]

    def utr_named(self):
        """the names (lowercase) whose "(... Name) [UTR]" is the encoder's own: utr_encoder_names, and the tiers of any
        source that never refuse UTR (Prof, SEV)"""
        return set(self._keep("utr_named", self._utr_named))

    def _utr_named(self):
        return {n.lower() for n in self.utr_encoder_names()} | {
            n.lower() for t in self.ladder() if t not in ("fallback", "trusted265") and not self.tier_def(t).get("source")
            and "UTR" not in self.tier_def(t).get("exclude", ()) for n in self.tier_names_of(t)}

    def x265br_names(self):
        """the x265 tier names whose Bluray encode earns the "x265 Bluray source" bonus, matched in the title as the
        tiers are. The trusted HEVC groups are not here: they are matched by release group, in their own format
        (their names include END, DEEP, SALT and the like, which are title words)"""
        names = []
        for t in self.ladder():
            if t == "fallback" or self.tier_def(t).get("source") == "web":
                continue
            names += self.cfg.get("tier_names", {}).get(t, self.tier_def(t)["names"]) + \
                self.cfg.get("extra_names", {}).get(t, [])
        return list(dict.fromkeys(names))

    def split_risky(self, names):
        """(the names that count anywhere in a title, those that count only at its end)"""
        return [n for n in names if n not in self.d["risky_names"]], [n for n in names if n in self.d["risky_names"]]

    def large264_formats(self):
        lims = self.d["large264"][self.app]
        x264_text = self.require_x264()
        common = [size_spec("Large", lims["min"], lims["max"]),
                  spec("1080p", "ResolutionSpecification", 1080, required=True),
                  spec("Not x265", "ReleaseTitleSpecification", self.m.rx("x265"), negate=True, required=True)]
        if self.app == "radarr":
            common.append(spec("Not REMUX", "QualityModifierSpecification", 5, negate=True, required=True))
        else:
            # Sonarr's size condition sees a season pack's TOTAL size: packs are never "large x264 files"
            common += [spec("Not a season pack", "ReleaseTitleSpecification", self.m.rx("season_pack_title"),
                            negate=True, required=True),
                       # Sonarr gives a remux the source BlurayRaw (7): a big AVC remux is not a "large x264 file"
                       spec("Not REMUX", "SourceSpecification", 7, negate=True, required=True)]
        S = self.scores()
        out = [("Large x264 (legacy import)", common + [spec("LEGACY264", "ReleaseGroupSpecification", "^(LEGACY264)$",
                                                           required=True)], S["legacy264"])]
        known = self.x264_known_groups()
        tx = [spec("x264", "ReleaseTitleSpecification", self.m.rx("x264"), required=True)] if x264_text else []
        # 1.0.9: with the file marker on, the two rescue formats are file-only (a file you own keeps Large; a release
        # of an unknown group is ranked by the size rules instead). The legacy import needs none: LEGACY264 only
        # exists in file names
        file_only = [self.file_marker_spec()] if file_marker_on(self.cfg) else []

        # the Bluray tie-breaker goes with the rescue: never on a listed group (its tier score stands) or another
        # legacy label; a legacy import keeps it (its Large score is its own, "Large x264 (legacy import)")
        out.append(("Large x264 Bluray source",
                    common + tx + [spec("BLURAY", "SourceSpecification", SRC[self.app]["bluray"], required=True),
                                   spec("Named group", "ReleaseGroupSpecification", r".", required=True),
                                   spec("Not a listed group", "ReleaseGroupSpecification",
                                        self.group_alt(known - {"LEGACY264"}), negate=True, required=True)]
                    + file_only,
                    S["large264"] - S["large264br"]))
        out.append(("Large x264 (other group)",
                    common + [spec("x264", "ReleaseTitleSpecification", self.m.rx("x264"), required=True),
                              spec("Named group", "ReleaseGroupSpecification", r".", required=True),
                              self.not_listed_spec()] + file_only, 0))
        return [(n, sp, S["large264"] - base) for n, sp, base in out]

    def x264_known_groups(self):
        """the groups the Large x264 rescue and the unknown-group lift leave alone: every legacy label (LEGACY264,
        …HQ, …LO, LEGACY265, LEGACYREPLACE scores as its own format), the x265 tier names, the LQ lists, the listed
        x264 groups (they keep their tier score) and the groups in the owner's own ranks (they keep that rank's)"""
        lists = self.group_lists()
        known = {tag for _, tag in self.d["legacy_labels"].values()} \
            | {n for t in self.d["x265_tiers"].values() for n in t["names"]} \
            | set(self.d["lq_groups"]) | set(self.d["lq_soft"])
        for g in ("t1", "t2", "t3"):
            known |= set(lists[g])
        known |= {g for ct in self.custom_tiers() for g in ct["groups"]}
        return known

    def not_listed_spec(self):
        """"Not a listed group": Large x264 (other group)'s condition, the same one the unknown-group lift uses"""
        return spec("Not a listed group", "ReleaseGroupSpecification", self.group_alt(self.x264_known_groups()),
                    negate=True, required=True)

    def file_marker_spec(self, negate=False):
        """the file marker: the title ends in a media extension. A file's name does; a release title never does (the
        arr strips that extension before it parses a release), so negated it means "a release, not a file on disk\""""
        if negate:
            return spec("Not a file on disk", "ReleaseTitleSpecification", self.m.rx("file_on_disk"), negate=True,
                        required=True)
        return spec(FILE_MARKER_CF, "ReleaseTitleSpecification", self.m.rx("file_on_disk"), required=True)

    def listed_x264_groups(self):
        """the x264 groups the size rules count as listed: Tier 1-3 and the groups of the owner's own ranks that can
        be x264 (codec x264 or any)"""
        lists = self.group_lists()
        out = lists["t1"] + lists["t2"] + lists["t3"]
        out += [g for ct in self.custom_tiers() if ct.get("codec", "any") in ("x264", "any") for g in ct["groups"]]
        return list(dict.fromkeys(out))

    def x264_size_formats(self, with_lift=True):
        """[(format name, conditions, score)] for the 1.0.9 x264 size rules (data/tiers.json x264_size): the Bluray
        size bands of a named group's 1080p x264 release (a listed group's only when with_lift is False: then no Large
        keeps an unknown group's file; a season pack's band is always a listed group's only) (release-only, a sweet spot: never higher for bigger), the
        one lift for an unknown group's big x264 Bluray release (release-only; with_lift False when the instance
        has large264 off), "x264 kept" for a listed group's file on disk or repack release, and the top service bonus
        back for a listed x264 WEB file whose name lost its service tag. Built only with the file marker on"""
        app, m, S = self.app, self.m, self.scores()
        lims = self.d["x264_size"][app]
        src = SRC[app]
        x264_text = [spec("x264", "ReleaseTitleSpecification", m.rx("x264"), required=True)] \
            if self.require_x264() else []
        enc = [spec("1080p", "ResolutionSpecification", 1080, required=True),
               *self.not_newer_codec()]
        not_remux = [spec("Not REMUX", "QualityModifierSpecification", 5, negate=True, required=True)] \
            if app == "radarr" else [spec("Not REMUX", "SourceSpecification", 7, negate=True, required=True)]
        bluray = [spec("BLURAY", "SourceSpecification", src["bluray"], required=True)]
        # Sonarr's size condition sees a season pack's TOTAL size: packs get no size rule
        no_pack = [spec("Not a season pack", "ReleaseTitleSpecification", m.rx("season_pack_title"), negate=True,
                        required=True)] if app == "sonarr" else []
        listed = spec("Listed x264 group", "ReleaseGroupSpecification", self.group_alt(self.listed_x264_groups()),
                      required=True)
        named = spec("Named group", "ReleaseGroupSpecification", r".", required=True)
        tags = sorted({tag for _, tag in self.d["legacy_labels"].values()})
        not_label = spec("Not a legacy label", "ReleaseGroupSpecification", "^(" + "|".join(tags) + ")$",
                         negate=True, required=True)
        not_file = self.file_marker_spec(negate=True)
        not_repack = spec("Not a repack", "ReleaseTitleSpecification", m.rx("repack_any"), negate=True, required=True)
        # who gets a band: any named non-legacy group while Large keeps an unknown group's big file; with large264 off
        # nothing gives an unknown group's FILE its band back, so the bands go to listed groups only (no self-loop)
        who = [named, not_label] if with_lift else [listed]
        out = []
        for band in ("small", "sweet", "big"):
            lo, hi = lims[band]
            out.append((X264_SIZE_CF[band], enc + x264_text + bluray + not_remux + no_pack +
                        [size_spec("Size", lo, hi)] + who + [not_file, not_repack],
                        S["x264_size_" + band]))
        # 1.1.0 (26): past the big band a little lower, so two offers that score the same otherwise go to the smaller
        # one. Releases only, like every band; on Sonarr not a multi-episode release (S01E01E02 at 11 GiB is 5.5 an
        # episode)
        lo, hi = lims["too_big"]
        multi = [spec("Not multi-episode", "ReleaseTitleSpecification", m.rx("multi_episode"), negate=True,
                      required=True)] if app == "sonarr" else []
        out.append((X264_TOO_BIG_CF, enc + x264_text + bluray + not_remux + no_pack + multi +
                    [size_spec("Size", lo, hi)] + who + [not_file, not_repack], S["x264_size_too_big"]))
        # 1.1.1 (26): and lower again past far_too_big[0] (movies 30 GiB, episodes 13), the same conditions
        if "far_too_big" in lims:
            lo, hi = lims["far_too_big"]
            out.append((X264_FAR_TOO_BIG_CF, enc + x264_text + bluray + not_remux + no_pack + multi +
                        [size_spec("Size", lo, hi)] + who + [not_file, not_repack], S["x264_size_far_too_big"]))
        if app == "sonarr":
            # 1.1.0 (23): a season pack gets one band for the whole pack (Size sees its total), the sweet spot's
            # conditions with "a season pack" for "not a season pack" and a floor for the whole pack instead of the
            # per-episode bands. A higher tier's pack can replace a listed episode file by tier alone (the owner's
            # stated exception to I1, packs only; x264_size_invariants). 1.2.5 narrows it: listed groups only. An unknown
            # group's episode files lose the band (no 'x264 kept'), so two such packs replaced each other in turn
            pack_spec = spec("Season pack", "ReleaseTitleSpecification", m.rx("season_pack_title"), required=True)
            lo, hi = lims["pack"]
            out.append((X264_PACK_CF, enc + x264_text + bluray + not_remux +
                        [pack_spec, size_spec("Size", lo, hi), listed, not_file, not_repack], S["x264_size_pack"]))
            # 1.1.1 (23): Sonarr hands a format the pack's whole size (Release.Size; no episode count, no runtime),
            # so the per-episode bands can't apply. Past pack[1] (24 episodes at the sweet spot's top) no season of
            # up to 24 episodes is in the sweet spot, and past pack_too_big[0] (24 at the big band's top) every one
            # is too big: those packs get the big and too-big bands. One season only: a multi-season pack's episode
            # count is anyone's guess, so past pack[1] it gets no band
            one = [spec("Not a multi-season pack", "ReleaseTitleSpecification", m.rx("multi_season"), negate=True,
                        required=True)]
            for key, cf, sc in (("pack_big", X264_PACK_BIG_CF, "x264_size_big"),
                                ("pack_too_big", X264_PACK_TOO_BIG_CF, "x264_size_too_big")):
                if key in lims:
                    lo, hi = lims[key]
                    out.append((cf, enc + x264_text + bluray + not_remux + [pack_spec] + one +
                                [size_spec("Size", lo, hi), listed, not_file, not_repack], S[sc]))
        if with_lift:
            lo, hi = lims["lift"]
            out.append((X264_LIFT_CF, enc + [spec("x264", "ReleaseTitleSpecification", m.rx("x264"), required=True)]
                        + bluray + not_remux + no_pack +
                        [size_spec("Size", lo, hi), named, self.not_listed_spec(), not_file], S["unknown_x264_lift"]))
            # 1.1.0 (24): the same lift's shape for an unknown group's big x264 WEB-DL, never Hulu (its own penalty
            # stays) and never a WEBRip. The range starts above the Large size like the Bluray lift (I6): the file
            # it becomes scores Large x264, so the release never scores over its own file (no re-grab loop)
            lo, hi = lims["web_lift"]
            hulu = next(rx for k, rx, _only in self.d["streaming"] if k.upper() == "HULU")
            out.append((X264_WEB_LIFT_CF, enc + [spec("x264", "ReleaseTitleSpecification", m.rx("x264"), required=True)]
                        + [spec("WEBDL", "SourceSpecification", src["webdl"], required=True)] + not_remux + no_pack +
                        [size_spec("Size", lo, hi), named, self.not_listed_spec(), not_file,
                         spec("Not Hulu", "ReleaseTitleSpecification", hulu, negate=True, required=True)],
                        S["unknown_x264_web_lift"]))
            # 1.1.1 (24): the same for a WEBRip (its own range, under the WEB-DL lift: a WEBRip is a re-encode).
            # Large x264 (other group) takes any source, so the file it becomes scores Large x264 too (I6)
            lo, hi = lims.get("webrip_lift") or lims["web_lift"]
            out.append((X264_WEBRIP_LIFT_CF, enc + [spec("x264", "ReleaseTitleSpecification", m.rx("x264"),
                                                         required=True)]
                        + [spec("WEBRIP", "SourceSpecification", src["webrip"], required=True)] + not_remux + no_pack +
                        [size_spec("Size", lo, hi), named, self.not_listed_spec(), not_file,
                         spec("Not Hulu", "ReleaseTitleSpecification", hulu, negate=True, required=True)],
                        S["unknown_x264_webrip_lift"]))
        # one condition: a file on disk OR a repack/proper/rerip release (the arr ORs the ReleaseTitle conditions that
        # are not required, so both sides sit in one regex)
        kept_rx = "(?:" + m.rx("file_on_disk") + ")|" + m.rx("repack_any")
        out.append((X264_KEPT_CF, enc + x264_text + not_remux +
                    [listed, spec("File on disk or a repack", "ReleaseTitleSpecification", kept_rx, required=True)],
                    S["x264_size_sweet"]))
        # every service's tag, whichever app it is ranked in: a name with any of them keeps its own service bonus
        svc_rx = "(?:" + "|".join(rx for _nm, rx, _only in self.d["streaming"]) + ")"
        out.append((X264_KEPT_WEB_CF, [self.file_marker_spec()] + enc + x264_text +
                    [spec("WEBDL", "SourceSpecification", src["webdl"]),
                     spec("WEBRIP", "SourceSpecification", src["webrip"]), listed,
                     spec("No streaming service tag", "ReleaseTitleSpecification", svc_rx, negate=True,
                          required=True)],
                    S["streaming_top"]))
        return out

    def custom_tiers(self):
        """the library's own ranks (custom_tiers), as the config has them; [] when none or not a Managed library"""
        cts = self.cfg.get("custom_tiers") if self.cfg.get("mode") == "tiered" else None
        return [ct for ct in cts if isinstance(ct, dict)] if isinstance(cts, list) else []

    def custom_tier_refusal(self, groups):
        """why these groups can't go in one of the owner's own ranks in this library, in words, or None: a group the
        library's rank data still ranks (it would score two ranks at once) or a legacy label (it has its own place)"""
        tags = {tag.lower() for _, tag in self.d["legacy_labels"].values()}
        for g in groups:
            if g.lower() in tags:
                return (f"{g} is a legacy label: place it with Rank it like on Ranks → Legacy labels, not in a rank "
                        "of your own")
            pos = rank_positions(self.d, g)
            if pos:
                return (f"{g} is still ranked in {self.name} ({', '.join(pos)}): move it out first (What if → no "
                        "rank, in this library only), or the Organize page's form does it for you")
        return None

    def custom_tier_formats(self):
        """[(format name, conditions, score)] for the library's own ranks. A group its rank data still ranks, or a
        legacy label, stops the build in words (fail closed: never a file scoring two ranks)"""
        out = []
        for ct in self.custom_tiers():
            why = self.custom_tier_refusal(ct["groups"])
            if why:
                die(f"config: instance {self.name} custom_tiers '{ct['name']}': {why}")
            specs = []
            codec = ct.get("codec", "any")
            if codec == "x265":
                specs.append(spec("x265/HEVC", "ReleaseTitleSpecification", self.m.rx("x265"), required=True))
            elif codec == "x264":
                specs += self.not_newer_codec()
            specs += self.group_tier_specs("custom", ct["groups"])
            out.append((custom_tier_cf(ct["name"]), specs, ct["score"]))
        return out

    def not_legacy(self, lo=False):
        out = [spec("Not legacy x264", "ReleaseGroupSpecification", "^(LEGACY264)$", True, True),
               spec("Not legacy x264 HQ", "ReleaseGroupSpecification", "^(LEGACY264HQ)$", True, True),
               spec("Not legacy x265", "ReleaseGroupSpecification", "^(LEGACY265)$", True, True),
               # relabel-replace's label: its own low score is what it scores (a guard's -10000 on top would let any
               # release replace it, junk included)
               spec("Not legacy (replace)", "ReleaseGroupSpecification", "^(LEGACYREPLACE)$", True, True)]
        if lo:
            out.append(spec("Not legacy x264 LO", "ReleaseGroupSpecification", "^(LEGACY264LO)$", True, True))
        return out

    # -- the whole desired state
    def build(self):
        """-> dict(cfs=OrderedDict name->body, scores, adopt, thresholds, profile flags, ...)"""
        cfg, app, d, m = self.cfg, self.app, self.d, self.m
        mode = cfg["mode"]
        R = {"mode": mode, "cfs": collections.OrderedDict(), "scores": {}, "adopt": {}, "notes": [],
             "thresholds": {}, "merge": False, "no_brdisk": False, "merge_remux": False, "delete_profiles": [],
             "variants": [], "mediamanagement": None, "size_floor": None, "profile_language_any": False,
             "managed_extra": set(), "tier_cf": {}, "retired": set(),
             # owner-declared settings (docs/profiles.md): opt in per library, None/{} when not set
             "profile_settings": {k: v for k, v in (cfg.get("quality_profiles") or {}).items() if not k.startswith("_")},
             "delay_profiles": cfg.get("delay_profiles"), "release_profiles": cfg.get("release_profiles"),
             "quality_sizes": quality_sizes_want(cfg),
             # the profiles a managed library scores get Upgrades Allowed turned on by the plan (a scored
             # profile with upgrades off never upgrades: the upgrade search skips it). Not on add-on libraries
             # (their profiles stay as they are) and never on a protected one
             "upgrades_on": [p for p in cfg.get("score_profiles") or [] if isinstance(p, str)]
             if mode == "tiered" else []}
        if mode == "protect":
            return R
        if mode == "addon":
            # a library whose own formats/profiles stay as they are (e.g. 4K): only the language guards are added,
            # built exactly as for the tiered libraries, and only their scores are set
            blocks = bool((cfg.get("features") or {}).get("language_blocks"))
            guards = language_guards_on(cfg)
            # any real ladder builds the same guards; a "_comment" entry under "ladders" is not one
            t = Builder(m, self.name, cfg={"app": app, "mode": "tiered", "ladder": real_ladders(m.c)[0],
                                           "score_overrides": cfg.get("score_overrides", {}),
                                           "features": {"language_blocks": blocks, "language_guards": guards}}).build()
            pk = d["packs"][cfg["pack"]] if cfg.get("pack") else None
            for n in ADDON_LANGUAGE + (ADDON_LANGUAGE_BLOCKS if blocks else []):
                if pk is None or n in pk.get("guards", []):     # a pack keeps only the guards that suit it
                    if n in t["cfs"]:
                        R["cfs"][n], R["scores"][n] = t["cfs"][n], t["scores"][n]
                        if n == "Foreign dub (RU/UA)" and pk and pk.get("multi_ok"):
                            R["cfs"][n] = c = copy.deepcopy(t["cfs"][n])        # MULTi is no dub in this pack
                            c["specifications"][0]["fields"][0]["value"] = m.rx("foreign")
                        if n == "Dual audio (extra language)" and "dual_extra" not in (cfg.get("score_overrides") or {}):
                            # the tiered -3000 assumes their -1000 floor; an add-on library keeps its own (often 0)
                            R["scores"][n] = d["scores"].get("dual_extra_addon", R["scores"][n])
                    else:                                       # guards off: a copy already there stops blocking
                        R["scores"][n] = 0
            R.update(delete_cfs=[], drop_specs={}, drop_release_type_specs=[], set_spec_values={})
            if pk is not None:
                ov = cfg.get("score_overrides") or {}
                R["pack"], R["pack_cfs"] = cfg["pack"], []
                for n, specs, sc in pack_formats(d, cfg["pack"], app):
                    R["cfs"][n] = {"name": n, "includeCustomFormatWhenRenaming": False, "specifications": specs}
                    R["scores"][n] = ov.get(n, sc)
                    R["pack_cfs"].append(n)
                R["thresholds"] = dict(pk.get("thresholds") or {}, **(cfg.get("thresholds") or {}))
            self._user_formats(R)
            return R
        S = self.scores()

        def add(name, specs, score, adopt=()):
            R["cfs"][name] = {"name": name, "includeCustomFormatWhenRenaming": False, "specifications": specs}
            R["scores"][name] = score
            if adopt:
                R["adopt"][name] = list(adopt)

        # a format renamed in data/tiers.json lists its old name under "adopt": the plan renames the live format (same
        # id, so its scores and the files matched to it stay) instead of creating a second one beside it
        tier_adopt = {k: v.get("adopt", []) for k, v in d["cartoon_tiers" if mode == "ladder" else "x265_tiers"].items()}
        others = self.other_tier_names() if mode == "tiered" else {}
        trusted_ex = self.trusted_group_excluders() if mode == "tiered" else set()
        fb_ex = self.fallback_excludes() if mode == "tiered" else []
        for t in self.ladder():
            td = self.tier_def(t)
            names = cfg.get("tier_names", {}).get(t, td["names"]) + cfg.get("extra_names", {}).get(t, [])
            sp = (t == "fallback" and cfg.get("fallback_season_pack", False))
            specs = self.tier_specs(names, season_pack=sp, exclude=td.get("exclude", ()), source=td.get("source"),
                                    not_source=td.get("not_source"), utr_form=self.keeps_utr_reposts(t))
            if t == "trusted265" and self.hevc_untouched():
                # a trusted group's WEB-DL titled H.265/HEVC scores as untouched instead; one titled x265 (an encode)
                # stays Tier 7 (the untouched format needs the H.265/HEVC text)
                specs.append(spec("Not untouched HEVC WEB-DL", "ReleaseTitleSpecification", self.untouched_title_rx(),
                                  negate=True, required=True))
            if others.get(t):
                specs.append(spec("Not another tier's encoder" if t == "qxr" else "Not a higher tier",
                                  "ReleaseTitleSpecification", self.names_regex(others[t]), negate=True,
                                  required=True))
            if t in trusted_ex:
                specs.append(spec("Not a trusted HEVC group", "ReleaseGroupSpecification",
                                  self.group_alt(self.trusted265_groups()), negate=True, required=True))
            if t == "fallback" and fb_ex:
                specs.append(spec("Not a tier that keeps UTR re-uploads", "ReleaseTitleSpecification",
                                  self.names_regex(fb_ex), negate=True, required=True))
            if t == "fallback" and self.utr_encoder_names():
                specs.append(spec("Not an encoder's UTR re-post", "ReleaseTitleSpecification",
                                  self.utr_repost_regex(self.utr_encoder_names()), negate=True, required=True))
            if t == "trusted265":
                specs += self.group_tier_specs("trusted", self.trusted265_groups())
            add(td["cf"], specs, S[t], cfg.get("adopt", {}).get(t, []) + tier_adopt.get(t, []))
            R["tier_cf"][t] = td["cf"]
        R["adopt_config"] = {a for v in (cfg.get("adopt") or {}).values() if isinstance(v, list) for a in v}
        th = shipped_thresholds(d, self.app) if mode == "tiered" else {}
        th.update(cfg.get("thresholds", {}))
        R["thresholds"] = th
        if mode == "ladder":
            self._finish(R)
            return R

        # ---- tiered
        x264_text = self.require_x264()
        lists = self.group_lists()
        for g in ("t1", "t2", "t3"):
            add(d["x264_tier_cf"][g], self.group_tier_specs(g, lists[g], not_x265=True, x264_text=x264_text), S[g],
                d["x264_tier_adopt"][g] + cfg.get("adopt", {}).get(g, []))
        if cfg.get("large264", True):
            for n, sp, sc in self.large264_formats():
                add(n, sp, sc)
        src = SRC[app]
        x264br = [spec("BLURAY", "SourceSpecification", src["bluray"], required=True),
                  *self.not_newer_codec()]
        if x264_text:
            x264br.append(spec("x264", "ReleaseTitleSpecification", m.rx("x264"), required=True))
        if app == "radarr":
            x264br.append(spec("Not REMUX", "QualityModifierSpecification", 5, negate=True, required=True))
        add("x264 Bluray source", x264br, S["x264br"])
        if file_marker_on(cfg):
            # 1.0.9: the 0-point file marker, then the x264 size rules (large264 false leaves out the lift only)
            add(FILE_MARKER_CF, [self.file_marker_spec()], 0)
            for n, sp, sc in self.x264_size_formats(with_lift=cfg.get("large264", True)):
                add(n, sp, sc)
        br_names = self.x265br_names()
        if br_names:
            # with no names the format would have no Group condition and give every x265 Bluray the bonus
            ue = {n.lower() for n in self.utr_encoder_names()}
            anywhere, at_end = self.split_risky(br_names)
            for cfname, names, first in zip(X265_BLURAY_CFS, (anywhere, at_end), ([], anywhere)):
                if names:
                    # first: a title that names one of the first list too has the first format's bonus, never both
                    add(cfname, self.tier_specs(names, exclude=["UTR"], compact=True,
                                                utr_names=[n for n in (at_end if first else br_names) if n.lower() in ue]) +
                        [spec("BLURAY", "SourceSpecification", src["bluray"], required=True)] +
                        ([spec("Not a name of the other format", "ReleaseTitleSpecification",
                               self.names_regex(first, compact=True), negate=True, required=True)] if first else []), S["x265br"])
        if "trusted265" in self.ladder() and self.trusted265_groups():
            # the same bonus for a trusted group's Bluray x265, by release group; never with a tier name in the
            # title (that release already has "x265 Bluray source")
            add(X265_BLURAY_CFS[2], self.tier_specs([], exclude=["UTR"]) +
                [spec("BLURAY", "SourceSpecification", src["bluray"], required=True)] +
                # an empty name list is a regex that matches every title: negated, the format would never match
                [spec(nm, "ReleaseTitleSpecification", self.names_regex(names, compact=True), negate=True, required=True)
                 for nm, names in zip(("Not an x265-tier name", "Not an x265-tier name (at the end)"),
                                      self.split_risky(br_names)) if names] +
                self.group_tier_specs("trusted", self.trusted265_groups()),
                S["x265br"])
        for key, (cfname, tag) in d["legacy_labels"].items():
            if key == "legacy264lo" and not self.m.feat(self.name, "lo_label"):
                continue
            if key == "legacy264hq" and not self.m.feat(self.name, "hq_label"):
                continue
            add(cfname, self.group_tier_specs("legacy", [tag]), S[key])
        # the owner's own ranks (custom_tiers): one format each, by release group, scored like a rank
        R["custom_cf"] = []
        for cfname, specs, sc in self.custom_tier_formats():
            add(cfname, specs, sc)
            R["custom_cf"].append(cfname)
        lq = [g for g in d["lq_groups"] if g not in cfg.get("lq_exclude", [])]
        add("LQ groups (block)", self.group_tier_specs("lq", lq), S["lq"], ["LQ"])
        add("LQ groups (last resort)", self.group_tier_specs("lq", d["lq_soft"]), S["lq_soft"])
        small = self.small265_groups()
        if S.get("small265") and small:         # 1.2.5: "Smallest files" only; everyone else's score for it is 0: no format
            add(SMALL265_CF, [spec("x265/HEVC", "ReleaseTitleSpecification", m.rx("x265"), required=True)] +
                self.group_tier_specs("lq", small), S["small265"])
        add("LQ titles (last resort)", [spec("PiRaTeS (no WEB)", "ReleaseTitleSpecification", m.rx("pirates_nonweb"))],
            S["lq_soft"])
        if d.get("obfuscated") and "obfuscated" in S:   # Usenet re-posts under a made-up name: last resort, not LQ
            add("Obfuscated re-post (last resort)", [spec(nm, "ReleaseTitleSpecification", rx)
                                                     for nm, rx in d["obfuscated"]], S["obfuscated"])
        add("LQ titles (block)", [spec(nm, "ReleaseTitleSpecification", rx) for nm, rx in d["lq_title"]
                                   if app == "radarr" or nm not in d["lq_title_radarr_only"]], S["lq"],
            ["LQ (Release Title)", "LQQ", "LQ PiRaTeS (non-WEB)", "YTS Yiffy", "x265 (Yify)"])
        add("HDR/DV (block)", [spec("HDR/DV", "ReleaseTitleSpecification", m.rx("hdr"), required=True)],
            S["hdr_block"], ["HDR/DV"])
        if app == "radarr":
            add("3D (block)", [spec(nm, "ReleaseTitleSpecification", rx) for nm, rx in d["three_d"]], S["threed_block"],
                ["3D"])
        for cfname, rx, val, radarr_only in d["audio"]:
            if radarr_only and app != "radarr":
                continue
            add(cfname, [spec(cfname, "ReleaseTitleSpecification", rx, required=True)], val)
        add("AI upscale", [spec("AI", "ReleaseTitleSpecification", m.rx("ai_upscale"), required=True)], S["ai_upscale"])
        # fake / malware releases: an executable or "codec required" bait in the title (queue-clean also catches the
        # ones whose name looks normal, from the arr's own "dangerous file" warning)
        add("Suspicious release (block)", [spec("Executable / bait", "ReleaseTitleSpecification", m.rx("suspicious"),
                                                required=True)], S["suspicious_block"])
        guards = language_guards_on(cfg)
        if guards:
            # a legacy label keeps its own score: a guard's -10000 on top would make the sweep search it first
            add("Foreign dub (RU/UA)", [spec("RU/UA, MULTi", "ReleaseTitleSpecification",
                                             m.rx("foreign_multi") + "|" + m.rx("foreign"),
                                             required=True)] + self.not_legacy(), S["foreign_block"])
        add("Audio description", [spec("Audio description", "ReleaseTitleSpecification", m.rx("audio_description"),
                                       required=True)] + self.not_legacy(), S["audio_description"])
        eng = {"name": "English", "implementation": "LanguageSpecification", "negate": False, "required": True,
               "fields": [{"name": "value", "value": 1}, {"name": "exceptLanguage", "value": False}]}
        only_eng = {"name": "No other language", "implementation": "LanguageSpecification", "negate": True,
                    "required": True, "fields": [{"name": "value", "value": 1}, {"name": "exceptLanguage", "value": True}]}
        lang = {"name": "Language", "implementation": "LanguageSpecification", "negate": False, "required": True,
                "fields": [{"name": "value", "value": -2}, {"name": "exceptLanguage", "value": True}]}
        if guards:
            nol_dual = dict(copy.deepcopy(lang), name="Not original language")   # KOR alone on a Korean film: fine
            # 1.1.6: Japanese, Korean or Chinese with English's own sound track beside it (Japanese DDP5.1 English DDP5.1)
            # is dual audio, not a foreign dub. What the one takes with these, the other leaves out. German + English says
            # nothing about the original, so it stays Not original language, as before
            beside = [(nm, m.lang_named_re(rx)) for nm, rx in d["lang_beside_english"]]
            add("Dual audio (extra language)", [nol_dual, spec("Language codes", "ReleaseTitleSpecification", m.dual3_re())]
                + [spec(nm, "ReleaseTitleSpecification", rx) for nm, rx in beside] + self.not_legacy(), S["dual_extra"])
            add("Dual audio (English title)", [eng, only_eng, spec("DUAL tag", "ReleaseTitleSpecification",
                                                                  m.rx("dual_tag"), required=True)] + self.not_legacy(),
                S["dual_english"])
            nm, rx = d["lang_beside_english_sound"]
            add("Not original language", [lang, spec("Language tag", "ReleaseTitleSpecification",
                                                     m.lang_named_re(d["lang_tag_template"], app) + "|" + m.rx("rus_ukr"),
                                                     required=True)]
                + [spec(nm, "ReleaseTitleSpecification", rx, negate=True, required=True)
                   for nm, rx in beside + [(nm, m.lang_named_re(rx))]] + self.not_legacy(), S["not_original"])
        else:
            # features.language_guards: false. Not built; a copy already in the arr is scored 0 (kept, not deleted)
            for n in ADDON_LANGUAGE:
                R["scores"][n] = 0
        # each repack version its own format (REPACK2 must not score like REPACK)
        r2, r3 = r"\b(Repack2|Proper2|Rerip2|REAL[ ._-](?:PROPER|REPACK))\b", r"\b(Repack3|Proper3|Rerip3|REAL[ ._-]REAL)\b"
        # every ReleaseTitle spec of one format is OR'd by the arr, so the "not a later version" part sits inside
        # each regex as a lookahead, not as a negated spec
        add("Repack or proper", [spec(w, "ReleaseTitleSpecification", rf"^(?!.*(?:{r2}|{r3})).*\b({w})\b")
                              for w in ("Repack", "Proper", "Rerip")], S["repack"], ["Repack/Proper"])
        add("Repack v2", [spec("Repack v2", "ReleaseTitleSpecification", rf"^(?!.*{r3}).*{r2}", required=True)],
            S.get("repack2", S["repack"]))
        add("Repack v3", [spec("Repack v3", "ReleaseTitleSpecification", r3, required=True)], S.get("repack3", S["repack"]))
        # extras / bonus discs (Radarr: "Bonus" is a common episode title); kids edition traps (opt-in)
        if app == "radarr" and m.d["regex"].get("extras"):
            add("Extras (block)", [spec("Extras / bonus", "ReleaseTitleSpecification", m.rx("extras"), required=True)],
                S.get("extras_block", -10000))
        if self.m.feat(self.name, "edition_traps"):
            after = r"\b[12]\d{3}\b.*" if app == "radarr" else r"\bS\d{2}(?:E\d{2,3})?\b.*"
            for nm, rx in d.get("edition_traps") or []:
                add(f"{nm} (block)", [spec(nm, "ReleaseTitleSpecification", after + rx, required=True)],
                    S.get("edition_trap", -10000))
        if cfg.get("streaming", True):
            # ranked by service (the source of a WEB release's picture), not one flat +25
            web = [spec("WEBDL", "SourceSpecification", src["webdl"]), spec("WEBRIP", "SourceSpecification", src["webrip"])]
            st = d.get("streaming_tiers") or {}

            def svc(names):
                return [spec(nm, "ReleaseTitleSpecification", rx) for nm, rx, only in d["streaming"]
                        if only in (None, app) and nm in names]
            placed = set()
            for key, cfname, skey in (("top", "Streaming service (top)", "streaming_top"),
                                      ("good", "Streaming service (good)", "streaming_good")):
                names = set(st.get(key) or [])
                placed |= names
                if svc(names):
                    add(cfname, svc(names) + web, S[skey])
            # Dictionarry op 431: MA a little above the other top services below 2160p, under the upgrade gap
            if svc(set(st.get("ma_1080") or [])) and "streaming_ma_1080" in S:
                add("Streaming service: MA (below 2160p)", [dict(x, required=True) for x in svc(set(st["ma_1080"]))]
                    + web + [spec("Not 2160p", "ResolutionSpecification", 2160, negate=True, required=True)],
                    S["streaming_ma_1080"])
            hulu = set(st.get("hulu") or [])
            placed |= hulu
            add("Streaming service", svc({nm for nm, _, _ in d["streaming"]} - placed) + web, S["streaming"])
            if svc(hulu):
                tiered_groups = [g for t in ("t1", "t2", "t3") for g in lists[t]]
                add("Streaming service: Hulu (penalty)",
                    [dict(x, required=True) for x in svc(hulu)] + web +
                    [spec("x264", "ReleaseTitleSpecification", m.rx("x264"), required=True)] +   # x265 judged by encoder
                    [spec(g, "ReleaseGroupSpecification", self.group_regex(g)) for g in dict.fromkeys(tiered_groups)],
                    S["streaming_hulu"])
        add("Preferred edition", [spec("Edition", "ReleaseTitleSpecification", m.rx("edition"), required=True)],
            S["edition"])
        if cfg.get("remux") == "replace" and app == "radarr":
            add("Remux (block new)", [spec("REMUX", "QualityModifierSpecification", 5, required=True)], S["remux_block_new"])
            add("Legacy remux", [spec("REMUX", "QualityModifierSpecification", 5, required=True)] +
                [spec(t, "ReleaseGroupSpecification", self.group_regex(t)) for t in ("LEGACY264", "LEGACY265")],
                S["legacy_remux"])
        # ---- feature formats (formerly arr_policy.py)
        f = cfg.get("features", {})
        if f.get("season_pack_bonus") and app == "sonarr":
            types = self.season_pack_types()
            sp = ([spec("Season pack", "ReleaseTypeSpecification", types[0], required=True)] if len(types) == 1 else
                  [spec(f"Season pack {t}", "ReleaseTypeSpecification", t) for t in types])
            add("Season pack (prefer)", sp, S["season_pack"])
        if f.get("language_blocks"):
            add("Polish voice-over (block)",
                [spec("Lektor / PLSUB / Dubbing PL", "ReleaseTitleSpecification", m.rx("polish_voiceover"), required=True)]
                + self.not_legacy(lo=True), S["polish_block"])
            nol = copy.deepcopy(lang)
            nol["name"] = "Not original language"
            add("Language code tag (not original)",
                [nol, spec("Language code tag", "ReleaseTitleSpecification", m.lang_code_re(), required=True)]
                + self.not_legacy(lo=True), S["lang_code_block"])
            add("AI dub (block)",
                [spec("AI dub or voice-over", "ReleaseTitleSpecification", m.ai_dub_re(), required=True)]
                + self.not_legacy(lo=True), S["ai_dub_block"])
        if f.get("codec_rules"):
            add("Codec: AV1 (last resort)", [spec("AV1", "ReleaseTitleSpecification", m.rx("av1"), required=True)], S["av1"])
            add("Codec: VVC (last resort)", [spec("VVC", "ReleaseTitleSpecification", m.rx("vvc"), required=True)], S["vvc"])
            add("x264 10-bit / Hi10P (block)",
                [spec("x264", "ReleaseTitleSpecification", m.rx("x264"), required=True),
                 spec("10-bit", "ReleaseTitleSpecification", m.rx("ten_bit"), required=True),
                 spec("Not x265", "ReleaseTitleSpecification", m.rx("x265"), negate=True, required=True)], S["hi10p_block"])
        if self.hevc_untouched():
            ug = []
            for t in ("t1", "t2"):
                ug += [g for g in lists[t] if g.lower() not in {x.lower() for x in self.d["x264_groups"]["extra_t2"]}]
            add("HEVC WEB-DL (untouched)",
                [spec("HEVC", "ReleaseTitleSpecification", m.rx("h265_text"), required=True),
                 spec("WEBDL", "SourceSpecification", src["webdl"], required=True),
                 spec("Not HDR/DV", "ReleaseTitleSpecification", m.rx("hdr"), negate=True, required=True),
                 spec("Not 2160p", "ResolutionSpecification", 2160, negate=True, required=True),
                 spec("Not UTR", "ReleaseTitleSpecification", r"\bUTR\b", negate=True, required=True)]
                + ([spec("Not an x265-tier encoder", "ReleaseTitleSpecification",
                         self.names_regex(self.untouched_excluded_names()), negate=True, required=True)]
                   if self.untouched_excluded_names() else [])
                + [spec(g, "ReleaseGroupSpecification", self.group_regex(g)) for g in dict.fromkeys(ug)],
                S["hevc_webdl_untouched"])
            R["tier_cf"]["hevc_webdl_untouched"] = "HEVC WEB-DL (untouched)"
        if m.decision("qxr_low_bitrate_penalty") and app in ("radarr", "sonarr") and "qxr" in self.ladder():
            add("QxR low-bitrate encoders",
                [spec("x265", "ReleaseTitleSpecification", m.rx("x265"), required=True),
                 spec("Encoder", "ReleaseTitleSpecification",
                      r"\bt3nzin\b|" + self.name_regex("MONOLITH"), required=True)],
                m.decision("qxr_low_bitrate_penalty", "score", -250))
        for n in d.get("retired_formats") or []:
            if n not in R["cfs"]:
                R["scores"][n] = 0           # a copy left in the arr stops counting
                R["retired"].add(n)
        for n, v in {"Criterion Collection": S["criterion"], **cfg.get("bonus", {})}.items():
            R["scores"].setdefault(n, v)
            R["managed_extra"].add(n)
        R["mediamanagement"] = {"downloadPropersAndRepacks": "doNotPrefer"}
        rb = m.dec.get("recycle_bin") or {}
        if rb.get("manage"):
            R["mediamanagement"].update({"recycleBin": rb["path_template"].format(instance=self.name),
                                         "recycleBinCleanupDays": rb["cleanup_days"]})
        R["merge"] = cfg.get("merge_qualities", True)
        R["no_brdisk"] = True
        R["merge_remux"] = cfg.get("remux") == "replace"
        R["delete_profiles"] = list(cfg.get("delete_profiles", []))
        if f.get("size_floor"):
            R["size_floor"] = dict(d["size_floor"])
        R["profile_language_any"] = bool(f.get("profile_language_any"))
        R["variants"] = list(f.get("variants", []))
        # the owner's own styles (1.1.1): copies like Keep and Efficient, listed after the data's
        R["styles"] = list(self.styles()) if mode == "tiered" else []
        R["style_from"] = {n: style_from(v) for n, v in self.styles().items()} if mode == "tiered" else {}
        R["variants"] += [n for n in R["styles"] if n not in R["variants"]]
        self._user_formats(R)
        self._finish(R)
        return R

    def _user_formats(self, R):
        """the owner's custom_formats: built and scored like this tool's own (so plan, apply and verify cover them).
        A name this tool already builds is refused: it would hide one of the ladder's formats."""
        R["user_cfs"] = []
        for cf in self.cfg.get("custom_formats") or []:
            if cf["name"] in R["cfs"] or cf["name"] in R["scores"]:
                die(f"config: instance {self.name} custom_formats '{cf['name']}' has the name of a format this tool "
                    "builds; pick another name")
            R["cfs"][cf["name"]] = custom_format_body(cf)
            R["scores"][cf["name"]] = cf["score"]
            R["user_cfs"].append(cf["name"])

    def _finish(self, R):
        cfg = self.cfg
        R["delete_cfs"] = list(cfg.get("delete_cfs", []))
        R["drop_specs"] = dict(cfg.get("drop_specs", {}))
        # listing a format here is the opt-in (decisions.survivor_pack_fix is an old name for it, no longer needed)
        R["drop_release_type_specs"] = list(cfg.get("drop_release_type_specs", []))
        # {format name: {condition name: value}} on formats you made by hand (e.g. widen a season regex)
        R["set_spec_values"] = {k: dict(v) for k, v in (cfg.get("set_spec_values") or {}).items() if not k.startswith("_")}

    def variant_scores(self, R, variant):
        """score overrides + thresholds + fields for one variant profile (one of the data's, or one of the library's
        own styles; a style another library names scores here as its base)"""
        if variant not in self.d["variants"]:
            return self.style_scores(R, variant) if variant in self.styles() else ({}, {}, {})
        vd = self.d["variants"][variant]
        # a variant's penalty (Efficient refuses AI upscales and extra-language dual audio in full) only where this
        # library builds the format: with language guards off a copy left in the arr stays at 0
        if self.cfg.get("mode") == "addon":
            # 1.1.10: Language guards only sets the guards, at one score in every profile: a copy that held Managed's
            # own -10,000 kept the library from leaving Managed, since the check wants the guard's score there
            return {}, {}, dict(vd.get("fields", {}))
        sc = {k: v for k, v in (vd.get("scores") or {}).items() if not (v < 0 and k not in R["cfs"])}
        for t in vd.get("zero_tiers", []):
            if t in R["tier_cf"]:
                sc[R["tier_cf"][t]] = 0
        if variant == "Lossless" and SMALL265_CF in R["cfs"]:
            sc[SMALL265_CF] = 0                # "Smallest files" has points for four x265 groups: none on this copy
        th = dict(vd.get("thresholds", {}))
        if variant == "Efficient" and self.cfg.get("mode") == "tiered":
            sc, th = self.efficient_own(R, sc, th)
        return sc, th, dict(vd.get("fields", {}))

    def styles(self):
        """{style name: spec} of this library's own styles"""
        return styles_of(self.cfg)

    def style_build(self, style):
        """(Builder, R) of one of the library's styles: the library's config with the style's places, scores and
        until score laid on (style_cfg), on the library's own tier data"""
        spec = self.styles()[style]
        lm = library_model(self.m, self.name)
        sm = copy.copy(lm)
        c = dict(lm.c)
        c["instances"] = dict(c["instances"], **{self.name: style_cfg(self.cfg, spec)})
        sm.c = c
        b = Builder(sm, self.name)
        return b, b.build()

    def style_scores(self, R, style):
        """score changes + thresholds + fields of a style's profile copy, against the library's own R. From
        Efficient: Efficient's changes on the style's ladder, less the ranks the style sets itself (its places and
        scores win), and Efficient's until score unless the style names its own"""
        spec = self.styles()[style]
        b, Rs = self.style_build(style)
        sc = {cf: v for cf, v in Rs["scores"].items() if R["scores"].get(cf) != v}
        th = {k: v for k, v in Rs["thresholds"].items() if R["thresholds"].get(k) != v}
        fields = {}
        if style_from(spec) == "Efficient":
            own = set(_style_dict(spec, "places")) | set(_style_dict(spec, "scores"))
            names = dict(Rs.get("tier_cf") or {}, **(self.d.get("x264_tier_cf") or {}),
                         **{k: v[0] for k, v in (self.d.get("legacy_labels") or {}).items()})
            mine = {names[k] for k in own if k in names}
            esc, eth, fields = b.variant_scores(Rs, "Efficient")
            sc.update({cf: v for cf, v in esc.items() if cf not in mine})
            th = dict(th, **({k: v for k, v in eth.items() if not (k == "cutoffFormatScore" and
                                                                     spec.get("until") is not None)}))
        return sc, th, fields

    def efficient_own(self, R, sc, th):
        """1.1.1: Efficient on this library's own ladder. Its settle line (2200 in the data: Tier 7's score) follows
        the library's Tier 7, wherever its score_overrides or rank_places put it, and a rank the library already
        scores over that line keeps its own score: Efficient never pulls a rank back down (MeGusta placed at the top
        of a library stays at the top in its Efficient copy)"""
        shipped = (self.d.get("scores") or {}).get("mid")
        own = self.scores().get("mid")
        shift = own - shipped if isinstance(own, int) and isinstance(shipped, int) and "mid" in self.ladder() else 0
        out = {}
        for cf, v in sc.items():
            if v > 0:
                v += shift
                cur = R["scores"].get(cf)
                if isinstance(cur, int) and not isinstance(cur, bool) and cur > v:
                    v = cur
            out[cf] = v
        if isinstance(th.get("cutoffFormatScore"), int):
            th["cutoffFormatScore"] += shift
        return out, th


def variant_of(name):
    if not isinstance(name, str):       # a profile name from a garbled report: no variant, not a crash
        return None
    for v in ("Keep", "Efficient", "Lossless"):
        if name.endswith(SEP + v):
            return v
    # the owner's own styles (1.1.1): one name can't end another's. A snapshot: a Model built in another page
    # thread may add a name while this one reads, and a set that changes size mid-loop raises
    for v in tuple(STYLE_NAMES):
        if name.endswith(SEP + v):
            return v
    return None


def base_of(name):
    v = variant_of(name)
    return name[: -len(SEP + v)] if v else name


def scored_by_name(pname, names):
    """is this profile scored because the config names it? Named in score_profiles, or a Keep / Efficient / Lossless
    copy of a named one (1.1.0): the copy is scored with its base even before it carries a format score of its own.
    The plan, apply and the page (profile_tool_sets) read the same rule"""
    if not isinstance(pname, str):
        return False
    names = {x for x in names or () if isinstance(x, str)}
    return pname in names or (bool(variant_of(pname)) and base_of(pname) in names)


# ================================================================= CF evaluator (offline tests, simulation, /parse)
def _parse_ctx(title):
    t = title
    low = t.lower()
    res = 2160 if re.search(r"\b2160p\b", t, re.I) else 1080 if re.search(r"\b1080p\b", t, re.I) else \
        720 if re.search(r"\b720p\b", t, re.I) else 480
    if re.search(r"remux", low):
        source, mod = "bluray", 5
    else:
        mod = 0
        source = "bluray" if re.search(r"blu-?ray|bdrip|brrip|\bbd\b", low) else \
            "webrip" if re.search(r"webrip|web-rip", low) else \
            "webdl" if re.search(r"web-?dl|\bweb\b", low) else "hdtv" if "hdtv" in low else "unknown"
    stem = re.sub(r"\.(mkv|mp4|m4v|avi|ts|webm|wmv)$", "", t.strip(), flags=re.I)
    stem = re.sub(r"\s*\[[^\]]*\]\s*$", "", stem)
    g = re.search(r"-([A-Za-z0-9_.]+?)(?:\[[^\]]*\])?$", stem)
    group = g.group(1) if g else ""
    pack = bool(re.search(r"^(?!.*\bS\d{1,4}[ ._-]?E\d{1,4}\b).*\b(?:S\d{1,4}|Season[ ._-]?\d{1,4})\b", t, re.I))
    return {"title": t, "filename": None, "group": group, "source": source, "resolution": res, "modifier": mod,
            "size_gib": None, "languages": _parse_languages(t), "original": "English", "release_type": 3 if pack else 1}


# the language tags the arrs' own parser reads from a release title (a rough copy, for offline evaluation and the
# test /parse): only after the year, the episode or the resolution, so "The Italian Job" is not Italian
_LANG_TAGS = [("English", r"ENG|ENGLISH"), ("Italian", r"ITA|ITALIAN"), ("German", r"GER|GERMAN"),
              ("French", r"FRE|FRA|FRENCH|TRUEFRENCH|VFF|VFQ"), ("Spanish", r"SPA|ESP|SPANISH|CASTELLANO|LATINO"),
              ("Portuguese", r"POR|PORTUGUESE|PT[ ._-]?BR"), ("Polish", r"POL|PL|POLISH"),
              ("Russian", r"RUS|RUSSIAN"), ("Ukrainian", r"UKR|UKRAINIAN"), ("Japanese", r"JPN|JAP|JAPANESE"),
              ("Korean", r"KOR|KOREAN"), ("Chinese", r"CHI|CHN|CHINESE|MANDARIN|CANTONESE"),
              ("Hindi", r"HIN|HINDI"), ("Dutch", r"DUT|NLD|DUTCH|FLEMISH"), ("Czech", r"CZE|CZ|CZECH"),
              ("Hungarian", r"HUN|HUNGARIAN"), ("Turkish", r"TUR|TURKISH"), ("Swedish", r"SWE|SWEDISH")]
_LANG_RX = [(lg, re.compile(r"\b(?:" + rx + r")\b", re.I)) for lg, rx in _LANG_TAGS]


def _parse_languages(title):
    m = re.search(r"\b(?:19|20)\d{2}\b|\bS\d{1,4}(?:[ ._-]?E\d{1,4})?\b|\b\d{3,4}p\b", title, re.I)
    tail = title[m.end():] if m else ""
    found = [lg for lg, rx in _LANG_RX if rx.search(tail)]
    return found or ["English"]


SRC_NAME = {"radarr": {7: "webdl", 8: "webrip", 9: "bluray"}, "sonarr": {3: "webdl", 4: "webrip", 6: "bluray"}}
LANG_IDS = {1: "English", -2: "Original", 8: "Japanese", 10: "Chinese", 21: "Korean"}


@functools.lru_cache(maxsize=4096)
def _rx(v):
    """compiled, case-insensitive. The format set holds 550+ patterns, more than re's own 512-entry cache, which then
    recompiled on every evaluation (the test suite ran twice as long)"""
    return re.compile(v, re.I)


# the only characters outside a-z that Python's re.I takes for one of those letters: a name with one skips the word check
_ODD_CASE_RX = re.compile("[\u0130\u0131\u017f\u212a]")
_NOT_THERE = ("(?!", "(?<!")


@functools.lru_cache(maxsize=4096)
def pattern_parts(v):
    """pattern v cut at its outermost "|": ((part, words), ...). v matches a name exactly when one of the parts does. words:
    lower-case words of which a name must hold at least one for that part to match, or None when that can't be told.
    Reads the pattern's own text and gives up on anything it doesn't know: then the whole pattern, with None"""
    pos, parts = 0, []

    def better(a, b):
        key = lambda w: (min(map(len, w)), -len(w))          # noqa: E731
        return b if a is None or (b is not None and key(b) > key(a)) else a

    def alternation(depth):
        nonlocal pos
        out, best, run, whole, start = set(), None, "", True, pos

        def close(run, best):
            return better(best, {run}) if len(run) > 1 else best
        while True:
            c = v[pos:pos + 1]
            if c in ("", "|", ")"):
                best = close(run, best)
                if not depth:
                    parts.append((v[start:pos], tuple(sorted(best)) if best else None))
                    start = pos + 1
                whole = whole and best is not None
                out |= best or set()
                best, run = None, ""
                if c != "|":
                    if (c == ")") != (depth > 0):
                        raise ValueError
                    pos += c == ")"
                    return out if whole else None
                pos += 1
                continue
            got = lit = None
            if c == "(":
                m = re.compile(r"\(\?(?:-?i:|[:>=!]|<[=!]|P<\w+>)|\((?!\?)").match(v, pos)
                if not m:                                # flags, a back-reference, a condition, a comment
                    raise ValueError
                pos = m.end()
                got = alternation(depth + 1)
                if m.group().startswith(_NOT_THERE):
                    got = None
            elif c == "[":
                m = re.compile(r"\[\^?\]?(?:[^\]\\]|\\.)*\]", re.S).match(v, pos)
                if not m:
                    raise ValueError
                pos = m.end()
            elif c == "\\":
                e = v[pos + 1:pos + 2]
                if not e or e.isdigit() or e in "xuUN":
                    raise ValueError
                lit = None if e.isalpha() or not e.isascii() else e
                pos += 2
            else:
                lit = None if c in ".^$" or not c.isascii() else c.lower()
                pos += 1
            q = v[pos:pos + 1]
            if q and q in "?*+{":
                m = re.compile(r"(?:[?*+]|\{(?:[0-9]+(?:,[0-9]*)?|,[0-9]*)\})[?+]?").match(v, pos)
                if not m:
                    raise ValueError
                pos = m.end()
                if q == "+":
                    best = better(best, got) if got else best
                    run += lit or ""
                best, run = close(run, best), ""
            elif lit is not None:
                run += lit
            else:
                best, run = close(run, best), ""
                best = better(best, got) if got else best
    try:
        alternation(0)
    except (ValueError, RecursionError):
        return ((v, None),)
    free = "|".join(p for p, words in parts if words is None)       # these are always searched: once, together
    return tuple(x for x in parts if x[1]) + (((free, None),) if any(x[1] is None for x in parts) else ())


@functools.lru_cache(maxsize=65536)
def _group_hit(v, group):
    """does pattern v match this group's name? It sees nothing else, and a library has a few hundred names: kept"""
    return bool(_rx(v).search(group))


def _title_hit(v, ctx):
    """does pattern v match the name or the file name? A plain look for the words it needs comes first: most patterns
    are a few dozen words that most names don't hold"""
    title, fname = ctx["title"], ctx.get("filename")
    low = ctx.get("low")
    if low is None:
        low = title + "\n" + (fname or "")
        low = ctx["low"] = "" if _ODD_CASE_RX.search(low) else low.lower()
    _rx(v)                                           # a pattern Python can't read raises here, as it always did
    for part, words in pattern_parts(v) if low else ((v, None),):
        if words is not None:
            for w in words:
                if w in low:
                    break
            else:
                continue
        r = _rx(part)
        if r.search(title) or fname and r.search(fname):
            return True
    return False


def spec_matches(s, ctx, app):
    return _spec_ok(s, sval(s), ctx, app)


def _spec_ok(s, v, ctx, app):
    """spec_matches with the condition's value already read (prepare_cfs reads it once per run). ctx's "title_seen" keeps
    this file's answers, so a pattern many ranks share is searched once (1.2.9: evaluate puts it there itself, and a
    group's answers are kept by _group_hit)"""
    impl = s["implementation"]
    try:
        if impl == "ReleaseTitleSpecification":
            seen = ctx.get("title_seen")
            ok = seen.get(v) if seen is not None else None
            if ok is None:
                ok = _title_hit(v, ctx)
                if seen is not None:
                    seen[v] = ok
        elif impl == "ReleaseGroupSpecification":
            ok = _group_hit(v, ctx.get("group") or "")
        elif impl == "SourceSpecification":
            remux = app == "sonarr" and ctx.get("source") == "bluray" and ctx.get("modifier") == 5
            # Sonarr gives a remux the source BlurayRaw (7), so its Bluray (6) spec doesn't match one
            ok = (v == 7) if remux else SRC_NAME[app].get(v) == ctx.get("source")
        elif impl == "ResolutionSpecification":
            ok = ctx.get("resolution") == v
        elif impl == "QualityModifierSpecification":
            ok = ctx.get("modifier") == v
        elif impl == "SizeSpecification":
            sz = ctx.get("size_gib")
            mn, mx = fval(s, "min"), fval(s, "max")      # a size spec saved without min or max crashed here
            ok = sz is not None and (mn is None or mn < sz) and (mx is None or sz <= mx)
        elif impl == "ReleaseTypeSpecification":
            ok = ctx.get("release_type") == v
        elif impl == "LanguageSpecification":
            exc = bool(fval(s, "exceptLanguage"))
            target = ctx.get("original") if v == -2 else LANG_IDS.get(v, str(v))
            langs = ctx.get("languages") or []
            ok = any(lg != target for lg in langs) if exc else target in langs
        else:
            ok = False
    except re.error:
        ok = False
    return ok != bool(s.get("negate"))


def regex_unreadable(specs):
    """True when a format's title or group condition is a regex Radarr and Sonarr (.NET) read and Python doesn't (a
    look-behind of varying length, as some TRaSH formats have). Such a condition never matches here, so a file's score
    can't be worked out with it: the format is said to be left out, never counted as one that
    doesn't match"""
    for s in specs or ():
        if s.get("implementation") in ("ReleaseTitleSpecification", "ReleaseGroupSpecification"):
            try:
                _rx(sval(s))
            except (re.error, TypeError):
                return True
    return False


def cf_matches(cf, ctx, app):
    groups = collections.defaultdict(list)
    for s in cf["specifications"]:
        groups[s["implementation"]].append(s)
    for impl, specs in groups.items():
        res = [(s, spec_matches(s, ctx, app)) for s in specs]
        if any(s.get("required") and not ok for s, ok in res):
            return False
        if not any(ok for _, ok in res):
            return False
    return True


# the condition kinds that are a lookup or a comparison, never a regex: prepare_cfs checks their groups first
_CHEAP_SPECS = frozenset(("SourceSpecification", "ResolutionSpecification", "QualityModifierSpecification",
                          "SizeSpecification", "ReleaseTypeSpecification", "LanguageSpecification"))


class PreparedCFs(tuple):
    """formats made ready for many evaluations (prepare_cfs): (name, groups) pairs, each group (required, optional)
    conditions as (spec, value) pairs. evaluate takes one in place of the format list"""


def prepare_cfs(cfs):
    """the formats `cfs` ready to evaluate thousands of files (the Estimate, FILES DEMOTED, what-if): each format's
    conditions grouped by kind once, each condition's value read once, the cheap kinds (source, resolution, size...)
    before the regex ones and smaller groups first, so a format that can't match stops before most of its regexes.
    The answer is cf_matches's exactly: a format matches when, in every kind, no required condition fails and at
    least one condition holds; the order only decides how soon a format that fails stops"""
    out = []
    for c in cfs:
        groups = collections.OrderedDict()
        for sp in c.get("specifications") or ():
            groups.setdefault(sp["implementation"], []).append(sp)
        gl = []
        for impl, specs in groups.items():
            req = tuple((x, sval(x)) for x in specs if x.get("required"))
            opt = _joined_optional(impl, [(x, sval(x)) for x in specs if not x.get("required")])
            gl.append((impl not in _CHEAP_SPECS, len(specs), req, opt))
        gl.sort(key=lambda g: (g[0], g[1]))
        out.append((c["name"], tuple((r, o) for _, _, r, o in gl)))
    return PreparedCFs(out)


# a pattern that can't sit inside an alternation unchanged: a back-reference (its number would shift), a named one,
# or an inline flag group (Python 3.11 refuses a global flag that isn't at the start)
_NOT_JOINABLE_RX = re.compile(r"\\[1-9]|\(\?P=|\(\?[aiLmsux-]")


def _joined_optional(impl, pairs):
    """a kind's optional conditions for prepare_cfs: the plain title or group patterns (not negated, joinable) as one
    alternation, since "any of them holds" is one search of (?:a)|(?:b)|...; everything else as it was. A joined
    pattern that doesn't compile falls back to the conditions one by one (each then fails on its own, as before)"""
    if impl not in ("ReleaseTitleSpecification", "ReleaseGroupSpecification"):
        return tuple(pairs)
    plain = [(x, v) for x, v in pairs if not x.get("negate") and isinstance(v, str) and v
             and not _NOT_JOINABLE_RX.search(v)]
    if len(plain) < 2:
        return tuple(pairs)
    joined = "|".join(f"(?:{v})" for _, v in plain)
    try:
        for v in [v for _, v in plain] + [joined]:      # each on its own too: a broken one never matches, joined or not
            _rx(v)
    except re.error:
        return tuple(pairs)
    ids = {id(x) for x, _ in plain}
    return tuple([({"implementation": impl, "negate": False}, joined)] + [(x, v) for x, v in pairs if id(x) not in ids])


def _prepared_matches(groups, ctx, app):
    for req, opt in groups:
        for sp, v in req:
            if not _spec_ok(sp, v, ctx, app):
                return False
        # every required condition holds: with one or more, the kind holds; with none, one optional must
        if not req and not any(_spec_ok(sp, v, ctx, app) for sp, v in opt):
            return False
    return True


# the arrs' own media extensions (MediaFiles/FileExtensions.cs, plus .par2/.nzb): their parser strips one from the
# end of a release title before any format sees it (Parser.ParseMovieTitle / ParseTitle -> RemoveFileExtension)
ARR_MEDIA_EXT_RX = re.compile(
    r"\.(?:mkv|mp4|m4v|avi|ts|m2ts|mts|wmv|mov|webm|mpe?g|divx|xvid|ogm|ogv|flv|vob|iso|img|wtv|mk3d|3gp|rmvb|rm|"
    r"asf|m2v|strm|nuv|qt|par2|nzb)\Z", re.I)


def release_title(title):
    """a release title as the arr's formats see it: one trailing media extension stripped"""
    t = str(title or "")
    return ARR_MEDIA_EXT_RX.sub("", t) if ARR_MEDIA_EXT_RX.search(t) else t


# 1.3.0 (S13-3): where Radarr's Parser.cs (ReportMovieTitleRegex) says a movie's name ends. In its order: a [group] in
# front, German or TrueFrench without a year before it, an edition before the year, the year, brackets in the name
_EDITION = (r"\(?\b(?:(?:(?:Recut.|Extended.|Ultimate.)?(?:Director.?s|Collector.?s|Theatrical|Ultimate|Extended|Despecialized|"
            r"(?:Special|Rouge|Final|Assembly|Imperial|Diamond|Signature|Hunter|Rekall)(?=.(?:Cut|Edition|Version))|"
            r"\d{2,3}(?:th)?.Anniversary)(?:.(?:Cut|Edition|Version))?"
            r"(?:.(?:Extended|Uncensored|Remastered|Unrated|Uncut|Open.?Matte|IMAX|Fan.?Edit))?)|"
            r"Uncensored|Remastered|Unrated|Uncut|Open?.Matte|IMAX|Fan.?Edit|Restored|Encore|Redux|[234]in1)\b\)?")
_MOVIE_NAME_RXS = tuple(re.compile(x, re.I) for x in (
    r"^\[.+?\][-_. ]?(?P<name>(?![(\[]).+?)(?:[-_\W](?<![)\[!]))*(?:1[89]|20)\d{2}(?!p|i|x|\d|\]|\W\d)",
    r"^(?P<name>(?![(\[])(?:(?!(?:19|20)\d{2}).)+?)[\W_](?:" + _EDITION + r".{1,3})?(?<!Good[_ .-])(?<!The[_ .-])"
    r"(?:German|TrueFrench).",
    r"^(?P<name>(?![(\[]).+?)(?:[-_\W](?<![)\[!]))*" + _EDITION + r".{1,3}(?:1[89]|20)\d{2}(?!p|i|\d|\]|\W\d)(?:\W|_|$)",
    r"^(?P<name>(?![(\[]).+?)(?:[-_\W](?<![)\[!]))*(?:1[89]|20)\d{2}(?!p|i|(?:1[89]|20)\d{2}|\]|\W+(?:1[89]|20)\d{2})(?:\W|_|$)",
    r"^(?P<name>(?![(\[]).+?)(?:[-_\W](?<![)!]))*(?:1[89]|20)\d{2}(?!p|i|\d|\W\d)(?:\W|_|$)",
    r"^(?P<name>.+?)(?:[-_\W](?<![)\[!]))*(?:1[89]|20)\d{2}(?!p|i|\d|\]|\W\d)(?:\W|_|$)"))
# a site's name in front, which Radarr leaves out first (ParserCommon.cs, WebsitePrefixRegex)
# (_NOT_NAME_RX: words Radarr takes out before it looks for the year, SimpleTitleRegex; dots here, so the places stay the same)
_NOT_NAME_RX = re.compile(r"(?:(?:480|540|576|720|1080|2160)[ip]|[xh][\W_]?26[456]|DD\W?5\W1|848x480|1280x720|1920x1080|3840x2160|"
                          r"4096x2160|(?:8|10)b(?:it)?|10-bit)\s*?(?![a-b0-9])", re.I)
_SITE_RX = re.compile(r"^(?:[\[(]\s*)?(?:www\.)?[-a-z0-9]{1,256}\.[a-z]{2,6}(?:\.[a-z]{2,6})?\b(?:\s*[\])]|[ -]{2,})[ -]*", re.I)


@functools.lru_cache(maxsize=4096)
def radarr_release_title(title):
    """a release title as Radarr's formats see it: "A.Movie" stands for the movie's name (Parser.cs, SimpleReleaseTitle),
    so a name such as Kievan Rus or The MP3 Story matches no format. The file keeps its whole name. Sonarr swaps nothing"""
    site = _SITE_RX.match(title)
    front, rest = (site.group(), title[site.end():]) if site else ("", title)
    plain = _NOT_NAME_RX.sub(lambda m: "." * len(m.group()), rest)
    for rx in _MOVIE_NAME_RXS:
        m = rx.search(plain)
        if m:
            a, b = m.span("name")
            return front + rest[:a] + ("A.Movie" if "." in rest[a:b] else "A Movie") + rest[b:]
    return title


def evaluate(cfs, title, app, filename=None, **over):
    """the formats `cfs` that match. A release (filename None): its title with a trailing media extension stripped,
    as the arr parses it (Radarr without the movie's name: radarr_release_title). A file on disk: its title (scene name, else file name) and its file name WITH the
    extension (`filename`), which title conditions see too (ReleaseTitleSpecification matches either), as the
    arrs score a stored file (CustomFormatCalculationService: Filename = GetFileName(RelativePath)).
    over["size_gib"] is the size the arr hands a Size condition: a release's whole size (a season pack's total:
    Sonarr's DownloadDecisionMaker passes Release.Size, never per episode) or a file's own size"""
    if filename:
        ctx = _parse_ctx(title)
        ctx["filename"] = str(filename)
    else:
        ctx = _parse_ctx(release_title(title))
        if filename is None and app == "radarr":         # "": a file whose name isn't known, scored on its whole title
            ctx["title"] = t = radarr_release_title(ctx["title"])
            ctx["languages"] = _parse_languages(t)
    ctx.update(over)
    ctx.setdefault("title_seen", {})                 # one name, many formats: a shared pattern is searched once
    if isinstance(cfs, PreparedCFs):
        return {name for name, groups in cfs if _prepared_matches(groups, ctx, app)}
    return {c["name"] for c in cfs if cf_matches(c, ctx, app)}


def _base_name(p):
    """the last part of a path the arr stores (either slash: an arr on Windows writes backslashes)"""
    return re.split(r"[\\/]", str(p or ""))[-1]


def stored_file_name(f):
    """the file name, with its extension, of a file the audit snapshot saw (snapshot_file's "file"). A snapshot from
    before 1.0.9 has none: its name is the file name when no scene name was kept, else the scene name, whose file
    is taken as .mkv (the arrs' usual container)"""
    v = f.get("file") if isinstance(f, dict) else None
    if isinstance(v, str) and v:
        return v
    name = str((f or {}).get("name") or "") if isinstance(f, dict) else ""
    if not name:
        return ""
    return name + ".mkv" if f.get("scene") else _base_name(name)


