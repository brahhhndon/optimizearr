# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= config review (1.1.1; only reads)
# The owner's config (instances.json, overlay.json) and what the live arrs hold, set against what this version
# expects: what is left over, what doesn't fit together, and what is worth turning on. It never changes anything.
# Each finding names the key or the Settings field where the owner changes it, never a value that could be secret
# (an address is "set" or "not set"; no key, token, password or query string is ever read for it).
#   config_review(c, o, live) -> [finding], from the config alone plus the live facts doctor or verify gathered
#   (review_live_facts: each library's profiles and how many titles each holds, and the apps the arrs' own download
#   clients, notifications and indexers name, or the appdata folders name). The page works it out again from the
#   current config each time (so a fix shows at once) with the live facts of config-review.json.
# A finding: {"id", "severity" ("problem" | "look" | "new"), "library" (or None), "what", "why", "where", "key",
# "link"}, and "items" with "items_noun" ("key" or "library": what a finding names, when there are many). A check is one small function in CONFIG_REVIEW_CHECKS: a later version adds one there (and a test, and a
# line in docs/diagnostics.md).
CONFIG_REVIEW_FILE = "config-review.json"
REVIEW_SEVERITIES = ("problem", "look", "new")
REVIEW_SEVERITY_WORDS = {"problem": "problem", "look": "worth a look", "new": "new option"}
REVIEW_FINDINGS_MAX = 200            # findings kept (a config with hundreds of old keys is said in the first 200)
REVIEW_MANY_TITLES = 10              # a profile no score_profiles entry covers is named from this many titles ...
REVIEW_MANY_SHARE = 0.05             # ... and this share of the library
REVIEW_VARIANTS = ("Keep", "Efficient", "Lossless")
# what a variant is, in one line (the findings' words)
REVIEW_VARIANT_WORDS = {"Keep": "a per-title copy with upgrades off (the file you have stays)",
                        "Efficient": "a per-title copy that stops at a compact x265 encode (smaller files)",
                        "Lossless": "a copy that keeps big files with lossless audio (x265 Tiers 5-8 score 0)"}
# keys an older version read and this one doesn't: {(section, key): what to use instead}
REVIEW_OLD_KEYS = {("decisions", "survivor_pack_fix"): "listing a format in the library's drop_release_type_specs is "
                                                       "the opt-in now"}
# the apps a found app's block would add, in one line each (check 4)
REVIEW_INTEGRATION_WORDS = {
    "sab": ("SABnzbd", "the upgrade search waits while SABnzbd is paused, and usenet-audit lists paused, failing, stuck "
                       "and never-imported downloads on To fix"),
    "nzbget": ("NZBGet", "the upgrade search waits while NZBGet is paused, and usenet-audit lists its paused, failing "
                         "and never-imported downloads"),
    "qbit": ("qBittorrent", "queue cleaning keeps torrents other torrents share (cross-seeds), and the torrent checks "
                            "and tags read it"),
    "transmission": ("Transmission", "queue cleaning keeps torrents other torrents share, and torrent-audit reads it"),
    "deluge": ("Deluge", "queue cleaning keeps torrents other torrents share, and torrent-audit reads it"),
    "rtorrent": ("rTorrent", "queue cleaning keeps torrents other torrents share, and torrent-audit reads it"),
    "prowlarr": ("Prowlarr", "Apps reads its indexers' health, and the upgrade search waits while indexers back off "
                             "and keeps to their limits"),
    "bazarr": ("Bazarr", "the subtitle check reads subtitle scores and language profiles"),
    "tautulli": ("Tautulli", "watch history for Leaving Soon and the storage ideas from watch history"),
    "plex": ("Plex", "the media-server check (Plex out of step with Radarr and Sonarr), the date fix and Leaving Soon"),
    "jellyfin": ("Jellyfin", "the media-server check (Jellyfin out of step with Radarr and Sonarr) and the date fix"),
    "emby": ("Emby", "the media-server check (Emby out of step with Radarr and Sonarr) and the date fix"),
    "seerr": ("Seerr", "requests not in your media server yet, and Leaving Soon keeps requested titles"),
}
# appdata folder names -> the block (detect_apps' DETECT_APPS names, and Prowlarr's): only the names, nothing inside
REVIEW_FOLDER_RX = dict({b: rx for b, (_t, rx, _p) in DETECT_APPS.items()}, prowlarr=r"prowlarr")
# the upgrade search's guards that are on unless set to false: {key: what turning it off lets happen}
REVIEW_GUARDS = collections.OrderedDict([
    ("respect_handpicked", "the upgrade search replaces files you picked by hand in Interactive Search"),
    ("respect_score_drift", "the upgrade search replaces files a scoring change pushed down"),
    ("respect_compact_collections", "the upgrade search replaces titles whose files are mostly one compact group"),
    ("respect_blocked", "the upgrade search replaces files a -10000 format blocks, before you check them"),
    ("health_guard", "the upgrade search runs while Radarr/Sonarr report a health error"),
    ("command_guard", "the upgrade search sends while Radarr/Sonarr's own command queue is busy"),
    ("indexer_guard", "the upgrade search runs while half or more of a library's indexers are backing off"),
])
REVIEW_SCHEDULE_PACE = "/settings?tab=schedule#job-sweep-pace"


