# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= planning (pure; works against any client)
def _group_member(it):
    """a single quality item moved into a group: a deep copy that keeps every field the arr sent (Sonarr 5's
    minSize/maxSize/preferredSize live here, and a PUT without them sets them to null = unlimited), allowed, with no
    sub-items and no item id (only groups carry one)"""
    m = copy.deepcopy(it)
    m.pop("id", None)
    m["items"], m["allowed"] = [], True
    return m


def merge_qualities(profile):
    changes = []
    for res in (1080, 720):
        items = profile["items"]

        def holds(it, nm):
            if "quality" in it and not it.get("items"):
                return it["quality"]["name"] == nm
            return any(q["quality"]["name"] == nm for q in it.get("items", []))
        bi = next((i for i, it in enumerate(items) if it["allowed"] and holds(it, f"Bluray-{res}p")), None)
        wi = next((i for i, it in enumerate(items) if it["allowed"] and it.get("items") and holds(it, f"WEBDL-{res}p")), None)
        if bi is None or wi is None or bi == wi:
            continue
        web, br = items[wi], items[bi]
        br_items = br["items"] if br.get("items") else [_group_member(br)]
        grp = dict(copy.deepcopy(web), id=web["id"], name=web["name"] if br.get("items") else f"{res}p",
                   allowed=True, items=copy.deepcopy(web["items"]) + br_items)
        new = [it for i, it in enumerate(items) if i not in (wi, bi)]
        pos = sum(1 for i in range(max(wi, bi)) if i not in (wi, bi))
        new.insert(pos, grp)
        profile["items"] = new
        old_ids = {web["id"], br.get("id")} | ({br["quality"]["id"]} if "quality" in br else set())
        old_ids |= {q["quality"]["id"] for q in br_items}
        if profile["cutoff"] in old_ids:
            profile["cutoff"] = web["id"]
        changes.append(f"merged Bluray-{res}p with WEB {res}p")
    for res in (1080, 720):
        items = profile["items"]
        hi = next((i for i, it in enumerate(items) if "quality" in it and not it.get("items")
                   and it["quality"]["name"] == f"HDTV-{res}p" and it["allowed"]), None)
        gi = next((i for i, it in enumerate(items) if it.get("items") and it["allowed"]
                   and any(q["quality"]["name"] == f"WEBDL-{res}p" for q in it["items"])), None)
        if hi is None or gi is None:
            continue
        items[gi]["items"].append(_group_member(items[hi]))
        if profile["cutoff"] == items[hi]["quality"]["id"]:
            profile["cutoff"] = items[gi]["id"]
        del items[hi]
        changes.append(f"HDTV-{res}p moved into the {res}p WEB/Bluray group")
    return changes


def leaf_items(profile):
    """every single-quality item of a profile: the top-level ones and those inside groups"""
    for it in profile.get("items") or []:
        if it.get("items"):
            yield from (x for x in it["items"] if isinstance(x, dict))
        elif it.get("quality"):
            yield it


def profile_sizes(p):
    """Sonarr 5: the per-quality size limits a profile carries, sorted -> ((quality, min, max, preferred), ...).
    All None on apps/versions without them, so read-back compares the same there."""
    rows = [((str((it.get("quality") or {}).get("id")), str((it.get("quality") or {}).get("name"))),
             it.get("minSize"), it.get("maxSize"), it.get("preferredSize")) for it in leaf_items(p)]
    return tuple(sorted(rows, key=lambda x: x[0]))


def profile_size_floor(model, R, profile):
    """Sonarr 5: raise the size floor (MB/min) of the floor qualities in this profile's items, in place. Raise only
    (size_floor_exact also lowers a stricter one). A preferred size under the new floor is raised with it (Sonarr
    refuses preferred < min); a max under the floor is never touched: that item is skipped with a note.
    -> (changes [{quality, old, new, preferred?}], notes)"""
    fl = R.get("size_floor") or {}
    if not fl:
        return [], []
    exact = bool(model.decision("size_floor_exact"))
    rows, notes = [], []
    for it in leaf_items(profile):
        qn = (it.get("quality") or {}).get("name")
        if qn not in fl["names"] or _qs_declared_min(R, qn):
            continue
        cur, new = it.get("minSize"), fl["min"]
        if not ((cur or 0) < new or (exact and cur != new)):
            continue
        if it.get("maxSize") is not None and it["maxSize"] < new:
            notes.append(f"'{profile.get('name')}' {qn}: max size {it['maxSize']} is under the floor {new}; its "
                         "floor is not raised (raise the max in Sonarr first)")
            continue
        row = {"quality": qn, "old": cur, "new": new}
        it["minSize"] = new
        if it.get("preferredSize") is not None and it["preferredSize"] < new:
            row["preferred"] = [it["preferredSize"], new]
            it["preferredSize"] = new
        rows.append(row)
    return rows, notes


CLEANUP_SHAPE_IMPLS = {"ReleaseTitleSpecification", "SourceSpecification", "ResolutionSpecification",
                       "QualityModifierSpecification"}


def cleanup_shape_ok(name, c):
    """a data/tiers.json cleanup_delete name is deleted only when the format looks like the old one of that name:
    title, source, resolution or modifier conditions, and every title regex names the format ('NF' ->
    \\b(nf|netflix)\\b). Anything else (a group, size or language condition, an unrelated regex) is the owner's"""
    specs = c.get("specifications") or []
    if not specs:
        return False
    toks = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if t != "not"]
    toks += [d for t in toks for d in re.findall(r"\d{3,}", t) if d != t]
    pats = [re.compile(re.escape(t[:5]) if len(t) >= 5 else rf"(?<![a-z0-9]){re.escape(t)}(?![a-z])") for t in toks]
    for sp in specs:
        impl = sp.get("implementation")
        if impl not in CLEANUP_SHAPE_IMPLS:
            return False
        if impl == "ReleaseTitleSpecification":
            v = re.sub(r"\\[a-z]", " ", str(sval(sp) or "").lower())
            if not any(p.search(v) for p in pats):
                return False
    return True


def language_guards_on(cfg):
    """features.language_guards: on unless set to false"""
    return (cfg.get("features") or {}).get("language_guards") is not False


def profile_target(R, prof, builder):
    """(scores, thresholds, fields) this live profile should have"""
    scores = dict(R["scores"])
    th = dict(R["thresholds"])
    fields = {}
    v = variant_of(prof["name"])
    if v:
        sc, vth, vf = builder.variant_scores(R, v)
        scores.update(sc)
        th.update(vth)
        fields.update(vf)
    if R.get("profile_language_any") and prof.get("language") is not None:
        fields["language"] = {"id": -1, "name": "Any"}
    if plan_turns_upgrades_on(R, prof.get("name")):
        fields["upgradeAllowed"] = True
    if R.get("mode") == "tiered":
        # the owner's "stop scoring it" for a format this tool didn't build (zero_formats): 0 in every profile it
        # scores, a planned change like any score; never a format of the tool's own
        for n in (builder.cfg.get("zero_formats") or []) if isinstance(builder.cfg.get("zero_formats"), list) else []:
            if isinstance(n, str) and n not in scores and n not in R["cfs"]:
                scores[n] = 0
        # one of the owner's own ranks taken out of the config (or renamed): its old format stops scoring, so no
        # group keeps a rank's points after its rank is gone
        for fi in prof.get("formatItems") or []:
            n = fi.get("name") if isinstance(fi, dict) else None
            if isinstance(n, str) and n.startswith(CUSTOM_TIER_PREFIX) and n not in R["cfs"] and n not in scores:
                scores[n] = 0
    # 1.1.10, whose formats (owned_scores): the owner's format whose job ours does goes to 0 beside it; ours that this
    # setup no longer builds go to 0, and leaving Managed gives the owner's back, in the recorded profiles only
    own = R.get("owned") or {}
    pid = str(prof.get("id"))
    for n in own.get("zero") or ():
        scores[n] = 0
    # a copy made from a recorded profile has no number yet: it starts without our old scores too
    for n in (own.get("own") or {}).get(pid, ()) if prof.get("id") is not None else \
            {x for v in (own.get("own") or {}).values() for x in v}:
        scores.setdefault(n, 0)
    for n, s in ((own.get("give") or {}).get(pid) or {}).items():
        scores.setdefault(n, s)
    return scores, th, fields


def owned_scores(R, cfg, own, cfs, profiles, scored_profiles, renames, deleting, beside, keep):
    """the scores a plan changes because of whose the formats are -> {"zero": the owner's formats whose job ours does,
    "was": {format: {profile id: its score now}} for the record, "own": {profile id: our formats this setup no longer
    builds}, "give": {profile id: {format: the owner's score from before Managed}}}"""
    zero = {n for n in cfg.get("zero_formats") or [] if isinstance(n, str)}
    out = {"zero": sorted(set(beside) - keep), "was": {}, "own": {}, "give": {}}
    for p in scored_profiles:
        for fi in p["formatItems"]:
            if fi["score"] and fi["name"] in beside and fi["name"] not in keep | zero:
                out["was"].setdefault(fi["name"], {})[str(p["id"])] = fi["score"]
    block = own["block"] or {}
    gone = {r["name"] for r in own["rows"].values()} - set(R["cfs"]) - set(R["scores"]) - set(renames) - deleting - keep \
        - set(block.get("left") or []) - set(R["drop_specs"]) - set(R["drop_release_type_specs"]) - set(R["set_spec_values"])
    ids = {c["name"]: c["id"] for c in cfs}
    for p in profiles:
        pid = str(p["id"])
        if pid not in own["profiles"] or left_out_4k(cfg, p) or p["name"] in R["delete_profiles"]:
            continue
        now = {fi["name"]: fi["score"] for fi in p["formatItems"]}
        names = sorted(n for n in gone if now.get(n))
        if names:
            out["own"][pid] = names
        # theirs back: when the library left Managed or its pack is off, and one the owner keeps scored after all
        back = {n: r["scores"][pid] for n, r in (block.get("beside") or {}).items() if pid in r["scores"]
                and (R["mode"] == "addon" or n in keep) and ids.get(n) == r.get("id")
                and now.get(n) == (r.get("ours") or {}).get(pid, 0) != r["scores"][pid]
                and n not in R["scores"] and n not in zero}
        if back:
            out["give"][pid] = back
    return out


def plan_turns_upgrades_on(R, pname):
    """does the plan turn Upgrades Allowed on for this profile? Yes for a profile the library scores
    (score_profiles) and its Lossless / Efficient copies; never a Keep copy (Keep keeps upgrades off), never where the
    owner's quality_profiles entry sets upgrade_allowed itself, never on an add-on or protected library"""
    if not isinstance(pname, str) or variant_of(pname) == "Keep":
        return False
    base = base_of(pname)
    if base not in (R.get("upgrades_on") or ()):
        return False
    return "upgrade_allowed" not in ((R.get("profile_settings") or {}).get(base) or {})


def apply_profile(profile, scores, th, fields, R):
    """set a profile to what it should have -> what changed, in words: its settings first, then its scores"""
    sc = []
    for fi in profile["formatItems"]:
        if fi["name"] in scores and fi["score"] != scores[fi["name"]]:
            sc.append(f"{fi['name']}: {fi['score']} -> {scores[fi['name']]}")
            fi["score"] = scores[fi["name"]]
    return apply_profile_settings(profile, th, fields, R) + sc


def apply_profile_settings(profile, th, fields, R):
    ch = []
    for k, v in th.items():
        if profile.get(k) != v:
            ch.append(f"{k}: {profile.get(k)} -> {v}")
            profile[k] = v
    for k, v in fields.items():
        cur = profile.get(k)
        if k == "language":
            if (cur or {}).get("id") != v["id"]:
                # in words, without the config key
                why = ", because the language formats decide now, not the profile (with the language guards on they " \
                      "refuse foreign dubs; a film in another original language isn't refused)" \
                    if R.get("profile_language_any") and v.get("id") == -1 else ""
                ch.append(f"language: {(cur or {}).get('name')} -> {v['name']}{why}")
                profile[k] = v
        elif k == "upgradeAllowed" and v is True:
            if cur is not True:
                # in words, so the owner reads it in the plan before Apply
                ch.append(f"Upgrades Allowed: {'off' if cur is False else 'not set'} -> on (a scored profile with "
                          "upgrades off never upgrades: the upgrade search skips its titles)")
                profile[k] = v
        elif cur != v:
            ch.append(f"{k}: {cur} -> {v}")
            profile[k] = v
    spec = (R.get("profile_settings") or {}).get(base_of(profile.get("name") or ""))
    if spec and spec.get("qualities"):
        # the owner laid out this profile's qualities: the tool's own merges and BR-DISK rule stay out of it
        return ch + profile_settings_apply(profile, spec, fields)
    if R.get("merge"):
        ch += merge_qualities(profile)
    if R.get("merge_remux"):
        items = profile["items"]
        ri = next((i for i, it in enumerate(items) if "quality" in it and not it.get("items")
                   and it["quality"]["name"] == "Remux-1080p" and it["allowed"]), None)
        gi = next((i for i, it in enumerate(items) if it.get("items") and it["allowed"]
                   and any(q["quality"]["name"] == "Bluray-1080p" for q in it["items"])), None)
        if ri is not None and gi is not None:
            items[gi]["items"].append(_group_member(items[ri]))
            if profile["cutoff"] == items[ri]["quality"]["id"]:
                profile["cutoff"] = items[gi]["id"]
            del items[ri]
            ch.append("Remux-1080p moved into the 1080p group")
    if R.get("no_brdisk"):
        for it in profile["items"]:
            if "quality" in it and not it.get("items") and it["quality"]["name"] == "BR-DISK" and it["allowed"] \
                    and profile["cutoff"] != it["quality"]["id"]:
                it["allowed"] = False
                ch.append("BR-DISK disallowed")
    if spec:
        ch += profile_settings_apply(profile, spec, fields)
    return ch


# ================================================================= owner-declared profile settings (docs/profiles.md)
# Opt in per library: quality_profiles (cutoff, upgrades, allowed qualities and their order/grouping, language),
# delay_profiles and, on Sonarr, release_profiles. Only the keys the owner wrote are managed; every other field is
# kept as the arr sent it. Nothing is ever deleted: a delay or release profile the config doesn't name is reported.
QP_KEYS = {"cutoff", "upgrade_allowed", "language", "qualities"}
QP_LANGUAGES = {"any": {"id": -1, "name": "Any"}, "original": {"id": -2, "name": "Original"}}
# config key -> the arr's field (Radarr and Sonarr /api/v3/delayprofile)
DELAY_FIELDS = {"enable_usenet": "enableUsenet", "enable_torrent": "enableTorrent",
                "preferred_protocol": "preferredProtocol", "usenet_delay": "usenetDelay",
                "torrent_delay": "torrentDelay", "bypass_if_highest_quality": "bypassIfHighestQuality",
                "bypass_if_above_score": "bypassIfAboveCustomFormatScore",
                "minimum_score": "minimumCustomFormatScore"}
DELAY_NEW = {"enableUsenet": True, "enableTorrent": True, "preferredProtocol": "usenet", "usenetDelay": 0,
             "torrentDelay": 0, "bypassIfHighestQuality": False, "bypassIfAboveCustomFormatScore": False,
             "minimumCustomFormatScore": 0}
# Sonarr /api/v3/releaseprofile: name is the match key, never changed
RELEASE_FIELDS = {"enabled": "enabled", "required": "required", "ignored": "ignored", "indexer": "indexerId"}
# Sonarr 5 keeps a list of indexers; its v3 API turns indexerId 0 ("any") into [0], which matches no indexer
# (Sonarr issue 9418), and still answers 0 on a read, so nothing would show it
ANY_INDEXER_V5 = ("it is for any indexer, and Sonarr 5 would save it as one that matches no indexer, so it would "
                  "silently stop working (Sonarr issue 9418)")
RELEASE_NEW = {"enabled": True, "required": [], "ignored": [], "indexerId": 0}


def _is_int(v, lo=0):
    return isinstance(v, int) and not isinstance(v, bool) and v >= lo


def _strs(v, nonempty=True):
    return isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v) and bool(v or not nonempty)


def profile_conf_errors(inst, cfg):
    """config errors in one instance's quality_profiles / delay_profiles / release_profiles (pure; [] = fine)"""
    errs = []
    keys = [k for k in ("quality_profiles", "delay_profiles", "release_profiles", "quality_sizes")
            if cfg.get(k) is not None]
    if keys and cfg.get("mode") == "protect":
        errs.append(f"instance {inst} is protected (Read only): {', '.join(keys)} would never be written; remove "
                    "them or change the mode")
    qp = cfg.get("quality_profiles")
    if qp is not None:
        if not isinstance(qp, dict) or not [k for k in qp if not k.startswith("_")]:
            errs.append(f'instance {inst}: quality_profiles is {{"<profile name>": {{"cutoff": ..., '
                        '"upgrade_allowed": ..., "qualities": [...]}}}} (see docs/profiles.md)')
            qp = {}
        for pn, sp in qp.items():
            if pn.startswith("_"):
                continue
            where = f"instance {inst} quality_profiles '{pn}'"
            if variant_of(pn):
                errs.append(f"{where}: name the base profile ('{base_of(pn)}'); its variants follow it")
            if not isinstance(sp, dict) or not [k for k in sp if not k.startswith("_")]:
                errs.append(f"{where}: needs at least one of {sorted(QP_KEYS)}")
                continue
            bad = sorted(k for k in sp if not k.startswith("_") and k not in QP_KEYS)
            if bad:
                errs.append(f"{where}: unknown key(s) {bad} (known: {sorted(QP_KEYS)})")
            if "upgrade_allowed" in sp and not isinstance(sp["upgrade_allowed"], bool):
                errs.append(f"{where}: upgrade_allowed must be true or false")
            if "language" in sp:
                lg = sp["language"]
                if cfg.get("app") != "radarr":
                    errs.append(f"{where}: Sonarr 4+ quality profiles have no language (use a language custom "
                                "format instead)")
                elif (cfg.get("features") or {}).get("profile_language_any"):
                    errs.append(f"{where}: language is set here and by features.profile_language_any; keep one")
                elif not ((isinstance(lg, str) and lg.lower() in QP_LANGUAGES) or
                          (isinstance(lg, dict) and _is_int(lg.get("id"), -2) and isinstance(lg.get("name"), str))):
                    errs.append(f'{where}: language is "Any", "Original" or {{"id": N, "name": "..."}} (the id '
                                "from Radarr/Sonarr's /api/v3/language)")
            tops = None
            if "qualities" in sp:
                q = sp["qualities"]
                names, tops = [], []
                if not isinstance(q, list) or not q:
                    errs.append(f"{where}: qualities is a non-empty list, highest first: quality names, or "
                                '{"name": "group", "qualities": [...]} for a group')
                    q = []
                for e in q:
                    if isinstance(e, str) and e.strip():
                        names.append(e)
                        tops.append(e)
                    elif isinstance(e, dict) and isinstance(e.get("name"), str) and e["name"].strip() and \
                            _strs(e.get("qualities")) and not (set(e) - {"name", "qualities"}):
                        names += [e["name"]] + e["qualities"]
                        tops.append(e["name"])
                    else:
                        errs.append(f"{where}: qualities entry {e!r} is not a quality name or "
                                    '{"name": "group", "qualities": ["...", ...]}')
                dup = sorted({n for n in names if names.count(n) > 1})
                if dup:
                    errs.append(f"{where}: qualities names {dup} more than once")
            if "cutoff" in sp:
                if not isinstance(sp["cutoff"], str) or not sp["cutoff"].strip():
                    errs.append(f"{where}: cutoff is the name of a quality or group (the UI's Upgrade Until)")
                elif tops is not None and sp["cutoff"] not in tops:
                    errs.append(f"{where}: cutoff '{sp['cutoff']}' is not one of its qualities' top-level entries "
                                f"{tops}")
    dp = cfg.get("delay_profiles")
    if dp is not None:
        if not isinstance(dp, list) or not dp:
            errs.append(f'instance {inst}: delay_profiles is a list of {{"tags": [], ...}} (see docs/profiles.md)')
            dp = []
        seen = []
        for i, e in enumerate(dp):
            where = f"instance {inst} delay_profiles[{i}]"
            if not isinstance(e, dict) or not _strs(e.get("tags"), nonempty=False):
                errs.append(f"{where}: needs \"tags\": a list of tag names ([] = the default profile)")
                continue
            bad = sorted(k for k in e if not k.startswith("_") and k not in set(DELAY_FIELDS) | {"tags"})
            if bad:
                errs.append(f"{where}: unknown key(s) {bad} (known: tags, {', '.join(sorted(DELAY_FIELDS))})")
            if not set(e) & set(DELAY_FIELDS):
                errs.append(f"{where}: sets nothing (known: {', '.join(sorted(DELAY_FIELDS))})")
            ts = sorted(t.lower() for t in e["tags"])
            if ts in seen:
                errs.append(f"{where}: another entry has the same tags {ts}")
            seen.append(ts)
            for k in ("enable_usenet", "enable_torrent", "bypass_if_highest_quality", "bypass_if_above_score"):
                if k in e and not isinstance(e[k], bool):
                    errs.append(f"{where}: {k} must be true or false")
            for k in ("usenet_delay", "torrent_delay"):
                if k in e and not _is_int(e[k]):
                    errs.append(f"{where}: {k} is whole minutes, 0 or more")
            if "minimum_score" in e and not _is_int(e["minimum_score"], -10 ** 6):
                errs.append(f"{where}: minimum_score must be a whole number")
            if "preferred_protocol" in e and e["preferred_protocol"] not in ("usenet", "torrent"):
                errs.append(f"{where}: preferred_protocol is \"usenet\" or \"torrent\"")
            if e.get("enable_usenet") is False and e.get("enable_torrent") is False:
                errs.append(f"{where}: usenet and torrent can't both be off")
    rp = cfg.get("release_profiles")
    if rp is not None:
        if cfg.get("app") != "sonarr":
            errs.append(f"instance {inst}: release_profiles are managed on Sonarr only")
        if not isinstance(rp, list) or not rp:
            errs.append(f'instance {inst}: release_profiles is a list of {{"name": "...", ...}} (see '
                        "docs/profiles.md)")
            rp = []
        names = []
        for i, e in enumerate(rp):
            where = f"instance {inst} release_profiles[{i}]"
            if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not e["name"].strip():
                errs.append(f"{where}: needs a \"name\" (how the tool finds it in Sonarr)")
                continue
            where = f"instance {inst} release profile '{e['name']}'"
            if e["name"] in names:
                errs.append(f"{where}: named twice")
            names.append(e["name"])
            bad = sorted(k for k in e if not k.startswith("_") and k not in set(RELEASE_FIELDS) | {"name", "tags"})
            if bad:
                errs.append(f"{where}: unknown key(s) {bad} (known: name, tags, {', '.join(sorted(RELEASE_FIELDS))})")
            if "enabled" in e and not isinstance(e["enabled"], bool):
                errs.append(f"{where}: enabled must be true or false")
            for k in ("required", "ignored"):
                if k in e and not _strs(e[k], nonempty=False):
                    errs.append(f"{where}: {k} is a list of terms (text, or /regex/)")
            if "tags" in e and not _strs(e["tags"], nonempty=False):
                errs.append(f"{where}: tags is a list of tag names")
            if "indexer" in e and e["indexer"] is not None and not (isinstance(e["indexer"], str) and
                                                                    e["indexer"].strip()):
                errs.append(f"{where}: indexer is an indexer's name, or null for any")
    errs += quality_sizes_conf_errors(inst, cfg)
    return errs


def _qname(it):
    """a top-level item's name: a group's name or the quality's"""
    return it.get("name") if it.get("items") else (it.get("quality") or {}).get("name")


def quality_layout(items):
    """comparable shape of a profile's items, highest first: (name, allowed, members) per top-level entry"""
    return [(_qname(it), bool(it.get("allowed")), tuple((q.get("quality") or {}).get("name") for q in it["items"])
             if it.get("items") else None) for it in reversed(items or [])]


def allowed_layout(items):
    """the allowed entries, highest first, as a short text: 'WEB 1080p (WEBDL-1080p+WEBRip-1080p), HDTV-720p'"""
    return ", ".join(str(n) + (f" ({'+'.join(map(str, m))})" if m else "")
                     for n, a, m in quality_layout(items) if a) or "(none)"


QUALITY_RES_RX = re.compile(r"(\d{3,4})p(?![a-z])", re.I)     # "WEBDL-1080p", "Remux-2160p", "Bluray-480p"
QUALITY_SD_NAMES = frozenset({"sdtv", "dvd", "dvd-r", "dvdscr", "regional", "tvrip"})


def quality_res(name):
    """a quality's resolution from its name (1080 for "WEBDL-1080p", 480 for SDTV or DVD), or 0 when the name has
    none ("Unknown", "Raw-HD", a CAM)"""
    s = str(name or "").strip()
    m = QUALITY_RES_RX.search(s)
    if m and int(m.group(1)) in (360, 480, 540, 576, 720, 1080, 1440, 2160, 4320):
        return 576 if int(m.group(1)) == 576 else 480 if int(m.group(1)) < 576 else int(m.group(1))
    return 480 if s.lower() in QUALITY_SD_NAMES else 0


def mixed_resolution_groups(allowed):
    """the allowed groups of a profile that hold qualities of more than one resolution -> [(group name, [resolutions,
    highest first])]. allowed: [(name, members or None)] (quality_layout's allowed entries, or the Profiles view's
    "allowed" list). The arr ranks every quality in one group the same, so inside it the format score alone decides
    and a 720p release can beat a 1080p one (docs/tiers.md, How resolution is ranked)"""
    out = []
    for a in allowed or []:
        if not isinstance(a, (list, tuple)) or len(a) < 2 or not isinstance(a[1], (list, tuple)):
            continue
        res = sorted({quality_res(q) for q in a[1]} - {0}, reverse=True)
        if len(res) > 1:
            out.append((str(a[0] or ""), res))
    return out


def mixed_resolution_words(app, profile, group, res, stage=True):
    """one plain warning for a profile group of several resolutions: what it does and what the owner can do in the
    arr (this tool never regroups a profile on its own). stage: say the Profiles page can stage the order too (not
    for a Read only library)"""
    rs = " and ".join(f"{r}p" for r in res)
    arr = {"radarr": "Radarr", "sonarr": "Sonarr"}.get(app, str(app).capitalize())
    return (f"quality profile '{profile}' groups {rs} together in '{group}', so {arr} ranks them the same and the "
            f"format score alone decides: a {res[-1]}p release with a higher score is taken over a {res[0]}p one. To "
            f"prefer {res[0]}p, open {arr} → Settings → Profiles → {profile}, take the qualities out of '{group}' "
            f"and put the {res[0]}p ones above" + (" (or stage the allowed qualities, highest first, on Profiles)"
                                                    if stage else "") + ". Optimizearr never regroups a profile on its own")


def profile_resolution_warnings(app, profiles, names=None):
    """the mixed-resolution warnings for a library's quality profiles (the live /qualityprofile list): with names (its
    score_profiles), only the profiles the plan scores (named, a copy of a named one, or already carrying a format
    score); else every one. Read-only"""
    out = []
    for p in profiles or []:
        if not isinstance(p, dict):
            continue
        if names and p.get("name") not in names and base_of(str(p.get("name") or "")) not in names and not any(
                isinstance(fi, dict) and fi.get("score") for fi in p.get("formatItems") or []):
            continue
        allowed = [(n, m) for n, a, m in quality_layout([x for x in p.get("items") or [] if isinstance(x, dict)])
                   if a]
        out += [mixed_resolution_words(app, p.get("name"), g, r) for g, r in mixed_resolution_groups(allowed)]
    return out


def remux_first(allowed):
    """a 1080p remux quality a profile allows above its other 1080p qualities -> its name, or "". allowed: as
    mixed_resolution_groups takes it, highest first. Radarr and Sonarr compare quality before score, so there a remux
    wins over every encode whatever it scores. "" when it shares their group (the score decides) or ranks below them"""
    found = ""
    for a in allowed or []:
        if not isinstance(a, (list, tuple)) or not a:
            continue
        names = [str(q) for q in (a[1] if len(a) > 1 and isinstance(a[1], (list, tuple)) and a[1] else [a[0]])]
        hd = [n for n in names if quality_res(n) == 1080]
        if any("remux" not in n.lower() for n in hd):
            return found
        found = found or (hd[0] if hd else "")
    return ""


def remux_first_words(app, profile, quality, stage=True):
    """one plain warning for remux_first: what it does, and the owner's way out (this tool never turns a quality off
    on its own). stage: as mixed_resolution_words"""
    arr = {"radarr": "Radarr", "sonarr": "Sonarr"}.get(app, str(app).capitalize())
    return (f"quality profile '{profile}' allows {quality} above the other 1080p qualities, and {arr} compares quality "
            "before score: for a title it still looks for, a remux wins over every x265 and x264 encode, and no encode "
            f"replaces it later. For small files, open {arr} → Settings → Profiles → {profile} and untick {quality}" +
            (" (or stage the allowed qualities on Profiles)" if stage else "") + ". A title that only exists as a remux "
            "is then not taken. Optimizearr never turns it off on its own")


def remux_first_warnings(cfg, app, profiles):
    """remux_first_words for the profiles a Managed library scores. Not for a Keep copy (it keeps the file it has), a
    4K profile left alone, or a profile whose qualities the owner listed in the config (quality_profiles)"""
    if not isinstance(cfg, dict) or cfg.get("mode") != "tiered":
        return []
    listed = {n for n, s in (cfg.get("quality_profiles") or {}).items() if isinstance(s, dict) and s.get("qualities")} \
        if isinstance(cfg.get("quality_profiles"), dict) else set()
    sp = [x for x in cfg.get("score_profiles") or [] if isinstance(x, str)] \
        if isinstance(cfg.get("score_profiles"), list) else []
    out = []
    for p in profiles or []:
        name = str((p or {}).get("name") or "") if isinstance(p, dict) else ""
        if not name or base_of(name) in listed or variant_of(name) == "Keep" or left_out_4k(cfg, p) or not (
                scored_by_name(name, sp) or any(isinstance(fi, dict) and fi.get("score")
                                                for fi in p.get("formatItems") or [])):
            continue
        q = remux_first([(n, m) for n, a, m in quality_layout([x for x in p.get("items") or [] if isinstance(x, dict)])
                         if a])
        if q:
            out.append(remux_first_words(app, name, q))
    return out


def cutoff_name(profile):
    """the profile's cutoff (Upgrade Until) by name: a group's id or a quality's id -> its name"""
    c = profile.get("cutoff")
    for it in profile.get("items") or []:
        if it.get("items") and it.get("id") == c:
            return it.get("name")
        if not it.get("items") and (it.get("quality") or {}).get("id") == c:
            return it["quality"].get("name")
    return None if c is None else f"#{c}"


def layout_items(profile, entries):
    """the profile's items laid out as the owner listed them (highest first, each listed entry allowed). Every quality
    the arr sent stays in the profile with all its fields (Sonarr 5's sizes); unlisted ones keep their order below,
    not allowed. A live group whose name is listed is reused (its id kept); a new group gets the next free id."""
    pname = profile.get("name")
    leaves = {}
    for q in leaf_items(profile):
        leaves.setdefault((q.get("quality") or {}).get("name"), q)
    listed_q = [n for e in entries for n in ([e] if isinstance(e, str) else e["qualities"])]
    gnames = {e["name"] for e in entries if isinstance(e, dict)}
    unknown = [n for n in listed_q if n not in leaves]
    if unknown:
        die(f"profile '{pname}': quality {unknown} is not in this profile (names as Radarr/Sonarr shows them, e.g. "
            f"{sorted(str(n) for n in leaves if n)[:8]})")
    groups = {it.get("name"): it for it in profile.get("items") or [] if it.get("items")}
    clash = sorted(n for n in gnames if n in leaves)
    if clash:
        die(f"profile '{pname}': group name {clash} is also a quality name")
    nid = max([g["id"] for g in groups.values() if _is_int(g.get("id"))] + [999]) + 1
    top = []
    for e in entries:
        if isinstance(e, str):
            x = copy.deepcopy(leaves[e])
            x.pop("id", None)
            x.update(items=[], allowed=True)
            top.append(x)
            continue
        if e["name"] in groups:
            g = copy.deepcopy(groups[e["name"]])
        else:
            g, nid = {"id": nid, "name": e["name"]}, nid + 1
        g.update(items=[_group_member(leaves[n]) for n in e["qualities"]], allowed=True)
        top.append(g)
    rest, listed = [], set(listed_q)
    for it in profile.get("items") or []:
        if it.get("items"):
            mem = [q for q in it["items"] if (q.get("quality") or {}).get("name") not in listed]
            if len(mem) == len(it["items"]) and it.get("name") not in gnames:
                rest.append(dict(copy.deepcopy(it), allowed=False))
                continue
            for q in mem:
                x = copy.deepcopy(q)
                x.update(items=[], allowed=False)
                rest.append(x)
        elif (it.get("quality") or {}).get("name") not in listed:
            rest.append(dict(copy.deepcopy(it), allowed=False))
    return rest + list(reversed(top))


def profile_settings_apply(profile, spec, fields=None):
    """set the owner's declared settings on one profile, in place -> change strings. fields: the variant's own fields
    (Keep: upgradeAllowed false), which win over the declaration. Unresolvable names stop (die)."""
    fields = fields or {}
    ch = []
    old_cut = cutoff_name(profile)
    if spec.get("qualities"):
        new = layout_items(profile, spec["qualities"])
        if quality_layout(new) != quality_layout(profile.get("items")):
            ch.append(f"qualities: {allowed_layout(profile.get('items'))} -> {allowed_layout(new)}")
            profile["items"] = new
            if "cutoff" not in spec:          # keep the cutoff where it was, by name (a group's id may be new)
                hit = next((it for it in new if _qname(it) == old_cut and it.get("allowed")), None)
                if hit is None:
                    die(f"profile '{profile.get('name')}': its cutoff '{old_cut}' is not allowed in the declared "
                        "qualities; add \"cutoff\" to its quality_profiles entry")
                profile["cutoff"] = hit["id"] if hit.get("items") else hit["quality"]["id"]
    if spec.get("cutoff") is not None:
        hit = next((it for it in profile.get("items") or [] if _qname(it) == spec["cutoff"]), None)
        if hit is None or not hit.get("allowed"):
            die(f"profile '{profile.get('name')}': cutoff '{spec['cutoff']}' is not an allowed top-level quality or "
                f"group in it (allowed: {allowed_layout(profile.get('items'))})")
        want = hit["id"] if hit.get("items") else hit["quality"]["id"]
        if profile.get("cutoff") != want:
            ch.append(f"cutoff: {old_cut} -> {spec['cutoff']}")
            profile["cutoff"] = want
    if "upgrade_allowed" in spec and "upgradeAllowed" not in fields and \
            profile.get("upgradeAllowed") != spec["upgrade_allowed"]:
        ch.append(f"upgradeAllowed: {profile.get('upgradeAllowed')} -> {spec['upgrade_allowed']}")
        profile["upgradeAllowed"] = spec["upgrade_allowed"]
    if spec.get("language") is not None and "language" not in fields:
        lg = spec["language"]
        lg = QP_LANGUAGES[lg.lower()] if isinstance(lg, str) else {"id": lg["id"], "name": lg["name"]}
        if "language" not in profile:
            die(f"profile '{profile.get('name')}' has no language field; remove language from its quality_profiles "
                "entry")
        if (profile.get("language") or {}).get("id") != lg["id"]:
            ch.append(f"language: {(profile.get('language') or {}).get('name')} -> {lg['name']}")
            profile["language"] = dict(lg)
    return ch


def variant_fields(model, R, profile):
    """the fields a profile's variant rules (and profile_language_any) set: they win over a declared setting"""
    v = variant_of(profile.get("name") or "")
    # one of the owner's styles (1.1.1) takes Efficient's fields when it is built from Efficient, none otherwise
    vd = model.d["variants"].get(v) or (model.d["variants"].get("Efficient")
                                        if (R.get("style_from") or {}).get(v) == "Efficient" else None)
    fields = dict((vd or {}).get("fields") or {}) if v else {}
    if R.get("profile_language_any") and profile.get("language") is not None:
        fields["language"] = {"id": -1, "name": "Any"}
    return fields


def profile_settings_invariants(model, name, R, profiles):
    """every declared profile exists, and it and its variants hold the declared settings"""
    fails = []
    want = R.get("profile_settings") or {}
    have = {p.get("name") for p in profiles or []}
    for pn in sorted(set(want) - have):
        fails.append(f"{name}: quality_profiles names profile '{pn}', which does not exist")
    for p in profiles or []:
        sp = want.get(base_of(p.get("name") or ""))
        if not sp or p.get("name") in (R.get("delete_profiles") or ()):
            continue
        try:
            ch = profile_settings_apply(copy.deepcopy(p), sp, variant_fields(model, R, p))
        except Abort as e:
            ch = [str(e)]
        fails += [f"{name}: '{p['name']}' {c}" for c in ch]
    return fails


def _tag_ids(name, labels, tags, what):
    by = {str(t.get("label") or "").lower(): t.get("id") for t in tags or []}
    miss = [x for x in labels if x.lower() not in by]
    if miss:
        die(f"{name}: {what} names tag(s) {miss} that don't exist; create them in Settings > Tags first")
    return sorted(by[x.lower()] for x in labels)


def _terms(v):
    """release-profile terms as a list (Sonarr 4 sends a list; older ones a comma-separated string)"""
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return list(v or [])


def plan_delay_profiles(name, want, live):
    """-> (ops [{id|None, label, body, changes}], notes). Matched to the live profile with the same tags; only the
    declared fields change; one that doesn't exist is created; one the config doesn't name is never touched."""
    if want is None:
        return None, []
    if live.get("delayprofiles") is None:
        die(f"{name}: delay profiles were not read; nothing planned")
    out, matched = [], set()
    for e in want:
        tids = _tag_ids(name, e["tags"], live.get("tags"), "delay_profiles")
        label = "default (no tags)" if not tids else "tags " + ", ".join(sorted(e["tags"]))
        cands = [d for d in live["delayprofiles"] if sorted(d.get("tags") or []) == tids]
        if len(cands) > 1:
            die(f"{name}: {len(cands)} delay profiles have {label}; leave one and re-plan")
        body = {DELAY_FIELDS[k]: v for k, v in e.items() if k in DELAY_FIELDS}
        if cands:
            d = cands[0]
            matched.add(d.get("id"))
            new = dict(d, **body)
            ch = [f"{k}: {d.get(k)} -> {v}" for k, v in body.items() if d.get(k) != v]
        else:
            if not tids:
                die(f"{name}: there is no default delay profile (the one with no tags) to set")
            d = None
            new = dict(DELAY_NEW, **body)
            ch = [f"{k}: (new) {v}" for k, v in sorted(new.items())]
            new["tags"] = tids
        if not (new.get("enableUsenet") or new.get("enableTorrent")):
            die(f"{name}: delay profile {label} would have usenet and torrent both off")
        if ch:
            out.append({"id": d.get("id") if d else None, "label": label, "body": new, "changes": ch})
    notes = []
    extra = [d for d in live["delayprofiles"] if d.get("id") not in matched]
    if extra:
        notes.append(f"{len(extra)} delay profile(s) not in the config, left as they are (tag ids "
                     f"{[d.get('tags') or [] for d in extra][:6]})")
    return out, notes


def plan_release_profiles(name, want, live):
    """-> (ops [{id|None, name, body, changes}], notes): Sonarr release profiles matched by name; only the declared
    fields change; never deleted"""
    if want is None:
        return None, []
    if live.get("releaseprofiles") is None:
        die(f"{name}: release profiles were not read (Sonarr only); nothing planned")
    out, seen = [], set()
    idx = {str(i.get("name") or "").lower(): i.get("id") for i in live.get("indexers") or []}

    def same(k, a, b):
        if k in ("required", "ignored"):
            return _terms(a) == _terms(b)
        if k == "tags":
            return sorted(a or []) == sorted(b or [])
        return a == b
    for e in want:
        cands = [r for r in live["releaseprofiles"] if r.get("name") == e["name"]]
        if len(cands) > 1:
            die(f"{name}: {len(cands)} release profiles are named '{e['name']}'; rename or remove one and re-plan")
        body = {}
        for k, f in RELEASE_FIELDS.items():
            if k not in e:
                continue
            v = e[k]
            if k == "indexer":
                if v is None:
                    v = 0
                elif v.lower() not in idx:
                    die(f"{name}: release profile '{e['name']}' names indexer '{v}', which {name} doesn't have")
                else:
                    v = idx[v.lower()]
            body[f] = list(v) if k in ("required", "ignored") else v
        if "tags" in e:
            body["tags"] = _tag_ids(name, e["tags"], live.get("tags"), f"release profile '{e['name']}'")
        if cands:
            r = cands[0]
            seen.add(r.get("id"))
            new = dict(r, **body)
            ch = [f"{k}: {r.get(k)} -> {v}" for k, v in body.items() if not same(k, r.get(k), v)]
        else:
            r = None
            new = dict(RELEASE_NEW, tags=[])
            new.update(body, name=e["name"])
            if not (new["required"] or new["ignored"]):
                die(f"{name}: new release profile '{e['name']}' needs a required or ignored term (Sonarr refuses one "
                    "without)")
            ch = [f"{k}: (new) {new[k]}" for k in ("enabled", "required", "ignored", "indexerId", "tags")]
        if ch and live.get("sizes_in_profiles") and not new.get("indexerId"):
            die(f"{name}: release profile '{e['name']}' can't be saved: {ANY_INDEXER_V5}. Name one indexer for it, or take "
                "it out of release_profiles and set it in Sonarr")
        if ch:
            out.append({"id": r.get("id") if r else None, "name": e["name"], "body": new, "changes": ch})
    notes = []
    if live.get("sizes_in_profiles") and any(o["id"] for o in out):          # Sonarr 5
        notes.append("Sonarr 5: a release profile this plan changes keeps only one indexer. If you gave one several "
                     "in Sonarr, set them there again after Apply")
    extra = [r for r in live["releaseprofiles"] if r.get("id") not in seen]
    if extra:
        notes.append(f"{len(extra)} release profile(s) not in the config, left as they are: "
                     f"{[r.get('name') or '#' + str(r.get('id')) for r in extra][:6]}")
    return out, notes


def resource_invariants(name, R, live):
    """the declared delay and release profiles hold on this state (live, or the simulated state after a plan)"""
    fails = []
    for what, fn, want in (("delay profile", plan_delay_profiles, R.get("delay_profiles")),
                           ("release profile", plan_release_profiles, R.get("release_profiles"))):
        if want is None:
            continue
        try:
            ops, _ = fn(name, want, live)
        except Abort as e:
            fails.append(str(e))
            continue
        for o in ops or []:
            fails.append(f"{name}: {what} {o.get('label') or repr(o.get('name'))}: " + "; ".join(o["changes"][:4]))
    return fails + quality_size_invariants(name, R, live)


def _extra_sig(x, keys):
    return {k: (_terms(x.get(k)) if k in ("required", "ignored") else sorted(x.get(k) or []) if k == "tags"
                else x.get(k)) for k in keys}


def execute_profiles_extra(cli, ops, log, readback=True):
    """write the planned delay and release profiles (PUT one that exists, POST a new one) and read each back"""
    name = ops["instance"]
    for kind, path, key, fields in (("delay profile", "/delayprofile", "delay_profiles",
                                     list(DELAY_FIELDS.values()) + ["tags"]),
                                    ("release profile", "/releaseprofile", "release_profiles",
                                     list(RELEASE_FIELDS.values()) + ["tags", "name"])):
        for o in ops.get(key) or []:
            label = o.get("label") or f"'{o.get('name')}'"
            if o.get("id") is None:
                made = cli.post(path, {k: v for k, v in o["body"].items() if k != "id"}) or {}
                rid = made.get("id")
            else:
                cli.put(f"{path}/{o['id']}", o["body"])
                rid = o["id"]
            if readback:
                got = next((x for x in cli.get(path) or [] if x.get("id") == rid), None) if rid is not None else None
                keys = [k for k in fields if k in o["body"]]
                if not got or _extra_sig(got, keys) != _extra_sig(o["body"], keys):
                    die(f"read-back mismatch for {kind} {label} on {name}")
            log(f"  {'created' if o.get('id') is None else 'updated'} {kind} {label}: " + "; ".join(o["changes"][:6]))