def review_finding(fid, severity, what, why, where, key=None, link=None, library=None, harmless=False):
    """harmless (1.1.3): leaving it as it is costs nothing, so To fix shows it as a note and doesn't count it"""
    return dict({"id": str(fid)[:200], "severity": severity, "library": library, "what": what, "why": why,
                 "where": where, "key": key, "link": link}, **({"harmless": True} if harmless else {}))


def _rv_lib_link(n):
    return f"/settings?tab=libraries#lib-{n}" if INSTANCE_NAME_RX.match(str(n)) else "/settings?tab=libraries"


def _rv_file_where(key):
    """a change Settings has no switch for: its key and the file (1.1.3, FIX-6)"""
    return f"{key} in config/instances.json"


def _rv_copy_place(n, i, vs):
    """where variants vs of library n are turned on -> (where, link): Settings → Libraries has a tick box for Keep and
    Efficient on a Managed library that isn't 4K, and for nothing else (1.1.3, FIX-3 and FIX-6)"""
    if i.get("mode") == "tiered" and not is_4k_conf(n, i) and isinstance(i.get("features", {}), dict) and \
            not [v for v in vs if v not in ("Keep", "Efficient")]:
        return f"Settings → Libraries → {n} (Per-title copies), or instances.{n}.features.variants", _rv_lib_link(n)
    return _rv_file_where(f"instances.{n}.features.variants"), None


def _rv_insts(c):
    """[(name, instance block)] of the config's libraries (not "_" notes, not a block that isn't an object)"""
    insts = c.get("instances") if isinstance(c.get("instances"), dict) else {}
    return [(n, i) for n, i in insts.items() if not str(n).startswith("_") and isinstance(i, dict)]


def _rv_managed(i):
    return i.get("mode") != "protect" and i.get("app") in ("radarr", "sonarr")