# ================================================================= owner-declared quality sizes (docs/profiles.md)
# quality_sizes per library, {"<quality>": {"min": MB/min, "preferred": ..., "max":
# ...}}, opt in like quality_profiles and managed the same way: plan lists each change, apply writes it through
# /qualitydefinition/update (Radarr, Sonarr 4) or, on Sonarr 5 where sizes live in the profiles, in each profile's
# items (never /qualitydefinition/update there), reads it back and re-plans to empty; verify and drift fail on a
# difference. Only the keys the owner wrote change; a quality it names gets them in every profile (Sonarr 5), as the
# global definition did. The size floor (features.size_floor) leaves a quality whose min is declared here alone.
QS_FIELDS = {"min": "minSize", "preferred": "preferredSize", "max": "maxSize"}
QS_LIMIT = {"radarr": 2000, "sonarr": 1000}       # MB/min: the most the arr's own size slider takes


def quality_sizes_want(cfg):
    """the declared quality sizes ({quality: {min/preferred/max: value}}), or None when the library has none"""
    qs = cfg.get("quality_sizes")
    if not isinstance(qs, dict):
        return None
    out = {q: {k: v for k, v in sp.items() if k in QS_FIELDS} for q, sp in qs.items()
           if not str(q).startswith("_") and isinstance(sp, dict)}
    return out or None


def _qs_num(v):
    # json.load takes NaN and Infinity, which slip past every < and > check
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def quality_sizes_conf_errors(inst, cfg):
    """config errors in one instance's quality_sizes (pure; [] = fine)"""
    qs = cfg.get("quality_sizes")
    if qs is None:
        return []
    errs = []
    eg = '{"<quality name>": {"min": 5, "preferred": 30, "max": 100}} in MB per minute (see docs/profiles.md)'
    if not isinstance(qs, dict) or not [k for k in qs if not str(k).startswith("_")]:
        return [f"instance {inst}: quality_sizes is {eg}"]
    top = QS_LIMIT.get(cfg.get("app"), 1000)
    for q, sp in qs.items():
        if str(q).startswith("_"):
            continue
        where = f"instance {inst} quality_sizes '{q}'"
        if not str(q).strip() or len(str(q)) > 60 or any(ord(c) < 32 for c in str(q)):
            errs.append(f"{where}: name a quality as Radarr/Sonarr does (WEBDL-1080p, Bluray-2160p ...)")
            continue
        if not isinstance(sp, dict) or not [k for k in sp if not str(k).startswith("_")]:
            errs.append(f"{where}: needs at least one of min, preferred, max")
            continue
        bad = sorted(k for k in sp if not str(k).startswith("_") and k not in QS_FIELDS)
        if bad:
            errs.append(f"{where}: unknown key(s) {bad} (known: max, min, preferred)")
        for k in QS_FIELDS:
            if k not in sp:
                continue
            v = sp[k]
            if v is None and k == "min":
                errs.append(f"{where}: min is a number (0 for none)")
            elif v is not None and (not _qs_num(v) or v < 0 or v > top):
                errs.append(f"{where}: {k} is MB per minute from 0 to {top}" + ("" if k == "min" else
                                                                                  ", or null for no limit"))
        vals = [(k, sp.get(k)) for k in ("min", "preferred", "max") if _qs_num(sp.get(k))]
        for i, (a, x) in enumerate(vals):
            for b, y in vals[i + 1:]:
                if x > y:
                    errs.append(f"{where}: {a} {x} is above {b} {y} (min <= preferred <= max)")
    return errs


def _qs_eq(a, b):
    if a is None or b is None:
        return a is None and b is None
    return _qs_num(a) and _qs_num(b) and abs(float(a) - float(b)) < 1e-6


def _qs_changes(obj, spec):
    """{key: [old, new]} for the declared keys this definition or profile item doesn't hold yet"""
    return {k: [obj.get(QS_FIELDS[k]), v] for k, v in spec.items() if k in QS_FIELDS and
            not _qs_eq(obj.get(QS_FIELDS[k]), v)}


def _qs_set(obj, spec):
    for k, v in spec.items():
        if k in QS_FIELDS:
            obj[QS_FIELDS[k]] = v


def _qs_order_refusal(name, where, obj, spec):
    """why the sizes after the change would be out of order (min <= preferred <= max, None = no limit), or None"""
    new = {k: obj.get(f) for k, f in QS_FIELDS.items()}
    new.update({k: v for k, v in spec.items() if k in QS_FIELDS})
    mn, pr, mx = new["min"] or 0, new["preferred"], new["max"]
    if (pr is not None and pr < mn) or (mx is not None and mx < mn) or (pr is not None and mx is not None and pr > mx):
        return (f"{name}: quality_sizes '{where}' would leave min {_qs_v(new['min'])}, preferred {_qs_v(pr)}, max "
                f"{_qs_v(mx)} out of order; set the other sizes of that quality too")
    return None


def x265_size_limit(d):
    """MB per minute above which a 1080p quality's minimum size refuses compact x265 encodes: lo_gbh (GB an hour,
    the low-bitrate x264 line) in the arr's unit"""
    return float(d["lo_gbh"]) * 1000 / 60


def size_min_refuses_x265(d, quality, mn):
    """a quality_sizes min that refuses compact x265 encodes: one of the size floor's 1080p encode qualities with a
    min above x265_size_limit (TRaSH's Movie preset: Bluray-1080p 50.8 MB/min, about 3 GB an hour)"""
    return quality in ((d.get("size_floor") or {}).get("names") or ()) and _qs_num(mn) and mn > x265_size_limit(d)


def plan_quality_sizes(name, want, live, skip_profiles=()):
    """-> (qdef ops [{id, quality, changes}] or None, profile ops [{id, name, sizes: [{quality, changes}]}] or None,
    notes). Radarr and Sonarr 4: the quality definitions. Sonarr 5 (sizes in the profiles): every profile's items of
    each named quality. A quality the arr doesn't have stops the plan."""
    if not want:
        return None, None, []
    if live.get("sizes_in_profiles"):
        out, seen = [], set()
        for p in live.get("profiles") or []:
            if p.get("name") in skip_profiles:
                continue
            rows = []
            for it in leaf_items(p):
                qn = (it.get("quality") or {}).get("name")
                if qn not in want:
                    continue
                seen.add(qn)
                ch = _qs_changes(it, want[qn])
                if ch:
                    why = _qs_order_refusal(name, f"{qn}' in profile '{p.get('name')}", it, want[qn])
                    if why:
                        die(why)
                    rows.append({"quality": qn, "changes": ch})
            if rows:
                out.append({"id": p.get("id"), "name": p.get("name"), "sizes": rows})
        miss = sorted(set(want) - seen)
        if miss and live.get("profiles"):
            die(f"{name}: quality_sizes names {miss}, which no quality profile of {name} has (names as in Settings > "
                "Profiles)")
        return None, out, []
    qdefs = live.get("qdefs")
    if qdefs is None:
        die(f"{name}: quality definitions were not read; quality sizes not planned")
    by = {(q.get("quality") or {}).get("name"): q for q in qdefs if isinstance(q, dict)}
    miss = sorted(set(want) - set(by))
    if miss:
        die(f"{name}: quality_sizes names {miss}, which {name} doesn't have (names as in Settings > Quality)")
    out = []
    for qn in sorted(want, key=lambda x: (by[x].get("id") or 0, x)):
        ch = _qs_changes(by[qn], want[qn])
        if ch:
            why = _qs_order_refusal(name, qn, by[qn], want[qn])
            if why:
                die(why)
            out.append({"id": by[qn].get("id"), "quality": qn, "changes": ch})
    return out, None, []


def _qs_v(v):
    return "no limit" if v is None else (f"{v:g}" if _qs_num(v) else str(v))


def _qs_text(ch):
    return ", ".join(f"{k} {_qs_v(a)} -> {_qs_v(b)}" for k, (a, b) in ch.items())


def quality_size_invariants(name, R, live):
    """the declared quality sizes hold on this state (live, or the simulated state after a plan)"""
    if not R.get("quality_sizes") or R.get("mode") == "protect":
        return []
    try:
        qd, pr, _ = plan_quality_sizes(name, R["quality_sizes"], live, R.get("delete_profiles") or ())
    except Abort as e:
        return [str(e)]
    fails = [f"{name}: quality size {o['quality']}: {_qs_text(o['changes'])}" for o in qd or []]
    fails += [f"{name}: profile '{o['name']}' quality size " + "; ".join(f"{r['quality']} {_qs_text(r['changes'])}"
                                                                          for r in o["sizes"][:4]) for o in pr or []]
    return fails


# Radarr and Sonarr cache their quality definitions: a GET right after PUT /qualitydefinition/update can still return
# the old sizes. A read-back waits these seconds between tries (about 15 s in all), then says what it saw; never a
# second write
QDEF_READBACK_WAITS = (1, 2, 4, 8)
SIZE_OPS = ("qdef_update", "size_update", "qsize_update", "qsize_profile_update")


def _settle_sleep(sec):
    time.sleep(sec)


def read_until(read, ok):
    """read() until ok(result), waiting QDEF_READBACK_WAITS between tries -> (last result, seconds waited, ok)"""
    got, waited = read(), 0
    for w in QDEF_READBACK_WAITS:
        if ok(got):
            return got, waited, True
        _settle_sleep(w)
        waited += w
        got = read()
    return got, waited, ok(got)


def only_size_ops(ops):
    """a re-plan whose only changes are quality sizes (the definitions the arr may still be serving from its cache)"""
    return bool(count_ops(ops)) and count_ops(ops) == sum(
        (1 if ops.get(k) else 0) if k == "qdef_update" else len(ops.get(k) or []) for k in SIZE_OPS)


def execute_quality_sizes(cli, ops, R, log, readback=True):
    """write the planned quality sizes and read each back: the definitions through /qualitydefinition/update
    (Radarr, Sonarr 4), or each profile's items with a profile PUT (Sonarr 5)"""
    name, want = ops["instance"], R.get("quality_sizes") or {}
    if ops.get("qsize_update"):
        ids = {o["id"]: o["quality"] for o in ops["qsize_update"]}
        qd = cli.get("/qualitydefinition") or []
        for q in qd:
            qn = (q.get("quality") or {}).get("name")
            if q.get("id") in ids and qn in want:
                _qs_set(q, want[qn])
        cli.put("/qualitydefinition/update", qd)
        if readback:
            got, waited, ok = read_until(
                lambda: {q.get("id"): q for q in cli.get("/qualitydefinition") or []},
                lambda g: all(i in g and not _qs_changes(g[i], want.get(qn) or {}) for i, qn in ids.items()))
            for i, qn in ids.items():
                if i not in got or _qs_changes(got[i], want.get(qn) or {}):
                    die(f"read-back mismatch for the quality size of {qn} on {name} (not visible yet after "
                        f"{waited} s)")
            if waited:
                log(f"  quality sizes read back after {waited} s")
        log("  quality sizes set: " + "; ".join(f"{o['quality']} {_qs_text(o['changes'])}"
                                                for o in ops["qsize_update"]))
    for o in ops.get("qsize_profile_update") or []:
        p = next((x for x in cli.get("/qualityprofile") or [] if x.get("id") == o["id"]), None)
        if p is None:
            die(f"profile '{o['name']}' vanished on {name}")
        for it in leaf_items(p):
            qn = (it.get("quality") or {}).get("name")
            if qn in want:
                _qs_set(it, want[qn])
        cli.put(f"/qualityprofile/{p['id']}", p)
        if readback:
            got = next((x for x in cli.get("/qualityprofile") or [] if x.get("id") == o["id"]), None)
            if not got or any(_qs_changes(it, want[(it.get("quality") or {}).get("name")])
                              for it in leaf_items(got) if (it.get("quality") or {}).get("name") in want):
                die(f"read-back mismatch for the quality sizes of profile '{o['name']}' on {name}")
        log(f"  quality sizes set in profile '{o['name']}': " + ", ".join(r["quality"] for r in o["sizes"]))


def _after_size_floor(live, ops):
    """live as it will be once the plan's size floor raises are in (qdef_update, Sonarr 5's size_update), so the
    quality sizes are checked for order against the min the arr will really have"""
    if not ops.get("qdef_update") and not ops.get("size_update"):
        return live
    out = dict(live)
    if ops.get("qdef_update") and live.get("qdefs") is not None:
        raised = {c["id"]: c for c in ops["qdef_update"]}
        out["qdefs"] = [dict(q, minSize=raised[q.get("id")]["new"],
                             **({"preferredSize": raised[q.get("id")]["preferred"][1]}
                                if raised[q.get("id")].get("preferred") else {}))
                        if q.get("id") in raised else q for q in live["qdefs"]]
    if ops.get("size_update") and live.get("profiles") is not None:
        out["profiles"] = copy.deepcopy(live["profiles"])
        by = {u["id"]: {r["quality"]: r for r in u["sizes"]} for u in ops["size_update"]}
        for p in out["profiles"]:
            for it in leaf_items(p) if p.get("id") in by else ():
                r = by[p["id"]].get((it.get("quality") or {}).get("name"))
                if r:
                    it["minSize"] = r["new"]
                    if r.get("preferred"):
                        it["preferredSize"] = r["preferred"][1]
    return out


def _qs_declared_min(R, qn):
    """True when quality_sizes sets this quality's min (the size floor then leaves it alone)"""
    return "min" in ((R.get("quality_sizes") or {}).get(qn) or {})


_BRACKET = re.compile(r"^\(?\\\[([\w.-]+)\\\]\)?\Z")
_LOOSE_GROUP = re.compile(r"^\(([\w.-]+)\)\Z")


def set_sval(s, v):
    if isinstance(s["fields"], dict):
        s["fields"]["value"] = v
    else:
        for x in s["fields"]:
            if x.get("name") == "value":
                x["value"] = v


def regex_bugfix(cf):
    """safe mechanical fixes: '\\[GRP\\]' title patterns -> \\bGRP\\b, loose '(GRP)'
    group patterns -> ^(GRP)$, and the EDITH typo. Returns (fixed_cf, [descriptions])."""
    new = copy.deepcopy(cf)
    notes = []
    for s in new.get("specifications", []):
        v = sval(s)
        if not isinstance(v, str):
            continue
        nv = None
        if s["implementation"] == "ReleaseTitleSpecification":
            m = _BRACKET.match(v)
            if m:
                nv = r"\b" + m.group(1) + r"\b"
            if s.get("name") == "EDITH" and v == r"\bEDIT\b":
                nv = r"\bEDITH\b"
        elif s["implementation"] == "ReleaseGroupSpecification":
            m = _LOOSE_GROUP.match(v)
            if m:
                nv = "^(" + m.group(1) + ")$"
        if nv is not None:
            set_sval(s, nv)
            notes.append(f"{s.get('name')}: {v} -> {nv}")
    return new, notes


# ---- what a format's conditions match, in short words, for the Changes page's format choices (pure, no secrets:
# a condition's implementation and its value, each value cut to 60 characters)
CF_CODEC_RX = re.compile(r"x26[45]|h\W{0,3}26[45]|\[xh\]|hevc|\bavc\b|av1|xvid|divx|vc-?1|\bmpeg", re.I)
CF_CONTAINER_RX = re.compile(r"\b(mp4|mkv|avi|wmv|m2ts|m4v|iso|ts)\b", re.I)
# title words about the release, not about which titles: a title regex of these alone is not "scoped"
CF_TECH_RX = re.compile(
    r"remux|blu-?ray|bdrip|brrip|web[ ._-]?(dl|rip)?|hdtv|dvd|hdr|\bdv\b|dovi|dolby|vision|atmos|truehd|dts|aac|"
    r"\bdd\+?|ddp|eac3|ac3|flac|opus|10.?bit|imax|repack|proper|\brerip|hybrid|\d{3,4}p|\b[48]k\b|uhd|sdr|hlg|"
    r"amzn|amazon|atvp|\bnf\b|netflix|dsnp|disney|hmax|\bmax\b|hulu|pcok|peacock|pmtp|paramount|stan|crav|it?unes|"
    r"criterion|extended|director|uncut|unrated|remaster|dubbed|multi|dual|subbed|season|complete|pack|x26[45]|"
    r"hevc|avc|av1|xvid|mp4|mkv|avi|scene|internal|\blq\b|\bhq\b|upscale|3d|sample|\bts\b|\bcam\b|telesync", re.I)
CF_SOURCES = {"radarr": {0: "unknown", 1: "CAM", 2: "telesync", 3: "telecine", 4: "workprint", 5: "DVD", 6: "TV",
                         7: "WEB-DL", 8: "WEBRip", 9: "Blu-ray"},
              "sonarr": {0: "unknown", 1: "TV", 2: "raw TV", 3: "WEB-DL", 4: "WEBRip", 5: "DVD", 6: "Blu-ray",
                         7: "raw Blu-ray"}}
CF_MODIFIERS = {0: "none", 1: "regional", 2: "screener", 3: "RAWHD", 4: "BRDISK", 5: "REMUX"}
CF_RELEASE_TYPES = {0: "unknown", 1: "single episode", 2: "multi episode", 3: "season pack"}


def cf_cut(v, n=60):
    """one condition value as plain text, at most n characters"""
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(v)).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def cf_rx_words(v):
    """a title or group regex, a little easier to read: \\b, (?i), ^ and $ and one pair of outer brackets dropped"""
    s = re.sub(r"\\b|\(\?i\)", "", str(v)).strip()
    s = re.sub(r"^\^|\$$", "", s)
    if s.startswith("(") and s.endswith(")") and s.count("(") == 1:
        s = s[1:-1]
    return cf_cut(s or v)


def cf_rx_plain(v):
    """a title regex with its letter escapes (\\b, \\s, \\d …) turned into spaces, for the word patterns above"""
    return re.sub(r"\\[a-zA-Z]", " ", str(v))


def cf_title_kind(v):
    """a ReleaseTitleSpecification's value -> "codec" | "container" | "tech" | "title" (some show or movie names)"""
    s = str(v)
    plain = cf_rx_plain(s)   # the patterns run on the value without its escapes: "\\bAVC\\b" keeps no stray "b"
    if CF_CODEC_RX.search(plain) and not re.sub(r"x26[45]|h26[45]|xh|hevc|avc|av1|xvid|divx|vc1|mpeg2|mpeg|265|264", "",
                                                re.sub(r"\\b|[\W_]", "", s), flags=re.I).strip():
        return "codec"
    if CF_CONTAINER_RX.search(plain) and len(re.sub(r"\\[a-z]|[\W_]", "", s)) <= 12:
        return "container"
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9+]+", plain) if len(w) > 1]
    if words and not CF_CODEC_RX.search(plain) and not CF_TECH_RX.search(plain):
        return "title"
    return "tech"


def cf_codec_word(v):
    s = str(v).lower()
    return ("x265" if re.search(r"265|hevc", s) else "x264" if re.search(r"264|avc", s) else "AV1" if "av1" in s
            else "XviD" if "xvid" in s or "divx" in s else cf_rx_words(v))


def cf_cond_words(sp, app=None):
    """one condition -> a short line: "release group PMTP", "title matches Islanders (required)", "codec x265" """
    impl = str(sp.get("implementation") or "")
    v = sval(sp)
    if impl == "ReleaseGroupSpecification":
        w = f"release group {cf_rx_words(v)}"
    elif impl == "ReleaseTitleSpecification":
        k = cf_title_kind(v)
        w = (f"codec {cf_codec_word(v)}" if k == "codec" else
             f"container {(CF_CONTAINER_RX.search(cf_rx_plain(v)).group(1)).lower()}" if k == "container" else
             f"title matches {cf_rx_words(v)}")
    elif impl == "EditionSpecification":
        w = f"edition matches {cf_rx_words(v)}"
    elif impl == "ResolutionSpecification":
        w = f"resolution {v}p" if isinstance(v, int) and not isinstance(v, bool) else f"resolution {cf_cut(v)}"
    elif impl == "SourceSpecification":
        w = f"source {CF_SOURCES.get(app, CF_SOURCES['radarr']).get(v, cf_cut(v)) if app else cf_cut(v)}"
    elif impl == "QualityModifierSpecification":
        w = f"quality modifier {CF_MODIFIERS.get(v, cf_cut(v))}"
    elif impl == "ReleaseTypeSpecification":
        w = f"release type {CF_RELEASE_TYPES.get(v, cf_cut(v))}"
    elif impl == "LanguageSpecification":
        w = f"language {({-2: 'Original', -1: 'Any', 0: 'Unknown', 1: 'English'}).get(v, cf_cut(v))}"
    elif impl in ("SizeSpecification", "YearSpecification"):
        lo, hi = fval(sp, "min"), fval(sp, "max")
        w = f"{'size' if impl == 'SizeSpecification' else 'year'} {cf_cut(lo, 12)} to {cf_cut(hi, 12)}" + \
            (" GB" if impl == "SizeSpecification" else "")
    elif impl == "IndexerFlagSpecification":
        w = f"indexer flag {cf_cut(v)}"
    else:
        w = f"{cf_cut(impl.replace('Specification', '') or 'condition', 40)} {cf_cut(v)}"
    return ("not " if sp.get("negate") else "") + w + (" (required)" if sp.get("required") else "")


def cf_conditions(cf, app=None):
    """a live custom format -> (kind, conds, more): kind is "scoped" (a required title regex naming some titles, not
    a group, codec or other release word), "groups" (a release group it matches), "codec" (only codec title
    regexes), else "other"; conds the first 4 conditions in short words; more how many were left out"""
    specs = [s for s in (cf or {}).get("specifications") or [] if isinstance(s, dict)]
    pos = [s for s in specs if not s.get("negate")]
    title = lambda s: s.get("implementation") == "ReleaseTitleSpecification"  # noqa: E731
    if any(title(s) and s.get("required") and cf_title_kind(sval(s)) == "title" for s in pos):
        kind = "scoped"
    elif any(s.get("implementation") == "ReleaseGroupSpecification" for s in pos):
        kind = "groups"
    elif pos and all(title(s) and cf_title_kind(sval(s)) == "codec" for s in pos):
        kind = "codec"
    else:
        kind = "other"
    # the conditions that say most first: the titles it is tied to, then what it matches, then what it rules out
    order = sorted(range(len(specs)), key=lambda i: (bool(specs[i].get("negate")),
                                                    not (title(specs[i]) and cf_title_kind(sval(specs[i])) == "title"
                                                         and specs[i].get("required")), i))
    words = [cf_cond_words(specs[i], app) for i in order]
    return kind, words[:4], max(0, len(words) - 4)


# words a release name says of any title (its language, its cut, its service): a pattern that matches one of them alone
# isn't about the title that has the word in its name ("French" and The French Dispatch)
CF_NOT_TITLE_WORDS = tuple("""English French TRUEFRENCH VFF VFQ VOSTFR German Italian iTA Spanish Castellano Latino Portuguese
    Dutch Flemish Russian Polish Czech Hungarian Greek Turkish Hebrew Arabic Hindi Tamil Telugu Korean Japanese Chinese
    Mandarin Cantonese Thai Vietnamese Nordic Swedish Danish Norwegian Finnish Icelandic MULTi Dual Dubbed Subbed Limited
    Anniversary Special Final Ultimate Extended Theatrical Unrated Uncut Uncensored Redux Remastered Restored Criterion
    Collectors Directors IMAX Noir Chrome Hybrid Proper Repack Internal Complete Extras RED MAX Stan Hulu iTunes 3D""".split()) + (
    "Final Cut", "Director's Cut", "Directors Cut", "Extended Cut", "Extended Edition", "Special Edition", "Open Matte",
    "Black and White", "Anniversary Edition", "Collector's Edition", "Ultimate Edition", "Theatrical Cut", "Dual Audio")
OWN_FEW_TITLES = 10             # a format whose title pattern names at most this many of the library's titles is "for those"


def cf_few_titles(cf, items):
    """1.1.3 (CHG-1): do this format's required title patterns name a few of the library's own titles (a show and its
    spin-offs)? Then it can't lift any other title's release. Checked against the library: a required pattern that
    names no title of it (a group's or a service's name) says nothing about which titles it is for -> False. To name a
    title it must match from its start (after The, A or An) and cover more than half its words, and must not match a word
    any release can have (CF_NOT_TITLE_WORDS)"""
    rx = [sval(s) for s in (cf or {}).get("specifications") or [] if isinstance(s, dict) and s.get("required")
          and not s.get("negate") and s.get("implementation") == "ReleaseTitleSpecification"
          and cf_title_kind(sval(s)) == "title"]
    names = [str(it.get("title") or "") for it in items or () if isinstance(it, dict) and it.get("title")]
    for v in rx:
        try:
            r = _rx(v)
        except (re.error, TypeError):
            continue
        if any(r.search(w) for w in CF_NOT_TITLE_WORDS):
            continue
        k, named = 0, False
        for t in names:
            t2 = re.sub(r"[^A-Za-z0-9]+", ".", t)
            hits = [(x, m) for x, m in ((t, r.search(t)), (t2, r.search(t2))) if m]
            k += bool(hits)
            for x, m in hits:
                words = [w for w in re.finditer(r"[^\W_]+", x)]
                if len(words) > 1 and words[0].group().lower() in ("the", "a", "an"):
                    words = words[1:]
                got = sum(1 for w in words if w.start() >= m.start() and w.end() <= m.end())
                named = named or bool(words) and m.start() <= words[0].start() and got * 2 > len(words)
        if named and k <= OWN_FEW_TITLES:
            return True
    return False


def cf_plain_specs(cf):
    """a live format's conditions with only what decides a match (kind, required, negate, values): what the plan keeps
    so a file can be scored with it later without asking the arr"""
    return [{"name": str(s.get("name") or ""), "implementation": s.get("implementation"),
             "negate": bool(s.get("negate")), "required": bool(s.get("required")),
             "fields": [{"name": f.get("name"), "value": f.get("value")} for f in s.get("fields") or ()
                        if isinstance(f, dict)]}
            for s in (cf or {}).get("specifications") or [] if isinstance(s, dict)]


def cf_spec_diff(mine, ladder, app=None):
    """your format's conditions against the ladder's -> ("same" | "differs", up to 3 short lines of what differs)"""
    a = collections.Counter(norm_spec(s) for s in mine if isinstance(s, dict))
    b = collections.Counter(norm_spec(s) for s in ladder if isinstance(s, dict))
    if a == b:
        return "same", []
    only_a = a - b
    only_b = b - a
    out, seen = [], set()
    for who, specs, only in (("yours", mine, only_a), ("the ladder's", ladder, only_b)):
        for s in specs:
            k = norm_spec(s) if isinstance(s, dict) else None
            if k in only and (who, k) not in seen:
                seen.add((who, k))
                out.append(f"only {who}: {cf_cond_words(s, app)}")
    return "differs", out[:3]


# the title conditions this tool builds from a list of group names (Builder.names_regex), by their name
CF_NAME_LISTS = frozenset({"Group", "Not an x265-tier name", "Not an x265-tier name (at the end)", "Not a name of the other format",
                           "Not an x265-tier encoder", "Not another tier's encoder", "Not a higher tier", "Not a tier that keeps UTR re-uploads"})
# these name the same groups again (a re-post of one of them): said only when nothing else changed
CF_UTR_LIST_RX = re.compile(r"Not UTR(?: \(\d+\))?\Z|Not an encoder's UTR re-post\Z")
# how names_regex opens its end-anchored names, up to 1.2.4 and since
_CF_RISKY_LIST = re.compile("|".join(re.escape(x) for x in (r"(?<=[\s.\-_\[(])(?:", r"(?<=[\s._[(-])(?:")))
CHANGE_NAMES_MAX = 40                                       # group names one line of a format's change holds


def _rx_split(v):
    """a regex at its top-level "|" (never inside brackets, a class or an escape)"""
    out, cur, depth, cls, i = [], "", 0, False, 0
    while i < len(v):
        c = v[i]
        if c == "\\":
            cur, i = cur + v[i:i + 2], i + 2
            continue
        if cls:
            cls = c != "]"
        elif c == "[":
            cls = True
        elif c in "()":
            depth += 1 if c == "(" else -1
        elif c == "|" and not depth:
            out.append(cur)
            cur, i = "", i + 1
            continue
        cur, i = cur + c, i + 1
    return out + [cur]


def cf_group_names(sp, aliases=None):
    """the release groups one condition lists: {name}, or None when it isn't a list of groups or can't be read as one.
    aliases: tiers.json's group_aliases, so a group with several spellings counts by its own name"""
    impl, v = sp.get("implementation"), sval(sp)
    if not isinstance(v, str):
        return None
    v = v.replace("(?-i:Kira)", "Kira")
    if impl == "ReleaseTitleSpecification" and sp.get("name") in CF_NAME_LISTS:
        head, *rest = _CF_RISKY_LIST.split(v, maxsplit=1)
        ends = rest[0].partition(r")[\])\s]*")[0].replace(f"(?:{UTR_FORM})?", "") if rest else ""
        parts = re.sub(r"\(\?:|\)", "", ends).split("|")
        for m in re.finditer(r"\\b\(\?:((?:[^()\\]|\\.)*)\)\\b", head):
            parts += m.group(1).split("|")
        head = re.sub(r"\\b\(\?:(?:[^()\\]|\\.)*\)\\b", "", head)
        parts += re.findall(r"\\b((?:[^\\|()]|\\[^bBsSdDwW])+)\\b", head)
    elif impl == "ReleaseGroupSpecification":
        v = re.sub(r"^\^(?:\(\?:10bit-\|8bit-\)\?)?|\$\Z", "", v)
        if len(_rx_split(v)) == 1 and v.startswith("(") and v.endswith(")") and not v.startswith("(?"):
            v = v[1:-1]
        by_rx = {rx: g for g, rx in (aliases or {}).items()}
        if v in by_rx:
            return {by_rx[v]}
        for rx, g in sorted(by_rx.items(), key=lambda x: -len(x[0])):
            v = re.sub(r"(?:(?<=\|)|\A)" + re.escape(rx) + r"(?=\||\Z)", lambda m, g=g: re.escape(g), v)
        parts = _rx_split(v)
    else:
        return None
    parts = [p for p in parts if p]
    if not parts or any(re.search(r"[()\[\]|*?+^$.\\\n]", re.sub(r"\\\W", "", p)) or not re.search(r"[^\W_]", p) for p in parts):
        return None                                    # a pattern, not a name
    return {re.sub(r"\\(\W)", r"\1", p) for p in parts}


def cf_only_groups(specs, aliases=None):
    """the release groups a format is for: {name} when its one group condition is a required list, set() when any group
    will do (none, or only "has a group name"), None when it can't be said that simply"""
    pos = [s for s in specs if not s.get("negate") and sval(s) != "." and
           (s.get("implementation") == "ReleaseGroupSpecification" or s.get("name") in CF_NAME_LISTS)]
    return set() if not pos else cf_group_names(pos[0], aliases) if len(pos) == 1 and pos[0].get("required") else None


def cf_change_lines(old, new, aliases=None):
    """what an update does to a format's conditions, in short lines: the release groups added to and removed from what
    it matches ("adds group A") and from what it leaves out, then any other condition by its name. From any group to a
    list (or back) is said as that: "adds groups" would sound like more get in when fewer do. [] when its conditions
    stay as they are"""
    a = [s for s in (old or {}).get("specifications") or [] if isinstance(s, dict)]
    b = [s for s in (new or {}).get("specifications") or [] if isinstance(s, dict)]
    ka, kb = collections.Counter(norm_spec(s) for s in a), collections.Counter(norm_spec(s) for s in b)
    if ka == kb:
        return []
    was, now_ = cf_only_groups(a, aliases), cf_only_groups(b, aliases)
    flip = "to" if was == set() and now_ else "from" if was and now_ == set() else ""
    sets = {(side, neg): set() for side in "ab" for neg in (False, True)}
    rest, lists = {"a": [], "b": []}, {"a": {}, "b": {}}
    for side, specs, only in (("a", a, ka - kb), ("b", b, kb - ka)):
        for s in specs:
            names, label = cf_group_names(s, aliases), str(s.get("name") or "a condition")
            if names is not None:
                sets[side, bool(s.get("negate"))] |= names
                if norm_spec(s) in only:
                    lists[side][label] = ({n.lower() for n in names}, bool(s.get("negate")), bool(s.get("required")),
                                          sorted(re.split(r"[|()]+", str(sval(s)))))
            elif norm_spec(s) in only and not (flip and sval(s) == "." and not s.get("negate") and
                                               s.get("implementation") == "ReleaseGroupSpecification"):
                rest[side].append(label)
    order = [k for k, x in lists["a"].items() if lists["b"].get(k) == x]        # the same names, in another order
    for side, other in (("a", "b"), ("b", "a")):
        for label, (names, neg, *_how) in lists[side].items():
            # a list that names the same groups and yet changed (how one is spelled, required or not), or one the
            # other side's lists hold already: the group lines below can't say it
            twin = lists[other].get(label)
            if label not in order and (twin[:2] == (names, neg) if twin else
                                       names <= {n.lower() for n in sets[other, neg]}):
                rest[side].append(label)
    lines = []

    def said(verb, names, tail="", noun="group", plural="groups"):
        if names:
            ns = sorted(names, key=lambda x: (x.lower(), x))
            more = len(ns) - CHANGE_NAMES_MAX
            lines.append(f"{verb} {noun if len(ns) == 1 else plural} {', '.join(ns[:CHANGE_NAMES_MAX])}"
                         + (f" and {more} more" if more > 0 else "") + tail)
    if flip:
        said("now only for" if flip == "to" else "no longer only for", now_ or was,
             f" ({'before' if flip == 'to' else 'now'}: any group not left out)", "this group:", "these groups:")
    # a group whose capital letters alone changed is the same group to the arr
    for neg, add, rem in ((False, "", ""), (True, " to the ones it leaves out", " from the ones it leaves out")):
        x, y = sets["a", neg], sets["b", neg]
        lx, ly = {n.lower() for n in x}, {n.lower() for n in y}
        if flip:                             # the line above says it; left out is news only for a group on the list
            listed = {n.lower() for n in now_ or was}
            x, y = ({n for n in s if neg and n.lower() in listed} for s in (x, y))
        said("adds", {n for n in y if n.lower() not in lx}, add)
        said("removes", {n for n in x if n.lower() not in ly}, rem)
    gone, come = (list(dict.fromkeys(n for n in rest[k] if not (lines and CF_UTR_LIST_RX.match(n)))) for k in "ab")
    for verb, names in (("changes", [n for n in come if n in gone]), ("adds", [n for n in come if n not in gone]),
                        ("removes", [n for n in gone if n not in come])):
        if names:
            lines.append(f"{verb} condition{'s' if len(names) > 1 else ''} " + ", ".join(f"'{cf_cut(n)}'" for n in names[:6])
                         + (f" and {len(names) - 6} more" if len(names) > 6 else ""))
    if not lines:
        lines = ["lists the same groups in another order" if order else "changes how its conditions are written"]
    return lines


# ================================================================= the file marker and its two-round rollout (1.0.9)
# One 0-point format, "File on disk", tells a file on disk from a release: its Release Title condition matches a
# media extension, which a stored file's name carries and a release title never does (the arr strips it). The
# formats that rely on it are laid on in a second plan/apply round, only after plan has read, read-only, that the
# live arr behaves: stored files list the marker, a test release does not. (FILE_MARKER_CF itself is set above.)
FILE_MARKER_KEPT_CF = "x264 kept (listed group)"
FILE_MARKER_LARGE_CF = "Large x264 (other group)"
# the formats a release must never list (verify X9 d)
FILE_MARKER_FILE_ONLY = (FILE_MARKER_CF, FILE_MARKER_LARGE_CF, "Large x264 Bluray source", FILE_MARKER_KEPT_CF)
FILE_MARKER_TEST = {"radarr": "Optimizearr.Marker.Check.2020.1080p.BluRay.x264-NOGRP",
                    "sonarr": "Optimizearr.Marker.Check.S01E01.1080p.BluRay.x264-NOGRP"}
FILE_MARKER_OFF_WORDS = ("set instances.{name}.features.file_marker: false to keep 1.0.9 without the size rules; "
                         "nothing has changed")
FILE_MARKER_SERIES_CAP = 80        # series whose file lists the check reads at most (as the size guard's check)


def file_marker_enabled(model, name):
    """features.file_marker: on unless set to false"""
    f = (model.inst(name) or {}).get("features") or {}
    return not (isinstance(f, dict) and f.get("file_marker") is False)


def file_marker_rx(R):
    """the media-extension regex of the desired 'File on disk' format, or None when the build has none"""
    c = (R.get("cfs") or {}).get(FILE_MARKER_CF)
    for s in (c or {}).get("specifications") or []:
        if s.get("implementation") == "ReleaseTitleSpecification" and not s.get("negate"):
            v = sval(s)
            return v if isinstance(v, str) and v else None
    return None


def _has_marker_spec(cf, rx):
    return any(isinstance(sval(s), str) and rx in sval(s) for s in (cf or {}).get("specifications") or [])


def marker_formats(R):
    """the desired formats (the marker itself left out) with a condition built on the marker's regex: the ones that
    wait for round 2"""
    rx = file_marker_rx(R)
    if not rx:
        return []
    return sorted(n for n, c in (R.get("cfs") or {}).items() if n != FILE_MARKER_CF and _has_marker_spec(c, rx))


def rollout_stage(model, name, R, live_cfs):
    """None (no marker in this build: not Managed, or features.file_marker false), "P0" (the marker is missing or
    differs), "P1" (the marker is in place, a format that relies on it is not), "P2" (everything is in place)"""
    if R.get("mode") != "tiered" or not file_marker_enabled(model, name):
        return None
    probe, rx = (R.get("cfs") or {}).get(FILE_MARKER_CF), file_marker_rx(R)
    if not probe or not rx:
        return None
    by = {c.get("name"): c for c in live_cfs or [] if isinstance(c, dict)}
    have = by.get(FILE_MARKER_CF)
    if have is None or norm(dict(have, **probe)) != norm(have):
        return "P0"
    for n in marker_formats(R):
        if n not in by or not _has_marker_spec(by[n], rx):
            return "P1"
    return "P2"


def marker_update_pending(R, live_cfs):
    """True when a library already past the 1.0.9 rollout (some format that relies on the file marker is live) lacks
    another one: an update added formats that rely on it (1.1.0's x264 size rules). The plan then holds them like round
    2, and the words say why (not "the rollout is half done")"""
    rx = file_marker_rx(R)
    if not rx:
        return False
    by = {c.get("name"): c for c in live_cfs or [] if isinstance(c, dict)}
    want = marker_formats(R)
    live = [n for n in want if n in by and _has_marker_spec(by[n], rx)]
    return bool(live) and len(live) < len(want)


UPDATE_WORDS = "new formats in this update rely on the file marker"


def hold_for_rollout(ops, stage, checked=False, update=False):
    """round 1 of 2 (or the round-1 view of a library between rounds): only the ops that create or fix 'File on
    disk' stay; every other change is held, counted in one note. ops["rollout"]["held"] makes execute() leave every
    profile as it is too (it re-derives profiles from the desired state)."""
    keep_c = [b for b in ops["cf_create"] if b.get("name") == FILE_MARKER_CF]
    keep_u = [u for u in ops["cf_update"] if (u.get("body") or {}).get("name") == FILE_MARKER_CF
              and u.get("old_name") == FILE_MARKER_CF]
    held_f = len(ops["cf_create"]) + len(ops["cf_update"]) + len(ops["cf_delete"]) - len(keep_c) - len(keep_u)
    held_p = len(ops["profile_create"]) + len(ops["profile_update"]) + len(ops["profile_delete"])
    held_o = (1 if ops["qdef_update"] else 0) + (1 if ops["mm_update"] else 0) + len(ops["moves"]) + sum(
        len(ops.get(k) or []) for k in ("size_update", "delay_profiles", "release_profiles", "qsize_update",
                                        "qsize_profile_update"))
    ops["cf_create"], ops["cf_update"], ops["cf_delete"] = keep_c, keep_u, []
    ops["profile_create"], ops["profile_update"], ops["profile_delete"] = [], [], []
    ops["qdef_update"], ops["mm_update"], ops["moves"] = None, None, []
    ops.pop("mm_was", None)
    for k in ("size_update", "delay_profiles", "release_profiles", "qsize_update", "qsize_profile_update"):
        if k in ops:
            ops[k] = []
    if ops.get("owned"):                       # no profile is written this round, so nothing goes to 0 yet
        ops["owned"] = {"zero": [], "was": {}, "own": {}, "give": {}}
        ops["whose"]["held"] = True
    ops["own_replaced"] = [r for r in ops.get("own_replaced") or [] if FILE_MARKER_CF in (r.get("name"), r.get("to"))]
    ops["rollout"] = {"stage": stage, "held": True, "held_formats": held_f, "held_profiles": held_p,
                      "held_other": held_o}
    if update:
        ops["rollout"]["update"] = True
    what = f"{plural_n(held_f, 'format change')}, {plural_n(held_p, 'profile change')}" + (
        f", {plural_n(held_o, 'other change')}" if held_o else "")
    if update:
        ops["notes"].append(f"{UPDATE_WORDS}: held until plan checks the marker: {what}. Plan, then Apply")
    elif stage == "P0":
        ops["notes"].append(f"part 1 of 2: only '{FILE_MARKER_CF}' (0 points) is planned; held until part "
                            f"2: {what} (the file marker must be proven first). Apply, then plan again")
    else:
        ops["notes"].append(f"part 2 of 2 waits: held until part 2: {what} (the file marker must be "
                            "proven first: plan checks it, then Apply)")
    return ops


def rollout_held_changes(model, name, live, R=None):
    """between the file marker's rounds the plan holds every change, so verify's 'live differs from desired' can't
    see a hand edit. None when live is what the last apply left (applied.json rollout_held), else why not, in words
    (fail closed: no record counts as a change). With no record and a library already past the rollout, the reason
    is an update's new formats (marker_update_pending): the words say that"""
    prev = read_json_quiet(state_path(model, "applied.json"))
    held = prev.get("rollout_held") if isinstance(prev, dict) else None
    rec = held.get(name) if isinstance(held, dict) else None
    if rec and rec == fingerprint(live):
        return None
    if not rec and R is not None and marker_update_pending(R, live.get("cfs")):
        return (f"{name}: {UPDATE_WORDS} ('{FILE_MARKER_CF}'), and Radarr/Sonarr doesn't have them yet: plan and Apply them "
                "(plan checks the marker first), then verify again")
    return (f"{name}: between the rollout's rounds verify sees only round 1, and Radarr/Sonarr's formats, profiles or "
            "settings are not what the last Apply left" + ("" if rec else " (no record of round 1's Apply)")
            + ": plan and Apply round 2 (its plan shows every change), then verify again")


def rollout_words(ops):
    """'' or the rollout state in a few words, for doctor and audit"""
    ro = ops.get("rollout") or {}
    if not ro.get("held"):
        return ""
    if ro.get("update"):
        return f" ({UPDATE_WORDS}: plan and Apply)"
    return " (rollout round 1 of 2 pending)" if ro.get("stage") == "P0" else " (rollout round 2 of 2 pending)"


# 1.1.3: the libraries that had their first full Apply (setup_done_libraries), so a new library's checks can say
# "part 1 of 2 done" or "not applied yet" instead of a failure, and an established one never can
SETUP_WAITING_WORDS = {"first": "not applied yet", "part2": "part 1 of 2 applied"}


def setup_done_mark(model, names):
    """these libraries carry the whole desired state now (a full Apply, or a passing verify): kept for good"""
    old = setup_done_libraries(model)
    new = {n: now().isoformat() for n in names if n not in old}
    if new:
        write_json_atomic(state_path(model, SETUP_DONE_FILE), {"done": dict(old, **new)})


def never_set_up(model, name, R, live):
    """no full Apply on record (setup_done_mark) and none of this tool's rank formats live (a library set up before the
    record has them)"""
    want = set((R.get("tier_cf") or {}).values()) or set(R.get("cfs") or {})
    return name not in setup_done_libraries(model) and \
        not want & {c.get("name") for c in live.get("cfs") or [] if isinstance(c, dict)}


def setup_waiting(model, name, R, live, ops):
    """why a Managed library can't match its desired state yet, by design: "first" (nothing applied yet) or "part2"
    (the file marker's round 1 is applied, round 2 isn't), else None. Fail closed: only a library that was never set up
    (never_set_up); and between the rounds only while live is exactly what round 1's Apply left (rollout_held_changes)"""
    ro = ops.get("rollout") or {}
    if not (count_ops(ops) or ro.get("held")) or not never_set_up(model, name, R, live):
        return None
    if ro.get("stage") == "P1":
        return "part2" if not ro.get("update") and rollout_held_changes(model, name, live, R) is None else None
    return "first"


def setup_waiting_line(waiting):
    """"radarr (part 1 of 2 applied), sonarr (not applied yet)": the service reads it back (setup_waiting_libs)"""
    return ", ".join(f"{n} ({SETUP_WAITING_WORDS[w]})" for n, w in sorted(waiting.items(), key=lambda x: (x[1] == "first", x[0])))