def _rv_list(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _rv_set(v):
    """is a config block there and filled in? (an object with a key that isn't a note, or a list of them)"""
    if isinstance(v, dict):
        return any(not str(k).startswith("_") for k in v)
    return isinstance(v, list) and any(isinstance(x, dict) and x for x in v)


def _rv_n(n, word, many=None):
    """1 title, 3 titles"""
    return f"{n:,} {word if n == 1 else many or word + 's'}"


def _rv_and(xs):
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


# ---------------------------------------------------------------- the checks: (ctx) -> [finding]
def review_variants(ctx):
    """1. features.variants against score_profiles, the live copies and overlay.json's per-title lists"""
    out = []
    ov = (ctx["o"].get("instances") or {}) if isinstance(ctx["o"].get("instances"), dict) else {}
    for n, i in _rv_insts(ctx["c"]):
        if not _rv_managed(i) or i.get("mode") == "addon":
            continue
        feats = i.get("features") if isinstance(i.get("features"), dict) else {}
        vs = _rv_list(feats.get("variants"))
        sp = _rv_list(i.get("score_profiles"))
        # a copy the config names, or a live copy of a named profile, of a variant the library doesn't list
        named = collections.OrderedDict()
        for p in sp:
            v = variant_of(p)
            if v and v not in vs:
                named.setdefault(v, []).append(p)
        prof = ((ctx["live"].get("instances") or {}).get(n) or {}).get("profiles") or []
        for p in prof:
            pn = p.get("name") if isinstance(p, dict) else None
            v = variant_of(pn)
            if v and v not in vs and scored_by_name(pn, sp) and pn not in named.get(v, []) and \
                    isinstance(p.get("titles"), int) and p["titles"] > 0:
                named.setdefault(v, []).append(pn)
        for v, ps in named.items():
            where, link = _rv_copy_place(n, i, [v])
            out.append(review_finding(
                f"variant-unlisted:{n}:{v}", "look",
                f"{n}: {_rv_and(repr(x) for x in ps)} {'is a' if len(ps) == 1 else 'are'} {v} cop"
                f"{'y' if len(ps) == 1 else 'ies'}, but {v} isn't in this library's variants",
                f"The plan scores a {v} copy as {v} by its name, but with {v} not listed it never moves a title into "
                f"or out of it, the page doesn't offer {v} for this library's titles, and overlay.json's {v} list "
                f"for it is skipped. If you use it, add {v} to the variants. If not, nothing breaks.",
                where, key=f"instances.{n}.features.variants", link=link, library=n))
        # per-title choices in overlay.json for a variant the library doesn't list: the plan skips every one
        ovv = (ov.get(n) or {}).get("variants") if isinstance(ov.get(n), dict) else None
        for v, rows in (ovv.items() if isinstance(ovv, dict) else []):
            if v in REVIEW_VARIANTS and v not in vs and isinstance(rows, list) and rows:
                where, link = _rv_copy_place(n, i, [v])
                out.append(review_finding(
                    f"overlay-variant-unlisted:{n}:{v}", "problem",
                    f"{n}: overlay.json lists {_rv_n(len(rows), 'title')} under {v}, which this library's variants "
                    "leave out",
                    f"The plan skips every one of them, so they stay in whatever profile Radarr/Sonarr has them in: "
                    f"your {v} choices for these titles are not used. Add {v} to the variants (then plan and Apply), "
                    "or take the list out of overlay.json.",
                    where, key=f"instances.{n}.features.variants", link=link, library=n))
        # a listed variant with no copy in the arr yet: said, not a problem (the plan makes one when a title moves in)
        if prof and sp:
            live_names = {p.get("name") for p in prof if isinstance(p, dict)}
            bases = [p for p in sp if not variant_of(p) and p in live_names]
            none = [v for v in vs if v in REVIEW_VARIANTS and bases and not any(b + SEP + v in live_names for b in bases)]
            if none:
                where, link = _rv_copy_place(n, i, [v for v in none if v != "Lossless"] or none)
                out.append(review_finding(
                    f"variant-no-copy:{n}", "look",
                    f"{n}: no {_rv_and(none).replace(' and ', ' or ')} copy of {_rv_and(repr(b) for b in bases[:4])} exists yet",
                    " ".join(f"{v} is {REVIEW_VARIANT_WORDS[v]}." for v in none) + " The plan makes a copy the first "
                    "time a title moves into it (a pick on the page, overlay.json, or for Lossless a file with "
                    "lossless audio). Nothing to do unless you expected one.",
                    where, key=f"instances.{n}.features.variants", link=link, library=n, harmless=True))
    return out


def review_protect_variants(ctx):
    """9. a Read only library that lists variants: nothing is built there, so the list does nothing"""
    out = []
    for n, i in _rv_insts(ctx["c"]):
        feats = i.get("features") if isinstance(i.get("features"), dict) else {}
        if i.get("mode") == "protect" and _rv_list(feats.get("variants")):
            out.append(review_finding(
                f"protect-variants:{n}", "look", f"{n} is Read only but lists variants",
                "This tool writes no profile to a Read only library, so features.variants does nothing there. "
                "Leave it if you plan to make the library Managed. Otherwise it can go.",
                _rv_file_where(f"instances.{n}.features.variants"), key=f"instances.{n}.features.variants",
                library=n, harmless=True))
    return out


def setup_example(c, state_dir):
    """1.2.3: the shipped example config when Setup wrote config c from it (its first start's mark is still there, or the
    wizard was finished), else None: a config made by hand keeps its template rows"""
    if not (isinstance(c, dict) and c.get("_seeded_by")):
        d = read_json_quiet(os.path.join(state_dir, "wizard-draft.json"))
        if not (isinstance(d, dict) and d.get("done_at")):
            return None
    return read_json_quiet(os.path.join(os.path.dirname(TOOL_PATH), "config", "instances.example.json"))


def review_examples(ctx):
    """2. the example config's template blocks ("_sab_example", an instance's "_quality_profiles_example"): text
    nothing reads. Never the owner's real blocks, never a "_why" note"""
    c, rows = ctx["c"], []
    ours = ctx.get("example") if isinstance(ctx.get("example"), dict) else {}
    ours_in = [i for _n, i in _rv_insts(ours)]
    for k in c:
        if isinstance(k, str) and k.startswith("_") and k.endswith("_example"):
            if k in ours and c[k] == ours[k]:      # 1.2.3 (FIRST-4): Setup wrote it, as it is
                continue
            real = k[1:-len("_example")]
            rows.append((k, real, _rv_set(c.get(real))))
    for n, i in _rv_insts(c):
        for k in i:
            if isinstance(k, str) and k.startswith("_") and k.endswith("_example"):
                if any(k in x and i[k] == x[k] for x in ours_in):
                    continue
                real = k[1:-len("_example")]
                rows.append((f"instances.{n}.{k}", f"instances.{n}.{real}", _rv_set(i.get(real))))
    if not rows:
        return []
    done = [r for _k, r, have in rows if have]     # the real blocks, not the template keys
    f = review_finding(
        "example-blocks", "look",
        f"{_rv_n(len(rows), 'template block')} from the example config {'is' if len(rows) == 1 else 'are'} still in "
        "the config",
        "Nothing reads a key that starts with _. "
        + (f"The real {'block' if len(done) == 1 else 'blocks'} {_rv_and(done[:6])}{' and more' if len(done) > 6 else ''} "
           f"{'is' if len(done) == 1 else 'are'} set, so {'its template is' if len(done) == 1 else 'their templates are'} "
           "left over. " if done else "")
        + "You can delete them, or rename one (drop the leading _ and the _example) to use it.",
        "config/instances.json (by hand: Settings shows only the real blocks)", key=None, link=None, harmless=True)
    f["items"], f["items_noun"] = [k for k, _r, _h in rows][:100], "key"
    return [f]


def review_old_keys(ctx):
    """3. keys this version doesn't read: an old name (with what replaced it) or one no section knows"""
    c, out = ctx["c"], []
    known = {"": KNOWN_CONFIG_KEYS, "decisions": KNOWN_DECISIONS, "sweep": KNOWN_SWEEP_KEYS,
             "fleet": KNOWN_FLEET_KEYS, "cloudflare": CLOUDFLARE_KEYS}
    known.update(ctx.get("extra_known") or {})
    for sec, ks in known.items():
        blk = c if not sec else c.get(sec)
        if not isinstance(blk, dict):
            continue
        for k in blk:
            if not isinstance(k, str) or k.startswith("_") or (k in ks and (sec, k) not in REVIEW_OLD_KEYS):
                continue
            path = f"{sec}.{k}" if sec else k
            instead = REVIEW_OLD_KEYS.get((sec, k))
            out.append(review_finding(
                f"old-key:{path}", "look", f"{path} does nothing in this version",
                (f"It is an old name: {instead}. " if instead else "No part of this version reads it (a typo, or a key "
                 "an older version had). ") + "Delete it from the config.",
                f"{path} in config/instances.json", key=path))
    for n, i in _rv_insts(c):
        for k in i:
            if isinstance(k, str) and not k.startswith("_") and k not in KNOWN_INSTANCE_KEYS:
                out.append(review_finding(
                    f"old-key:instances.{n}.{k}", "look", f"instances.{n}.{k} does nothing in this version",
                    "No part of this version reads it (a typo, or a key an older version had). Delete it from the "
                    "config.", f"instances.{n}.{k} in config/instances.json", key=f"instances.{n}.{k}", library=n))
        feats = i.get("features") if isinstance(i.get("features"), dict) else {}
        for k in feats:
            if isinstance(k, str) and not k.startswith("_") and k not in KNOWN_FEATURES:
                out.append(review_finding(
                    f"old-key:instances.{n}.features.{k}", "look",
                    f"instances.{n}.features.{k} does nothing in this version",
                    "No part of this version reads it. Delete it from the config.",
                    f"instances.{n}.features.{k} in config/instances.json", key=f"instances.{n}.features.{k}",
                    library=n))
    return out


def review_integrations(ctx):
    """4. apps the arrs' own connections or the appdata folders name, with no block in the config"""
    c, out = ctx["c"], []
    found = ctx["live"].get("found") if isinstance(ctx["live"].get("found"), dict) else {}
    conn = c.get("connection") if isinstance(c.get("connection"), dict) else {}
    # a discovery connection (local, ssh) reads Prowlarr from its appdata folder with no prowlarr.url
    # (prowlarr_client): it is connected already (live check 2026-12-20: Apps read it while this said it wasn't)
    discovers = str(conn.get("method") or "static") != "static"

    def connected(b):
        if b == "prowlarr":
            return (isinstance(c.get(b), dict) and bool(c[b].get("url"))) or (
                discovers and "a folder in the appdata share" in (found.get(b) or []))
        return _rv_set(c.get(b))
    for key, how in sorted(found.items()):
        blocks = [b for b in str(key).split("|") if b in REVIEW_INTEGRATION_WORDS]
        if not blocks or not isinstance(how, list) or any(connected(b) for b in blocks):
            continue
        name = " or ".join(REVIEW_INTEGRATION_WORDS[b][0] for b in blocks)
        adds = REVIEW_INTEGRATION_WORDS[blocks[0]][1]
        tmpl = [f"_{b}_example" for b in blocks if f"_{b}_example" in c]
        out.append(review_finding(
            f"integration:{key}", "look", f"{name} found, but the config doesn't connect it",
            f"Found by {_rv_and([str(x) for x in how][:3])}. Connected, {adds}. "
            + (f"The config has its template under {tmpl[0]}. " if tmpl else "")
            + "It only reads. Its key goes in an environment variable or on Settings → Keys, never in the file.",
            "Settings → Integrations", key=" or ".join(blocks), link="/settings?tab=integrations"))
    return out


def review_notify(ctx):
    """5. alerts that go nowhere but the page"""
    nt = ctx["c"].get("notify")
    nt = nt if isinstance(nt, dict) else {}
    targets = nt.get("targets")
    if nt.get("ntfy_url") or (isinstance(targets, list) and any(isinstance(t, dict) for t in targets)):
        return []
    return [review_finding(
        "notify-nowhere", "look", "Alerts only show on the page",
        "notify.ntfy_url is not set and notify.targets is empty, so a failed config check, a drift or a stuck "
        "download reaches you only when you open the page. A target (ntfy, Discord, Apprise, a webhook, ...) "
        "pushes them.", "Settings → Notifications", key="notify.targets",
        link="/settings?tab=notifications#notify-targets")]


def review_day_ceiling(sw):
    """the most searches a day the pace allows: titles a batch x batches an hour x hours outside quiet hours, under
    max_searches_per_hour (the Schedule row's own sum)"""
    def num(v, d):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else d
    batch, pause = num(sw.get("batch"), 5), num(sw.get("pause"), 900)
    per_hour = batch * 3600 / max(pause, 1)
    hc = num(sw.get("max_searches_per_hour"), 0)
    if hc:
        per_hour = min(per_hour, hc)
    quiet = 0
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*\Z", str(sw.get("quiet_hours") or ""))
    if m:
        a, b = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
        quiet = ((b - a) % 1440) / 60
    return int(per_hour * (24 - quiet))


def review_pacing(ctx):
    """6. a lane with no cap and no hourly or daily ceiling: how many searches a day that allows"""
    c = ctx["c"]
    sw = c.get("sweep") if isinstance(c.get("sweep"), dict) else {}
    try:
        lanes = sweep_lanes(sw)
    except (AttributeError, TypeError):
        return []
    open_ = [L for L, v in lanes.items() if v is None]

    def cap(k):
        v = sw.get(k)
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
    if not open_ or cap("max_searches_per_hour") or cap("max_searches_per_day"):
        return []
    sv = c.get("service") if isinstance(c.get("service"), dict) else {}
    jobs = sv.get("jobs") if isinstance(sv.get("jobs"), dict) else {}
    on = isinstance(jobs.get("sweep"), dict) and jobs["sweep"].get("enabled") is True
    batch = sw.get("batch") if isinstance(sw.get("batch"), int) and sw.get("batch") > 0 else 5
    pause = sw.get("pause") if isinstance(sw.get("pause"), (int, float)) and sw.get("pause") > 0 else 900
    return [review_finding(
        "search-pace", "look", "The upgrade search has no daily ceiling",
        f"The {_rv_and(open_)} lane{'s have' if len(open_) > 1 else ' has'} no daily cap set, and "
        "sweep.max_searches_per_hour and sweep.max_searches_per_day are 0, so at "
        f"{_rv_n(batch, 'title')} a batch every {pause / 60:g} min it may send up to "
        f"{review_day_ceiling(sw):,} searches a day" + ("" if on else " once it is on") + ". Each search asks every "
        "indexer of its library, and public indexers may rate-limit or ban at that pace. If yours have limits, set "
        "searches a day (or an hourly cap) to fit them. Private indexers with no limit can leave it.",
        "Settings → Schedule → Upgrade search (Pace)", key="sweep.max_searches_per_day", link=REVIEW_SCHEDULE_PACE)]


def review_one_address(ctx):
    """1.3.0 (S5-6): two libraries of the config that are one Radarr or Sonarr, by their addresses in the config or by what
    the last check reached (live "same": groups of names, never an address)"""
    by, groups = collections.OrderedDict(), []
    insts = dict(_rv_insts(ctx["c"]))
    for n, i in insts.items():
        if isinstance(i.get("url"), str) and i["url"].strip():
            by.setdefault(_url_key(i["url"].strip()), []).append(n)
    live = ctx["live"].get("same") if isinstance(ctx["live"].get("same"), list) else []
    for g in [*by.values(), *live]:
        g = sorted({n for n in _rv_list(g) if n in insts})
        if len(g) > 1 and not any(set(g) <= set(x) for x in groups):
            groups.append(g)
    out = []
    for g in groups:
        writes = any(_rv_managed(insts[n]) for n in g)
        out.append(review_finding(
            f"one-address:{','.join(g)}", "problem" if writes else "look",
            f"{_rv_and(g)} have one address: they are the same {arr_word_of(insts[g[0]].get('app'))}",
            ("Both write to it: the first Apply can stop halfway, and with different settings each undoes the other. "
             if len([n for n in g if _rv_managed(insts[n])]) > 1 else
             "A change made for one of them is made in the other too, also where that one is Read only. " if writes else
             "Every report counts its titles more than once. ") + "Correct one address, or remove one of the two.",
            f"Settings → Libraries → {g[-1]}", key=f"instances.{g[-1]}.url", link=_rv_lib_link(g[-1]), library=g[-1]))
    return out


def review_guards_off(ctx):
    """7b. a guard of the upgrade search that is on unless set to false, set to false"""
    sw = ctx["c"].get("sweep") if isinstance(ctx["c"].get("sweep"), dict) else {}
    return [review_finding(
        f"guard-off:{k}", "problem", f"A guard of the upgrade search is off: sweep.{k}",
        f"It is on by default. Off, {words}. Turning it off is your call: this only says it is off.",
        "config/instances.json" if not k.startswith("respect_") else "Settings → Schedule → Upgrade search",
        key=f"sweep.{k}", link=None if not k.startswith("respect_") else REVIEW_SCHEDULE_PACE)
        for k, words in REVIEW_GUARDS.items() if sw.get(k) is False]


REVIEW_QXR_SCORE = 3700              # data/tiers.json's score of x265 QxR (test_config_review holds them together)


def _rv_small_first(i):
    """1.2.5: a "Smallest files" library, from its config alone (reports.py size_first asks the built scores)"""
    ov = i.get("score_overrides") if isinstance(i.get("score_overrides"), dict) else {}
    qxr = ov.get("qxr", REVIEW_QXR_SCORE)
    return _cf_int(ov.get("compact")) and _cf_int(qxr) and ov["compact"] > qxr


def _rv_opt_variants(ctx):
    libs, small = [], []
    for n, i in _rv_insts(ctx["c"]):
        if not _rv_managed(i) or i.get("mode") != "tiered" or is_4k_conf(n, i):
            continue                          # a 4K library gets no copies
        vs = _rv_list((i.get("features") or {}).get("variants") if isinstance(i.get("features"), dict) else None)
        first = _rv_small_first(i)            # its own order is smaller than Efficient's: only Keep is worth a word there
        if [v for v in (("Keep",) if first else ("Keep", "Efficient")) if v not in vs]:
            libs.append(n)
            small += [n] if first else []
    if not libs:
        return []
    offer = ("Keep",) if len(small) == len(libs) else ("Keep", "Efficient")
    f = review_finding(
        "new:variants", "new", f"Per-title {' and '.join(offer)} copies" + (f" in {libs[0]}" if len(libs) == 1 else ""),
        " ".join(f"{v}: {REVIEW_VARIANT_WORDS[v]}." for v in offer) + (
            f" Only Keep makes sense in {', '.join(small)} (Smallest files)." if small and len(offer) > 1 else "") + " Listed in a library's "
        "variants, the page offers them on each of its titles, and the plan moves only the titles you pick.",
        "Settings → Libraries (each library's Per-title copies)", key="instances.<library>.features.variants",
        link=_rv_lib_link(libs[0]) if len(libs) == 1 else "/settings?tab=libraries",
        library=libs[0] if len(libs) == 1 else None)
    if len(libs) > 1:
        f["items"], f["items_noun"] = libs[:100], "library"
    return [f]


def _rv_opt(key, what, why, where, link, harmless=False):
    """a switch that is off unless set: offered while it is not set at all (never once the owner chose)"""
    def fn(ctx):
        blk = ctx["c"]
        parts = key.split(".")
        for p in parts[:-1]:
            blk = blk.get(p) if isinstance(blk, dict) else None
        if not isinstance(blk, dict) and blk is not None:
            return []
        if isinstance(blk, dict) and parts[-1] in blk:
            return []
        return [review_finding(f"new:{key}", "new", what, why, where, key=key, link=link, harmless=harmless)]
    return fn


def _rv_opt_require_x264(ctx):
    d = ctx["c"].get("decisions") if isinstance(ctx["c"].get("decisions"), dict) else {}
    v = d.get("require_x264_text")
    if v is not None or not any(_rv_managed(i) and i.get("mode") == "tiered" for _n, i in _rv_insts(ctx["c"])):
        return []
    return [review_finding(
        "new:decisions.require_x264_text", "new", "Require x264 in the name",
        "After the naming fix, the x264 ranks can need x264, h264 or AVC in the name, not just \"not x265\". Do it "
        "after the naming fix: a file whose name has no codec would lose its x264 rank.",
        "Setup → the x264 step (it stages it on Changes)", key="decisions.require_x264_text", link="/setup")]


def _rv_opt_fix_lanes(ctx):
    sw = ctx["c"].get("sweep") if isinstance(ctx["c"].get("sweep"), dict) else {}
    lanes = sw.get("lanes") if isinstance(sw.get("lanes"), dict) else {}
    # the hdr lane searches Managed 4K libraries only (the page's managed_4k rule): not offered without one
    uhd = any(not i.get("archived") and i.get("mode") in ("tiered", "addon") and (
        i.get("uhd") is True or i.get("pack") == "uhd") for _n, i in _rv_insts(ctx["c"]))
    off = [L for L in ("language", "hdr", "badfile") if L not in lanes and (uhd or L != "hdr")]
    if not off:
        return []
    return [review_finding(
        "new:sweep.lanes.fix", "new", f"The upgrade search's fix lane{'s' if len(off) > 1 else ''}: {_rv_and(off)}",
        "Off until you give " + ("them" if len(off) > 1 else "it") + " searches a day: " + _rv_and([
            {"language": "language searches again for a file whose name marks a wrong audio language",
             "hdr": "hdr for a 4K file with poor HDR" if len(off) > 1 else "hdr searches again for a 4K file with poor HDR",
             "badfile": "badfile for a file the import check found broken" if len(off) > 1 else
             "badfile searches again for a file the import check found broken"}[L] for L in off]) + ". " + (
            "They only search." if len(off) > 1 else "It only searches."), "Settings → Schedule → Upgrade search (lanes)", key="sweep.lanes", link=REVIEW_SCHEDULE_PACE)]


# 7. options that are off unless set, offered while the config doesn't set them (a choice made either way is never
# offered again): one line each
REVIEW_NEW_OPTIONS = (
    _rv_opt_variants,
    _rv_opt_require_x264,
    _rv_opt_fix_lanes,
    _rv_opt("sweep.skip_file_only", "Skip titles a search can't fix",
            "The upgrade search skips a title the last audit found scored down by a format only a stored file can "
            "carry (often your own, such as one for MP4 files): the same release would carry the same penalty.",
            "Settings → Schedule → Upgrade search", REVIEW_SCHEDULE_PACE),
    _rv_opt("sweep.repair_quality", "Fix the quality label of what the upgrade search imported",
            "After each batch the upgrade search checks what it just imported and sets a wrong quality label "
            "right (as repair-quality does).", _rv_file_where("sweep.repair_quality"), None, harmless=True),
)


def review_new_options(ctx):
    """7. new options the owner hasn't set whose default is off, one line each"""
    out = []
    for fn in REVIEW_NEW_OPTIONS:
        out += fn(ctx)
    return out


def review_uncovered_profiles(ctx):
    """8. a profile that holds many titles, but no score_profiles entry covers and carries no format score"""
    out = []
    for n, i in _rv_insts(ctx["c"]):
        if not _rv_managed(i) or i.get("mode") != "tiered":
            continue
        prof = ((ctx["live"].get("instances") or {}).get(n) or {}).get("profiles") or []
        prof = [p for p in prof if isinstance(p, dict) and isinstance(p.get("name"), str)]
        total = sum(p["titles"] for p in prof if isinstance(p.get("titles"), int))
        sp = _rv_list(i.get("score_profiles"))
        gone = set(_rv_list(i.get("delete_profiles")))
        for p in prof:
            t = p.get("titles") if isinstance(p.get("titles"), int) else 0
            # 1.1.3: never "score it" for a 4K profile: Managed would refuse HDR and Dolby Vision there
            if p.get("scored") or scored_by_name(p["name"], sp) or p["name"] in gone or p.get("uhd") or \
                    t < REVIEW_MANY_TITLES or t < REVIEW_MANY_SHARE * total:
                continue
            out.append(review_finding(
                f"profile-uncovered:{n}:{p['name']}", "look",
                f"{n}: {_rv_n(t, 'title')} use the profile {p['name']!r}, which isn't scored",
                "No score_profiles entry names it and it carries no format score, so the ladder doesn't rank these "
                "titles' releases and nothing upgrades them to a better tier. If they should follow the ladder, add "
                "it to the scored profiles (then plan and Apply). If you keep them that way on purpose, Hide this.",
                f"Settings → Libraries → {n} (Score profiles)", key=f"instances.{n}.score_profiles",
                link=_rv_lib_link(n), library=n))
    return out


# the checks, in the order they run: a later version adds one here (and a test, and a line in docs/diagnostics.md)
CONFIG_REVIEW_CHECKS = collections.OrderedDict([
    ("one-address", review_one_address),
    ("variants", review_variants),
    ("examples", review_examples),
    ("old-keys", review_old_keys),
    ("integrations", review_integrations),
    ("notify", review_notify),
    ("pacing", review_pacing),
    ("new-options", review_new_options),
    ("guards-off", review_guards_off),
    ("profiles", review_uncovered_profiles),
    ("protect-variants", review_protect_variants),
])


def config_review(c, o=None, live=None, extra_known=None, example=None):
    """every finding, problems first. c: the config, o: overlay.json, live: config-review.json's "live" facts (None:
    the checks that need them say nothing). A check that trips on a hand edit it can't read is left out, never an
    error: the config check itself says what is wrong with the file. example: setup_example's"""
    if not isinstance(c, dict):
        return []
    ctx = {"c": c, "o": o if isinstance(o, dict) else {},
           "live": live if isinstance(live, dict) else {}, "extra_known": extra_known or {}, "example": example}
    out, seen = [], set()
    for _name, fn in CONFIG_REVIEW_CHECKS.items():
        try:
            got = fn(ctx)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        for f in got:
            if f["id"] not in seen:
                seen.add(f["id"])
                out.append(f)
    order = {s: k for k, s in enumerate(REVIEW_SEVERITIES)}
    out.sort(key=lambda f: order.get(f["severity"], 9))
    return out[:REVIEW_FINDINGS_MAX]


def _rv_found(found, block, how):
    found.setdefault(block, [])
    if how not in found[block]:
        found[block].append(how)


def review_live_facts(model, clients, lives=None):
    """what the live checks need, read-only: each Radarr/Sonarr library's profiles (name, titles in it, whether it
    carries a format score; Managed libraries only), and the apps the arrs' own download clients, notifications and
    indexers name (by implementation or a Prowlarr-synced indexer's name: never a field, an address or a key), or a
    folder in the appdata share is named like (names only). lives: {library: read_live()'s answer} already read"""
    facts, same = {"instances": {}, "found": {}}, collections.defaultdict(list)
    for n, u in (getattr(model, "connect_urls", None) or {}).items():
        if n in (clients or {}):
            same[_url_key(u)].append(n)
    if any(len(g) > 1 for g in same.values()):
        facts["same"] = [sorted(g) for g in same.values() if len(g) > 1]
    for n, (cli, app, _ver) in (clients or {}).items():
        if app not in ("radarr", "sonarr"):
            continue
        if not model.protected(n):
            try:
                lv = (lives or {}).get(n) or {}
                profiles = lv.get("profiles") if isinstance(lv.get("profiles"), list) else cli.get("/qualityprofile")
                items = lv.get("items") if isinstance(lv.get("items"), list) else \
                    cli.get("/movie" if app == "radarr" else "/series")
                per = collections.Counter(x.get("qualityProfileId") for x in items or [] if isinstance(x, dict))
                facts["instances"][n] = {"app": app, "profiles": [
                    {"name": p.get("name"), "titles": per.get(p.get("id"), 0),
                     "scored": any(fi.get("score") for fi in p.get("formatItems") or [] if isinstance(fi, dict)),
                     **({"uhd": True} if is_4k_profile(p) else {})}
                    for p in profiles or [] if isinstance(p, dict) and isinstance(p.get("name"), str)]}
            except Exception:                       # noqa: BLE001  a library that can't be read adds nothing
                pass
        label = f"{arr_word_of(app)}'s"
        for path, src in (("/downloadclient", "download clients"), ("/notification", "connections")):
            try:
                rows = cli.get(path) or []
            except Exception:                       # noqa: BLE001
                continue
            for r in rows if isinstance(rows, list) else []:
                blocks = DETECT_ARR_IMPL.get(str((r or {}).get("implementation") or "").lower()) \
                    if isinstance(r, dict) else None
                if blocks:
                    _rv_found(facts["found"], "|".join(blocks), f"{label} {src}")
        try:
            ixs = cli.get("/indexer") or []
        except Exception:                           # noqa: BLE001
            ixs = []
        if any(isinstance(x, dict) and str(x.get("name") or "").endswith("(Prowlarr)") for x in ixs or []):
            _rv_found(facts["found"], "prowlarr", f"{label} indexers (synced from Prowlarr)")
    con = model.c.get("connection") if isinstance(model.c.get("connection"), dict) else {}
    if con.get("method") in ("local", "ssh-discovery"):
        try:
            folders = detect_folders(con)
        except Exception:                           # noqa: BLE001
            folders = []
        for b, rx in REVIEW_FOLDER_RX.items():
            if any(re.search(rx, str(f), re.I) for f in folders):
                _rv_found(facts["found"], b, "a folder in the appdata share")
    return facts


def arr_word_of(app):
    return {"radarr": "Radarr", "sonarr": "Sonarr"}.get(app, str(app).capitalize())


def config_review_save(model, clients, lives=None):
    """work the review out and write config-review.json (the live facts and the findings) for the page -> findings"""
    live = review_live_facts(model, clients, lives)
    found = config_review(model.c, getattr(model, "o", None), live, example=setup_example(model.c, model.state_dir))
    write_json_atomic(state_path(model, CONFIG_REVIEW_FILE),
                      {"at": now().isoformat(timespec="seconds"), "version": VERSION, "live": live,
                       "findings": found}, indent=1)
    return found


def config_review_lines(found, full=False):
    """doctor's lines: the counts and the problems (full: every finding, with why and where)"""
    if not found:
        return ["  review  your config fits this version: nothing to say"]
    n = collections.Counter(f["severity"] for f in found)
    head = ", ".join(_rv_n(n[s], "problem") if s == "problem" else _rv_n(n[s], "new option") if s == "new" else
                     f"{n[s]} worth a look" for s in REVIEW_SEVERITIES if n[s])
    out = [f"  review  your config against {VERSION}: {head}"
           + ("" if full else " (doctor --config-review lists them, the page's To fix → Suggestions too)")]
    for f in found:
        if not full and f["severity"] != "problem":
            continue
        out.append(f"  {REVIEW_SEVERITY_WORDS[f['severity']].upper():13} {f['what']}")
        if full:
            out.append(f"          {f['why']}")
            if f.get("items"):
                out.append("          " + ", ".join(str(x) for x in f["items"]))
            out.append(f"          change it: {f['where']}" + (f" ({f['key']})" if f.get("key") and f["key"] not in
                                                                f["where"] else ""))
    return out