# 1.1.6: what each library looked like the last time it matched the desired state (after an Apply, or a clean config
# check or check for edits), and what that state was made from. It proves whether a difference is only this version's own
LAST_MATCH_FILE = "last-match.json"
# the config a format, score, profile, size or naming is made from is "instances", "ladders" and "decisions". Every other
# block is listed here: saving one never hides an update's proof. A new block belongs in one of the two (a test asks); one
# in neither counts as a change (fail closed)
MATCH_CONFIG_USED = ("instances", "ladders", "decisions")
MATCH_CONFIG_LEFT_OUT = (
    "schema", "state_dir", "connection", "service", "notify", "report_only", "sweep", "queue_clean", "quality_repair",
    "keep_fixed", "leaving_soon", "quarantine", "integrity_scan", "import_check", "watch_audit", "sub_audit", "arr_settings",
    "detect_deletions", "trash_watch", "ignored_downloads", "storage", "fleet", "cloudflare", "prowlarr", "unpackerr",
    "cross_seed", "plex", "jellyfin", "emby", "tautulli", "bazarr", "seerr", "sab", "nzbget", "qbit", "qbit_writes",
    "transmission", "deluge", "rtorrent")
# the same inside a library and "decisions": what only the search, the rename and label commands, the pages or the config
# check's own test names read. A library's url stays in: its own rank moves hold for one server
MATCH_LIBRARY_LEFT_OUT = ("api_key_env", "discovery_url", "archived", "lo_label_cap", "group_relabel", "verify_cases")
MATCH_DECISIONS_LEFT_OUT = ("sweep_min_tier", "allow_untested_arr_versions")


def live_things(live):
    """each thing this tool can write in a library -> a hash of how it is now: every format and profile by name, the
    quality sizes, media management, delay and release profiles. A profile's formats count by their scores only: the arr
    adds a new format to every profile at 0"""
    out = {f"format '{c['name']}'": stable_hash(norm(c)) for c in live["cfs"]}
    for p in live["profiles"]:
        out[f"profile '{p['name']}'"] = stable_hash(dict(p, formatItems={
            fi["name"]: fi["score"] for fi in p.get("formatItems") or [] if fi.get("score")}))
    out.update({k: stable_hash(live.get(at)) for k, at in (
        ("quality sizes", "qdefs"), ("media management", "mm"), ("delay profiles", "delayprofiles"),
        ("release profiles", "releaseprofiles"))})
    return out


def match_config(c):
    """the config `c` without what makes no format, score, profile, size or naming (MATCH_CONFIG_LEFT_OUT and the two
    lists after it, and "_comment" keys)"""
    def less(d, out):
        return {k: v for k, v in d.items() if k not in out and not str(k).startswith("_")} if isinstance(d, dict) else d
    c = less(c, MATCH_CONFIG_LEFT_OUT)
    if isinstance(c.get("instances"), dict):
        c["instances"] = {k: less(v, MATCH_LIBRARY_LEFT_OUT) for k, v in less(c["instances"], ()).items()}
    if "decisions" in c:
        c["decisions"] = less(c["decisions"], MATCH_DECISIONS_LEFT_OUT)
    return c


def match_inputs(model):
    """what the desired state is made from, for LAST_MATCH_FILE: desired_hash_parts, with match_config's config"""
    return dict(desired_hash_parts(model), config=stable_hash(match_config(model.c)))


def last_match(model, name):
    """name's record in LAST_MATCH_FILE, or None (none yet, or not one: then nothing is proven)"""
    d = read_json_quiet(state_path(model, LAST_MATCH_FILE))
    d = d.get("libraries") if isinstance(d, dict) else None
    r = d.get(name) if isinstance(d, dict) else None
    return r if isinstance(r, dict) and isinstance(r.get("inputs"), dict) and isinstance(r.get("things"), dict) else None


def last_match_mark(model, lives):
    """lives {library: live}: each of them matches the desired state right now"""
    if not lives:
        return
    d = read_json_quiet(state_path(model, LAST_MATCH_FILE))
    d = d.get("libraries") if isinstance(d, dict) else None
    new = {n: {"at": now().isoformat(), "version": VERSION, "inputs": match_inputs(model), "things": live_things(v)}
           for n, v in lives.items()}
    write_json_atomic(state_path(model, LAST_MATCH_FILE), {"libraries": dict(d if isinstance(d, dict) else {}, **new)})


def ops_things(ops):
    """the live_things a plan's changes touch; None in it for a change that is never an update's alone (a title's
    move or unmonitor, a profile made or deleted)"""
    out = {f"format '{u['old_name']}'" for u in ops["cf_update"]}
    out |= {f"format '{c['name']}'" for c in ops["cf_create"] + ops["cf_delete"]}
    out |= {f"profile '{p['name']}'" for k in ("profile_update", "size_update", "qsize_profile_update")
            for p in ops.get(k) or []}
    out |= {k for k, on in (("quality sizes", ops["qdef_update"] or ops.get("qsize_update")),
                            ("media management", ops["mm_update"]), ("delay profiles", ops.get("delay_profiles")),
                            ("release profiles", ops.get("release_profiles"))) if on}
    if ops["moves"] or ops.get("unmonitor") or ops["profile_create"] or ops["profile_delete"]:
        out.add(None)
    return out


def update_waiting(model, name, app, live, ops, R):
    """1.1.6: is this library out of step only because Optimizearr or its rank data was updated? -> None (no, or it
    can't be proven: a difference then counts as one somebody made), else {"count": the changes to apply, "formats":
    the formats this version writes differently, "fails": invariants that fail even with those changes made}. Proven
    only when the library matched the desired state before (LAST_MATCH_FILE), the owner's config, title lists and rank
    moves are the ones of that time, the tool or its data isn't, and everything to change is still exactly as it was"""
    held = (ops.get("rollout") or {}).get("held")
    rec = last_match(model, name)
    if rec is None or not (count_ops(ops) or held):
        return None
    was, is_ = rec["inputs"], match_inputs(model)
    if any(was.get(k) != is_[k] for k in ("config", "overlay", "moves")) or \
            all(was.get(k) == is_[k] for k in ("tool", "data")):
        return None
    now_ = live_things(live)
    # a held plan doesn't say what it holds back: nothing at all may have changed then
    touched = ops_things(ops) | (set(now_) | set(rec["things"]) if held else set())
    if None in touched or any(rec["things"].get(t) != now_.get(t) for t in touched):
        return None
    by = {c["name"]: c for c in live["cfs"]}
    formats = {n for n, b in R["cfs"].items() if n not in by or norm(dict(by[n], **b)) != norm(by[n])}
    formats |= {c["name"] for c in ops["cf_delete"]} | {u["old_name"] for u in ops["cf_update"]}
    if held:
        fails = tiered_score_invariants(model, name, R) if R.get("mode") == "tiered" else []
    else:
        try:
            mem = simulate_state(model, name, app, live, ops, R)
        except Exception:                      # noqa: BLE001  can't be worked out: not proven
            return None
        fails = invariants(model, name, R, mem.cfs, mem.profiles) + resource_invariants(
            name, R, dict(live, cfs=mem.cfs, profiles=mem.profiles, qdefs=mem.qdefs, mm=mem.mm,
                          delayprofiles=mem.delayprofile, releaseprofiles=mem.releaseprofile))
    ro = ops.get("rollout") or {}
    return {"count": count_ops(ops) + sum(int(ro.get(k) or 0) for k in ("held_formats", "held_profiles", "held_other")),
            "formats": formats, "fails": list(fails)}


def update_waiting_line(counts):
    """"Optimizearr 1.1.6 has 12 changes to apply in 2 libraries": short, since the service keeps 200 characters of a
    summary, and it reads this back (its UPDATE_WAITING_RX)"""
    n, k = sum(counts.values()), len(counts)
    return (f"Optimizearr {VERSION} has {n} change{'' if n == 1 else 's'} to apply in "
            f"{k} librar{'y' if k == 1 else 'ies'}")


def held_invariant_filter(model, name, R, live, ops, fails):
    """a held round is not the desired state by design (its scores are the old ones, a new library has none yet):
    on it only the failures that the live state does not already have count, plus every failure of the desired
    scores themselves (tiered_score_invariants), so a held round can't hide a broken score override"""
    if not (ops.get("rollout") or {}).get("held"):
        return fails
    base = set(invariants(model, name, R, live["cfs"], live["profiles"]) + resource_invariants(name, R, live))
    own = set(tiered_score_invariants(model, name, R)) if R.get("mode") == "tiered" else set()
    return [f for f in fails if f not in base or f in own]


def _library_files(cli, app, live):
    """the library's file records (not scored): Radarr's from the movie list, Sonarr's per series (at most
    FILE_MARKER_SERIES_CAP series with files). A generator: the gate stops once it has what it needs."""
    if app == "radarr":
        for m in live.get("items") or []:
            if isinstance(m, dict) and isinstance(m.get("movieFile"), dict):
                yield m["movieFile"]
        return
    n = 0
    for sr in live.get("items") or []:
        if not isinstance(sr, dict) or not sr.get("id"):
            continue
        st = sr.get("statistics") if isinstance(sr.get("statistics"), dict) else {}
        if st.get("episodeFileCount") == 0:
            continue
        n += 1
        if n > FILE_MARKER_SERIES_CAP:
            return
        for f in cli.get(f"/episodefile?seriesId={sr['id']}") or []:
            if isinstance(f, dict):
                yield f


_QUALITY_SOURCE = {"bluray": "bluray", "blurayraw": "bluray", "webdl": "webdl", "web": "webdl", "webrip": "webrip",
                   "tv": "hdtv", "television": "hdtv"}


def _predicted_file_formats(cfs, f, app):
    """what `cfs` should list on stored file `f` (an arr file record), scored offline as the arr scores a file"""
    q = (f.get("quality") or {}).get("quality") or {}
    kw = {"group": f.get("releaseGroup") or "", "size_gib": (f.get("size") or 0) / 1024 ** 3, "release_type": 1,
          "resolution": q.get("resolution") or 1080}
    src = _QUALITY_SOURCE.get(str(q.get("source") or "").lower())
    if src:
        kw["source"] = src
        if str(q.get("source") or "").lower() == "blurayraw" or str(q.get("modifier") or "").lower() == "remux":
            kw["modifier"] = 5
    name = f.get("sceneName") or f.get("relativePath") or f.get("path") or ""
    return evaluate(cfs, name, app, filename=_base_name(f.get("relativePath") or f.get("path") or ""), **kw)


def file_marker_checks(model, name, cli, app, live, R, parts="abcdef"):
    """verify X9 (parts a-f) and plan's round-2 gate (parts "bd"), read-only: GET /moviefile/{id},
    /episodefile?seriesId= and /episodefile/{id}, /parse. -> {"checks": [(label, ok)], "notes": [...]}"""
    rx = file_marker_rx(R)
    out = {"checks": [], "notes": []}
    if not rx:
        return out
    by = {c.get("name"): c for c in live.get("cfs") or [] if isinstance(c, dict)}

    def scored(f):
        return {cf.get("name") for cf in ((cli.get(f"/{'moviefile' if app == 'radarr' else 'episodefile'}/{f['id']}")
                                           or {}).get("customFormats") or []) if isinstance(cf, dict)}
    if "a" in parts:
        have, probe = by.get(FILE_MARKER_CF), R["cfs"][FILE_MARKER_CF]
        out["checks"].append((f"'{FILE_MARKER_CF}' exists with its exact condition",
                              have is not None and norm(dict(have, **probe)) == norm(have)))
        bad = [p.get("name") for p in live.get("profiles") or []
               if any(fi.get("score") for fi in p.get("formatItems") or [])
               and not left_out_4k(model.inst(name), p)       # plan and Apply leave it alone, so this does too
               and next((fi.get("score") for fi in p.get("formatItems") or [] if fi.get("name") == FILE_MARKER_CF),
                        None) != 0]
        out["checks"].append((f"'{FILE_MARKER_CF}' scores 0 in every scored profile" +
                              (f" (not in {', '.join(repr(x) for x in bad[:3])})" if bad else ""), not bad))
    full = any(p in parts for p in "cef")
    marked, outside, kept, big = [], 0, None, None
    want = [c for c in (FILE_MARKER_KEPT_CF, FILE_MARKER_LARGE_CF) if c in R["cfs"]]
    if "e" in parts and not (model.inst(name) or {}).get("large264", True):
        want = [c for c in want if c != FILE_MARKER_LARGE_CF]
    cfs = [R["cfs"][c] for c in want]
    lim = (model.d.get("large264") or {}).get(app) or {}
    if "b" in parts or full:
        for f in _library_files(cli, app, live):
            fn = _base_name(f.get("relativePath") or f.get("path") or "")
            if not fn or f.get("id") is None:
                continue
            if _rx(rx).search(fn):
                if len(marked) < 3:
                    marked.append(f)
            else:
                outside += 1
            if full and cfs and (kept is None or big is None) and file_codec(f) in ("x264", "?"):
                got = _predicted_file_formats(cfs, f, app)
                if kept is None and FILE_MARKER_KEPT_CF in got:
                    kept = f
                sz = (f.get("size") or 0) / 1024 ** 3
                if big is None and FILE_MARKER_LARGE_CF in got and f.get("releaseGroup") and \
                        (lim.get("min") is None or sz > lim["min"]) and (lim.get("max") is None or sz <= lim["max"]):
                    big = f
            if not full and len(marked) >= 3:
                break
    if "b" in parts:
        for f in marked:
            fn = _base_name(f.get("relativePath") or f.get("path") or "")
            out["checks"].append((f"file '{fn[-60:]}' lists '{FILE_MARKER_CF}'", FILE_MARKER_CF in scored(f)))
        if not marked:
            out["notes"].append("no file to check yet; verify re-checks the marker once one exists")
    if "d" in parts:
        for t in (FILE_MARKER_TEST[app], FILE_MARKER_TEST[app] + ".mkv"):
            res = cli.get("/parse?title=" + urllib.parse.quote(t)) or {}
            info = res.get("parsedMovieInfo") or res.get("parsedEpisodeInfo")
            hit = sorted({cf.get("name") for cf in res.get("customFormats") or [] if isinstance(cf, dict)}
                         & set(FILE_MARKER_FILE_ONLY))
            if not info:
                out["checks"].append((f"test release '{t}': Radarr/Sonarr's parser did not read it, so the marker "
                                      "can't be proven", False))
            else:
                out["checks"].append((f"test release '{t}' lists " + (", ".join(repr(x) for x in hit) if hit else
                                                                      "no file-only format"), not hit))
    if "c" in parts and FILE_MARKER_KEPT_CF in R["cfs"]:
        if kept is not None:
            fn = _base_name(kept.get("relativePath") or kept.get("path") or "")
            out["checks"].append((f"listed-group x264 file '{fn[-60:]}' lists '{FILE_MARKER_KEPT_CF}'",
                                  FILE_MARKER_KEPT_CF in scored(kept)))
        else:
            out["notes"].append(f"no listed-group x264 1080p file to test '{FILE_MARKER_KEPT_CF}' on")
    if "e" in parts and FILE_MARKER_LARGE_CF in [c for c in want]:
        if big is not None:
            fn = _base_name(big.get("relativePath") or big.get("path") or "")
            out["checks"].append((f"big unknown-group x264 file {(big.get('size') or 0) / 1024 ** 3:.1f} GiB "
                                  f"'{fn[-60:]}' lists '{FILE_MARKER_LARGE_CF}'", FILE_MARKER_LARGE_CF in scored(big)))
        else:
            out["notes"].append("no big unknown x264 file to test")
    if "f" in parts and outside:
        out["notes"].append(f"{outside} file(s) have an extension outside the media list: they score as releases")
    return out


def rollout_gate(model, name, cli, app, live, say=print):
    """plan's (and apply's) round-2 check as plan_instance calls it: -> (ok, first failure). Prints what it read."""
    def check(R):
        x = file_marker_checks(model, name, cli, app, live, R, parts="bd")
        for label, ok in x["checks"]:
            say(f"  [{'ok' if ok else 'FAIL':4}] {name}: file marker: {label}")
        for nt in x["notes"]:
            say(f"  note: {name}: {nt}")
        bad = [label for label, ok in x["checks"] if not ok]
        return (not bad), (bad[0] if bad else "")
    return check


LADDER_MAP_MAX = 300      # formats a library's ladder map lists at most (the rest are counted)


def ladder_map(ops, R, cfs, scored_profiles, after_sc, renames, held, keep, managed, zero, beside=()):
    """what the plan does with each format the library already has, read-only (the setup wizard's map step): for
    each live format its scores now and after, in the profiles the plan scores, and its fate: "renamed" (into the
    ladder's format "to"), "replaced" (the ladder's format of that name, rewritten), "ladder" (already the ladder's,
    unchanged), "fixed" (yours, a condition fixed: "why"), "deleted" ("why"), "held_delete" (would be deleted, but
    decisions.delete_unmanaged_formats is off), "held_shape" (a cleanup name whose conditions look like yours),
    "kept_choice" (keep_formats), "beside" (yours, left as it is; the ladder's "to" does its job), "zeroed" (zero_formats: stays, scores 0), "kept_scored" (stays and still scores,
    so its points add to the ladder's) or "kept" (stays, scores nothing). Plus the formats the plan adds, the
    file-only ones among them (the 1.0.9 rollout's round 2, after 'File on disk') and the profiles whose Upgrades
    Allowed it turns on. Made before hold_for_rollout, so a round-1 plan still shows round 2's map."""
    dels = {c.get("id"): c for c in ops["cf_delete"]}
    upd = {u.get("id"): u for u in ops["cf_update"]}
    rows = []
    for c in sorted((c for c in cfs if isinstance(c, dict) and c.get("name")), key=lambda c: str(c["name"]).lower()):
        n = c["name"]
        target = renames.get(n, n)
        scores = []
        for p in scored_profiles:
            now = next((fi["score"] for fi in p["formatItems"] if fi["name"] == n), 0)
            sc = after_sc.get(p["name"]) or {}
            after = None if c.get("id") in dels else sc.get(target, now)
            if now or after:
                scores.append([p["name"], now, after])
        row = {"name": n, "scores": scores}
        u = upd.get(c.get("id"))
        if c.get("id") in dels:
            row.update(fate="deleted", why=str(dels[c["id"]].get("why") or ""))
        elif u and (u.get("body") or {}).get("name") != n:
            row.update(fate="renamed", to=str((u.get("body") or {}).get("name")))
        elif n in held.get("off", ()):
            row["fate"] = "held_delete"
        elif n in held.get("shape", ()):
            row["fate"] = "held_shape"
        elif n in keep or n in held.get("keep", ()):
            row["fate"] = "kept_choice"
        elif n in beside:
            row.update(fate="beside", to=beside[n])
        elif n in managed:
            row.update(fate="replaced" if u else "ladder", **({"why": str(u["why"])} if u and u.get("why") else {}))
        elif u:
            row.update(fate="fixed", why=str(u.get("why") or ""))
        elif n in zero and R.get("mode") == "tiered":
            row["fate"] = "zeroed"
        elif any(s[1] for s in scores):
            row["fate"] = "kept_scored"
        else:
            row["fate"] = "kept"
        rows.append(row)
    added = [str(b.get("name")) for b in ops["cf_create"] if isinstance(b, dict) and b.get("name")]
    file_only = set(FILE_MARKER_FILE_ONLY) | set(marker_formats(R))
    return {"formats": rows[:LADDER_MAP_MAX], "more": max(0, len(rows) - LADDER_MAP_MAX), "added": added,
            "file_only": [n for n in added if n in file_only],
            # the profiles the scores are read from, so a page can say "in 2 of 4 profiles" (review 7, 5)
            "profiles": [str(p.get("name")) for p in scored_profiles if isinstance(p, dict)],
            "upgrades_on": [str(q.get("name")) for q in ops["profile_update"] if isinstance(q, dict) and any(
                str(x).startswith("Upgrades Allowed:") and "-> on" in str(x) for x in q.get("changes") or [])]}


# why a format is deleted with "Delete formats this tool didn't build" on; Apply's own check knows it by these words
UNUSED_WHY = "score 0 in every profile"


def ours_here(model, name, R, profiles):
    """1.2.8: (the numbers of the profiles this library's plan sets, the names of the formats it builds, takes over or has
    on record). The checks on a "· Keep" or "· Efficient" name and on x264 names are about these: no plan can change the
    others, so a check that refused them would refuse every plan"""
    d, _why = owners_read(model)
    b = (d or {"libraries": {}})["libraries"].get(name) or {}
    named = set((model.inst(name) or {}).get("score_profiles") or [])
    return ({p.get("id") for p in profiles or [] if str(p.get("id")) in (b.get("profiles") or {})
             or scored_by_name(p["name"], named) or any(fi.get("score") for fi in p.get("formatItems") or [])},
            set(R["cfs"]) | {a for v in R["adopt"].values() for a in v} | set(b.get("formats") or {}))


X264_NAMES = ("x264 Tier", "Large x264", "x264 Bluray", "x264 kept", "x264 WEB-DL")
X265_TITLES = ("Movie.2020.1080p.BluRay.x265-FLUX", "Movie 2020 (1080p BluRay x265 HEVC 10bit AAC 5.1 r00t) [QxR]",
               "Show.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.265-NTb", "Show.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.265-RANDOW")


def x264_name_hits(cfs, app):
    """[(an x265 title, the formats with an x264 name that match it)]"""
    fam = [c for c in cfs if c["name"].startswith(X264_NAMES)]
    hits = [(t, evaluate(fam, t, app, size_gib=9, group=_parse_ctx(t)["group"] or "QxR")) for t in X265_TITLES]
    return [(t, hit) for t, hit in hits if hit]


def unmanaged_notes(model, name, R, cfs, profiles):
    """1.2.8: what the checks of invariants() would refuse in a profile or format this library's plan doesn't set: said,
    never refused (ours_here)"""
    if R.get("mode") == "protect":
        return []
    out, (pids, names) = [], ours_here(model, name, R, profiles)
    gone = set(R.get("delete_profiles") or ())
    for p in profiles or []:
        v = variant_of(p["name"])
        if v and p.get("id") not in pids and p["name"] not in gone and not left_out_4k(model.inst(name), p) and (
                v in ("Efficient", "Lossless") + tuple(R.get("styles") or ()) or v == "Keep" and p.get("upgradeAllowed") is not False):
            out.append(f"!! '{p['name']}' has the name of a {v} copy, but nothing scores it here, so it is left as it is"
                       + (" (Upgrades Allowed is on in it)" if v == "Keep" else ""))
    hit = sorted({n for _t, h in x264_name_hits([c for c in cfs if c["name"] not in names], R.get("app")
                                                or model.inst(name)["app"]) for n in h}) if R["mode"] == "tiered" else []
    if hit:
        out.append(f"!! {_few(hit)} {'has' if len(hit) == 1 else 'have'} an x264 name but also "
                   f"match{'es' if len(hit) == 1 else ''} x265 releases. Not Optimizearr's, so left as "
                   f"{'it is' if len(hit) == 1 else 'they are'}")
    return out


def profiles_not_found(cfg, R, profiles, known):
    """1.2.8: the profiles the config names and the library doesn't have -> {"score_profiles": names, "quality_profiles":
    names, "now": {name: what it is called now, by its number in the record}, "have": its profiles}, or None when all are
    there. known: the record's {number: name}"""
    live = {p["name"] for p in profiles}
    out = {k: sorted(n for n in v if n not in live) for k, v in (
        ("score_profiles", cfg.get("score_profiles") or ()), ("quality_profiles", R.get("profile_settings") or ()))}
    if not any(out.values()):
        return None
    was = {n: str(i) for i, n in (known or {}).items()}
    now_ = {str(p["id"]): p["name"] for p in profiles}
    return dict(out, now={n: now_[was[n]] for n in sorted(set(out["score_profiles"]) | set(out["quality_profiles"]))
                          if was.get(n) in now_}, have=[p["name"] for p in profiles[:12]])


def keep_used_profiles(ops, items, app):
    """1.2.8: a profile of delete_profiles that a title still uses, or that a move of this plan fills, isn't planned for
    deletion (the app refuses it anyway, on every Apply): it is said instead. items None: not read, so nothing is taken out"""
    if items is None:
        return
    into, out = {m["to"] for m in ops["moves"]}, []
    for pd in ops["profile_delete"]:
        used = [str(it.get("title")) for it in items if it.get("qualityProfileId") == pd["id"]]
        if not used and pd["name"] not in into:
            out.append(pd)
            continue
        ops["notes"].append(f"'{pd['name']}' isn't deleted yet: " + (
            f"{plural_n(len(used), 'title')} still use{'s' if len(used) == 1 else ''} it ({_few(sorted(used), 5)})"
            if used else "this plan moves titles into it")
            + f". Give {'it' if len(used) == 1 else 'them'} another profile in {APP_LABEL.get(app, app)}, or take it off "
              "the library's delete_profiles")
    ops["profile_delete"] = out


def plan_instance(model, name, app, live, rollout_check=None):
    """live: dict(cfs, profiles, qdefs, mm, items) -> ops (pure, but for rollout_check: a read-only callable(R) ->
    (ok, why) that proves the file marker before round 2. Without one, a library between rounds gets its round-1
    view: verify, drift and the post-apply re-plan see it as done until round 2 is planned)."""
    if (model.inst(name) or {}).get("mode") == "tiered" and is_4k(name, model):
        die(TIERED_4K_MSG.format(inst=name))      # never build the 1080p HDR block into a 4K library
    b = Builder(model, name)
    R = b.build()
    ops = {"instance": name, "app": app, "mode": R["mode"], "cf_create": [], "cf_update": [], "cf_delete": [],
           "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None, "mm_update": None,
           "moves": [], "notes": []}
    if R.get("pack"):
        ops["pack"] = R["pack"]
    if R["mode"] == "protect":
        ops["notes"] += ["Read only: no changes planned"] + read_only_stays(model, name, live)
        return ops, R
    cfs, profiles = live["cfs"], live["profiles"]
    by_name = {c["name"]: c for c in cfs}
    # 1.1.10: only a format the record (or a rule after it) proves ours is renamed, rewritten or deleted
    own = format_owners(model, name, R, live)
    if own["broken"] or own["unproven"]:
        ops["unproven"] = {"names": own["unproven"], "broken": own["broken"]}
        return ops, R
    gone = profiles_not_found(b.cfg, R, profiles, own["profiles"])
    if gone:                                  # 1.2.8: this library's own stop, as an unproven format is; the others go on
        ops["unproven"] = {"names": [], "broken": "", "profiles": gone}
        return ops, R
    # what the config names itself (adopt) is the owner's own word for it
    ours = set(own["rows"]) | {c["id"] for c in cfs if c["name"] in (R.get("adopt_config") or ())}
    guide, held_4k = guide_names(model, app), {fi["name"] for p in profiles if left_out_4k(b.cfg, p)
                                               for fi in p["formatItems"] if fi["score"]}
    beside, used_4k = {}, []                  # {a format that isn't ours: the one of ours that does its job}
    managed, touched = set(), set()
    renames = {}
    # the owner's keep_formats: never adopted (renamed into the ladder) nor deleted as superseded; kept as it is
    keep = set(b.cfg.get("keep_formats") or [])
    for target, body in R["cfs"].items():
        existing = by_name.get(target)
        cands = [by_name[a] for a in R["adopt"].get(target, []) if a in by_name and by_name[a]["id"] not in touched]
        # not ours, or a shared name a 4K profile nobody picked scores (a rename would change that profile's format)
        used_4k += [c["name"] for c in cands if c["id"] in ours and c["name"] in guide & held_4k]
        for c in cands:
            if c["id"] not in ours or c["name"] in guide & held_4k:
                beside[c["name"]] = target
        cands = [c for c in cands if c["name"] not in beside and c["name"] not in keep]
        if existing is None and cands:
            existing = cands.pop(0)
        for extra in cands:
            if extra["name"] in guide and extra["name"] not in (R.get("adopt_config") or ()):
                beside[extra["name"]] = target                 # another tool may still use it: never deleted
            elif extra["name"] != target and extra["id"] not in touched:
                ops["cf_delete"].append({"id": extra["id"], "name": extra["name"], "why": f"superseded by '{target}'"})
                touched.add(extra["id"])
        managed.add(target)
        if existing is None:
            ops["cf_create"].append(body)
        elif existing["id"] not in ours:
            # a pack scores TRaSH's formats under TRaSH's names: the same conditions are shared, others stay the owner's
            touched.add(existing["id"])
            if norm(dict(existing, **body)) != norm(existing):
                ops["notes"].append(f"'{target}' isn't Optimizearr's and its conditions differ from this pack's: it is "
                                    "scored as the pack says and left as it is")
        else:
            touched.add(existing["id"])
            nb = dict(existing, **body)
            # 1.2.8: the owner's own tick in the app stays, unless the config asks for the switch
            nb[RENAME_SWITCH] = bool(existing.get(RENAME_SWITCH) or body.get(RENAME_SWITCH))
            # 1.3.0 (opt-1000 d): the switch alone is a change too, when the config asks for it and the app has it off
            switch = nb[RENAME_SWITCH] and not existing.get(RENAME_SWITCH)
            if norm(nb) != norm(existing) or switch:
                # diff: what changes, by group, for the plan's text and Changes (part of what apply works out again)
                ops["cf_update"].append({"id": existing["id"], "old_name": existing["name"], "body": nb,
                                         "diff": cf_change_lines(existing, nb, b.d.get("group_aliases")) + (
                                             ["Include Custom Format when Renaming: off -> on"] if switch else [])})
            if existing["name"] != target:
                renames[existing["name"]] = target
    for n in sorted(own["claimed"] & set(beside)):
        if beside[n] in by_name:
            ops["notes"].append(f"'{n}' was said to be Optimizearr's, but '{beside[n]}' is there already, so nothing is "
                                f"renamed: '{n}' stays as it is, at 0. Delete it in {APP_LABEL.get(app, app)} if you like")
    managed |= R["managed_extra"]
    scored = {fi["name"] for p in profiles for fi in p["formatItems"] if fi["score"] != 0}
    # formats the tool didn't build: deleted only with decisions.delete_unmanaged_formats, never one named in
    # keep_formats; a common name ('1080p', 'IMAX', 'NF') only when its conditions look like the format it replaces
    unmanaged_ok = bool(model.decision("delete_unmanaged_formats"))
    held = {"keep": [], "off": [], "shape": [], "names": [], "zero": []}
    zf = b.cfg.get("zero_formats")
    stopped = {n for n in zf if isinstance(n, str)} if isinstance(zf, list) else set()
    addon = R["mode"] == "addon"        # add-on libraries: never delete or rewrite a format the tool didn't build
    for n in R["delete_cfs"]:           # the owner's own list: first, so a cleanup name held below can't hide it
        c = by_name.get(n)
        if c and c["id"] not in touched and n not in managed:
            ops["cf_delete"].append({"id": c["id"], "name": n, "why": "retired format"}); touched.add(c["id"])
    if R["mode"] == "tiered":
        for n in model.d["cleanup_delete"]:
            c = by_name.get(n)
            if c and c["id"] not in touched and n not in managed and n not in beside:
                touched.add(c["id"])
                if n in keep:
                    held["keep"].append(n)
                elif not unmanaged_ok:
                    held["off"].append(n)
                elif n in stopped:             # 1.2.8: as below
                    held["zero"].append(n)
                elif not cleanup_shape_ok(n, c):
                    held["shape"].append(n)
                else:
                    ops["cf_delete"].append({"id": c["id"], "name": n, "why": "cleanup (superseded format)"})
    for cfname, drop in R["drop_specs"].items():
        c = by_name.get(cfname)
        if c:
            managed.add(cfname)
            if c["id"] not in touched and any(sp["name"] in drop for sp in c["specifications"]):
                nc = copy.deepcopy(c)
                nc["specifications"] = [sp for sp in nc["specifications"] if sp["name"] not in drop]
                ops["cf_update"].append({"id": c["id"], "old_name": cfname, "body": nc,
                                         "why": f"removed condition(s) {sorted(drop)}"})
                touched.add(c["id"])
    for cfname in R["drop_release_type_specs"]:
        c = by_name.get(cfname)
        if not c:
            ops["notes"].append(f"'{cfname}' not found (nothing to fix)")
            continue
        managed.add(cfname)
        if c["id"] not in touched and any(sp["implementation"] == "ReleaseTypeSpecification" for sp in c["specifications"]):
            nc = copy.deepcopy(c)
            gone = [sp["name"] for sp in nc["specifications"] if sp["implementation"] == "ReleaseTypeSpecification"]
            nc["specifications"] = [sp for sp in nc["specifications"] if sp["implementation"] != "ReleaseTypeSpecification"]
            if nc["specifications"]:
                ops["cf_update"].append({"id": c["id"], "old_name": cfname, "body": nc,
                                         "why": f"release-type condition(s) {gone} removed so season packs qualify"})
                touched.add(c["id"])
    for cfname, vals in R.get("set_spec_values", {}).items():
        c = by_name.get(cfname)
        if not c:
            ops["notes"].append(f"'{cfname}' not found (no condition value to set)")
            continue
        managed.add(cfname)
        pend = next((u for u in ops["cf_update"] if u["id"] == c["id"]), None)
        nc = copy.deepcopy(pend["body"] if pend else c)
        names = {sp.get("name") for sp in nc["specifications"]}
        missing = sorted(set(vals) - names)
        if missing:
            ops["notes"].append(f"'{cfname}': no condition named {missing} (nothing set for it)")
        changed = []
        for sp in nc["specifications"]:
            if sp.get("name") in vals and sval(sp) != vals[sp["name"]]:
                changed.append(f"{sp['name']}: {sval(sp)} -> {vals[sp['name']]}")
                set_sval(sp, vals[sp["name"]])
        if changed:
            why = "condition value(s) " + "; ".join(changed)
            if pend:
                pend["body"], pend["why"] = nc, "; ".join(x for x in (pend.get("why"), why) if x)
            else:
                ops["cf_update"].append({"id": c["id"], "old_name": cfname, "body": nc, "why": why})
                touched.add(c["id"])
    for c in cfs:                     # mechanical regex fixes; on a format that isn't ours only said (1.1.10)
        if addon or c["id"] in touched or c["name"] in managed:
            continue
        nc, why = regex_bugfix(c)
        if why and c["id"] not in ours:
            ops["notes"].append(f"!! '{c['name']}' has a condition that doesn't work as written ({'; '.join(why)}). It "
                                f"isn't Optimizearr's, so it is left as it is: fix it in {APP_LABEL.get(app, app)}")
        elif why:
            ops["cf_update"].append({"id": c["id"], "old_name": c["name"], "body": nc, "why": "; ".join(why)})
            touched.add(c["id"])
    was_beside = set((own["block"] or {}).get("beside") or ())
    for c in cfs:
        if addon:
            break
        if c["name"] in beside or c["name"] in was_beside:      # at 0 because of us: never "unused"
            continue
        if c["id"] not in touched and c["name"] not in managed and c["name"] not in scored and \
                (c["name"] not in R["scores"] or c["name"] in R.get("retired", ())):
            touched.add(c["id"])
            if c["name"] in keep:
                held["keep"].append(c["name"])
            elif not unmanaged_ok:
                held["off"].append(c["name"])
            elif c["name"] in stopped:         # 1.2.8: "stop scoring it" says 0, never deleted
                held["zero"].append(c["name"])
            elif c.get(RENAME_SWITCH):
                held["names"].append(c["name"])
            else:
                ops["cf_delete"].append({"id": c["id"], "name": c["name"], "why": UNUSED_WHY})
    if held["zero"]:
        ops["notes"].append("not deleted (you chose Stop scoring it): " + ", ".join(repr(n) for n in sorted(held["zero"])))
    if held["off"]:
        ops["notes"].append(f"not deleted (decisions.delete_unmanaged_formats is off): {len(held['off'])} format(s) the "
                            "tool doesn't use: " + ", ".join(repr(n) for n in sorted(held["off"])))
    if held["shape"]:
        ops["notes"].append("not deleted (its conditions aren't the old format of that name; yours?): "
                            + ", ".join(repr(n) for n in sorted(held["shape"])))
    if held["names"]:
        ops["notes"].append("not deleted (Include Custom Format when Renaming is on, so file names may use it): "
                            + ", ".join(repr(n) for n in sorted(held["names"])))
    if held["keep"]:
        ops["notes"].append("kept (keep_formats): " + ", ".join(repr(n) for n in sorted(held["keep"])))
    # ---- profiles
    live_names = {p["name"]: p for p in profiles}
    want_scored = set(b.cfg.get("score_profiles") or [])
    # scored: already carrying a format score, named in score_profiles, or a Keep / Efficient / Lossless copy of a
    # named one (1.1.0: scored with its base even before it has a score of its own). Never a 4K profile the config
    # doesn't name (1.1.3, left_out_4k; uhd_profile_notes says why)
    scored_profiles = [p for p in profiles if (any(fi["score"] for fi in p["formatItems"])
                                               or scored_by_name(p["name"], want_scored))
                       and p["name"] not in R["delete_profiles"] and not left_out_4k(b.cfg, p)]
    if not scored_profiles:
        ops["notes"].append("NO PROFILE CARRIES FORMAT SCORES: the formats would be created but nothing would use "
                            "them. " + score_profiles_hint(name, profiles))
    if R.get("pack") == "uhd" and scored_profiles and all(_profile_top_res(p) < 2160 for p in scored_profiles):
        ops["notes"].append("!! the 4K pack is on, but none of the scored profiles (" + ", ".join(
            repr(p["name"]) for p in scored_profiles[:6]) + ") allows a 2160p quality: this looks like a 1080p "
            "library. Its SDR, HDR and DV scores are for 4K releases; for a 1080p library use Managed instead")
    if R.get("pack") == "anime" and app == "sonarr":
        ops["notes"].append("anime pack: set each anime series' type to Anime in Sonarr (Series → Edit) or "
                            "absolute-numbered releases don't import (the hygiene-audit job lists series that look "
                            "like anime but aren't set to it, on the page's To fix). Merge the qualities as TRaSH's anime guide says: the pack doesn't touch them")
    settings = R.get("profile_settings") or {}
    # a declared profile is managed whether or not it carries scores (its settings only, then)
    scored_ids = {p["id"] for p in scored_profiles}
    ops["owned"] = R["owned"] = owned_scores(R, b.cfg, own, cfs, profiles, scored_profiles, renames,
                                             {c["name"] for c in ops["cf_delete"]}, beside, keep)
    ops["whose"] = whose_formats(model, own, held_4k, cfs, profiles, scored_profiles, renames, beside, used_4k, keep, ops, R)
    # a profile made in the app since the last Apply (a copy of one of ours) isn't in the record, so it is only named
    taken_back = {n for v in R["owned"]["own"].values() for n in v}
    for p in profiles:
        if str(p["id"]) not in own["profiles"] and not is_4k_profile(p) and p["name"] not in R["delete_profiles"]:
            c = sum(1 for fi in p["formatItems"] if fi["score"] and fi["name"] in taken_back)
            if c:
                ops["notes"].append(f"'{p['name']}' keeps {plural_n(c, 'score')} of ours: no Apply wrote that profile, so the "
                                    f"plan leaves it alone. Set them to 0 in {APP_LABEL.get(app, app)}, or delete the profile")
    if R["mode"] == "addon" and taken_back and own["block"] is None and taken_back & set(shared_names(model)):
        # formats only 1.1.10 and later make, and no record nor a copy of it
        ops["notes"].append("!! the record of your own scores is gone, and so is every copy of it: a score of yours that "
                            "Managed set to 0 stays at 0. Set it again in the app, or use Undo an apply → Restore")
    for n in sorted(own["claimed"] & {n for v in R["owned"]["give"].values() for n in v}):
        ops["notes"].append(f"'{n}' was said to be Optimizearr's, but the record has it as yours: its score comes back. Set "
                            f"it to 0 in {APP_LABEL.get(app, app)} if you don't want it")
    planned = {}                                      # {profile id: the profile as this plan leaves it}
    after_sc = {}                                     # the ladder map's scores after the plan, by scored profile
    for p in scored_profiles + [p for p in profiles if p["id"] not in scored_ids and base_of(p["name"]) in settings
                                and p["name"] not in R["delete_profiles"]]:
        q = copy.deepcopy(p)
        if p["id"] not in scored_ids:                 # declared but not scored: its settings, no scores
            ch = profile_settings_apply(q, settings[base_of(p["name"])], variant_fields(model, R, q))
            if ch:
                ops["profile_update"].append({"id": p["id"], "name": p["name"], "changes": ch})
            continue
        for fi in q["formatItems"]:
            fi["name"] = renames.get(fi["name"], fi["name"])
        sc, th, fl = profile_target(R, q, b)
        after_sc[p["name"]] = sc
        ch = apply_profile(q, sc, th, fl, R)
        planned[p["id"]] = q
        ops["notes"] += ["!! " + w for w in remux_first_warnings(b.cfg, app, [q])]
        if R.get("pack") and q.get("upgradeAllowed") is False and variant_of(q.get("name") or "") != "Keep":
            # a pack leaves Upgrades Allowed as it is: said here, so the owner knows its scores upgrade nothing
            ops["notes"].append(f"'{q.get('name')}' has Upgrades Allowed off: its new scores never upgrade a file "
                                "(Radarr/Sonarr and the upgrade search skip it). The pack leaves it as it is: turn it on in "
                                "Radarr/Sonarr, or set quality_profiles.<name>.upgrade_allowed: true")
        have = {fi["name"] for fi in q["formatItems"]}
        new_scores = {n: s for n, s in sc.items() if n not in have and s and n in R["cfs"]}
        if ch or new_scores:
            ops["profile_update"].append({"id": p["id"], "name": p["name"], "changes": ch +
                                          [f"{n}: (new) -> {s}" for n, s in sorted(new_scores.items())]})
    for pn in R["delete_profiles"]:
        if pn in live_names:
            ops["profile_delete"].append({"id": live_names[pn]["id"], "name": pn})
    # formats this tool didn't build that still carry a score in a profile it scores: their points add to the
    # tool's (a TRaSH or Recyclarr set left in place scores twice). Reported only; nothing is changed for them.
    deleting = {c["name"] for c in ops["cf_delete"]}
    foreign = collections.OrderedDict()
    for p in scored_profiles:
        done_for = R["owned"]["own"].get(str(p["id"]), ())      # ours, going to 0: not the owner's
        for fi in p["formatItems"]:
            nm = renames.get(fi["name"], fi["name"])
            if fi["score"] and nm not in managed and nm not in R["cfs"] and nm not in R["scores"] \
                    and nm not in deleting and nm not in R["owned"]["zero"] and nm not in done_for:
                foreign.setdefault(nm, []).append([p["name"], fi["score"]])
    zero = set(b.cfg.get("zero_formats") or []) if isinstance(b.cfg.get("zero_formats"), list) else set()
    ops["foreign_scored"] = []
    for n, v in sorted(foreign.items()):
        row = {"name": n, "profiles": v, "kept": n in keep, "zeroed": n in zero}
        if isinstance(by_name.get(n), dict):    # what it matches: the page's recommendation reads it, not the name
            row["kind"], row["conds"], more = cf_conditions(by_name[n], app)
            if more:
                row["more"] = more
            # 1.1.3 (CHG-1, CHG-2): what it matches, for the file counts, and whether it is only for a few titles
            row["specifications"] = cf_plain_specs(by_name[n])
            row["few_titles"] = cf_few_titles(by_name[n], live.get("items"))
            # 1.1.3 (U4-02): it cancels the x265 ranks (TRaSH's "x265 (HD)" at -10000): said, never changed
            neg = min(s for _p, s in v)
            if neg < 0 and not row["zeroed"]:
                off = x265_blocked(model, name, app, R, by_name[n], neg)
                if off:
                    row["x265"] = off
                    ops["notes"].append("!! " + x265_blocked_words(row, app))
        ops["foreign_scored"].append(row)
        # 1.3.0 (S5-5): the record's number of a format of ours whose name is gone, with our conditions still in it
        was = next((o for o, r in ((own["block"] or {}).get("formats") or {}).items() if by_name.get(n) and o not in by_name and o in R["cfs"]
                    and isinstance(r, dict) and r.get("id") == by_name[n]["id"]
                    and norm(dict(by_name[n], specifications=R["cfs"][o]["specifications"])) == norm(by_name[n])), None)
        if was:
            row["renamed_from"] = was
            ops["notes"].append(f"!! You renamed ours: '{n}' was Optimizearr's '{was}'. This plan makes a new '{was}', and a file both match "
                                f"gets the points twice. Give '{n}' its old name back in {APP_LABEL.get(app, app)} and plan again, or stop "
                                "scoring it on Changes")
    # 1.1.0 (backlog 29): the room left for the owner's own formats and which of them use it (read-only, for the page)
    if R["mode"] == "tiered":
        ops["own_room"] = own_format_room(model, name, ops["foreign_scored"])
    # the library's own formats this plan takes over (renamed into the ladder) or deletes: the page offers to keep each,
    # and says how yours differs from the ladder's ("case": only the name's capital letters, "same", "differs")
    ops["own_replaced"] = []
    for u in ops["cf_update"]:
        if u["old_name"] == u["body"]["name"] or u["id"] in own["rows"]:
            continue
        row = {"name": u["old_name"], "to": u["body"]["name"], "how": "renamed"}
        mine = by_name.get(u["old_name"])
        if isinstance(mine, dict):
            same, diff = cf_spec_diff(mine.get("specifications") or [], u["body"].get("specifications") or [], app)
            row["same"] = ("case" if same == "same" and u["old_name"].lower() == u["body"]["name"].lower() else same)
            row["diff"] = diff
        ops["own_replaced"].append(row)
    for c in ops["cf_delete"]:
        if c["id"] in own["rows"]:
            continue
        row = {"name": c["name"], "to": None, "how": "deleted", "why": c.get("why")}
        m = re.match(r"superseded by '(.+)'\Z", str(c.get("why") or ""))
        if m:
            row["by"] = m.group(1)
        ops["own_replaced"].append(row)
    for u in ops["cf_update"]:
        if u["old_name"] in keep and u["old_name"] == u["body"]["name"] and u["old_name"] in R["cfs"]:
            ops["notes"].append(f"'{u['old_name']}' is in keep_formats, but it has the name of a format this tool "
                                "builds, so it is still rewritten. Rename yours in the app to keep it")
    # ---- quality definitions: raise to the floor, never lower. Sonarr 5 keeps sizes per profile: raised there, in
    # every profile (as the global definition did), and /qualitydefinition is never written
    if R["size_floor"] and live.get("sizes_in_profiles"):
        su = []
        for p in profiles:
            if p["name"] in R["delete_profiles"] or left_out_4k(b.cfg, p):
                continue
            rows, notes = profile_size_floor(model, R, copy.deepcopy(p))
            ops["notes"] += notes
            if rows:
                su.append({"id": p["id"], "name": p["name"], "sizes": rows})
        if su:
            ops["size_update"] = su
    elif R["size_floor"] and live.get("qdefs") is not None:
        ch = []
        for qd in live["qdefs"]:
            cur = qd.get("minSize") or 0
            exact = bool(model.decision("size_floor_exact"))
            if qd["quality"]["name"] in R["size_floor"]["names"] and not _qs_declared_min(R, qd["quality"]["name"]) \
                    and (cur < R["size_floor"]["min"] or (exact and cur != R["size_floor"]["min"])):
                new = R["size_floor"]["min"]
                # Radarr's and Sonarr 4's /qualitydefinition/update runs no validator: a min above the max (or the
                # preferred) is saved as it is and then nothing of that quality is accepted. The same rule as
                # profile_size_floor: a max under the floor skips that quality; a preferred under it is raised too.
                if isinstance(qd.get("maxSize"), (int, float)) and qd["maxSize"] < new:
                    ops["notes"].append(f"{qd['quality']['name']}: max size {qd['maxSize']} is under the floor {new}; "
                                        "its floor is not raised (raise the max in Radarr/Sonarr first)")
                    continue
                row = {"id": qd["id"], "quality": qd["quality"]["name"], "old": qd.get("minSize"), "new": new}
                if isinstance(qd.get("preferredSize"), (int, float)) and qd["preferredSize"] < new:
                    row["preferred"] = [qd["preferredSize"], new]
                ch.append(row)
        if ch:
            ops["qdef_update"] = ch
    if R["mediamanagement"] and live.get("mm") is not None:
        diff = {k: v for k, v in R["mediamanagement"].items() if live["mm"].get(k) != v}
        if diff:                              # mm_was: the values now, for the plan's words (1.3.0, U1-6)
            ops["mm_update"], ops["mm_was"] = diff, {k: live["mm"].get(k) for k in diff}
    # ---- delay and release profiles: only for a library whose config declares them (the keys stay out otherwise)
    for key, fn in (("delay_profiles", plan_delay_profiles), ("release_profiles", plan_release_profiles)):
        if R.get(key) is not None:
            ops[key], notes = fn(name, R[key], live)
            ops["notes"] += notes
    # ---- quality sizes (quality_sizes): only for a library whose config declares them (the keys stay out otherwise)
    if R.get("quality_sizes"):
        qd, qp, notes = plan_quality_sizes(name, R["quality_sizes"], _after_size_floor(live, ops), R["delete_profiles"])
        ops["qsize_update"], ops["qsize_profile_update"] = qd or [], qp or []
        ops["notes"] += notes
        fl = R.get("size_floor") or {}
        low = sorted(q for q, sp in R["quality_sizes"].items() if q in (fl.get("names") or ())
                     and _qs_num(sp.get("min")) and sp["min"] < fl.get("min", 0))
        if low:
            ops["notes"].append(f"quality_sizes sets a min under the size floor ({fl.get('min')} MB/min) for "
                                f"{', '.join(low)}: your value wins there")
        # a TRaSH-style 1080p minimum (Movie: 50.8 MB/min, about 3 GB an hour) refuses most compact x265 encodes
        hi_mb = x265_size_limit(model.d)
        high = sorted(q for q, sp in R["quality_sizes"].items() if _qs_num(sp.get("min"))
                      and size_min_refuses_x265(model.d, q, sp["min"]))
        if high and not is_4k(name, model):
            ops["notes"].append(
                f"quality_sizes sets a min above {hi_mb:.0f} MB/min ({model.d['lo_gbh']:g} GB an hour) for "
                f"{', '.join(high)}: x265 encodes smaller than that are refused, which includes many of the x265 "
                f"ladder's compact encodes (the tool's own floor is {fl.get('min') or model.d['size_floor']['min']} "
                "MB/min)")
    # ---- title moves between base and variant profiles
    if R["variants"] and live.get("items") is not None:
        ops["moves"] = hold_unsafe_moves(model, name, app, R, profiles, ops, plan_moves(
            model, name, app, R, profiles, live["items"], live.get("files"), ops))
        ops["notes"] += efficient_refuse_notes(model, name, app, ops["moves"])
    keep_used_profiles(ops, live.get("items"), app)
    # variant profiles are created only when a title is about to move into one (the old arr_policy.py did the same):
    # no empty "Any · Keep" / "SD · Lossless" clutter for every scored base profile
    for to in dict.fromkeys(mv["to"] for mv in ops["moves"]):
        v = variant_of(to)
        if v and to not in live_names:
            base = base_of(to)
            if base not in live_names:
                die(f"{name}: variant '{to}' needs base profile '{base}', which does not exist")
            ops["profile_create"].append({"name": to, "base": base, "variant": v})
    # ---- the ladder map (read-only, for the setup wizard's "your formats and the ladder"): made before the rollout
    # holds round 2, so a first plan still says what happens to each of the library's own formats
    ops["ladder_map"] = ladder_map(ops, R, cfs, scored_profiles, after_sc, renames, held, keep, managed,
                                   set(b.cfg.get("zero_formats") or []) if isinstance(b.cfg.get("zero_formats"), list)
                                   else set(), beside)
    # ---- the file marker's two rounds: round 1 writes only 'File on disk'; round 2 only after it is proven live
    stage = rollout_stage(model, name, R, cfs)
    update = stage == "P1" and marker_update_pending(R, cfs)
    if stage == "P0" or (stage == "P1" and rollout_check is None):
        hold_for_rollout(ops, stage, update=update)
    elif stage == "P1":
        ok, why = rollout_check(R)
        if not ok:
            die(f"{name}: the file marker check failed ({why}): plan refuses "
                + ("the new formats that rely on it" if update else "round 2 of the 1.0.9 rollout") + ". "
                + FILE_MARKER_OFF_WORDS.format(name=name))
        ops["rollout"] = {"stage": stage, "held": False}
        if update:
            # the update's new formats, not round 2: the wizard's map and the notes say so
            ops["rollout"]["update"] = True
            ops["notes"].append(f"{UPDATE_WORDS}: the file marker was checked on the live library ('{FILE_MARKER_CF}' "
                                "on the stored files it has, if any, not on a test release); the new formats are planned now")
        else:
            ops["notes"].append(f"part 2 of 2: the file marker was checked on the live library "
                                f"('{FILE_MARKER_CF}' on the stored files it has, if any, not on a test release); every held change is "
                                "planned now")
    elif stage == "P2":
        ops["rollout"] = {"stage": stage, "held": False}
    # 1.1.3: the 4K profiles of a Managed library, last: which formats this plan changes is known now (a round-1 plan
    # changes none)
    ops["notes"] += uhd_profile_notes(b.cfg, app, [planned.get(p["id"], p) for p in profiles], ops)
    ops["notes"] += unmanaged_notes(model, name, R, cfs, profiles)
    return ops, R


# the id an overlay entry pins its title by (overlay-pin writes it; the page stages it from the audit's snapshot)
OVERLAY_ID_KEY = {"sonarr": "tvdbId", "radarr": "tmdbId"}


def overlay_entry_words(e, idk):
    """an overlay entry as the notes name it: "Title (year)", or its id when it has no title"""
    return f"{e['title']} ({e.get('year')})" if e.get("title") else f"{idk} {e.get(idk)}"


def overlay_lists(model, name, idk):
    """[(list, its entries)] of one library's overlay; STOP on an entry nothing can be looked up by (a hand edit)"""
    ov = ((model.o.get("instances") or {}).get(name) or {}).get("variants") or {}
    if not isinstance(ov, dict):
        die(f"overlay.json: {name}'s \"variants\" must be an object of lists")
    out = []
    for v, lst in ov.items():
        if str(v).startswith("_"):
            continue
        if not isinstance(lst, list):
            die(f"overlay.json: {name}'s {v} must be a list of entries")
        for i, e in enumerate(lst, 1):
            t = e.get("title") if isinstance(e, dict) else None
            if not isinstance(e, dict) or not (isinstance(t, str) and t.strip() or t is None and e.get(idk)):
                die(f"overlay.json: {name}'s {v} list, entry {i} ({str(e)[:80]}) needs a title, e.g. "
                    f'{{"title": "Example Show", "year": 2005}} (or a {idk})')
        out.append((v, lst))
    return out


def overlay_finder(items, idk):
    """-> find(entry): the one title of the library an overlay entry names, or None. By its pinned id; else by title
    and year; else by title alone when the entry has no year or one at most a year off (release years differ by one
    between sources). A pinned id never falls back to a title that has another id: that is a different title of the
    same name"""
    by_id = {s.get(idk): s for s in items if s.get(idk)}
    by_t = collections.defaultdict(list)
    for s in items:
        by_t[str(s.get("title") or "").lower()].append(s)

    def find(e):
        if e.get(idk) and e[idk] in by_id:
            return by_id[e[idk]]
        same = by_t.get(str(e.get("title") or "").lower()) or [] if e.get("title") else []
        y = e.get("year")
        c = [s for s in same if s.get("year") == y]
        if len(c) != 1:
            c = same if len(same) == 1 and (not _cf_int(y) or not _cf_int(same[0].get("year")) or
                                            abs(same[0]["year"] - y) <= 1) else []
        return c[0] if c and not (e.get(idk) and c[0].get(idk)) else None
    return find


def resolve_overlay(model, name, series, app="sonarr", twice=None):
    """-> {seriesId or movieId: variant} for the Keep/Efficient/Standard lists (overlay_finder), and the entries that
    name no title of the library: the caller fails closed on those. A title in two lists (a hand edit): an entry with its
    id wins over one by name (1.2.10: the page always writes the id, so its press counts), else the later list. An entry by
    name in a later Keep list still wins, as before: this never takes a title out of Keep.
    twice: a dict that gets {title: ([its lists], the one used)} of those"""
    idk = OVERLAY_ID_KEY.get(app, "tvdbId")
    find = overlay_finder(series, idk)
    out, unresolved, by_id, named = {}, [], set(), {}
    for v, lst in overlay_lists(model, name, idk):
        for e in lst:
            s = find(e)
            if s is None:
                unresolved.append(overlay_entry_words(e, idk))
                continue
            named.setdefault(s["id"], (s, []))[1].append(v)
            if e.get(idk):
                by_id.add(s["id"])
            elif s["id"] in by_id and v != "Keep":
                continue
            out[s["id"]] = v
    if twice is not None:
        twice.update({overlay_entry_words(s, idk): (list(dict.fromkeys(vs)), out[i]) for i, (s, vs) in named.items()
                      if len(set(vs)) > 1})
    return out, unresolved


def overlay_gone(model, name, items, app):
    """1.2.8 (M2-1): the entries of the per-title lists that name a deleted title: [{"list", "title", "year", "id"}]. Only
    one with a TMDB / TVDB id (a number) no title of the library has, while no title there has its name and year: an
    entry without an id may be a renamed title, and one whose name is there may only have a new id"""
    idk = OVERLAY_ID_KEY.get(app, "tvdbId")
    ids = {s.get(idk) for s in items}
    named = collections.defaultdict(list)
    for s in items:
        named[str(s.get("title") or "").lower()].append(s.get("year"))
    out = []
    for v, lst in overlay_lists(model, name, idk):
        for e in lst:
            y = e.get("year")
            if _cf_int(e.get(idk)) and e[idk] > 0 and e[idk] not in ids and not any(
                    not _cf_int(y) or not _cf_int(x) or abs(x - y) <= 1 for x in named.get(str(e.get("title") or "").lower(), ())):
                out.append({"list": v, "title": e.get("title"), "year": y, "id": e[idk]})
    return out


def audio_info(mi):
    """the audio as {codec, channels, languages, tracks}. Radarr 7 / Sonarr 5 list every track in audioStreams[]
    and keep the flat fields only as a copy of the first (primary) track, marked obsolete; read the streams first and
    fall back to the flat fields on older versions. Empty placeholder tracks (no codec, 0 channels) don't count."""
    mi = mi or {}
    st = mi.get("audioStreams")
    if isinstance(st, list) and st:
        tracks = [x for x in st if isinstance(x, dict) and (str(x.get("codec") or "").strip() or
                                                            (x.get("channels") or 0) > 0)]
        first = tracks[0] if tracks else {}
        return {"codec": str(first.get("codec") or "").strip(), "channels": first.get("channels", 0) if first else 0,
                "languages": [str(x.get("language") or "").strip().lower() for x in tracks
                              if str(x.get("language") or "").strip()],
                "tracks": len(tracks)}
    langs = [x.strip().lower() for x in re.split(r"[/,]", str(mi.get("audioLanguages") or "")) if x.strip()]
    codec = str(mi.get("audioCodec") or "").strip()
    ch = mi.get("audioChannels")                   # None when not reported: only a reported 0 means silence
    return {"codec": codec, "channels": ch, "languages": langs,
            "tracks": mi.get("audioStreamCount") or (1 if codec or ch else 0)}


def audio_codecs(mi):
    """every audio track's codec as "codec profile" (Sonarr 5 / Radarr 7 audioStreams[] carry Sonarr's formatted
    codec, e.g. "DTS", and ffprobe's profile, e.g. "DTS-HD MA", separately), else the flat audioCodec (the primary
    track only)"""
    mi = mi or {}
    st = mi.get("audioStreams")
    if isinstance(st, list) and st:
        out = [" ".join(x for x in (str(t.get("codec") or "").strip(), str(t.get("profile") or "").strip()) if x)
               for t in st if isinstance(t, dict)]
        out = [x for x in out if x]
        if out:
            return out
    codec = str(mi.get("audioCodec") or "").strip()
    return [codec] if codec else []


def file_analyzed(mf):
    """did Radarr read this file's video and audio? Without both nothing says which profile it belongs in"""
    mi = (mf or {}).get("mediaInfo") or {}
    return bool(mi.get("videoCodec") and audio_info(mi)["codec"])


def is_lossless_x264(model, mf):
    """x264 video with a lossless audio track. Every track counts, not only the first: a stereo AAC or commentary
    track listed before the TrueHD / DTS-HD MA one must not hide it."""
    mi = (mf or {}).get("mediaInfo") or {}
    return bool(CODEC_X264.match((mi.get("videoCodec") or "").strip())) and \
        any(re.search(model.d["lossless_audio_re"], c, re.I) for c in audio_codecs(mi))


def leaving_profile(cfg, pname):
    """1.2.8: why a title's profile keeps it out of every search, or "": its library's delete_profiles names it, so no plan
    scores it and none of the blocks in it are known to be there"""
    if not pname or (cfg or {}).get("mode") == "protect" or pname not in ((cfg or {}).get("delete_profiles") or ()):
        return ""
    return f"its profile '{pname}' is in the library's delete_profiles, so it isn't scored any more: give the title another profile"


def hold_unsafe_moves(model, name, app, R, profiles, ops, moves):
    """1.2.8: the moves whose target is safe. Left out and said: one into a profile that delete_profiles names, or into a copy
    that is there and that no plan of this library sets (ours_here): a "· Keep" with upgrades on, or an Efficient, Lossless
    or style copy nothing scores. Its files could be replaced there, and none of the checks would see it"""
    byname = {p["name"]: p for p in profiles}
    pids, gone = ours_here(model, name, R, profiles)[0], set(R.get("delete_profiles") or ())
    off = {u["id"] for u in ops["profile_update"] if any(str(c).startswith("Upgrades Allowed:") and "-> off" in str(c)
                                                         for c in u["changes"])}
    arr, why, out = APP_LABEL.get(app, app), {}, []
    for m in moves:
        p, v = byname.get(m["to"]), variant_of(m["to"])
        fix = f"add '{base_of(m['to'])}' to the library's score_profiles, or rename '{m['to']}' in {arr}"
        if m["to"] in gone:                     # first: one that was deleted already isn't made again
            why.setdefault(m["to"], ["the library's delete_profiles names it. Take it off that list first", []])[1].append(m["title"])
        elif p is None:
            out.append(m)                       # this plan makes it
        elif v == "Keep" and p["id"] not in pids and p.get("upgradeAllowed") is not False and p["id"] not in off:
            why.setdefault(m["to"], [f"Upgrades Allowed is on in it, and no plan sets it. Turn that off in {arr}, or {fix}", []])[
                1].append(m["title"])
        elif v and v != "Keep" and p["id"] not in pids:
            why.setdefault(m["to"], [f"nothing scores it here. To use it, {fix}", []])[1].append(m["title"])
        else:
            out.append(m)
    if why:
        ops["held_moves"] = [f"{plural_n(len(ts), 'title')} not moved into '{to}' ({_few(sorted(ts), 5)}): {w}"
                             for to, (w, ts) in sorted(why.items())]
        ops["held_kinds"] = dict(collections.Counter(variant_of(to) or "" for to, (_w, ts) in why.items() for _t in ts))
        ops["notes"] += ["!! " + w for w in ops["held_moves"]]
    return out


def plan_moves(model, name, app, R, profiles, items, files, ops):
    byid = {p["id"]: p for p in profiles}
    moves = []
    # a profile named in score_profiles (or a copy of a named one) is scored by this apply even while it carries no
    # scores yet: its titles move now, not on the plan after (which would then not be empty)
    want_scored = set((model.inst(name) or {}).get("score_profiles") or [])

    gone = set(R.get("delete_profiles") or ())

    # as plan_instance's scored_profiles: never a profile the plan deletes
    def scored(p):
        return bool(p) and p["name"] not in gone and not left_out_4k(model.inst(name), p) and (any(fi["score"] for fi in p["formatItems"])
                                                      or scored_by_name(p["name"], want_scored))
    def label(it):
        y = f" ({it['year']})" if it.get("year") else ""        # Sonarr puts it in some titles itself
        return it["title"] + ("" if it["title"].endswith(y) else y)

    # Radarr's Lossless copy goes by the file (evidence): an x264 file with a lossless track. -> "Lossless", None (any
    # other analyzed file) or False (no file, or not analyzed yet: no evidence either way, so it doesn't move)
    def lossless_says(it):
        if app != "radarr" or "Lossless" not in R["variants"]:
            return False
        mf = it.get("movieFile")
        if not file_analyzed(mf):
            return False
        return "Lossless" if is_lossless_x264(model, mf) else None

    # the per-title lists (Keep, Efficient; "Standard" the way out): Sonarr always, Radarr when its features list Keep
    # or Efficient (1.1.1). Before, Radarr had the Lossless copy only and read no overlay at all.
    # the copies a title is held in until the owner moves it out: Keep, Efficient and the library's own styles (1.1.1)
    hv = ("Keep", "Efficient") + tuple(R.get("styles") or ())
    use_overlay = app == "sonarr" or any(v in R["variants"] for v in hv)
    want, no_outbound, suppressed, held_live = {}, False, set(), []
    if use_overlay:
        twice = {}
        want, unresolved = resolve_overlay(model, name, items, app, twice)
        for t, (lists, used) in sorted(twice.items())[:8]:
            ops["notes"].append(f"{t} is in more than one list of overlay.json ({', '.join(lists)}): {used} is used")
        if len(twice) > 8:
            ops["notes"].append(f"{len(twice) - 8} more titles are in more than one list of overlay.json")
        # fail closed: if the overlay can't be fully resolved (a title renamed live, an ambiguous title), nothing is
        # moved OUT of Keep/Efficient (or a style) - an unresolved entry is indistinguishable from "remove this show
        # from Keep", and turning upgrades back on is the costly direction.
        # A missing or empty list no longer holds anything back (1.1.1): the overlay only adds, so a title leaves a
        # held copy only when the overlay names it elsewhere ("Standard" or another copy). Holding that explicit entry
        # because the copy it leaves has no list of its own only contradicted the note that says "list it under
        # Standard" (with no list, nothing can be emptied by mistake any more).
        suppressed = set(hv) if unresolved else set()
        if unresolved:
            # what the page's button may take off the lists. The block itself stays until they are off
            ops["overlay_gone"] = {"entries": overlay_gone(model, name, items, app), "of": len(unresolved),
                                   "titles": sum(1 for it in items if _has_copy(app, it))}    # as the audit counts: with a file
            ops["notes"].append(f"{len(unresolved)} overlay titles not found live (deleted or renamed): "
                                f"{', '.join(repr(t) for t in unresolved[:8])}{' ...' if len(unresolved) > 8 else ''}")
        if suppressed:
            ops["notes"].append(f"OUTBOUND MOVES SUPPRESSED ({'/'.join(sorted(suppressed))}): the overlay has "
                                f"unresolved titles, so no title leaves {'/'.join(sorted(suppressed))} this run. Fix "
                                f"overlay.json (or run overlay-pin) and re-plan.")
        no_outbound = bool(suppressed)
    elif app == "radarr" and "Lossless" not in R["variants"]:
        return moves
    # 1.1.1: the overlay only ever ADDS. A title the arr already holds in Keep or Efficient stays there unless the
    # overlay names it somewhere else (another variant, or its "Standard" list). Before, one entry in a variant's
    # list made every other title in that profile, set in the arr and never listed, move back to Standard on the
    # next apply (Keep -> Standard turns upgrades back on): a page's Keep/Efficient button could do that.
    # Radarr with Lossless as well (docs/profiles.md, "Keep, Efficient and Lossless on Radarr"): a movie named in Keep
    # or Efficient goes there even with a lossless x264 file, and out of Lossless too; the Lossless moves (by the
    # file) never take a movie out of Keep or Efficient; a movie named under "Standard" leaves Keep/Efficient for
    # its Lossless copy when its file is lossless x264, else for the base profile.
    for s in items:
        cur = byid.get(s["qualityProfileId"])
        if not scored(cur):
            continue
        curv = variant_of(cur["name"])
        v = want.get(s["id"])
        if v is not None and v != "Standard" and v not in R["variants"]:
            if app == "sonarr":
                continue
            v = None                           # Radarr: a list this library doesn't build counts as no list
        if curv in hv and v is None:
            if use_overlay:
                held_live.append(label(s))
            continue                           # held: the overlay only adds, and the file never moves it out
        if v in hv:
            if curv == "Lossless" and app != "radarr":
                continue
            tv = v
        elif app == "radarr":
            # named Standard, or not named: the file decides between the base profile and its Lossless copy
            tv = lossless_says(s)
            if tv is False:                    # no evidence: it stays, unless it leaves Keep/Efficient (for the base)
                tv = None if curv in hv else curv
        else:
            if curv is not None and curv not in hv:
                continue
            tv = None
        # nothing leaves a suppressed list: not to the base (or Lossless), and not out of Keep into Efficient either
        # (that turns upgrades back on, the costly direction). Efficient -> Keep stays allowed: it only stops upgrades.
        if no_outbound and curv in suppressed and (tv not in hv or curv == "Keep"):
            continue
        tgt = base_of(cur["name"]) + (SEP + tv if tv else "")
        if tgt != cur["name"]:
            moves.append({"id": s["id"], "title": label(s), "from": cur["name"], "to": tgt})
    if held_live:
        arr = "Sonarr" if app == "sonarr" else "Radarr"
        # 1.1.2 live review (core-21): two whole sentences, no file name, nothing the page splits into a list
        ops["notes"].append(f"{len(held_live)} titles stay in the Keep/Efficient profile {arr} has them in because "
                            f"your Keep and Efficient lists only add titles and never move one out. To move one back "
                            f"change its profile in {arr}.")
    return moves


# 1.2.7 (C8-1; the owner's yes, 2026-12-28): a movie that only waits to move to its Lossless copy is no fault of the
# library, so the config check and the check for edits count it apart. Nothing else is let through
LOSSLESS_WAIT_SKIP = "it waits to move to its Lossless copy (Changes: plan, then Apply), and a search could replace its lossless sound"


# 1.3.1 (opt-140; the owner's yes, 2026-12-30): the way back, a movie that waits to leave its Lossless copy for the base profile
LOSSLESS_LEAVE_SKIP = "it waits to leave its Lossless copy (Changes: plan, then Apply), and a search would still go by that copy's scores"


# 1.2.8: the plan makes no move into a profile that delete_profiles names (hold_unsafe_moves), so "Apply" isn't the way out
LOSSLESS_GONE_SKIP = ("its Lossless copy '{to}' is in the library's delete_profiles, so it can't move there, and a search could "
                      "replace its lossless sound: take it off that list, or turn Lossless off")
# nor into one of that name that nothing scores
LOSSLESS_BARE_SKIP = ("nothing scores its Lossless copy '{to}' here, so it can't move there, and a search could replace its lossless "
                      "sound: add '{base}' to the library's score_profiles, or rename '{to}' in Radarr")


# the same for a title your Keep list names: it stays where upgrades are on, so a search could replace the file to keep
KEEP_GONE_SKIP = ("your Keep list names it, but its Keep copy '{to}' is in the library's delete_profiles, so it can't move there, and "
                  "a search could replace the file you keep: take it off that list, or take the title off Keep")
KEEP_OPEN_SKIP = ("your Keep list names it, but Upgrades Allowed is on in '{to}' and no plan sets it, so it can't move there, and a search "
                  "could replace the file you keep: turn that off in Radarr or Sonarr, or add '{base}' to the library's score_profiles")


def keep_held(why):
    """which of the two reasons above a search's skip is: "gone", "open", or "" """
    return next((k for k, w in (("gone", KEEP_GONE_SKIP), ("open", KEEP_OPEN_SKIP)) if re.match(
        re.escape(w).replace(re.escape("{to}"), ".*").replace(re.escape("{base}"), ".*"), str(why or ""), re.S)), "")


def lossless_held(why):
    """which of the reasons above a search's skip is: "wait", "leave", "gone", "bare", or "" """
    why = str(why or "")
    same = {LOSSLESS_WAIT_SKIP: "wait", LOSSLESS_LEAVE_SKIP: "leave"}
    return same.get(why) or next((k for k, w in (("gone", LOSSLESS_GONE_SKIP), ("bare", LOSSLESS_BARE_SKIP))
                                  if why.startswith(w.split("{to}")[0])), "")


def lossless_waiting(model, name, app, live, ops):
    """the plan's moves of a movie from a base profile to that profile's Lossless copy, in a Managed Radarr library, each
    proven again on what was read: the movie is in the list once, in that profile, with an x264 file that has a lossless
    track. [] when the read doesn't hold together (a title in a profile that isn't in the list, two profiles with one
    name): the moves then count as every other difference does"""
    return [m for m, mf in _lossless_moves(model, name, app, live, [
        m for m in ops.get("moves") or [] if variant_of(m["from"]) is None and m["to"] == m["from"] + SEP + "Lossless"])
            if is_lossless_x264(model, mf)]


def lossless_leaving(model, name, app, live, ops):
    """1.3.1 (opt-140): the same for the plan's moves out of a Lossless copy into its own base profile, which has to be there
    already. Proven again: the movie has a file whose video and audio were read, and it is no x264 file with a lossless track"""
    there = {p["name"] for p in live["profiles"]}
    return [m for m, mf in _lossless_moves(model, name, app, live, [
        m for m in ops.get("moves") or [] if variant_of(m["to"]) is None and m["from"] == m["to"] + SEP + "Lossless" and m["to"] in there])
            if file_analyzed(mf) and not is_lossless_x264(model, mf)]


def _lossless_moves(model, name, app, live, moves):
    """[(move, its movie's file)] of these moves, in a Managed Radarr library whose read holds together: the movie is in the
    list once, in the profile the move starts from"""
    if not moves or app != "radarr" or model.protected(name) or model.inst(name).get("mode") != "tiered":
        return []
    pname = {p["id"]: p["name"] for p in live["profiles"]}
    items = [it for it in live.get("items") or [] if isinstance(it, dict)]
    if len(set(pname.values())) < len(live["profiles"]) or any(it.get("qualityProfileId") not in pname for it in items):
        return []
    by = collections.defaultdict(list)
    for it in items:
        by[it.get("id")].append(it)
    return [(m, by[m["id"]][0].get("movieFile")) for m in moves
            if len(by[m["id"]]) == 1 and pname[by[m["id"]][0]["qualityProfileId"]] == m["from"]]


def ops_without_moves(ops, gone):
    """these ops without the moves in gone, and without the copies only those need (plan_instance makes a copy's profile
    when a title is about to move into it). Everything else stays as it was"""
    if not gone:
        return ops
    left = [m for m in ops["moves"] if m not in gone]
    alone = {m["to"] for m in gone} - {m["to"] for m in left}
    return dict(ops, moves=left, profile_create=[p for p in ops["profile_create"] if p.get("name") not in alone])


def lossless_waiting_words(counts):
    """"1 movie waits to move to its Lossless copy: plan, then Apply" """
    n = sum(counts.values())
    return f"{n} movie{' waits' if n == 1 else 's wait'} to move to {'its' if n == 1 else 'their'} Lossless copy: plan, then Apply"


def lossless_leaving_words(counts):
    """"1 movie waits to leave its Lossless copy: plan, then Apply" """
    n = sum(counts.values())
    return f"{n} movie{' waits' if n == 1 else 's wait'} to leave {'its' if n == 1 else 'their'} Lossless copy: plan, then Apply"


def built_once(model, name, built=None):
    """a library's Builder(…).build(), worked out once in a run (1.3.0, opt-168). built: the run's own {library: it}; None: no
    memory. It comes from this tool's files and the config, which a run is checked against before every batch. What the app says
    (the title, its profile, the profile list) and the overlay lists are never kept: they are read each time"""
    if built is None:
        return Builder(model, name).build()
    if name not in built:
        built[name] = Builder(model, name).build()
    return built[name]


def lossless_waiting_ids(model, name, cli, app, items=None, built=None):
    """{movie id: why it isn't searched} of the movies whose Lossless copy is where they belong now, and (1.3.1) of those that
    belong in its base profile again: the upgrade search leaves them alone until Apply has moved them.
    items: only these (default: the whole library)"""
    if app != "radarr" or model.protected(name) or model.inst(name).get("mode") != "tiered":
        return {}
    R = built_once(model, name, built)
    if "Lossless" not in R["variants"]:
        return {}
    gone, items = set(R.get("delete_profiles") or ()), cli.get("/movie") if items is None else items
    profiles = cli.get("/qualityprofile")
    if not isinstance(items, list) or not isinstance(profiles, list):
        raise RuntimeError("its movies or quality profiles were not read")
    pids = ours_here(model, name, R, profiles)[0]
    bare = {p["name"] for p in profiles if p.get("id") not in pids}
    moves = plan_moves(model, name, app, R, profiles, items, None, {"notes": []})
    return {m["id"]: LOSSLESS_GONE_SKIP.format(to=m["to"]) if m["to"] in gone else
            LOSSLESS_BARE_SKIP.format(to=m["to"], base=base_of(m["to"])) if m["to"] in bare else LOSSLESS_WAIT_SKIP
            for m in moves if variant_of(m["to"]) == "Lossless"} | {
                m["id"]: LOSSLESS_LEAVE_SKIP for m in moves
                if m["from"] == m["to"] + SEP + "Lossless" and variant_of(m["to"]) is None and m["to"] not in gone}


def keep_held_words(n):
    """"1 title can't move to Keep: run plan" """
    return f"{plural_n(n, 'title')} can't move to Keep: run plan"


def keep_held_ids(model, name, cli, app, items=None, built=None):
    """1.2.8: {title id: why it isn't searched} of the titles on the Keep list whose move there is held (hold_unsafe_moves). Their
    file could be replaced where they are. Only the profiles are read while no Keep copy is of that kind. items: only these"""
    if model.protected(name) or model.inst(name).get("mode") != "tiered":
        return {}
    R = built_once(model, name, built)
    if "Keep" not in R["variants"] or not any(v == "Keep" and lst for v, lst in overlay_lists(model, name, OVERLAY_ID_KEY.get(app, "tvdbId"))):
        return {}
    gone, profiles = set(R.get("delete_profiles") or ()), cli.get("/qualityprofile")
    if not isinstance(profiles, list):
        raise RuntimeError("its quality profiles were not read")
    pids = ours_here(model, name, R, profiles)[0]
    why = dict({p["name"]: KEEP_OPEN_SKIP.format(to=p["name"], base=base_of(p["name"])) for p in profiles if variant_of(p["name"]) == "Keep"
                and p.get("id") not in pids and p.get("upgradeAllowed") is not False},
               **{x: KEEP_GONE_SKIP.format(to=x) for x in gone if variant_of(x) == "Keep"})
    if not why:
        return {}
    items = cli.get("/movie" if app == "radarr" else "/series") if items is None else items
    if not isinstance(items, list):
        raise RuntimeError("its titles were not read")
    return {m["id"]: why[m["to"]] for m in plan_moves(model, name, app, R, profiles, items, None, {"notes": []}) if m["to"] in why}


def efficient_refuse_notes(model, name, app, moves):
    """a note naming the titles a planned move into Efficient would leave with a file Efficient refuses (the last
    audit's efficient-refuse.json): their own file would then score -10000 or lower, and the arr's RSS replaces it"""
    into = [m for m in moves or () if variant_of(m.get("to") or "") == "Efficient"]
    rows = efficient_refuse_rows(model, name) if into else {}
    hit = [(m, rows[m["id"]]) for m in into if m.get("id") in rows]
    if not hit:
        return []
    arr = "Radarr" if app == "radarr" else "Sonarr"
    named = "; ".join(f"'{m['title']}' ({', '.join(r.get('formats') or [])}: {r.get('now')} now, "
                      f"{r.get('efficient')} on Efficient)" for m, r in hit[:8]) + (" ..." if len(hit) > 8 else "")
    return [f"EFFICIENT WOULD REFUSE ITS OWN FILE: {len(hit)} title(s) this plan moves into Efficient have a file "
            f"Efficient scores {EFFICIENT_REFUSE_AT:,} or lower (the last audit): {named}. While monitored, {arr}'s "
            "RSS would replace it with almost anything: put it in Keep instead (Stage: Keep this copy, or "
            "overlay.json's Keep list), then plan again."]


# fields of a movie or series no reader of these lists uses
TITLE_LIST_DROP = frozenset(("images", "alternateTitles", "overview", "remotePoster", "keywords", "website", "youTubeTrailerId",
                             "popularity", "certification", "studio"))


def title_list(cli, app):
    """every movie or series of a library without TITLE_LIST_DROP, for a job that only looks at them (a client without get_slim,
    as the simulated one, gives them whole, and so does an app that is neither Radarr nor Sonarr)"""
    p = "/movie" if app == "radarr" else "/series"
    slim = getattr(cli, "get_slim", None) if app in ("radarr", "sonarr") else None
    return slim(p, TITLE_LIST_DROP) if slim else cli.get(p)


def read_live(cli, app, with_items=True):
    live = {"cfs": cli.get("/customformat"), "profiles": cli.get("/qualityprofile"),
            "qdefs": cli.get("/qualitydefinition"), "mm": cli.get("/config/mediamanagement")}
    if app == "sonarr":
        ver = getattr(cli, "version", None)
        if ver is None:
            try:
                ver = (cli.get("/system/status") or {}).get("version")
            except Exception:      # an older test double: the version gate (set from /system/status) still holds
                ver = None
        if sizes_in_profiles(app, ver):
            live["sizes_in_profiles"] = True
    # delay profiles, tags and (Sonarr) release profiles and indexer names: for the opt-in profile settings
    # (docs/profiles.md). Indexers are cut to id and name at once (their settings hold credentials).
    live["delayprofiles"] = cli.get("/delayprofile")
    live["tags"] = [{"id": t.get("id"), "label": t.get("label")} for t in cli.get("/tag") or []]
    if app == "sonarr":
        live["releaseprofiles"] = cli.get("/releaseprofile")
        live["indexers"] = [{"id": i.get("id"), "name": i.get("name")} for i in cli.get("/indexer") or []]
    if with_items:
        live["items"] = title_list(cli, app)
    shapes = {"cfs": list, "profiles": list, "qdefs": list, "mm": dict, "delayprofiles": list, "items": list,
              "releaseprofiles": list}
    bad = sorted(k for k, t in shapes.items() if k in live and not isinstance(live[k], t))
    if bad:
        die(f"{getattr(cli, 'name', app)}: Radarr/Sonarr's reply for {', '.join(bad)} is not the JSON it should be (empty, "
            "or a proxy or login page?): nothing was planned")
    return live


def fingerprint(live):
    fp = {"cfs": live["cfs"], "profiles": live["profiles"], "qdefs": live.get("qdefs"), "mm": live.get("mm")}
    # delay and release profiles (and the tags they name): a hand edit there makes a plan stale too
    fp.update({k: live[k] for k in ("delayprofiles", "releaseprofiles", "tags") if live.get(k) is not None})
    return stable_hash(fp)


def count_ops(ops):
    return (len(ops["cf_create"]) + len(ops["cf_update"]) + len(ops["cf_delete"]) + len(ops["profile_create"])
            + len(ops["profile_update"]) + len(ops["profile_delete"]) + (1 if ops["qdef_update"] else 0)
            + len(ops.get("size_update") or [])
            + (1 if ops["mm_update"] else 0) + len(ops["moves"]) + len(ops.get("unmonitor") or [])
            + len(ops.get("delay_profiles") or []) + len(ops.get("release_profiles") or [])
            + len(ops.get("qsize_update") or []) + len(ops.get("qsize_profile_update") or []))


# a library's mode as the page names it (the plan text is shown on Changes)
MODE_PAGE_WORDS = {"protect": "Read only", "tiered": "Managed", "addon": "Language guards only",
                   "ladder": "Managed, own ladder"}
PACK_PAGE_WORDS = {"uhd": "Managed (4K)", "anime": "Managed (anime)"}


def own_replaced_lines(ops):
    """1.1.3 (U4-03): the library's own formats a plan takes over, by name, in plain words, before its notes. Nothing
    for a library with none (a retired format of the tool's own isn't one)"""
    own = [o for o in ops.get("own_replaced") or [] if isinstance(o, dict) and o.get("name")
           and o.get("why") != "retired format"]
    if not own:
        return []
    L = [f"  YOUR FORMATS THIS PLAN CHANGES ({len(own)}), because your settings say so:"]
    for how, word in (("renamed", "replaced"), ("rewritten", "rewritten"), ("deleted", "deleted")):
        rows = [o for o in own if o.get("how") == how]
        if rows:
            L.append(f"      {word}: " + ", ".join(
                f"'{o['name']}'" + (f" (becomes '{o['to']}')" if how == "renamed" else
                                    f" ('{o['by']}' does its job)" if o.get("by") else "") for o in rows))
    if any(o.get("how") == "renamed" or o.get("by") for o in own):
        L.append("      keep one: Keep mine separate on Changes to apply (or name it in the library's keep_formats), "
                 "then plan again")
    return L


def describe(ops):
    mode = PACK_PAGE_WORDS.get(ops.get("pack")) if ops.get("mode") == "addon" else None
    L = [f"\n===== {ops['instance']} ({ops['app']}, {mode or MODE_PAGE_WORDS.get(ops['mode'], ops['mode'])})"]
    for b in ops["cf_create"]:
        L.append(f"  CREATE CF   '{b['name']}' ({len(b['specifications'])} conditions)")
    for u in ops["cf_update"]:
        lab = f"'{u['old_name']}'" + (f" -> '{u['body']['name']}'" if u["old_name"] != u["body"]["name"] else "")
        L.append(f"  UPDATE CF   {lab}" + (
            f"  ({u.get('why') or '; '.join(u['diff'])})" if u.get("why") or u.get("diff") else ""))
    for c in ops["cf_delete"]:
        L.append(f"  DELETE CF   '{c['name']}'  ({c['why']})")
    for p in ops["profile_create"]:
        L.append(f"  CREATE PROFILE '{p['name']}' (copy of '{p['base']}', {p['variant']} rules)")
    for p in ops["profile_update"]:
        L.append(f"  PROFILE     '{p['name']}':\n      " + "\n      ".join(p["changes"]))
    for p in ops["profile_delete"]:
        L.append(f"  DELETE PROFILE '{p['name']}' (kept if in use)")
    for q in ops["qdef_update"] or []:
        L.append(f"  SIZE FLOOR  {q['quality']}: {q['old']} -> {q['new']} MB/min (raise only)" +
                 (f" (preferred {q['preferred'][0]} -> {q['preferred'][1]})" if q.get("preferred") else ""))
    for p in ops.get("size_update") or []:
        L.append(f"  SIZE FLOOR  profile '{p['name']}': " + ", ".join(
            f"{r['quality']} {r['old']} -> {r['new']}" + (f" (preferred {r['preferred'][0]} -> {r['preferred'][1]})"
                                                          if r.get("preferred") else "") for r in p["sizes"]) +
                 " MB/min (raise only)")
    for q in ops.get("qsize_update") or []:
        L.append(f"  QUALITY SIZE {q['quality']}: {_qs_text(q['changes'])} MB/min")
    for p in ops.get("qsize_profile_update") or []:
        L.append(f"  QUALITY SIZE profile '{p['name']}': " + "; ".join(f"{r['quality']} {_qs_text(r['changes'])}"
                                                                    for r in p["sizes"]) + " MB/min")
    if ops["mm_update"]:
        L.append(f"  SETTINGS    media management: {ops['mm_update']}")
    for d in ops.get("delay_profiles") or []:
        L.append(f"  {'CREATE ' if d.get('id') is None else ''}DELAY PROFILE {d['label']}:\n      " +
                 "\n      ".join(d["changes"]))
    for r in ops.get("release_profiles") or []:
        L.append(f"  {'CREATE ' if r.get('id') is None else ''}RELEASE PROFILE '{r['name']}':\n      " +
                 "\n      ".join(r["changes"]))
    if ops["moves"]:
        by = collections.Counter((m["from"], m["to"]) for m in ops["moves"])
        for (a, b2), k in sorted(by.items()):
            L.append(f"  MOVE        {k:4} titles '{a}' -> '{b2}'")
    for u in ops.get("unmonitor") or []:
        L.append(f"  UNMONITOR   {u['title']}" + (f" ({u['year']})" if u.get("year") else "") +
                 (f" season(s) {', '.join(str(x) for x in u['seasons'])}" if u.get("seasons") else "") +
                 f": in Leaving Soon since {_day(u.get('entered'))}, grace ended {_day(u.get('deadline'))}"
                 f" ({u.get('reason') or 'rules'}); files and title stay")
    L += whose_lines(ops)
    L += own_replaced_lines(ops)
    for n in ops["notes"]:
        L.append(f"    note: {n}")
    if len(L) == 1:
        L.append("  no changes")
    return "\n".join(L)


