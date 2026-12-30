# ------------------------------------------------------------------------------------------------ the setup wizard
# Seven steps from a fresh container to a first plan: answers go into a draft (state/wizard-draft.json: names,
# addresses and choices only, never a key, a password or a cookie), and nothing reaches instances.json until Save…,
# which goes through save_config (the model check, a copy in state/config-backups, the reload) as the Settings
# sections the draft is turned into. It never applies a plan and never sets a writer switch.
WIZARD_POST = "/wizard"
WIZARD_FILE = "wizard-draft.json"
# (id, heading, the step bar's short word)
WIZARD_STEPS = (("welcome", "Welcome and password", "Welcome"), ("libraries", "Your libraries", "Libraries"),
                ("taste", "What you want", "What you want"), ("profiles", "Quality profiles", "Profiles"),
                ("apps", "Download clients and media server", "Apps"),
                ("jobs", "Reports that run on their own", "Reports"), ("review", "Review and save", "Review"))
# read-only jobs started after Save (a plan is queued too). upgrade-report reads Read only libraries too, so Upgrades
# fills at once even when the audit has nothing to score; storage-audit (1.2.0) gives even a Read only setup its files,
# size and x265 share
WIZARD_FIRST_LOOK = ("fleet", "audit", "upgrade-report", "storage-audit")
# read-only jobs that are off by default and the wizard may turn on (job_on refuses anything else); the block a
# job needs, when it needs one
WIZARD_JOBS = (("backup", None), ("backup-check", None), ("hygiene-audit", None), ("integrity-scan", None),
               ("torrent-audit", "qbit|transmission|deluge|rtorrent"), ("plex-snapshot", "plex"),
               ("media-snapshot", "jellyfin|emby"))
WIZARD_APP_BLOCKS = ("qbit", "transmission", "deluge", "rtorrent", "sab", "nzbget", "plex", "jellyfin", "emby",
                     "tautulli", "seerr", "bazarr", "prowlarr")
WIZARD_LIBS_MAX = 40
# the modes the wizard's step 3 offers (anything else is set in the config file)
# the library types the setup wizard's step 3 and Settings → Libraries offer, in the page's words; each is a config
# mode, with a pack for the 4K and anime ones (data/tiers.json "packs"; docs/tiers.md, 4K and anime packs)
LIB_KINDS = ("protect", "addon", "tiered", "uhd", "anime")
KIND_MODE = {"protect": ("protect", None), "addon": ("addon", None), "tiered": ("tiered", None),
             "uhd": ("addon", "uhd"), "anime": ("addon", "anime")}
KIND_WORDS = {"protect": "Read only", "addon": "Language guards only", "tiered": "Managed",
              "uhd": "Managed (4K)", "anime": "Managed (anime)"}
# "Pick this for ...": one line per type, said once (step 3's list above its table, Settings → Libraries' fold)
KIND_PICK_IF = {
    "protect": "a library you're not sure about yet, or one with unusual releases (concerts, sports, remuxes you "
               "hand-pick).",
    "addon": "a library whose formats you keep yourself (Recyclarr, TRaSH, hand-made) or that prefers x264: only the "
             "language guards are added.",
    "tiered": "a 1080p library where you want the x265-first ladder for smaller files. A plan shows every change "
              "before Apply.",
    "uhd": "a 4K library: TRaSH's 2160p formats rank Dolby Vision and HDR above SDR. Its own profiles and qualities "
           "stay.",
    "anime": "an anime library: TRaSH's anime group tiers. Dual audio and 10-bit allowed.",
}
# what to know before picking a pack, said on the confirm and the wizard's Review (docs/tiers.md, "Before you turn a
# pack on")
KIND_CAVEATS = {
    "tiered": ["Managed adds its own formats beside yours. Where one of yours does the same job (TRaSH's or Recyclarr's "
               "tier formats, for one), the plan sets yours to 0 in the profiles it scores and names each one. Nothing "
               "of yours is renamed or rewritten. It also sets the profiles' minimum score and upgrade until score.",
               "If Recyclarr, Configarr or Notifiarr scores these profiles too, turn its scores off for them (its formats "
               "may stay) and Recyclarr's reset_unmatched_scores, or each sync undoes these."],
    "addon": ["Your own formats and scores stay. Coming from Managed, the plan sets this tool's scores to 0 and gives "
              "yours back. If Recyclarr resets the scores of formats it doesn't manage, add the "
              "guard formats to its config or turn that reset off for these profiles, or each sync undoes them."],
    "uhd": ["Its own formats, profiles and qualities stay. The pack's formats are added and scored in the profiles "
            "it scores (Upgrades Allowed is left as it is).",
            "Dolby Vision without an HDR10 layer is refused (wrong colors on a player without DV). If every player "
            "plays DV, set that format's score to 0 in the config. HLG ranks like SDR.",
            "Turn off any other tool that syncs this library's formats (Recyclarr, Configarr, Notifiarr), or the two "
            "undo each other."],
    "anime": ["Its own formats, profiles and qualities stay. The pack's formats are added and scored in the profiles "
              "it scores. The pack doesn't touch qualities: merge them as TRaSH's anime guide says.",
              "Only the foreign-dub (Russian, Ukrainian) and wrong-language guards stay: dual audio is allowed.",
              "Turn off any other tool that syncs this library's formats (Recyclarr, Configarr, Notifiarr), or the "
              "two undo each other."],
}
KIND_CAVEAT_SONARR_ANIME = ("In Sonarr, set each anime series' type to Anime (Series → Edit), or releases numbered by "
                            "absolute episode don't import.")


WIZ_MODES = ("protect", "tiered", "addon", "uhd", "anime")      # LIB_KINDS: Managed (4K) and (anime) are packs
# a step's fields that are kept and shown again when the server refuses the step (addresses, picks, profile and
# tracker names). Never a key: step 2's key~ fields and step 5's key forms are not among them
WIZ_TYPED_RX = re.compile(r"(?:url|appurl|app|appk|bzlib|trk|trkn|pk|ptext|pshown|mode|lib|job|sm|smshown)~[A-Za-z0-9_.~-]{1,130}\Z|"
                          r"(?:host|files|originals|lossless|llshown|trackers|tracker_list)\Z")
# the apps step 5 offers a login for (user name and password slots, under these default variable names): a login is
# written to the config only once one is saved there
WIZ_LOGIN_BLOCKS = ("qbit",)
WIZ_LOGIN_ENVS = {"qbit": {"user_env": "QBIT_USER", "pass_env": "QBIT_PASSWORD"}}
HOST_HINT_TTL = 600
WIZARD_MANUAL_MAX = WIZARD_LIBS_MAX          # above the 30 libraries instance_add_mutation takes, so none is dropped
WIZARD_AT_ONCE = 4              # step 2's key tests and pings side by side
WIZARD_TRACKERS_MAX = 50
_WIZ_STEP_RX = re.compile(r"[1-7]\Z")
_WIZ_TEXT_RX = re.compile(r"[^\x00-\x1f\x7f]{1,100}\Z")
_WIZ_TRACKER_RX = re.compile(r"[^\x00-\x1f\x7f,]{1,100}\Z")


def _wiz_name_ok(n):
    return isinstance(n, str) and bool(arrtool.INSTANCE_NAME_RX.match(n)) and ".." not in n and not n.startswith("_")


def _wiz_env_ok(e):
    return isinstance(e, str) and bool(arrtool._ENV_NAME.match(e)) and not arrtool._ENV_DENY.match(e)


def wiz_plain_address(v):
    """an address as the wizard's file may hold it: nothing from the first ? or # on, and no login in front of the host.
    "" when it can't be told where a login ends, or a key is still in it. What isn't an address at all stays as typed"""
    m = re.match(r"([A-Za-z][A-Za-z0-9+.-]*:/{2,})?(.*)\Z", str(v or "").strip(), re.S)
    scheme, rest = m.group(1) or "", m.group(2)
    host = re.split(r"[/\\?#]", rest, maxsplit=1)[0]
    if "@" in rest[len(host):]:
        return ""                    # a password with a / ? or # in it, or an @ in the path: can't be told apart
    out = scheme + re.split(r"[?#]", host.rpartition("@")[2] + rest[len(host):], maxsplit=1)[0]
    # a word where the port goes may be a password whose @ was left out
    return "" if arrtool.redact(out) != out or arrtool._CUT_LOGIN_RX.search(out) else out


def wiz_address_check(label, u):
    """an address the draft can't hold (wiz_plain_address gives "") is refused in words, never dropped without one"""
    if u and not wiz_plain_address(u):
        raise ValueError(f"{label}: it can't be told from a login or a key (an @ or a long code in it), so it isn't kept. Use "
                         "one without it, such as http://192.168.1.10:7878")


def wiz_lost_keys(f, but=""):
    """what a button of one row says of the keys typed in step 2's other rows: they weren't saved. "" for none"""
    ns = sorted(k[4:] for k, v in f.items() if k.startswith("key~") and k[4:] != but and _wiz_name_ok(k[4:]) and str(v).strip())
    return "" if not ns else (f"The key you typed for {ns[0]} wasn't saved: paste it again." if len(ns) == 1 else
                              f"The keys you typed for {', '.join(ns)} weren't saved: paste them again.")


def _wiz_typed_value(k, v):
    """a typed field as the draft file may hold it: an address loses its ? or # part and its login"""
    return wiz_plain_address(v) if k == "host" or k.startswith(("url~", "appurl~")) else v


WIZ_SHORTENED = ("A login in an address and what follows a ? or # aren't kept, so the field below doesn't show them. A key "
                 "has its own field.")


def wiz_shortened_words(f):
    """what a refused step says when an address typed on it isn't shown back whole (_wiz_typed_value), or \"\""""
    return " " + WIZ_SHORTENED if any(isinstance(v, str) and WIZ_TYPED_RX.match(k) and
                                      _wiz_typed_value(k, v).strip() != v.strip() for k, v in f.items()) else ""


def wizard_clean(raw, cfg=None):
    """the wizard's state with only what it may hold: the step, Not now, when it was last saved, and the draft's
    library names, apps, modes, profile names, choices, addresses, variable NAMES, tracker names and job ids. Any
    other key (a key, a password, a cookie, anything a form slipped in) is dropped, and every value is checked.
    A hand-added library whose key variable an earlier one uses, or (cfg: the live config) a library, app or
    notification target of the config uses, is dropped too: a draft saved before that was checked can't save a
    key over another's. The dropped rows' names and variables are kept under draft["dropped"] while the wizard is on
    step 2 or before, so step 2 says which ones went and why."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"step": int(raw["step"]) if isinstance(raw.get("step"), int) and 1 <= raw["step"] <= 7 else 1,
           "dismissed": raw.get("dismissed") is True,
           "done_at": raw["done_at"] if isinstance(raw.get("done_at"), str) and len(raw["done_at"]) <= 40 else None,
           "started": [j for j in raw.get("started") or [] if j in WIZARD_FIRST_LOOK + ("verify",)]
           if isinstance(raw.get("started"), list) else []}
    # step 2's last key test per library: passed or not, and the address it was tested at; never the key
    kt = raw.get("keytest") if isinstance(raw.get("keytest"), dict) else {}
    out["keytest"] = {n: dict({"ok": v["ok"], "url": wiz_plain_address(v["url"])},
                              **({"at": v["at"]} if isinstance(v.get("at"), str) and len(v["at"]) <= 40 else {}))
                      for n, v in list(kt.items())[:WIZARD_LIBS_MAX]
                      if _wiz_name_ok(n) and isinstance(v, dict) and isinstance(v.get("ok"), bool)
                      and isinstance(v.get("url"), str) and len(v["url"]) <= 200}
    # the address an app named itself, with its URL Base, for the address it was asked at: a button in its row
    bs = raw.get("bases") if isinstance(raw.get("bases"), dict) else {}
    bs = {n: {"from": wiz_plain_address(v.get("from")).rstrip("/"), "to": wiz_plain_address(v.get("to"))}
          for n, v in list(bs.items())[:WIZARD_LIBS_MAX] if _wiz_name_ok(n) and isinstance(v, dict)}
    bs = {n: v for n, v in bs.items() if all(_url_ok(u) and len(u) <= 200 for u in v.values())
          and urllib.parse.urlsplit(v["from"])[:2] == urllib.parse.urlsplit(v["to"])[:2]}
    if bs:
        out["bases"] = bs
    # the variables a key was saved under on step 5 (names only): Save removes the ones its config doesn't use
    ak = list(dict.fromkeys(e for e in raw.get("appkeys") or [] if _wiz_env_ok(e)))[:30] \
        if isinstance(raw.get("appkeys"), list) else []
    if ak:
        out["appkeys"] = ak
    # step 2's addresses that didn't answer /ping and were said once (Next again goes on)
    wn = [u for u in map(wiz_plain_address, raw.get("warned") or []) if _url_ok(u) and len(u) <= 200][:40] \
        if isinstance(raw.get("warned"), list) else []
    if wn:
        out["warned"] = wn
    # what was typed on a step the server refused, shown again on it (WIZ_TYPED_RX: never a key or password field)
    ty = raw.get("typed") if isinstance(raw.get("typed"), dict) else {}
    tf = ty.get("fields") if isinstance(ty.get("fields"), dict) else {}
    if isinstance(ty.get("step"), int) and 2 <= ty["step"] <= 6 and tf:
        out["typed"] = {"step": ty["step"], "fields": {
            k: _wiz_typed_value(k, v) for k, v in list(tf.items())[:400] if isinstance(k, str) and WIZ_TYPED_RX.match(k)
            and isinstance(v, str) and len(v) <= 5000 and not any(ord(c) < 32 and c not in "\r\n" for c in v)}}
    if isinstance(raw.get("cfgfp"), str) and re.match(r"^[0-9a-f]{16}\Z", raw["cfgfp"]):
        out["cfgfp"] = raw["cfgfp"]                   # the config the draft's answers were given over
    if raw.get("restarted") in (True, "update"):
        out["restarted"] = raw["restarted"]                       # the answers were dropped (WIZ_RESTARTED): to be said once
    d = raw.get("draft") if isinstance(raw.get("draft"), dict) else {}
    dr = {}
    libs = {}
    for n, v in list((d.get("libs") or {}).items())[:WIZARD_LIBS_MAX] if isinstance(d.get("libs"), dict) else ():
        if not _wiz_name_ok(n) or not isinstance(v, dict) or v.get("app") not in INSTANCE_APPS:
            continue
        profs = [p for p in v.get("profiles") or [] if isinstance(p, str) and _WIZ_TEXT_RX.match(p)][:20] \
            if isinstance(v.get("profiles"), list) else []
        libs[n] = {"app": v["app"], "add": v.get("add") is True,
                   "mode": v["mode"] if v.get("mode") in WIZ_MODES else None,
                   "profiles": list(dict.fromkeys(profs)), "profiles_set": v.get("profiles_set") is True}
        if isinstance(v.get("url"), str) and _url_ok(v["url"]) and len(v["url"]) <= 200:
            libs[n]["url"] = wiz_plain_address(v["url"]).rstrip("/")
        if isinstance(v.get("small"), bool):
            libs[n]["small"] = v["small"]             # Smallest files' tick for this library (step 3)
    if libs:
        dr["libs"] = libs
    manual, dropped = [], []
    for m in d.get("manual") or [] if isinstance(d.get("manual"), list) else ():
        if not (isinstance(m, dict) and _wiz_name_ok(m.get("name")) and m.get("app") in INSTANCE_APPS and
                isinstance(m.get("url"), str) and _url_ok(wiz_plain_address(m["url"])) and _wiz_env_ok(m.get("env")) and
                m["name"] not in {x["name"] for x in manual}):
            continue
        # a key variable another row or the config already reads: dropped, and said on step 2 (names only: the
        # row's name, its variable and the earlier row that holds it; who in the config is read when it is drawn)
        by = next((x["name"] for x in manual if x["env"] == m["env"]), None)
        if by or (cfg is not None and arrtool.key_env_user(cfg, m["env"]) not in (None, m["name"])):
            dropped.append({"name": m["name"], "env": m["env"], "by": by})
            continue
        manual.append({"name": m["name"], "app": m["app"], "url": wiz_plain_address(m["url"]).rstrip("/")[:200], "env": m["env"]})
    if manual:
        dr["manual"] = manual[:WIZARD_MANUAL_MAX]
    un = [n for n in d.get("unused") or [] if _wiz_name_ok(n)] if isinstance(d.get("unused"), list) else []
    if un:
        dr["unused"] = list(dict.fromkeys(un))[:WIZARD_LIBS_MAX]          # step 2's "I don't use this one"
    # the rows dropped for a clash stay said on step 2 until the wizard moves past it (or the name is added again)
    for x in d.get("dropped") or [] if isinstance(d.get("dropped"), list) else ():
        if isinstance(x, dict) and _wiz_name_ok(x.get("name")) and _wiz_env_ok(x.get("env")) and \
                (x.get("by") is None or _wiz_name_ok(x.get("by"))):
            dropped.append({"name": x["name"], "env": x["env"], "by": x.get("by")})
    seen, keep = {x["name"] for x in manual}, []
    for x in dropped:
        if x["name"] not in seen:
            seen.add(x["name"])
            keep.append(x)
    if keep and out["step"] <= 2:
        dr["dropped"] = keep[:WIZARD_MANUAL_MAX]
    if d.get("files") in WIZ_FILES:
        dr["files"] = d["files"]
    if d.get("preset") in WIZ_PRESET_KEYS:
        dr["preset"] = d["preset"]
    if d.get("originals") in ("yes", "no", "mixed"):
        dr["originals"] = d["originals"]
    if isinstance(d.get("lossless"), bool):
        dr["lossless"] = d["lossless"]
    apps = {}
    for b, u in (d.get("apps") or {}).items() if isinstance(d.get("apps"), dict) else ():
        if b not in WIZARD_APP_BLOCKS:
            continue
        if isinstance(u, str) and (block_url_ok(b, u) or b == "rtorrent" and _scgi_url_ok(u, need_port=False)):
            apps[b] = wiz_plain_address(u).rstrip("/")[:200]
        elif isinstance(u, list) and b in WIZARD_MANY:
            xs = list(dict.fromkeys(wiz_plain_address(x).rstrip("/")[:200] for x in u if isinstance(x, str) and _url_ok(x)))
            xs = xs[:INTEGRATION_MANY_MAX]
            if xs:
                apps[b] = xs if len(xs) > 1 else xs[0]
    apps = {b: u for b, u in apps.items() if u}
    if apps:
        dr["apps"] = apps
    # step 5's new addresses for apps already in the config (1.0.5, J3): checked again against the config when the
    # forms are built (wizard_forms), so one for an app the config no longer has changes nothing
    ad = {b: wiz_plain_address(u).rstrip("/")[:200] for b, u in (d.get("appaddr") or {}).items()
          if b in WIZARD_APP_BLOCKS and b not in apps and isinstance(u, str) and len(u) <= 200
          and (block_url_ok(b, u) or b == "rtorrent" and _scgi_url_ok(u, need_port=False))} \
        if isinstance(d.get("appaddr"), dict) else {}
    ad = {b: u for b, u in ad.items() if u}
    if ad:
        dr["appaddr"] = ad
    if d.get("trackers") in ("none", "list"):
        dr["trackers"] = d["trackers"]
    tl = [t.strip() for t in d.get("tracker_list") or [] if isinstance(t, str) and _WIZ_TRACKER_RX.match(t.strip())] \
        if isinstance(d.get("tracker_list"), list) else []
    if tl:
        dr["tracker_list"] = list(dict.fromkeys(tl))[:WIZARD_TRACKERS_MAX]
    jobs = [j for j in d.get("jobs") or [] if j in dict(WIZARD_JOBS)] if isinstance(d.get("jobs"), list) else []
    if jobs:
        dr["jobs"] = list(dict.fromkeys(jobs))
    if d.get("started") is True:
        dr["started"] = True
    # the apps a Look for apps already picked for you once (found, not in the config): a later look doesn't pick
    # them again, so a Not now stays
    lk = [b for b in d.get("looked") or [] if b in WIZARD_APP_BLOCKS] if isinstance(d.get("looked"), list) else []
    if lk:
        dr["looked"] = sorted(set(lk))
    lg = [b for b in d.get("logins") or [] if b in WIZ_LOGIN_BLOCKS] if isinstance(d.get("logins"), list) else []
    if lg:
        dr["logins"] = sorted(set(lg))
    if isinstance(d.get("host"), str) and _HOST_RX.match(d["host"]):
        dr["host"] = d["host"]
    bl = d.get("bazarr_libs") if isinstance(d.get("bazarr_libs"), dict) else {}
    bl = {wiz_plain_address(u)[:200]: list(dict.fromkeys(n for n in v if _wiz_name_ok(n)))[:WIZARD_LIBS_MAX]
          for u, v in list(bl.items())[:INTEGRATION_MANY_MAX] if isinstance(u, str) and _url_ok(u) and isinstance(v, list)}
    if bl:
        dr["bazarr_libs"] = bl
    out["draft"] = dr
    return out


def _wiz_insts(cfg):
    """{name: instance} for the config's Radarr and Sonarr libraries"""
    return {n: i for n, i in ((cfg or {}).get("instances") or {}).items()
            if isinstance(i, dict) and not n.startswith("_") and i.get("app") in INSTANCE_APPS}


def _wiz_cur(insts, n, here):
    """a library's type now, as step 3 offers it (LIB_KINDS): Read only for one not in the config yet; a mode set in
    the config file only (a ladder of its own) stays its config mode, which isn't one of WIZ_MODES"""
    if not here:
        return "protect"
    i = insts.get(n) or {}
    return lib_kind(i) or i.get("mode") or "protect"


def _wiz_lg_on(inst):
    feats = (inst or {}).get("features")
    return not (isinstance(feats, dict) and feats.get("language_guards") is False)


def _wiz_job_on(cfg, n):
    try:
        return service_config(cfg or {})["jobs"].get(n, {}).get("enabled") is not False
    except (ValueError, KeyError, AttributeError, TypeError):
        return False


def _wiz_static(cfg):
    return (((cfg or {}).get("connection") or {}).get("method") or "static") == "static"


def wizard_draft_from_config(cfg, no_trackers=False):
    """a draft that says what the config says now: a re-run starts here, so its review shows only what changes"""
    insts = _wiz_insts(cfg)
    libs = {n: {"app": i["app"], "add": False, "mode": lib_kind(i),
                "profiles": [str(p) for p in i.get("score_profiles") or [] if isinstance(p, str)][:20],
                "profiles_set": True}
            for n, i in sorted(insts.items())}
    managed = [i for i in insts.values() if lg_settable(i)]      # the libraries the Languages answer sets
    qc = (cfg or {}).get("queue_clean") if isinstance((cfg or {}).get("queue_clean"), dict) else {}
    tl = [str(x) for x in qc.get("keep_in_client_indexers") or [] if isinstance(x, str)]
    d = {"libs": libs, "files": "small",
         "originals": "yes" if managed and all(not _wiz_lg_on(i) for i in managed) else
         "mixed" if any(not _wiz_lg_on(i) for i in managed) else "no",
         "trackers": "list" if tl else "none" if no_trackers else None, "tracker_list": tl,
         # ticked unless every managed non-4K library goes without the Lossless copy
         "lossless": _wiz_cfg_lossless(cfg),
         "jobs": [n for n, _need in WIZARD_JOBS if _wiz_job_on(cfg, n)], "started": True}
    return wizard_clean({"draft": d})["draft"]


# the config was changed somewhere else after the wizard's answers were given: saving them would put old settings back
WIZ_RESTARTED = ("Your settings changed after you started this setup, so its earlier answers were dropped. Every step "
                 "now shows your settings as they are.")
# a draft an older version saved doesn't say which settings it was started over, so it can't be told
WIZ_UPDATED = ("Optimizearr was updated after you started this setup, so its earlier answers were dropped. Every step "
               "now shows your current settings.")


def wiz_restarted_words(why):
    """why the wizard's answers were dropped (the draft state's "restarted")"""
    return WIZ_UPDATED if why == "update" else WIZ_RESTARTED


def wizard_config_fp(cfg):
    """a fingerprint of what the wizard sets, as the config has it now: each library's type, address and profiles, the
    server, the apps' addresses, the trackers and the reports. Any other setting may change under a draft"""
    def urls(b):
        v = (cfg or {}).get(b)
        return [x.get("url") for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)]
    con = (cfg or {}).get("connection") if isinstance((cfg or {}).get("connection"), dict) else {}
    what = [wizard_draft_from_config(cfg), {n: i.get("url") for n, i in _wiz_insts(cfg).items()},
            {b: urls(b) for b in WIZARD_APP_BLOCKS}, con.get("method"), con.get("host")]
    return hashlib.sha256(json.dumps(what, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _wiz_variants(feats):
    return [v for v in feats.get("variants") or [] if isinstance(v, str)] \
        if isinstance(feats, dict) and isinstance(feats.get("variants"), list) else []


def _wiz_cfg_lossless(cfg):
    """the tick box as the config has it: ticked unless every managed non-4K library goes without the Lossless
    copy (and ticked when there is none)"""
    libs = [i for n, i in _wiz_insts(cfg).items() if i.get("mode") == "tiered" and not library_is_4k(n, i)]
    return not libs or any("Lossless" in _wiz_variants(i.get("features")) for i in libs)


def wizard_lossless(n, app, here, draft, cfg):
    """(has the Lossless copy once Managed, wants it) for a library Save leaves Managed, or None for a 4K
    library or one whose features block is set in the file. Unticking takes it out; ticking keeps each library as it
    is, and adds it to the Radarr libraries (the example's place for it) only when the box was unticked before"""
    insts = _wiz_insts(cfg)
    v = (draft.get("libs") or {}).get(n) or {}
    inst = dict(insts.get(n) or {"app": app}) if here else {"app": app}
    if v.get("profiles_set"):
        inst["score_profiles"] = list(v.get("profiles") or [])
    if library_is_4k(n, inst):
        return None
    if here and "features" in inst:
        if not isinstance(inst["features"], dict):
            return None
        feats = inst["features"]
    else:
        feats = example_instance_defaults(app).get("features") or {}
    has = "Lossless" in _wiz_variants(feats)
    if draft.get("lossless") is False:
        return has, False
    return has, has or (app == "radarr" and not _wiz_cfg_lossless(cfg))


def _wiz_ladder(app, cfg):
    lads = ladders_for(app, sorted(((cfg or {}).get("ladders") or {})))
    return lads[0] if lads else None


def wiz_may_unuse(cfg, name):
    """step 2's "I don't use this one" is only for the first start's own example library, while its address is still the
    example: any other one is taken out on Settings → Libraries, which asks first"""
    i = _wiz_insts(cfg).get(name)
    return bool(i and _wiz_static(cfg) and (cfg or {}).get("_seeded_by") and wiz_example_url(i.get("url")))


def wiz_unused(draft, cfg):
    """the config's libraries Save takes out: marked on step 2, and still ones that may be (wiz_may_unuse)"""
    return [n for n in (draft or {}).get("unused") or [] if wiz_may_unuse(cfg, n)]


WIZ_LAST_LIBRARY = "{name} is the only library left: Optimizearr needs one Radarr or Sonarr"


def wizard_drop(name, draft, cfg):
    """step 2's Take out of a library added by hand. Refused when every other one is marked unused"""
    d = dict(draft, manual=[m for m in draft.get("manual") or [] if m["name"] != name])
    if wiz_unused(d, cfg) and not wizard_libraries(d, cfg):
        raise ValueError(WIZ_LAST_LIBRARY.format(name=str(name)[:60]))
    return d


def wizard_unuse(name, on, f, draft, ctx):
    """step 2's "I don't use this one" (on) or "Use it after all": the mark in the draft, nothing else. Refused in
    instance_remove_mutation's words when the config still names it, or nothing would be left"""
    cfg = ctx.get("cfg") or {}
    d = wizard_update(2, f, draft, ctx)
    un = [n for n in d.get("unused") or [] if n != name]
    if on:
        if not wiz_may_unuse(cfg, name):
            raise ValueError("only a library that still has the first start's example address can be left out here. Use "
                             "Remove… on Settings → Libraries")
        left = wizard_cfg(cfg, None, d.get("manual")) if d.get("manual") else copy.deepcopy(cfg)
        for n in wiz_unused(dict(d, unused=un), cfg):
            left["instances"].pop(n, None)
        if len(_wiz_insts(left)) <= 1:
            raise ValueError(WIZ_LAST_LIBRARY.format(name=name))
        config_mutation({"section": "instance_remove", "instance": name}, left)
        un.append(name)
        (d["libs"].get(name) or {}).pop("url", None)
    d["unused"] = un
    return d


def wizard_libraries(draft, cfg):
    """[(name, app, in the config now)] of the libraries the saved config will hold: the config's Radarr/Sonarr (not
    the ones marked unused), then the ticked ones Find libraries found, then the ones added by hand"""
    insts = _wiz_insts(cfg)
    gone = wiz_unused(draft, cfg)
    out = [(n, i["app"], True) for n, i in sorted(insts.items()) if n not in gone]
    for n, v in sorted((draft.get("libs") or {}).items()):
        if v.get("add") and n not in insts:
            out.append((n, v["app"], False))
    for m in draft.get("manual") or []:
        if m["name"] not in insts and m["name"] not in {x[0] for x in out}:
            out.append((m["name"], m["app"], False))
    return out


def _wiz_integration_form(block, cfg, **fields):
    """an Integrations form for one block that changes only the fields given: a Settings form leaves out a field to
    keep it, but sends every on/off (an unsent one means "default"), so each on/off is sent as the config has it"""
    cur = cfg.get(block) if isinstance(cfg.get(block), dict) else {}
    f = {"section": "integration", "block": block}
    for key, kind, _label, _lim in INTEGRATION_EDITORS[block][1]:
        if kind == "bool":
            v = _edit_get(cur, key)
            f[key] = "on" if v is True else "off" if v is False else "default"
    f.update(fields)
    return f


def wizard_forms(draft, cfg):
    """the draft as the Settings forms that would write it, in order (pure): instance_add for each new library,
    general for the modes, general again for language guards and quality profiles (checked after the modes are
    set), integration for each app address and the private trackers, job_on for each report. Only what differs
    from cfg is in a form, so a re-run that changes nothing gives []. Every form is one a Settings page posts, and
    config_mutation checks it again when it is applied; none of them can set a writer switch."""
    cfg = cfg or {}
    insts = _wiz_insts(cfg)
    libs = draft.get("libs") or {}
    forms = []
    for n, app, here in wizard_libraries(draft, cfg):
        if here:
            continue
        m = next((x for x in draft.get("manual") or [] if x["name"] == n), None)
        f = {"section": "instance_add", "new_name": n, "new_app": app}
        if m:
            f.update(new_url=m["url"], new_key_env=m["env"])
        forms.append(f)
    gone = wiz_unused(draft, cfg)
    forms += [{"section": "instance_remove", "instance": n} for n in gone]        # after the new ones: one always stays
    final = wizard_libraries(draft, cfg)
    modes = {"section": "general", "tab": "libraries"}
    if _wiz_static(cfg):
        for n, i in sorted(insts.items()):
            u = (libs.get(n) or {}).get("url") if n not in gone else None
            if u and u != str(i.get("url") or "").rstrip("/"):
                modes[f"url_{n}"] = u
    want_mode = {}
    for n, app, here in final:
        cur = _wiz_cur(insts, n, here)
        want = (libs.get(n) or {}).get("mode") or cur
        want_mode[n] = want if cur in WIZ_MODES else cur
        if cur not in WIZ_MODES or want == cur or want not in WIZ_MODES:
            continue
        if want in ("addon", "uhd", "anime"):
            modes[f"mode_{n}"] = kind_value(want)
        elif want == "tiered":
            lad = (insts.get(n) or {}).get("ladder") or _wiz_ladder(app, cfg)
            if not lad:
                want_mode[n] = cur
                continue
            modes[f"mode_{n}"] = f"tiered:{lad}"
        else:
            modes[f"mode_{n}"] = "protect"
    if len(modes) > 2:
        forms.append(modes)
    # the language guards each library has once the forms above are saved (a library turned Managed may get the
    # example's features): the Languages answer is compared with that, so only the owner's answer changes them,
    # never the library's name (a re-run with no edits changes nothing)
    after = insts
    if forms:
        work = copy.deepcopy(cfg)
        try:
            for f0 in forms:
                m0, _w0 = config_mutation(f0, work)
                m0(work)
            after = _wiz_insts(work)
        except (ValueError, KeyError, TypeError, AttributeError):
            after = insts
    more = {"section": "general", "tab": "libraries"}
    lg_want = draft.get("originals") != "yes"
    for n, app, here in final:
        if want_mode.get(n) in ("tiered", "addon") and draft.get("originals") in ("yes", "no"):
            cur_lg = _wiz_lg_on(after.get(n)) if n in after else True
            lw = lg_want
            if cur_lg != lw:
                more[f"lgshown~{n}"] = "1"
                if lw:
                    more[f"lg~{n}"] = "on"
        if want_mode.get(n) == "tiered":
            ll = wizard_lossless(n, app, here, draft, cfg)
            if ll and ll[0] != ll[1]:
                more[f"llshown~{n}"] = "1"
                if ll[1]:
                    more[f"ll~{n}"] = "on"
            # 1.1.1: Keep big x264 / lossless (files "keep", a new setup's preset) offers Keep this copy on every
            # Managed library that lacks it: Settings → Libraries' own tick boxes, only ever adding Keep, and only on a
            # new setup (a config of the owner's keeps its choices)
            ai = after.get(n) if isinstance(after.get(n), dict) else None
            if draft.get("files") == "keep" and wiz_presets_offered(cfg) and ai is not None \
                    and not variants_settable(n, dict(ai, mode="tiered")) \
                    and (ai.get("features") is None or isinstance(ai.get("features"), dict)):
                have = _wiz_variants(ai.get("features"))
                if "Keep" not in have:
                    more[f"vkshown~{n}"] = "1"
                    for k, v in enumerate(VARIANT_BOXES):
                        if v in have or v == "Keep":
                            more[f"vk~{n}~{k}"] = v
            # 1.2.5: Smallest files, only for the libraries it is ticked for, and only on a new setup
            if n in wiz_small_libs(draft, cfg) and ai is not None and not small_files_on(ai) \
                    and not small_files_refusal(n, dict(ai, mode="tiered")):
                more[f"files_{n}"] = "smallest"
        v = libs.get(n) or {}
        if not v.get("profiles_set"):
            continue
        cur = [str(p) for p in (insts.get(n) or {}).get("score_profiles") or []] if here else []
        if v.get("profiles", []) != cur:
            more[f"spshown~{n}"] = "1"
            for i, p in enumerate(v.get("profiles") or []):
                more[f"spk~{n}~{i}"] = p
    host = wizard_host_arg(draft, cfg)
    if host:
        more["conn_host"] = host
    if cfg.get("_seeded_by"):
        more["seeded_done"] = "on"
    if len(more) > 2:
        forms.append(more)
    for b, u in sorted((draft.get("apps") or {}).items()):
        cur = cfg.get(b)
        if b in INTEGRATION_EDITORS and not (isinstance(cur, dict) and cur.get("url")) and not isinstance(cur, list):
            if isinstance(u, list) or b == "bazarr":
                # several servers, or Bazarr with the libraries it serves: the list section (one server: the
                # plain block)
                xs = u if isinstance(u, list) else [u]
                bl = draft.get("bazarr_libs") or {}
                f = {"section": "integration_many", "block": b}
                for k, x in enumerate(xs):
                    f[f"url~{k}"] = x
                    if [n for n in bl.get(x) or () if n not in gone]:
                        f[f"libs~{k}"] = ",".join(n for n in bl[x] if n not in gone)
                forms.append(f)
            else:
                login = WIZ_LOGIN_ENVS.get(b, {}) if b in (draft.get("logins") or ()) else {}
                forms.append(_wiz_integration_form(b, cfg, url=u, **login))
    for b, u in sorted(wizard_readdr(draft, cfg).items()):
        # an app already in the config given a new address on step 5: the Settings card's form with its address
        # only (every on/off as the config has it), so nothing else on the card changes and no key is touched
        forms.append(_wiz_integration_form(b, cfg, url=u))
    if draft.get("trackers") == "list" and draft.get("tracker_list"):
        qc = cfg.get("queue_clean") if isinstance(cfg.get("queue_clean"), dict) else {}
        if list(qc.get("keep_in_client_indexers") or []) != draft["tracker_list"]:
            forms.append(_wiz_integration_form("queue_clean", cfg,
                                               keep_in_client_indexers="\n".join(draft["tracker_list"])))
    for j in draft.get("jobs") or []:
        if not _wiz_job_on(cfg, j) and turn_on_ok(j):
            forms.append({"section": "job_on", "job": j})
    return forms


def _wiz_anime(name):
    """a library whose name says anime: its originals are Japanese, so the language guards stay off"""
    return "anime" in str(name).lower()


def wizard_apps_cfg(draft, cfg):
    """the config with the apps the draft sets up on step 5 (their blocks as Save writes them, each with the variable
    its key goes in), and none of step 2's hand-added libraries: what those libraries' variables are checked against
    (one variable, one consumer)"""
    work = copy.deepcopy(cfg or {})
    for f in wizard_forms(draft, cfg):
        if f.get("section") not in ("integration", "integration_many"):
            continue
        try:
            m, _what = config_mutation(f, work)
            m(work)
        except ValueError:
            b = f.get("block")
            if b in DEFAULT_KEY_ENV and not work.get(b):        # refused on its own: its variable still counts
                work[b] = {"url": str(f.get("url") or f.get("url~0") or ""), "api_key_env": DEFAULT_KEY_ENV[b]}
    return work


def wizard_manual_clash(draft, cfg):
    """the first of step 2's hand-added libraries whose key variable a library, an app (in the config or picked on
    step 5), a notification target or an earlier hand-added library already uses: the refusal's words, or "" """
    manual = [m for m in (draft or {}).get("manual") or [] if isinstance(m, dict)]
    if not manual:
        return ""
    apps = wizard_apps_cfg(draft, cfg)
    for i, m in enumerate(manual):
        why = key_env_taken(apps, m.get("env"), str(m.get("name")), manual[:i])
        if why:
            return why
    return ""


def wizard_preview(draft, cfg):
    """(the config Save would write, the forms, the first refusal or None): each form checked by config_mutation
    against the config as the forms before it left it, as Save will. A hand-added library whose key variable
    another library or app uses is refused first, on step 2 (one variable, one consumer)"""
    work = copy.deepcopy(cfg or {})
    forms = wizard_forms(draft, cfg)
    clash = wizard_manual_clash(draft, cfg)
    if clash:
        return work, forms, WizErr(clash, 2)
    try:
        for f in forms:
            cur = f
            m, _what = config_mutation(f, work)
            m(work)
    except ValueError as e:
        return work, forms, WizErr(str(e), wizard_form_step(cur))
    return work, forms, None


class WizErr(str):
    """a wizard refusal's text, with the step of the form that raised it (never guessed from the words)"""
    step = None

    def __new__(cls, text, step=None):
        self = super().__new__(cls, text)
        self.step = step
        return self


def wizard_form_step(f):
    """the wizard step a form (wizard_forms) was built from: a new library or an address 2, modes and language
    guards 3, quality profiles 4, an app or the private trackers 5, a report 6"""
    s = f.get("section")
    if s in ("instance_add", "instance_remove"):
        return 2
    if s in ("integration", "integration_many"):
        return 5
    if s == "job_on":
        return 6
    if any(k.startswith(("lgshown~", "llshown~", "mode_", "files_")) for k in f):
        return 3
    if any(k.startswith("spshown~") for k in f):
        return 4
    return 2


def wizard_notes_no_trackers(draft, noted):
    """Save also notes "no private trackers" for Setup (state only): the draft says so and it isn't noted yet"""
    return (draft or {}).get("trackers") == "none" and not noted


def wizard_words(draft, cfg, noted=False):
    """what Save changes, in plain sentences (only what differs from the config now). noted: "no private trackers"
    is already noted"""
    return [t for _g, t, _d in wizard_word_items(draft, cfg, noted)]


def wizard_word_items(draft, cfg, noted=False):
    """wizard_words' sentences, each with its group and data: [(group, sentence, data)]. Groups: "lib" (a library
    change), "mode" (data: (library, mode, ladder)), "app" (data: {block, url, env}), "tracker", "report" (data: its
    name), "other", "stay" (a note beside a change, not a change itself: Review lists it under Stays as it is).
    wizard_groups builds Review and the confirm page from it, so the two say the same"""
    cfg = cfg or {}
    insts = _wiz_insts(cfg)
    out = []

    def add(g, t, data=None):
        out.append((g, t, data))
    for f in wizard_forms(draft, cfg):
        s = f["section"]
        if s == "instance_add":
            add("lib", f"Add the {f['new_app'].capitalize()} library {f['new_name']}, Read only to start"
                       + (f", at {f['new_url']} (its key goes in {f['new_key_env']}, saved on Settings → Keys)"
                          if f.get("new_url") else "") + ".")
        elif s == "instance_remove":
            add("lib", f"{f['instance']}, the first start's example, is left out: you don't use it.")
        elif s == "general":
            for k, v in sorted(f.items()):
                if k.startswith("url_"):
                    # a library already in the config given a new address on step 2: said as the change it is
                    was = str((insts.get(k[4:]) or {}).get("url") or "").rstrip("/")
                    add("addr", f"{k[4:]} address: {was} → {v}.", {"lib": k[4:], "old": was, "new": v})
                elif k.startswith("mode_"):
                    mode = ("tiered", v[7:]) if v.startswith("tiered:") else (v, None)
                    later = " (nothing is changed in it until you review a plan and press Apply on Changes)."
                    pk = v[6:] if v in ("addon:uhd", "addon:anime") else None
                    add("mode", f"{k[5:]}: " + (f"Managed{later}" if v.startswith(
                                                    "tiered:") else
                                                f"{KIND_WORDS[pk]}{later[:-1]} " + " ".join(kind_caveats(
                                                    pk, (insts.get(k[5:]) or {}).get("app") or next(
                                                        (a for x, a, _h in wizard_libraries(draft, cfg) if x == k[5:]),
                                                        None))) if pk else
                                                "Language guards only: its own formats and scores stay, only the "
                                                "language guards are added" + later if v == "addon" else "Read only."),
                        (k[5:],) + mode)
                elif k.startswith("lgshown~"):
                    n = k.split("~", 1)[1]
                    wm = ((draft.get("libs") or {}).get(n) or {}).get("mode") or lib_kind(insts.get(n) or {})
                    blocks = bool(((insts.get(n) or {}).get("features") or {}).get("language_blocks")) \
                        if isinstance((insts.get(n) or {}).get("features"), dict) else True
                    add("lib", f"{n}: language guards " + ("on (foreign dubs blocked)." if f.get(f"lg~{n}") else
                                                           "off (dubbed and dual-audio releases allowed).")
                        + (" " + addon_off_words(blocks) if wm == "addon" and not f.get(f"lg~{n}") else ""))
                elif k.startswith("vkshown~"):
                    n = k.split("~", 1)[1]
                    vs = [v2 for k2, v2 in sorted(f.items()) if k2.startswith(f"vk~{n}~")]
                    add("lib", f"{n}: Keep this copy is offered (styles: {', '.join(vs)}). A title moves "
                               "only when you stage it.")
                elif k.startswith("files_"):
                    n = k[6:]
                    app = (insts.get(n) or {}).get("app") or next(
                        (a for x, a, _h in wizard_libraries(draft, cfg) if x == n), "radarr")
                    add("lib", f"{n}: Smallest files. " + " ".join(small_files_what(app)))
                elif k.startswith("llshown~") and not f.get(f"ll~{k.split('~', 1)[1]}"):
                    add("lib", f"{k.split('~', 1)[1]}: titles with lossless audio stay in their profile (no "
                               "Lossless style).")
                elif k.startswith("spshown~"):
                    n = k.split("~", 1)[1]
                    names = [v2 for k2, v2 in sorted(f.items()) if k2.startswith(f"spk~{n}~")]
                    wm = ((draft.get("libs") or {}).get(n) or {}).get("mode") or lib_kind(insts.get(n) or {})
                    what = {"addon": "the language guards are added to", "uhd": "the 4K pack's formats are scored in",
                            "anime": "the anime pack's formats are scored in"}.get(
                        wm, "Optimizearr's formats and scores (x265 first) go in")
                    add("lib", f"{n}: {what} the quality profile{'s' if len(names) != 1 else ''} "
                               + (", ".join(names) if names else "(none)")
                               + (". Its own formats and scores stay." if wm in ("addon", "uhd", "anime") else "."))
                elif k == "conn_host":
                    add("lib", f"The server's address: {v} (the libraries and apps are read there; the keys come "
                               "from each app's appdata folder).")
                elif k == "seeded_done":
                    add("other", "The first-start note in the config is cleared.")
        elif s == "integration" and f["block"] == "queue_clean":
            add("tracker", "Private trackers kept seeding: " + ", ".join(draft.get("tracker_list") or []) + ".")
        elif s == "integration" and wiz_addr_editable(f["block"], cfg):
            # an app already in the config, given a new address on step 5 (1.0.5, J3)
            old = str(cfg[f["block"]].get("url") or "").rstrip("/")
            add("addr", f"{INTEGRATION_EDITORS[f['block']][0]} address: {old} → {f['url']}.",
                {"block": f["block"], "old": old, "new": f["url"]})
        elif s == "integration":
            add("app", f"{INTEGRATION_EDITORS[f['block']][0]} at {f['url']}.", {"block": f["block"], "url": f["url"]})
        elif s == "integration_many":
            ks = sorted((k for k in f if k.startswith("url~")), key=lambda k: int(k[4:]))
            urls = [f[k] for k in ks]
            serves = [[x for x in str(f.get("libs~" + k[4:], "")).split(",") if x] for k in ks]
            base = DEFAULT_KEY_ENV.get(f["block"], "X_API_KEY")[:-len("_API_KEY")]
            add("app", f"{INTEGRATION_EDITORS[f['block']][0]}: " + "; ".join(
                f"{u} (key in {base}{'' if k == 0 else k + 1}_API_KEY; serves "
                f"{', '.join(serves[k]) if serves[k] else 'no library yet'})" for k, u in enumerate(urls))
                + ". Keys go on Settings → Keys.", {"block": f["block"], "urls": urls, "serves": serves})
        elif s == "job_on":
            add("report", f"Turn on the {job_label(f['job'])[0]} report (only reads).", job_label(f["job"])[0])
    if wizard_notes_no_trackers(draft, noted):
        add("tracker", "No private trackers (noted for Setup; nothing in the config changes).")
    if draft.get("files") == "keep" and out:
        add("stay", "Keeping a big x264 file is set per title (Stage: Keep this copy, once the library is Managed): "
                   "no file moves by itself. Lossless audio has its own tick box on step 3.")
    if draft.get("preset") in WIZ_PRESET_KEYS and out:
        add("stay", "Started from the preset " + dict((k, n) for k, n, _w in WIZ_PRESETS)[draft["preset"]]
            + " (step 3).")
    for n, app, here in wizard_libraries(draft, cfg) if out else ():     # notes only beside a real change
        if here and n in insts and lib_kind(insts[n]) is None:
            add("stay", f"{n} stays {inst_mode_words(insts[n])} (set in the config file).")
        # a variant the config turns on moves titles to a copy of their profile: said before Save, not after
        want = ((draft.get("libs") or {}).get(n) or {}).get("mode") or (insts.get(n) or {}).get("mode")
        # Keep / Efficient move only titles you list; the Lossless copy (step 3's tick box) moves titles itself
        ll = wizard_lossless(n, app, here, draft, cfg) if want == "tiered" else None
        if ll and ll[1]:
            # a note under Stays as it is only when Save changes nothing about it: the library is in the config, its
            # mode there is Managed already, and its own features block (not the example's defaults) lists Lossless.
            # A Lossless copy Save adds, or one that starts to move titles because Save makes the library Managed, is
            # a change
            mine = insts.get(n) if here else None
            same = (isinstance(mine, dict) and mine.get("mode") == "tiered"
                    and "Lossless" in _wiz_variants(mine.get("features")))
            add("stay" if same else "lib",
                lossless_line(n, ((draft.get("libs") or {}).get(n) or {}).get("profiles") or []))
    return out


WIZ_MODE_ORDER = ("tiered", "uhd", "anime", "addon", "protect")
WIZ_NAMES_SHOWN = 4


# a Language guards only format -> its score in data/tiers.json (what Review says each one does)
ADDON_SCORE_KEYS = {"Foreign dub (RU/UA)": "foreign_block", "Dual audio (extra language)": "dual_extra_addon",
                    "Dual audio (English title)": "dual_english", "Not original language": "not_original",
                    "Polish voice-over (block)": "polish_block", "Language code tag (not original)": "lang_code_block",
                    "AI dub (block)": "ai_dub_block"}
# download clients whose login, if they ask for one, is set on their card after Save (qBittorrent's on step 5)
WIZ_LOGIN_CARD = ("transmission", "deluge", "nzbget", "rtorrent")
# where those apps' login goes: step 5 has no field for it, picked or not
WIZ_LOGIN_LATER = ("No key. A login, if its web UI asks for one, goes on its card on <a href='/settings?tab=integrations'>"
                   "Settings → Integrations</a> after Save.")


def addon_writes_words(n, inst, usage=None):
    """what Language guards only writes in library n (its config block after Save), exactly: the formats by name,
    their scores (-10000 refuses a release), the profiles they go in (named, and every profile already scored)"""
    inst = inst if isinstance(inst, dict) else {}
    feats = inst.get("features") if isinstance(inst.get("features"), dict) else {}
    guards = feats.get("language_guards") is not False
    names = (list(arrtool.ADDON_LANGUAGE) if guards else []) + \
        (list(arrtool.ADDON_LANGUAGE_BLOCKS) if feats.get("language_blocks") else [])
    if not names:
        return f"{n}: " + addon_off_words(False)
    sc = tiers_data().get("scores") or {}
    ov = inst.get("score_overrides") if isinstance(inst.get("score_overrides"), dict) else {}
    score = {x: _int(ov.get(ADDON_SCORE_KEYS[x], sc.get(ADDON_SCORE_KEYS[x], 0))) for x in names}
    refused = [x for x in names if score[x] <= -10000]
    lower = [f"{x} scores {score[x]}" for x in names if -10000 < score[x] < 0]
    named = [str(p) for p in inst.get("score_profiles") or [] if isinstance(p, str)]
    u = ((usage or {}).get("libraries") or {}).get(n) if isinstance(usage, dict) else None
    if isinstance(u, dict) and isinstance(u.get("profiles"), list):
        more = [p["name"] for p in u["profiles"] if isinstance(p, dict) and _int(p.get("scored"))
                and p.get("name") not in named]
        also = f", and in {', '.join(more[:6])} (already scored)" if more else ""
    else:
        also = ", and in every profile that already has format scores"
    return (f"{n}: adds {plural(len(names), 'language format')} ({', '.join(names)}) and scores them in "
            + (", ".join(named) if named else "no profile named yet") + also + ": "
            + (f"{len(refused)} refuse a release outright (-10000)" if refused else "")
            + ("; " if refused and lower else "") + "; ".join(lower)
            + ". Its own formats and scores are not touched.")


def wizard_groups(draft, cfg, noted=False, saved_envs=(), usage=None, asked=()):
    """what Save changes, grouped for Review and the confirm page (one builder, so the two never differ):
    {"modes": [(mode words, [library])] (every library's mode after Save, when a mode changes), "libs": [sentence],
    "caveats": [sentence] (what each new type does to the library's own formats, and the tools to stop first),
    "apps": [{app, url, env, envs, saved, login}], "trackers": [sentence], "reports": [report name],
    "other": [sentence], "was": [sentence] (a type, profile or tracker the config has now and Save changes or takes
    out)}. saved_envs: the key variables that already have a key (saved on the page, on step 5, or
    set on the container); usage: the last Read the profiles (the formats a library already scores); asked: the
    download clients known to ask for a login (their optional login is then said as needed)"""
    cfg = cfg or {}
    items = wizard_word_items(draft, cfg, noted)
    g = {"modes": [], "libs": [], "caveats": [], "apps": [], "addrs": [], "trackers": [], "reports": [], "other": [],
         "stay": [], "was": []}
    try:
        new, _forms, err = wizard_preview(draft, cfg)
    except Exception:                                   # noqa: BLE001  the groups then say less
        new, err = cfg, True
    if any(x[0] == "mode" for x in items):
        by = collections.OrderedDict()
        for n, i in sorted(_wiz_insts(new if not err else cfg).items()):
            by.setdefault(lib_kind(i) or i.get("mode"), []).append(n)
        order = [m for m in WIZ_MODE_ORDER if m in by] + [m for m in by if m not in WIZ_MODE_ORDER]
        g["modes"] = [(KIND_WORDS.get(m) or MODE_WORDS.get(m, str(m)), by[m]) for m in order]
    # what each type a library changes to does to its own formats: said plainly before Save, as the plan will
    once = set()
    for grp, _t, data in items:
        if grp != "mode" or err:
            continue
        n, mode, _lad = data
        inst = ((new or {}).get("instances") or {}).get(n) or {}
        kind = lib_kind(inst) or mode
        if kind == "tiered":
            own = wiz_own_formats(usage, n)
            if own:
                g["caveats"].append(f"{n}: " + own_formats_words(own))
            elif "tiered" not in once:
                once.add("tiered")
                g["caveats"].append("Managed: " + " ".join(KIND_CAVEATS["tiered"]))
        elif kind == "addon":
            g["caveats"].append(addon_writes_words(n, inst, usage))
            if "addon" not in once:
                once.add("addon")
                g["caveats"].append("Language guards only: " + " ".join(KIND_CAVEATS["addon"]))
        elif kind in ("uhd", "anime") and (kind, inst.get("app")) not in once:
            once.add((kind, inst.get("app")))
            g["caveats"].append(f"{KIND_WORDS[kind]}: " + " ".join(kind_caveats(kind, inst.get("app"))))
    # what a setting the config has now loses or turns into: a list of how things end up doesn't show it
    was, now = _wiz_insts(cfg), _wiz_insts(new if not err else cfg)
    for n in sorted(set(was) & set(now)):
        a, b = (lib_kind(x[n]) or x[n].get("mode") for x in (was, now))
        if a != b:
            g["was"].append(f"{n} changes type: " + " → ".join(
                KIND_WORDS.get(m) or MODE_WORDS.get(m, str(m)) for m in (a, b)))
        gone = [str(p) for p in was[n].get("score_profiles") or [] if p not in (now[n].get("score_profiles") or [])]
        if gone:
            g["was"].append(f"{n} stops using the quality profile{'s' if len(gone) != 1 else ''} {', '.join(gone)}")
    kept = [((c or {}).get("queue_clean") or {}).get("keep_in_client_indexers") or [] for c in
            (cfg, new if not err else cfg)]
    gone = [str(t) for t in kept[0] if t not in kept[1]]
    if gone:
        g["was"].append(f"Taken off the private trackers: {', '.join(gone)}")
    slots = arrtool.secret_slots(new if not err else cfg)
    saved = set(saved_envs or ())
    for grp, text, data in items:
        if grp == "lib":
            g["libs"].append(text)
        elif grp == "app":
            name = INTEGRATION_EDITORS[data["block"]][0]
            urls = data.get("urls") or [data["url"]]
            for k, u in enumerate(urls):
                envs = [x["env"] for x in slots if x["kind"] == data["block"] and x["url"] == u]
                sv = data["serves"][k] if data.get("serves") else None
                g["apps"].append({"app": name + (f" {k + 1}" if len(urls) > 1 else ""), "url": u,
                                  "env": envs[0] if envs else None, "envs": envs,
                                  "saved": bool(envs) and all(e in saved for e in envs), "serves": sv,
                                  "login": ("asked" if data["block"] in set(asked or ()) else "step5")
                                  if data["block"] in WIZ_LOGIN_BLOCKS and not envs else
                                  "card" if data["block"] in WIZ_LOGIN_CARD and not envs else None,
                                  "block": data["block"]})
        elif grp == "addr":
            # its key variables (names only) and whether each has a key for the NEW address: a key saved for the old
            # one isn't sent to the new one (arrtool.saved_key_state: "moved"), so it is said as not saved yet
            # (a library's key: step 2 shows its state for the address typed there, in its row)
            b = data.get("block")
            envs = sorted({x["env"] for x in slots if x["kind"] == b}) if b else []
            g["addrs"].append({"app": INTEGRATION_EDITORS[b][0] if b else data["lib"], "block": b,
                               "step": 5 if b else 2, "old": data["old"], "new": data["new"], "envs": envs,
                               "saved": all(e in saved for e in envs)})
        elif grp == "tracker":
            g["trackers"].append(text)
        elif grp == "report":
            g["reports"].append(data)
        elif grp == "other":
            g["other"].append(text)
        elif grp == "stay":
            g["stay"].append(text)
    return g


def _wiz_names(names):
    """library names, the first WIZ_NAMES_SHOWN then "and N more" with the whole list folded under it (HTML)"""
    if len(names) <= WIZ_NAMES_SHOWN:
        return _e(", ".join(names))
    return (_e(", ".join(names[:WIZ_NAMES_SHOWN])) + f" <details class=hmore><summary>and "
            f"{len(names) - WIZ_NAMES_SHOWN} more</summary>{_e(', '.join(names))}</details>")


def wizard_groups_html(g):
    """Review's "What Save changes": a small heading per group (Libraries, Apps to connect, Reports turned on,
    Other), the apps as one table that says once where keys go"""
    out = []
    if g["modes"] or g["libs"]:
        out.append("<h3 class=igrp>Libraries</h3><ul class=wwords>"
                   + "".join(f"<li><b>{_e(m)}</b>: {_wiz_names(ns)}</li>" for m, ns in g["modes"])
                   + "".join(f"<li>{_e(t)}</li>" for t in g["libs"]) + "</ul>")
    if g.get("was"):
        out.append("<h3 class=igrp>Different from now</h3><ul class=wwords>"
                   + "".join(f"<li>{_e(t)}</li>" for t in g["was"]) + "</ul>")
    if g.get("caveats"):
        out.append("<h3 class=igrp>What these types do to your formats</h3><ul class=wwords>"
                   + "".join(f"<li>{_e(t)}</li>" for t in g["caveats"]) + "</ul>")
    if g.get("addrs"):
        out.append("<h3 class=igrp>Addresses</h3><ul class=wwords>" + "".join(
            f"<li><b>{_e(a['app'])}</b> address: {_e(a['old'])} → {_e(a['new'])}"
            + ("" if a["saved"] or not a["envs"] else
               " <span class=mut>(its key: " + " ".join(f"<code>{_e(e)}</code>" for e in a["envs"])
               + f" not saved for the new address yet: <a href='/wizard?step=5#app-{_e(a['block'])}'>step 5</a> or "
               "Settings → Keys after Save)</span>") + "</li>" for a in g["addrs"]) + "</ul>"
            f"<p class=help>{_e(WIZ_ADDR_AFFECTS)}</p>")
    if g["apps"] or g["trackers"]:
        out.append("<h3 class=igrp>Apps to connect</h3>")
        if g["apps"]:
            out.append("<table class='wapps cards'><tr><th>App</th><th>Address</th><th>Key</th></tr>" + "".join(
                f"<tr><td><b>{_e(a['app'])}</b>" + (
                    "" if a.get("serves") is None else
                    f"<div class=mut>serves {_e(', '.join(a['serves']))}</div>" if a["serves"] else
                    "<div class=mut>serves no library yet: its subtitles count for none (tick them on step 5)</div>")
                + f"</td><td data-label=Address>{_e(a['url'])}</td><td data-label=Key>"
                + ("<span class='pill p-ok'>Saved</span>" if a["saved"] else
                   " ".join(f"<code>{_e(e)}</code>" for e in a.get("envs") or [a["env"]]) + " <span class=mut>not "
                   "saved yet</span>" if a["env"] else
                   f"<span class=mut>optional: if {_e(a['app'])} asks for a login, add it on <a "
                   f"href='/wizard?step=5#app-{_e(a['block'])}'>step 5</a></span>" if a.get("login") == "step5" else
                   f"<span class=bad>{_e(a['app'])} asked for a login: add its user name and password on <a "
                   f"href='/wizard?step=5#app-{_e(a['block'])}'>step 5</a></span>" if a.get("login") == "asked" else
                   "<span class=mut>a login, if it asks for one: on its card after Save</span>"
                   if a.get("login") == "card" else "<span class=mut>none needed</span>")
                + "</td></tr>" for a in g["apps"]) + "</table>")
            if any(a["env"] and not a["saved"] for a in g["apps"]):
                out.append("<p class=help>A key not saved yet goes on <a href='/wizard?step=5#apps'>step 5</a> now, or "
                           "on <a href='/settings?tab=keys'>Settings → Keys</a> after Save.</p>")
        out.append("".join(f"<p>{_e(t)}</p>" for t in g["trackers"]))
    if g["reports"]:
        out.append("<h3 class=igrp>Reports turned on (all only read)</h3><p>" + _e(", ".join(g["reports"])) + "</p>")
    if g["other"]:
        out.append("<h3 class=igrp>Other</h3>" + "".join(f"<p class=mut>{_e(t)}</p>" for t in g["other"]))
    if g.get("stay"):
        # notes beside the changes, not changes: the config diff has no line for them
        out.append("<h3 class=igrp>Stays as it is</h3><ul class=wwords>"
                   + "".join(f"<li class=mut>{_e(t)}</li>" for t in g["stay"]) + "</ul>")
    return "".join(out)


def wizard_groups_summary(g):
    """the confirm page's one line per group (the same builder as Review)"""
    out = []
    if g["modes"]:
        out.append("Libraries: " + "; ".join(f"{m}: {', '.join(ns[:WIZ_NAMES_SHOWN])}"
                                             + (f" and {len(ns) - WIZ_NAMES_SHOWN} more" if len(ns) > WIZ_NAMES_SHOWN
                                                else "") for m, ns in g["modes"]))
    elif g["libs"]:
        out.append(f"Libraries: {plural(len(g['libs']), 'change')} (profiles, language guards)")
    elif not any(a.get("step") == 2 for a in g.get("addrs") or ()):
        out.append("Libraries: no change")
    out += g.get("was") or []
    out += g.get("caveats") or []
    if g["apps"]:
        asked = [a["app"] for a in g["apps"] if a.get("login") == "asked"]
        out.append(f"Connects {plural(len(g['apps']), 'app')}: " + ", ".join(a["app"] for a in g["apps"])
                   + "".join(f". {x} asked for a login: add its user name and password on step 5" for x in asked)
                   + (". The keys not saved yet go on Settings → Keys" if any(a["env"] and not a["saved"]
                                                                            for a in g["apps"]) else ""))
    for a in g.get("addrs") or ():
        out.append(f"{a['app']} address: {a['old']} → {a['new']} (the next checks use the new address, and nothing else "
                   "changes" + ("" if a["saved"] or not a["envs"] else
                               ". Its key isn't sent there until it is saved for it") + ")")
    out += g["trackers"]
    if g["reports"]:
        out.append(f"Turns on {plural(len(g['reports']), 'report')} that only {'reads' if len(g['reports']) == 1 else 'read'}: " + ", ".join(g["reports"]))
    return out


WIZ_SAVE_STEPS = ("<ol class=help><li>Optimizearr's own settings are saved in one go. The old file is kept (<a "
                  "href='/settings?tab=general#config-backups'>Settings → General → Config backups</a> rolls it "
                  "back).</li><li>Then it reads your libraries (the Apps check, the library audit and Upgrades) and "
                  "makes a plan. Nothing is sent to an app until you press Apply on Changes.</li></ol>")


# a setting the config leaves out, and what that means where it is known
DIFF_UNSET_WORDS = {"language_guards": "(not set: on)"}


def diff_value_words(key, v):
    """a config diff cell: a missing value in words ("(not set)"), anything else as JSON"""
    if v is None:
        return DIFF_UNSET_WORDS.get(str(key).rsplit(".", 1)[-1], "(not set)")
    return json.dumps(v)[:200]


def wizard_diff(cfg, new):
    """the raw change as rows of dotted paths, old and new values (the support bundle's scrubbing: no address
    paths, keys or host names)"""
    sc = Scrubber()
    rows = []
    for r in _dict_diff(_flat_config(cfg or {}), _flat_config(new or {}), skip=()):
        leaf = r["key"].rsplit(".", 1)[-1]
        hide = lambda v: None if v is None else sc.config({leaf: v})[leaf]  # noqa: E731
        rows.append({"key": arrtool.redact(r["key"]), "old": hide(r["old"]), "new": hide(r["new"])})
    return rows[:CONFIG_DIFF_CAP]


def wizard_auto_open(cfg, state):
    """the wizard opens by itself (Status sends the owner there) on a first run: the config has no Radarr or Sonarr
    library yet, or it is still the one written at the first start (_seeded_by) — until it is saved once, or Not
    now is pressed"""
    state = state or {}
    if state.get("dismissed") or state.get("done_at"):
        return False
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    return bool((cfg or {}).get("_seeded_by")) or \
        not any(config_library(n, i) for n, i in insts.items())


def _wiz_found_libs(found, cfg):
    """[(row, may add, why not)] of a Find libraries answer"""
    insts = _wiz_insts(cfg)
    out = []
    for r in (found or {}).get("found") or [] if isinstance(found, dict) else ():
        if not isinstance(r, dict) or not _wiz_name_ok(r.get("name")):
            continue
        ok, why = found_addable(r, set(insts))
        if r.get("app") not in INSTANCE_APPS:
            # Prowlarr, Lidarr, Readarr: never a library here; said why, as the other rows are
            ok, why = False, f"{APP_NAMES.get(r.get('app'), str(r.get('app') or 'this app'))}: not a library " \
                + ("(connected on step 5)" if r.get("app") == "prowlarr" else
                   f"({FOUND_OTHER.get(r.get('app'), 'only read')})")
        out.append((r, ok, why))
    return out


def wizard_update(step, f, draft, ctx):
    """one step's form -> the new draft (pure; ValueError says what to fix). Only the step's own fields are read,
    each checked; anything a library, app or address list doesn't hold is refused, so the draft never holds a
    value the page didn't offer (and never a key: no step has a field for one)"""
    d = copy.deepcopy(draft or {})
    d["started"] = True
    cfg = ctx.get("cfg") or {}
    insts = _wiz_insts(cfg)
    libs = d.setdefault("libs", {})
    for n, i in insts.items():
        libs.setdefault(n, {"app": i["app"], "add": False, "mode": lib_kind(i), "profiles": [],
                            "profiles_set": False})
    if step == 2:
        if _wiz_static(cfg):
            # new ones are added by hand one at a time (wizard_add_hand); here only the addresses of those in the
            # config (the first start's are examples)
            for n, i in insts.items():
                u = str(f.get(f"url~{n}", "")).strip().rstrip("/")
                if not u or u == str(i.get("url") or "").rstrip("/"):
                    libs[n].pop("url", None)
                    continue
                typed_url_check(f"{n}'s address", u)
                wiz_address_check(f"{n}'s address", u)
                if not _url_ok(u) or len(u) > 200:
                    raise ValueError(f"{n}: an http(s) address such as http://192.168.1.10:7878")
                libs[n]["url"] = u
        else:
            if "host" in f:
                # a local connection's server address (the keys come from appdata; the address doesn't)
                h = str(f.get("host") or "").strip().lower().rstrip(".")
                if h and (len(h) > 253 or not _HOST_RX.match(h)):
                    raise ValueError("server address: a host name or IP address, such as 192.168.1.10")
                if h:
                    d["host"] = h
                else:
                    d.pop("host", None)
            rows = {r["name"]: r for r, ok, _why in _wiz_found_libs(ctx.get("found"), cfg) if ok}
            for k in f:
                if k.startswith("lib~") and f[k] == "on" and k[4:] not in rows:
                    raise ValueError(f"{k[4:][:60]}: not in the last Find libraries answer: press Find libraries again")
            for n, r in rows.items():
                if f.get(f"lib~{n}") == "on":
                    libs[n] = dict(libs.get(n) or {"mode": "protect", "profiles": [], "profiles_set": False},
                                   app=r["app"], add=True)
                elif n in libs and libs[n].get("add"):
                    libs[n]["add"] = False
    elif step == 3:
        if f.get("files") not in WIZ_FILES or (f["files"] == "smallest" and not wiz_presets_offered(cfg)):
            raise ValueError("pick what kind of files you want")
        if f.get("originals") not in ("yes", "no") + (("mixed",) if draft.get("originals") == "mixed" else ()):
            raise ValueError("say whether non-English originals matter")
        d["files"], d["originals"] = f["files"], f["originals"]
        if f.get("llshown") == "1":
            d["lossless"] = f.get("lossless") == "on"
        for n, app, here in wizard_libraries(d, cfg):
            cur = _wiz_cur(insts, n, here)
            if cur not in WIZ_MODES:
                continue
            m = f.get(f"mode~{n}", cur)
            if m not in WIZ_MODES:
                raise ValueError(f"{n}: Read only, Language guards only, Managed, Managed (4K) or Managed (anime)")
            if m != cur:
                why = kind_refusal(n, insts.get(n) or {"app": app}, KIND_MODE[m][0], KIND_MODE[m][1], cfg)
                if why:
                    raise ValueError(why)
            if m == "tiered" and not ((insts.get(n) or {}).get("ladder") or _wiz_ladder(app, cfg)):
                raise ValueError(f"{n}: the config has no ladder for {app}, so it can't be managed from here")
            if m in ("addon", "uhd", "anime") and not _wiz_ladder(app, cfg):
                raise ValueError(f"{n}: the config has no ladder to build the language guards from")
            libs.setdefault(n, {"app": app, "add": False, "profiles": [], "profiles_set": False})["mode"] = m
            if f.get(f"smshown~{n}") == "1":         # 1.2.5: Smallest files, picked library by library
                libs[n]["small"] = f.get(f"sm~{n}") == "on"
    elif step == 4:
        for n, app, here in wizard_libraries(d, cfg):
            if f.get(f"pshown~{n}") != "1":
                continue
            boxes = [str(f[k]) for k in sorted(f, key=lambda k: (len(k), k))
                     if k.startswith(f"pk~{n}~") and re.fullmatch(r"\d{1,2}", k[len(f"pk~{n}~"):])]
            typed = [x.strip() for x in str(f.get(f"ptext~{n}", "")).split(",") if x.strip()]
            names = list(dict.fromkeys(boxes + typed))
            for x in names:
                if not _WIZ_TEXT_RX.match(x):
                    raise ValueError(f"{n}: profile names up to 100 characters")
            if len(names) > 20:
                raise ValueError(f"{n}: at most 20 quality profiles")
            libs.setdefault(n, {"app": app, "add": False, "mode": None})
            libs[n]["profiles"], libs[n]["profiles_set"] = names, True
    elif step == 5:
        found = {a["block"]: a for a in ((ctx.get("detected") or {}).get("apps") or [])
                 if isinstance(a, dict) and a.get("block") in WIZARD_APP_BLOCKS}
        apps, addr = {}, {}
        for b in WIZARD_APP_BLOCKS:
            if wiz_addr_editable(b, cfg):
                # 1.0.5 (J3): an app already in the config: its address may be changed here, checked as a new app's
                # is; Save writes it through the same Settings form (url only). Blank or the same: kept as it is
                typed = str(f.get(f"appurl~{b}", "")).strip().rstrip("/")
                if typed and typed != str(cfg[b].get("url") or "").rstrip("/"):
                    wiz_app_url_check(b, typed)
                    addr[b] = typed
                continue
            if isinstance(cfg.get(b), (dict, list)) and cfg.get(b) or b == "prowlarr" and not _wiz_static(cfg):
                continue      # several servers (each row on its Settings card), or read from appdata (Prowlarr)
            xs = wiz_found_xs(found.get(b), cfg)
            typed = str(f.get(f"appurl~{b}", "")).strip().rstrip("/")
            if typed:
                wiz_app_url_check(b, typed)
            if b in WIZARD_MANY:
                # several servers: a tick box per found address, and a typed one adds one more
                picks, slot = [], {}
                for k in f:
                    if k.startswith(f"appk~{b}~") and f[k] == "on":
                        n_ = k[len(f"appk~{b}~"):]
                        if not re.fullmatch(r"\d", n_) or int(n_) >= len(xs):
                            raise ValueError(f"{b}: pick one of the addresses Look for apps found")
                        picks.append(xs[int(n_)]["address"])
                        slot[xs[int(n_)]["address"]] = n_
                if typed:
                    slot.setdefault(typed, "t")
                picks = list(dict.fromkeys(picks + ([typed] if typed else [])))
                # the libraries each Bazarr serves (its subtitles count for them): ticked, never guessed
                arr_names = {n for n, _a, _h in wizard_libraries(d, cfg)}
                bl = {}
                for u in picks:
                    names = [k.split("~", 2)[2] for k in f if f[k] == "on" and k.startswith(f"bzlib~{slot[u]}~")]
                    if any(x not in arr_names for x in names):
                        raise ValueError(f"{INTEGRATION_EDITORS[b][0]}: tick libraries this wizard lists")
                    if names:
                        bl[u] = sorted(names)
                d["bazarr_libs"] = bl
                if len(picks) > INTEGRATION_MANY_MAX:
                    raise ValueError(f"{INTEGRATION_EDITORS[b][0]}: at most {INTEGRATION_MANY_MAX}")
                if picks:
                    apps[b] = picks if len(picks) > 1 else picks[0]
                continue
            pick = f.get(f"app~{b}", "")
            if pick == "other" or (pick == "" and typed and not xs):
                if not typed:
                    raise ValueError(f"{INTEGRATION_EDITORS[b][0]}: type its address, or pick Not now")
                apps[b] = typed
                continue
            if pick in ("", "skip"):
                continue
            if not re.fullmatch(r"\d", pick) or int(pick) >= len(xs):
                raise ValueError(f"{b}: pick one of the addresses Look for apps found")
            apps[b] = xs[int(pick)]["address"]
        d["apps"] = apps
        d["appaddr"] = addr
        t = f.get("trackers", "")
        if t not in ("", "none", "list"):
            raise ValueError("private trackers: none, or list them")
        names = [x.strip() for x in str(f.get("tracker_list", "")).replace(",", "\n").splitlines() if x.strip()]
        known = [x for x in (ctx or {}).get("indexers") or [] if isinstance(x, str)]
        for k in f:
            if k.startswith("trk~") and f[k] == "on":
                i_ = k[4:]
                # the name shown beside the box: the list is read again here, and one more or one less moves the numbers
                shown = f.get(f"trkn~{i_}")
                if shown is not None and shown not in known:
                    raise ValueError("private trackers: one you ticked isn't among your indexers any more. The list below "
                                     "is new: check the ticks, then press Next")
                if shown is None and (not re.fullmatch(r"\d{1,2}", i_) or int(i_) >= len(known)):
                    raise ValueError("private trackers: tick one of the indexers listed")
                names.insert(0, known[int(i_)] if shown is None else shown)
        if names and t != "none":
            t = "list"                    # something ticked or typed: that's "Yes, these"
        if t == "list":
            if not names:
                raise ValueError("private trackers: list their indexer names, one a line (or pick None)")
            if len(names) > WIZARD_TRACKERS_MAX or not all(_WIZ_TRACKER_RX.match(x) for x in names):
                raise ValueError(f"private trackers: at most {WIZARD_TRACKERS_MAX} names, one a line, each up to 100 "
                                 "characters")
        d["trackers"] = t or None
        d["tracker_list"] = list(dict.fromkeys(names)) if t == "list" else []
    elif step == 6:
        d["jobs"] = [n for n, _need in WIZARD_JOBS if f.get(f"job~{n}") == "on" and turn_on_ok(n)]
    return wizard_clean({"draft": d})["draft"]


def wiz_addr_editable(b, cfg):
    """an app step 5 may give a new address: one already in the config as a single server with an address (several
    servers, a list, are changed row by row on their Settings card)"""
    cur = (cfg or {}).get(b)
    return b in WIZARD_APP_BLOCKS and b in INTEGRATION_EDITORS and isinstance(cur, dict) and bool(cur.get("url")) \
        and not (b == "prowlarr" and not _wiz_static(cfg))


def wizard_readdr(draft, cfg):
    """{block: new address} of the apps in the config that the draft gives a new address (step 5)"""
    return {b: u for b, u in ((draft or {}).get("appaddr") or {}).items()
            if wiz_addr_editable(b, cfg) and u != str(cfg[b].get("url") or "").rstrip("/")}


def wiz_app_url_check(b, typed):
    """step 5's check of one app address, new or changed (ValueError says what to fix): http(s) with a host and no
    user name or password in it (block_url_ok), rTorrent's scgi://host:port too, at most 200 characters, no ? part;
    a download client's address also by arrtool's own rules. Save checks it again with the Settings card's own
    validator (integration_mutation)"""
    name = INTEGRATION_EDITORS[b][0]
    typed_url_check(f"{name}'s address", typed)
    wiz_address_check(f"{name}'s address", typed)
    if not (block_url_ok(b, typed) or b == "rtorrent" and _scgi_url_ok(typed, need_port=False)) or \
            len(typed) > 200 or not (arrtool.WIZARD_URL_RX.match(typed) or
                                     b == "rtorrent" and typed.lower().startswith("scgi://")):
        raise ValueError(f"{name}: an http(s) address such as http://192.168.1.10:{URL_EXAMPLE_PORT.get(b, 8080)}"
                         + (" (or scgi://host:port)" if b == "rtorrent" else "") + ", with no user name or password "
                         "in it")
    if b in DL_CARD_KINDS:
        errs = arrtool.dl_client_conf_errors({b: {"url": typed}})
        if errs:
            raise ValueError(f"{name}: {errs[0]}")


def wizard_add_hand(f, draft, cfg):
    """the static connection's Add by hand in step 2: one library (name, app, address, the NAME of the variable its
    key is in) checked as Settings → Libraries → Add a library checks it"""
    name, app, url = f.get("new_name", "").strip(), f.get("new_app", ""), f.get("new_url", "").strip().rstrip("/")
    env = f.get("new_key_env", "").strip() or default_key_env(name)
    work = copy.deepcopy(cfg or {})
    for m in (draft or {}).get("manual") or []:
        work.setdefault("instances", {})[m["name"]] = {"app": m["app"], "mode": "protect", "api_key_env": m.get("env")}
    wiz_address_check(f"{name}'s address", url)
    instance_add_mutation({"new_name": name, "new_app": app, "new_url": url, "new_key_env": env}, work)
    # one key variable per library: a key typed for this one would replace the one another library or app uses,
    # including an app this draft sets up on step 5 (its block's variable, SAB_API_KEY for SABnzbd)
    why = key_env_taken(wizard_apps_cfg(draft, cfg), env, name, (draft or {}).get("manual") or ())
    if why:
        raise ValueError(why)
    if not arrtool.WIZARD_URL_RX.match(url):
        # the key test runs arrtool with this address (--draft-lib), which takes no ?query and a short path only
        raise ValueError(f"{name}: an address such as http://192.168.1.10:7878, with no ? part and a path of at most "
                         "80 characters")
    d = copy.deepcopy(draft or {})
    d.setdefault("manual", []).append({"name": name, "app": app, "url": url, "env": env})
    d["started"] = True
    return wizard_clean({"draft": d})["draft"]


# ------------------------------------------------------------------------------------- the wizard's pages
# 1.3.0 (X10-4): the wizard's links said that nothing is saved before the last step, but its keys are
WIZ_SAVED_WORDS = "Settings are saved at the last step. An API key is saved as soon as you test or enter it."
WIZARD_OFFER = ("<div class='pline wiz-offer'><p class=mut>New here, or changing the basics? The wizard walks through "
                "libraries, profiles and apps in seven steps. " + WIZ_SAVED_WORDS + "</p><div class=btnrow>"
                + post_form(WIZARD_POST, {"step": "1", "go": "start"}, "Run the setup wizard", "small") + "</div></div>")


# Setup once the first steps are done: the wizard is its tab above, so a line, not a button (J18)
SETUP_WIZARD_LINE = ("<p class='mut wiz-offer'>New here, or changing the basics? The <a href='/wizard'>Setup wizard</a> "
                     "tab walks through libraries, profiles and apps in seven steps. " + WIZ_SAVED_WORDS + "</p>")


WIZARD_OFFER_LEAD = ("<section class=wiz-lead><h2>Start with the wizard</h2><p>Seven short steps: your libraries, "
                     "what you want, profiles and apps. " + WIZ_SAVED_WORDS + "</p>"
                     + post_form(WIZARD_POST, {"step": "1", "go": "start"}, "Run the setup wizard", "pri") +
                     "</section>")


def wiz_unreached(draft, ctx):
    """{library: why} the last Apps check couldn't read, for the libraries still at the address it checked (one
    given a new address on step 2, or a local connection given a new server address, isn't judged by an old read;
    nor is one whose key test on step 2 passed after that check)"""
    cfg = ctx.get("cfg") or {}
    reach = ctx.get("reach") if isinstance(ctx.get("reach"), dict) else {}
    if not reach or (not _wiz_static(cfg) and (draft or {}).get("host")
                     and (draft or {}).get("host") != str(((cfg.get("connection") or {}).get("host")) or "")):
        return {}
    insts = {n: i for n, i in _wiz_insts(cfg).items() if n not in wiz_unused(draft, cfg)}
    typed = wizard_draft_urls(draft, cfg)
    lk = ctx.get("lib_keys") or {}
    at = parse_iso(ctx.get("reach_at"))

    def tested_since(n):
        # Save and test passed on this step after the Apps check: that read is out of date for this library
        k = lk.get(n) or {}
        t = parse_iso(k.get("test_at"))
        return k.get("test") is True and t is not None and at is not None and t > at
    return {n: why for n, why in reach.items()
            if n in insts and typed.get(n, str(insts[n].get("url") or "")) == str(insts[n].get("url") or "")
            and not tested_since(n)}


# step 2's pill by the kind of error: "not reachable" only when it didn't answer; an app that answered says so
WIZ_REACH_PILL = {"down": "not reachable", "timeout": "not reachable", "dns": "not reachable",
                  "key": "key refused", "login": "login refused", "apperror": "answered with an error",
                  "appdb": "answered with an error", "applocked": "answered with an error", "appdisk": "answered with an error"}


# J4: on a static connection's step 2 the fix is in the library's own row (its address field and Save and test),
# not on another page
WIZ_ROW_FIX = {"base": "Press the button under its address to use that one, then paste the key and press Save and test.",
               "key": "Paste the key again in this row and press Save and test.",
               "login": "Paste the key again in this row and press Save and test.",
               "down": "Correct the address in this row, then press Save and test.",
               "timeout": "Correct the address in this row, then press Save and test.",
               "dns": "Correct the address in this row, then press Save and test.",
               "redirect": "Correct the address in this row, then press Save and test.",
               "webpage": "Correct the address in this row, then press Save and test.",
               "notfound": "Correct the address in this row, then press Save and test.",
               "tls": "Correct the address in this row, then press Save and test."}


def wiz_reach_kind(why):
    """the kind of error (ErrorWords.kind: key, login, down, …) of a library the last Apps check couldn't read"""
    ew = error_words(why) if why else None
    return ew.kind if ew else ""


def wiz_reach_html(n, why, row=False):
    """step 2's note on a library the last Apps check couldn't read, with the reason in words; the pill (red: the
    connection is broken, H3) names the kind of error (an app that answered with an error is not called unreachable). row: the library's row has its
    own address and key fields (a static connection), so a wrong address or key is fixed right there"""
    ew = error_words(why, lib=n) if why else None
    if ew and row and ew.kind in WIZ_ROW_FIX:
        ew = ew._replace(fix=_e(WIZ_ROW_FIX[ew.kind]))
    pill = WIZ_REACH_PILL.get(ew.kind if ew else "", "couldn't be read")
    words = error_html(ew) if ew else "<span class=mut>at the last Apps check</span>"
    if "-" in str(n):         # the library's name in the sentence never breaks at its hyphen ("sonarr-" / "anime")
        words = nw_name(words, n)
    return (f"<div class=wreach><span class='pill p-bad'>{_e(pill)}</span> " + words + "</div>")


def nw_name(h, n):
    """html h with each whole-word mention of the name n in its text (not inside a tag or an address) kept on one
    line: a library's name never splits at its hyphen in a sentence"""
    en = re.escape(str(_e(n)))
    parts = re.split(r"(<[^>]*>)", h)
    return "".join(p if p.startswith("<") else
                   re.sub(rf"(?<![\w/=.#-]){en}(?![\w-])", lambda m: f"<span class=nw>{m.group(0)}</span>", p)
                   for p in parts)


def wiz_reach_summary(unreached, tests=False):
    """the line under step 2's libraries when the last Apps check couldn't read some: where the notes come from and
    how to clear them. tests: the rows have Save and test (a static connection), which clears a row's note too"""
    if not unreached:
        return ""
    one = len(unreached) == 1
    how = ((f"Save and test on {'its' if one else 'each'} row, or Check apps again on <a href='/apps'>Apps</a>, reads "
            f"{'it' if one else 'them'} again") if tests else
           f"Check apps again on <a href='/apps'>Apps</a> reads {'it' if one else 'them'} again")
    return ("<section class=warn><p>The last Apps check couldn't read "
            + _e(plural(len(unreached), "library", "libraries"))
            + (": the reason is on its row. Once it is fixed, " if one else
               ": the reason is on each row. Once they are fixed, ") + how + ".</p></section>")


# the wizard's Save waits while Changes holds staged changes: one note in one wording, with its two buttons, said on
# Setup, on step 1 (before the seven steps) and on Review (beside Save, when there is something to save) (J7)
WIZ_STAGED_NOTE = "You have {n} waiting on Changes. The wizard can't save until you apply or discard them."


def wiz_staged_note(n=None, back=None):
    """the staged-changes note: how many changes wait (n: a count; True or None when it isn't known), and Review on
    Changes / Discard staged changes… beside it"""
    k = n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else None
    words = WIZ_STAGED_NOTE.format(n=plural(k, "change") if k else "changes")
    return (f"<section class=warn><p{data_counts(staged=k)}>" + _e(words) + "</p><div class=btnrow><a class='btn small' href='/changes'>"
            "Review on Changes →</a> "
            + post_form("/changes/discard", {"back": back} if back else {}, "Discard staged changes…", "small")   # V3: amber confirm, neutral trigger
            + "</div></section>")


def wiz_warn_steps(draft, ctx):
    """the steps before the current one that aren't really done: 2 while a library has no working key or the last
    Apps check couldn't reach one, 4 while a managed library names no quality profile"""
    out = set()
    lk = ctx.get("lib_keys") or {}
    cfg = ctx.get("cfg") or {}
    if any(k.get("state") in ("unset", "moved") or k.get("test") is False for k in lk.values()) or \
            wizard_host(draft, cfg) == "" or wiz_unreached(draft, ctx):
        out.add(2)
    try:
        new, _forms, err = wizard_preview(draft, cfg)
    except Exception:                                   # noqa: BLE001  the bar is only a hint
        new, err = None, True
    if not err and any(isinstance(i, dict) and i.get("mode") == "tiered" and not i.get("score_profiles")
                       for i in ((new or {}).get("instances") or {}).values()):
        out.add(4)
    return out


def _wiz_progress(i, warn=frozenset()):
    amber = " class=warnst title='not finished yet'"
    lis = "".join(f"<li{' aria-current=step class=cur' if k == i else amber if k < i and k in warn else ' class=done' if k < i else ''}>"
                  + (f"<a href='/wizard?step={k}'><span class=n>{k}</span> {_e(t)}</a>" if k <= i else
                     f"<span class=n>{k}</span> {_e(t)}") + "</li>"
                  for k, (_s, _h, t) in enumerate(WIZARD_STEPS, 1))
    return (f"<p class=wcount>Step {i} of {len(WIZARD_STEPS)}</p><ol class=wsteps aria-label='Setup wizard steps'>"
            f"{lis}</ol>")


def _wt(ctx, name, default=""):
    """a field's value as typed on a step the server refused (ctx "typed"), else default"""
    t = (ctx or {}).get("typed")
    return t[name] if isinstance(t, dict) and isinstance(t.get(name), str) else default


def _wc(ctx, name, default):
    """a tick box as it was on a step the server refused (an unticked box isn't posted), else default"""
    t = (ctx or {}).get("typed")
    return name in t if isinstance(t, dict) and t else default


def _wiz_form(i, inner, next_label="Next", back=True, after=""):
    """one step's form (id wf<i>): its fields, then Back (keeps what is valid) and Next (checks it). after: forms of
    their own (step 5's key slots) shown above Back / Next; the two buttons then belong to the step's form by its id"""
    # Enter in a field presses the form's first button: a copy of Next comes first, out of sight, so it is never
    # a step's other button (Find, Use the suggestions, Show key slots)
    fa = f" form=wf{i}" if after else ""
    # 1.1.2: Back / Next stick to the window's foot (saverow) only on a step with a field to fill: in a form that
    # holds nothing but them (step 1 once a password is set) a sticky row has nowhere to move and sat, pinned, under
    # the phone's bottom bar
    fields = re.search(r"<(?:select|textarea)\b|<input\b(?![^>]*\btype=['\"]?hidden)", (inner or "") + (after or ""))
    nav = (f"<div class='wnav{' saverow' if fields else ''}'>" + (f"<button{fa} name=go value=back>‹ Back</button> " if back else "")
           + f"<button{fa} class=pri name=go value=next>{_e(next_label)} ›</button></div>")
    return (f"<form method=post action='{WIZARD_POST}' class=wform id=wf{i}><input type=hidden name=step value={i}>"
            "<button class=sr name=go value=next tabindex=-1 aria-hidden=true>Next</button>" + f"{inner}"
            + ("</form>" + after + nav if after else nav + "</form>"))


def _wiz_action(i, go, label, cls=""):
    return post_form(WIZARD_POST, {"step": i, "go": go}, label, cls)


# the upgrade search's gate in one sentence: the wizard's step 6, Setup's step and Settings → Schedule say the same
SWEEP_GATE_WORDS = "Setup's last step turns it on, once the plan is applied and the safety checks work"


# every step's footer but the last: what waits for Save and what doesn't (the keys of steps 2 and 5)
WIZ_FOOT = ("Nothing in the config changes until you press Save on the last step, and your apps only when you press "
            # V16: when a key is stored, as the code does it: step 2's Save and test at once, step 5's with Next
            "Apply on Changes after that. A key is stored sooner: on step 2 when you press Save and test, on step 5 "
            "when you press Next.")


def _wiz_page(i, body, msg="", err="", refresh=False, warn=frozenset()):
    top = ""
    if err:
        top += f"<section class=bad id=msg role=alert>{flash_err_html(err)}</section>"
    elif msg:
        top += f"<section class=ok id=msg role=status><p>{_e(msg)}</p></section>"
    # Not now belongs to the step's form when there is one, so it keeps this page's edits as Back does
    tools = (f"<button form=wf{i} class=wquiet name=go value=dismiss>Not now: finish later from Setup</button>"
             if f" id=wf{i}>" in body else
             post_form(WIZARD_POST, {"step": i, "go": "dismiss"}, "Not now: finish later from Setup", "wquiet"))
    foot = "" if i == 7 or "action='/settings/password'" in body else WIZ_FOOT
    if i == 7 and "Done: back to Setup" in body:
        tools = ""                  # J11: Review's own Done already goes back to Setup: one way out, not two
    # one column: the step bar, the boxes, the tables and the buttons share one width; "Not now" sits apart, below a
    # line, as the way out rather than a step button
    return page("Setup wizard", "<div class=wizcol>" + top + _wiz_progress(i, warn)
                + f"<h2 class=wtitle>{_e(WIZARD_STEPS[i - 1][1])}</h2>" + body
                + (f"<p class='mut wfoot'>{foot}</p>" if foot else "")
                + (f"<div class=wout>{tools}</div>" if tools else "") + "</div>",
                refresh=refresh, current="/wizard")


def _wiz_welcome(ctx):
    out = [help_list(
        ["It reads your Radarr and Sonarr and scores releases by encoder quality, x265 first.",
         "It changes Radarr and Sonarr only when you review a plan and press Apply on Changes: this wizard never does.",
         "It never deletes media on its own, unless you later let it remove imported fake episodes. Every other delete is a "
         "button you press, on a confirm page."],
        lead="This wizard sets up the basics in seven short steps, then reads your libraries once to show what "
             "it would change.")]
    if not ctx.get("auth"):
        pw = lambda n, ac: f"<input type=password name={n} autocomplete={ac} required minlength={PASSWORD_MIN}>"  # noqa
        out.append(
            "<section class=warn><h3>First, a password for this page</h3>" + help_list(
                ["This page has no login (“No login on this network” is on), and setup saves keys and settings, so it needs "
                 f"a password first: at least {PASSWORD_MIN} characters. Every page then asks for it, as Radarr and "
                 "Sonarr do.",
                 setup_code_help(ctx.get("setup_code_path"))]) +
            "<form method=post action='/settings/password'><input type=hidden name=next value=wizard>"
            "<label>Setup code <input name=code autocomplete=off required maxlength=40 spellcheck=false></label> "
            f"<label>Password {pw('new', 'new-password')}</label> <label>Again {pw('again', 'new-password')}</label> "
            "<button class=pri>Set password and go on</button></form></section>")
        return "".join(out)
    if ctx.get("staged"):
        out.append(wiz_staged_note(ctx.get("staged_n"), back="/wizard?step=1"))
    out.append("<p><span class='pill p-ok'>done</span> This page has a " +
               ("token (OPTIMIZEARR_TOKEN)." if ctx.get("token") else "password.") + "</p>")
    return "".join(out) + _wiz_form(1, "", back=False)


def _wiz_libraries(draft, ctx):
    cfg = ctx.get("cfg") or {}
    insts = _wiz_insts(cfg)
    out = []
    static = _wiz_static(cfg)
    addr_rows = ""
    man_ = [m for m in draft.get("manual") or [] if isinstance(m, dict) and m.get("name") not in insts] \
        if static else []
    if (insts or man_) and static:
        # one row per library, address and key together: Save and test keeps the address in the draft, saves
        # the key for THAT address and tests it there (the config's address changes only on the last step's Save).
        # A library added by hand below gets its row here at once, with the same key field and the same save
        libs = draft.get("libs") or {}
        lk = ctx.get("lib_keys") or {}
        rows = []

        unreached = wiz_unreached(draft, ctx)

        def base_btn(n, u):
            b = (lk.get(n) or {}).get("base") or {}
            return (f"<div><button class=small name=go value='base~{_e(n)}'>Use {_e(b['to'])}</button></div>"
                    if b and b["from"] == u.strip().rstrip("/") else "")

        def key_cell(n):
            k = lk.get(n) or {}
            if k.get("env"):
                st_ = k.get("state") if k.get("state") != "saved" else \
                    {True: "works", False: "failed"}.get(k.get("test"), "saved")
                # J4: the last Apps check couldn't read this library: a refused key says so in amber, and a key
                # it never got to (no answer, an error of the app's own) has no pill: "saved" in green would
                # read as fine
                kind_ = wiz_reach_kind(unreached[n]) if n in unreached and st_ == "saved" else ""
                st_ = "refused" if kind_ in ("key", "login") else st_
                cls, what = WIZ_KEY_PILL.get(st_)
                pill = "" if kind_ and st_ == "saved" else f"<span class='pill {cls}'>{_e(what)}</span>"
                # the field and its button first, on one line in every row; the key's state under them
                # 1.0.6 M18: a saved key's field says so (it is never shown back), not an empty "paste" prompt
                ph = WIZ_KEY_SAVED_PLACEHOLDER if k.get("state") == "saved" else "paste its API key"
                return (f"<span class=wkf><input type=password name='key~{_e(n)}' "
                        f"autocomplete=off aria-label='{_e(n)} API key' placeholder='{_e(ph)}'> "
                        f"<button name=go value='key~{_e(n)}'>Save and test</button></span>"
                        + (f"<div class=wkpill>{pill}</div>" if pill else ""))
            return ("<span class=mut>no key slot: this library's block in /config/instances.json names no key "
                    "variable (<code>api_key_env</code>), so the page can't hold its key</span>")
        gone = wiz_unused(draft, cfg)
        for n, i in insts.items():                       # the config's order
            if n in gone:
                rows.append(f"<tr><td class=nw>{_e(n)}</td><td data-label=App>{_e(APP_NAMES.get(i['app'], i['app']))}</td>"
                            "<td data-label=Address><span class=mut>left out: you don't use it</span></td>"
                            f"<td data-label='API key'><button class=small name=go value='reuse~{_e(n)}'>Use it after all"
                            "</button></td></tr>")
                continue
            u = _wt(ctx, f"url~{n}", (libs.get(n) or {}).get("url") or str(i.get("url") or ""))
            ex = wiz_example_url(u)
            key = key_cell(n)
            rows.append(f"<tr><td class=nw>{_e(n)}</td><td data-label=App>{_e(APP_NAMES.get(i['app'], i['app']))}</td><td data-label=Address><input "
                        f"name='url~{_e(n)}' value='{_e(u)}' maxlength=200 aria-label='{_e(n)} address'>"
                        # 6.2: the example under an empty field, never gray text in it that reads as an address
                        + ("" if u else f"<span class=fhelp>e.g. http://192.168.1.10:"
                                        f"{WIZ_APP_PORT.get(i['app'], 7878)}</span>")
                        + (" <span class='pill p-find'>same as the example: check it</span>" if ex else "")
                        + base_btn(n, u)
                        + (f"<div><button class=small name=go value='unuse~{_e(n)}' aria-label='I don&#39;t use {_e(n)}'>"
                           "I don't use this one</button></div>" if ex and wiz_may_unuse(cfg, n) else "")
                        + (wiz_reach_html(n, unreached[n], row=True) if n in unreached else "")
                        + f"</td><td class=wkey data-label='API key'>{key}</td></tr>")
        for m in man_:                                   # added by hand: its address is the one typed below
            rows.append(f"<tr><td>{_e(m['name'])} <span class='pill p-find'>added here</span></td><td data-label=App>"
                        f"{_e(APP_NAMES.get(m['app'], m['app']))}</td><td data-label=Address>{_e(m['url'])}{base_btn(m['name'], m['url'])}</td>"
                        f"<td class=wkey data-label='API key'>{key_cell(m['name'])}</td></tr>")
        addr_rows = ("<table class='wlibs cards'><tr><th>Library</th><th>App</th><th>Address</th>"
                     "<th>API key</th></tr>" + "".join(rows) + "</table>" + wiz_reach_summary(unreached, True)
                     + help_list(
                         [Html("Type each address: <code>http://radarr:7878</code> is right only when Radarr and Sonarr share "
                               "a Docker network with this container."),
                          "Paste its API key (in Radarr/Sonarr: Settings → General → API Key) and press Save and test: the "
                          "key is tested at the address you typed, at once. Next saves and tests a key you typed too.",
                          # 1.0.6 L2: the key store by what it is; its file name on hover, not in the sentence
                          Html("A key is saved in this page's <span title='secrets.json, next to the config'>key "
                               "store</span> for that address and never shown again. The address itself is saved "
                               "with the rest on the last step."),
                          Html("Only have one of these apps? Every check waits for the other's key, so "
                               + ("press <b>I don't use this one</b> in its row. Save then leaves it out."
                                  if any(wiz_may_unuse(cfg, n) for n in insts) else
                                  "take the one you don't use out: Remove… on <a href='/settings?tab=libraries'>Settings → "
                                  "Libraries</a> (it asks first)."))]))
    elif insts:
        # the last Apps check's reach per library: an amber note with the reason, beside its type
        unreached = wiz_unreached(draft, ctx)
        out.append("<h3>In the config now</h3><table><tr><th>Library</th><th>App</th><th>Type</th></tr>" + "".join(
            f"<tr><td>{_e(n)}</td><td>{_e(i['app'])}</td><td>{_e(mode_words(i.get('mode'), i.get('ladder')))}"
            + (wiz_reach_html(n, unreached[n]) if n in unreached else "") + "</td></tr>"
            for n, i in sorted(insts.items())) + "</table>"
            + wiz_reach_summary(unreached)
            + "<p class=help>To take one out, use Remove… on "
            "<a href='/settings?tab=libraries'>Settings → Libraries</a> (it asks first).</p>")
    if static:
        out.append("<section class=info><p>" + conn_static_html("libraries", "add each library by hand below") + "</p></section>")
        # the libraries first, then adding another, then Back / Next (the step's buttons come last, below "Add one by
        # hand": its own forms sit between, outside the step's form)
        extra = []
        man = (draft.get("manual") or [])
        gone = [x for x in draft.get("dropped") or [] if isinstance(x, dict)]
        if gone:
            extra.append("<div class=warn><p><b>Taken out of the libraries added here:</b></p><ul>" + "".join(
                f"<li>{_e(x['name'])}: its key row <code>{_e(x['env'])}</code> is already "
                + (f"the row of {_e(x['by'])}, added here above it" if x.get("by") else
                   f"read by {_e(arrtool.key_env_user(cfg, x['env']) or 'another part of the config')}")
                + ". One variable holds one key, so a key saved for it would replace the other one's.</li>"
                for x in gone) + "</ul><p class=help>Add it again below with another name for its key row "
                "(Optional: key name). Nothing was saved for it.</p></div>")
        if man:
            extra.append("<h3>Added here</h3><ul>" + "".join(
                f"<li>{_e(m['name'])} ({_e(m['app'])}) at {_e(m['url'])}, its key saved as <code>{_e(m['env'])}</code> "
                "(its key field is in its row above) "
                + post_form(WIZARD_POST, {"step": 2, "go": "drop", "name": m["name"]}, "Take out", "small")
                + "</li>" for m in man) + "</ul>")
        extra.append(
            "<h3>Add one by hand</h3>"
            f"<form method=post action='{WIZARD_POST}' class=lfl><input type=hidden name=step value=2>"
            "<input type=hidden name=go value=addhand><label>Name <input name=new_name maxlength=60 required>"
            "<span class=fhelp>e.g. radarr-4k</span></label> <label>App <select name=new_app><option value=radarr>"
            "Radarr</option><option value=sonarr>Sonarr</option></select></label> <label>Address <input name=new_url "
            "maxlength=200 required><span class=fhelp>e.g. http://192.168.1.10:7878</span></label> "
            "<details class='hmore flat waddmore'><summary>Optional: key name</summary><label>Key name <input "
            "name=new_key_env maxlength=60><span class=fhelp>Only a label, e.g. RADARR4K_API_KEY. Blank: made "
            "from the library's name. Never the key itself.</span></label></details>"
            "<div class=btnrow><button>Add</button></div></form>"
            "<p class=help>Once it is added, its row appears in the table above with a field for its API key: paste "
            "the key there, then Save and test.</p>")
        out.append(_wiz_form(2, addr_rows, after="".join(extra)))
        return "".join(out)
    found = ctx.get("found")
    host = wizard_host(draft, cfg)
    body = [_wiz_host_field(draft, ctx)]
    # Find is a button of the step's own form, so a server address typed above goes with it
    body.append("<div class=findpanel><h3>Find libraries on this server</h3><p class=help>Looks in the appdata share "
                "for every Radarr and Sonarr and asks each for its version"
                + (" at the server's address" if host or "host" in body[0] else "") + ". It only reads.</p>"
                f"<button name=go value=find>{'Find libraries' if not found else 'Find again'}</button></div>")
    rows = _wiz_found_libs(found, cfg)
    libs = draft.get("libs") or {}
    if found and not rows:
        err = str(found.get("error") or "")
        body.append("<p class='mut emptyl'>Nothing found" + (
            f": {_e(WIZ_NO_HOST)} (above), then Find again." if not host and "connection.host" in err else
            f": {_e(err)}" if err else ".") + "</p>")
    if rows:
        body.append("<table><tr><th>add</th><th>library</th><th>app</th><th>version</th><th>answers</th></tr>")
        for r, ok, why in rows:
            n = r["name"]
            err = str(r.get("error") or "")
            # the key comes from the folder's config.xml: a library that doesn't answer is about the address (or an
            # old key in an archived folder), not a key to paste
            key = ("<span class='pill p-ok'>yes</span>" if r.get("answering") else
                   # red: a connection that fails is broken (H3), as on the rows below
                   ("<span class='pill p-bad'>key refused</span>" if _ERR_KEY_RX.search(err) else
                    "<span class='pill p-bad'>no answer</span>")
                   + (f" <span class=mut>at {_e(r.get('address'))}</span>" if r.get("address") else "")
                   + f"<div class=mut>{_e(friendly_error(err))}</div>")
            if ok:
                tick = (f"<input type=checkbox name='lib~{_e(n)}' aria-label='Add {_e(n)}'"
                        f"{' checked' if _wc(ctx, f'lib~{n}', (libs.get(n) or {}).get('add')) else ''}>")
                note = "<div class=mut>stays untouched unless you add it</div>"
            else:
                tick = "<span class=mut>–</span>"
                note = f"<div class=mut>{_e(why)}</div>"
            body.append(f"<tr><td>{tick}</td><td>{_e(n)}{note}</td><td>{_e(r.get('app') or '?')}</td>"
                        f"<td>{_e(r.get('version') or '')}</td><td>{key}</td></tr>")
        body.append("</table><p class=help>Added libraries start Read only. The next step says which ones to "
                    "manage.</p>")
    elif not found:
        body.append("<p class=mut>Press Find libraries to see what this server has.</p>")
    return "".join(out) + _wiz_form(2, "".join(body))


def _wiz_host_field(draft, ctx):
    """step 2 of a local connection without a server address in the config (or with one typed here): the address
    field. The keys come from each arr's appdata folder; only the address is missing"""
    cfg = ctx.get("cfg") or {}
    cur = str(((cfg.get("connection") or {}).get("host")) or "")
    typed = (draft or {}).get("host") or ""
    if cur and not typed:
        return ""
    hint = ctx.get("host_hint") or ""
    val = _wt(ctx, "host", typed or hint)
    lead = ("<section class=warn id=host><h3>The server's address</h3><p>This container reads each app's key from "
            "its appdata folder, so there is no key to paste. What it needs is the address Radarr and Sonarr answer at: "
            "without it nothing can be read (step 4's profiles and step 5's apps wait for it).</p>"
            if not typed else "<section class=info id=host><h3>The server's address</h3>")
    note = (f"<p class=mut>{_e(hint)} was found automatically: Radarr and Sonarr answered there from this container. The "
            "server's LAN address (e.g. 192.168.1.10) works too.</p>" if hint and not typed else
            "<p class=mut>The server's LAN address, which Radarr and Sonarr's ports are published on, e.g. 192.168.1.10.</p>")
    return (lead + f"<label>Server address <input name=host value='{_e(val)}' maxlength=253 spellcheck=false "
            "aria-label='Server address'></label>" + note +
            "<p class=help>Saved with the rest on the last step (as connection.host; Settings → General → Connection "
            "changes it later).</p></section>")


WIZ_APP_PORT = {"radarr": 7878, "sonarr": 8989}         # the usual port, for step 2's address example
WIZ_EXAMPLE_HOSTS = ("radarr", "sonarr", "host")      # Docker-network names only: a LAN address can be the real one
# step 2's key pill per library: the key's state for the address typed there, and its last test
WIZ_KEY_PILL = {"env": ("p-ok", "from the container's variable"), "works": ("p-ok", "saved, works"),
                "failed": ("p-bad", "saved, test failed"), "saved": ("p-ok", "saved"),
                "refused": ("p-bad", "saved, refused"),
                "moved": ("p-warn", "saved for another address: save it again"), "unset": ("p-warn", "needed")}


def wizard_draft_urls(draft, cfg):
    """{library: address} typed on the wizard's step 2 for libraries already in the config (only those differ)"""
    insts = _wiz_insts(cfg)
    return {n: v["url"] for n, v in ((draft or {}).get("libs") or {}).items()
            if n in insts and isinstance(v, dict) and isinstance(v.get("url"), str) and v["url"]}


def wizard_cfg(cfg, urls, manual=None):
    """the config as it reads with the wizard's typed addresses, and with manual (step 2's hand-added libraries, from
    the draft) as the Read only libraries the last step's Save will add (a copy; nothing is written)"""
    if not urls and not manual:
        return cfg
    c = copy.deepcopy(cfg or {})
    for n, u in (urls or {}).items():
        if isinstance((c.get("instances") or {}).get(n), dict):
            c["instances"][n]["url"] = u
    for m in manual or ():
        if isinstance(m, dict) and m.get("name") not in (c.get("instances") or {}):
            c.setdefault("instances", {})[m["name"]] = {"app": m["app"], "mode": "protect", "url": m["url"],
                                                       "api_key_env": m["env"]}
    return c


def wizard_use_base(name, f, draft, ctx, bases):
    """step 2's "Use http://…/radarr": the address the app named (bases, never the form), put in its row in the draft.
    Pressed by the owner only; the other rows' typed addresses are kept as Next keeps them"""
    b = (bases or {}).get(name)
    man = wizard_manual(draft, ctx.get("cfg") or {}, name)
    if not b or not (man or name in _wiz_insts(ctx.get("cfg") or {})):
        raise ValueError("no address to use for that library: press Save and test in its row")
    d = wizard_update(2, dict(f, **({} if man else {f"url~{name}": b["to"]})), draft, ctx)
    if man:
        d["manual"] = [dict(m, url=b["to"]) if m["name"] == name else m for m in d.get("manual") or []]
    return d


def wizard_manual(draft, cfg, name):
    """step 2's hand-added library by that name (the draft's own entry), when the config doesn't have it yet"""
    if name in _wiz_insts(cfg):
        return None
    return next((m for m in (draft or {}).get("manual") or [] if isinstance(m, dict) and m.get("name") == name), None)


def draft_lib_args(m):
    """arrtool test-key's --draft-lib NAME=APP=VARIABLE=URL for one hand-added library (checked again in arrtool)"""
    if not isinstance(m, dict):
        return []
    parts = [str(m.get(k) or "") for k in ("name", "app", "env", "url")]
    if not (arrtool.INSTANCE_NAME_RX.match(parts[0]) and parts[1] in ("radarr", "sonarr")
            and arrtool._ENV_NAME.match(parts[2]) and arrtool.WIZARD_URL_RX.match(parts[3])):
        return []
    return ["--draft-lib", "=".join(parts)]


def draft_url_args(urls):
    """arrtool's --url NAME=URL for each typed address (names and addresses checked again here and in arrtool)"""
    out = []
    for n, u in sorted((urls or {}).items()):
        if isinstance(n, str) and isinstance(u, str) and arrtool.INSTANCE_NAME_RX.match(n) and \
                arrtool.WIZARD_URL_RX.match(u):
            out += ["--url", f"{n}={u}"]
    return out


def host_args(host):
    """arrtool's --host H for the wizard's typed server address (checked again here and in arrtool), or []"""
    return ["--host", host] if isinstance(host, str) and _HOST_RX.match(host) else []


def wizard_host(draft, cfg):
    """the server address the wizard reads a local connection at: the one typed on step 2, else the config's.
    "" when there is none yet; None for a static connection (each library has its own address)"""
    if _wiz_static(cfg):
        return None
    h = (draft or {}).get("host")
    return h if isinstance(h, str) and h else str(((cfg or {}).get("connection") or {}).get("host") or "")


def wizard_host_arg(draft, cfg):
    """--host for the wizard's reads: only a typed address that differs from the config's (else the config's own)"""
    h = (draft or {}).get("host")
    cur = str(((cfg or {}).get("connection") or {}).get("host") or "")
    return h if not _wiz_static(cfg) and isinstance(h, str) and h and h != cur else None


WIZ_NO_HOST = "Set the server's address on step 2 first"


def wiz_example_url(u):
    """the first start's example address (http://radarr:7878 and the like), not a real one yet"""
    try:
        h = (urllib.parse.urlsplit(str(u or "")).hostname or "").lower()
    except ValueError:
        return False
    return h in WIZ_EXAMPLE_HOSTS


# step 3's Files: the one way, and the Lossless copy (arrtool plan_moves / is_lossless_x264: Radarr, an x264 file
# with a lossless track anywhere in it; the copy scores data/tiers.json variants.Lossless.zero_tiers at 0)
WIZ_FILES = ("small", "keep", "smallest")         # "small" is the first preset's key from before 1.2.5: it stays
WIZ_FILES_LEAD = ("Best encoders, still small.", "The best encoders' x265 files win. A big x264 file stays until "
                                                 "something better comes.")
WIZ_LOSSLESS = ("Keep lossless audio where you have it",
                "Movies whose file is x264 with a lossless audio track (TrueHD, DTS-HD MA, DTS:X, FLAC or PCM: "
                "usually from a Blu-ray) move to a copy of their quality profile, e.g. '1080p · Lossless', where most "
                "x265 groups score nothing: only " + lossless_top_words() + " can still replace them with a smaller "
                "file and lossy audio. A title moves back when its file no longer has such a track. Unticked, they're upgraded "
                "like everything else. Managed Radarr libraries only, not 4K. The plan lists every title it moves.")
# step 3's Languages choice: (label, what it means). What the language guards refuse is a dub (a release tagged with a
# language that isn't the title's original, or a Russian / Ukrainian / MULTi one) and a dual-audio release; a film
# in its own language (Korean audio on a Korean film) is never one of them (arrtool's "Not original language")
WIZ_LANG_NO = ("Mostly English (recommended)",
               "A film or show in another language is still grabbed in its original language, for watching with "
               "subtitles. Dubbed releases are refused and dual-audio ones lose out.",
               "Dubbed means tagged with a language that isn't the original's, or Russian, Ukrainian or MULTi: refused "
               "in Managed and Language guards only libraries. Dual-audio releases (an extra language track) are "
               "refused or score far lower, so one without the extra track wins. A Managed (anime) library keeps them "
               "allowed: the anime pack sets its own. The library's name never decides it.")
WIZ_LANG_YES = ("I want dubs or dual-audio (anime, K\u2011drama…)",     # \u2011: a hyphen that never breaks the line
                "Dubbed and dual-audio releases are allowed, not preferred: they get no extra points, so a better-"
                "scored English copy can replace one. The language guards are off, but these blocks stay: Polish "
                "voice-overs, AI dubs, releases tagged with another language's code and, in Managed libraries, names with ITA, "
                "HIND or UKR right before ENG. Use this when most of what you watch isn't in English, or you want an English dub.",
                "Polish voice-overs, AI dubs and releases tagged "
                "with another language's code stay refused, so a Language guards only library then adds just those "
                "three blocks.")


# 1.1.1 (backlog 37): step 3's presets, the owner's three (2026-12-19). A preset only fills step 3's starting choices
# (Files, Lossless, Languages and, for anime, the libraries whose name says anime) for a NEW setup: a config that is
# still the first start's (_seeded_by) or holds no Radarr/Sonarr yet. It never overwrites an existing config's
# choices, and nothing is saved until Review's Save (its confirm page stays). (key, name, what it sets: lines)
WIZ_PRESETS = (
    ("small", "Best encoders, still small", (
        "The best encoders' x265 files win. Upgrades stop at x265 QxR (3,700 points) for TV, and at 4,100 for "
        "movies, so a QxR movie can still be replaced by its Bluray, Sartre, SEV or Prof. A file there or above is never "
        "replaced.",
        "Movies whose x264 file has lossless audio keep it until one of " + lossless_top_words() + " turns up (their "
        "Lossless style).",
        "Language guards on: a title's own language first, dubbed releases refused.")),
    ("smallest", "Smallest files", (
        "The smallest x265 encodes win, not the best ones: x265 Tier 8 compact first (then MeGusta for TV). Picture quality "
        "goes down.",
        "It goes by release group, not by the size of the file: now and then the new file is bigger.",
        "A good, bigger file you have now can be replaced by a small one, and only the app's Recycle Bin can bring it back.",
        "You pick which Managed libraries get it below. The others keep Best encoders, still small.",
        "No Lossless style: big files with lossless audio are replaced too. Language guards on.")),
    ("keep", "Keep big x264 / lossless", (
        "Movies whose x264 file has lossless audio keep it until one of " + lossless_top_words() + " turns up: lower "
        "x265 ranks never replace it (their Lossless style).",
        "Other x264 files, big ones too, are still replaced by x265 QxR or better, unless you press Keep this copy on "
        "the title: it is offered on every Managed library, and a title you keep is never replaced.",
        "New grabs still follow the ladder (x265 first, until x265 QxR). Language guards on.")),
    ("originals", "Anime / foreign originals", (
        "Language guards on: a title's own language (Japanese, Korean ...) first, dubbed releases refused.",
        "A library whose name says anime becomes Managed (anime): TRaSH's anime groups, dual audio allowed.",
        "In your other Managed libraries a dual-audio release still scores under one with only the original "
        "language.")),
)
WIZ_PRESET_KEYS = tuple(k for k, _n, _w in WIZ_PRESETS)
# 1.3.0 (U1-4): each preset in one sentence for somebody new; what it sets, in the ladder's words, is in the fold under it
WIZ_PRESET_SAID = {
    "small": "Smaller files from careful encoders. Good files are kept.",
    "smallest": "The smallest files win, not the best ones: picture quality goes down, and a good bigger file can be replaced.",
    "keep": "Big movie files with lossless sound stay until one of the best small ones turns up.",
    "originals": "Films and shows in their own language first. Dubbed copies are refused."}
WIZ_FILES_KEEP = ("Keep big x264 and lossless audio.", "Lossless audio stays until one of " + lossless_top_words()
                  + " turns up (its Lossless style). Any other x264 file is replaced by x265 QxR or better unless you "
                  "keep it: Keep this copy is offered on every Managed library for any title you want to keep as it is.")


WIZ_FILES_SMALLEST = ("Smallest files.", "The smallest x265 encodes win in the libraries ticked here, so picture quality goes "
                      "down there. Any other Managed library keeps the best encoders, still small.")


def wiz_small_libs(draft, cfg):
    """the libraries step 3's Smallest files is for: [name]. A new setup's, Managed there, not 4K, and sent
    with its tick on: one step 3 never showed a tick for never gets it"""
    d = draft or {}
    if d.get("files") != "smallest" or not wiz_presets_offered(cfg):
        return []
    insts, libs = _wiz_insts(cfg), d.get("libs") or {}
    return [n for n, app, here in wizard_libraries(d, cfg or {})
            if (libs.get(n) or {}).get("mode", _wiz_cur(insts, n, here)) == "tiered"
            and (libs.get(n) or {}).get("small") is True and app in SMALL_FILES_STOP
            and not library_is_4k(n, insts.get(n) or {"app": app})]


def wiz_small_ticks(draft, cfg, ctx=None):
    """step 3's tick per library for Smallest files. It works without a script: every library that could be Managed has one,
    and it counts only for one that is"""
    insts, libs = _wiz_insts(cfg), draft.get("libs") or {}
    rows = [n for n, app, here in wizard_libraries(draft, cfg) if _wiz_cur(insts, n, here) in WIZ_MODES
            and app in SMALL_FILES_STOP and not library_is_4k(n, insts.get(n) or {"app": app})]
    return ("<p>Use it for:</p>" + "".join(
        f"<input type=hidden name='smshown~{_e(n)}' value=1><label class=wchoice><input type=checkbox name='sm~{_e(n)}' value=on"
        f"{' checked' if _wc(ctx, f'sm~{n}', (libs.get(n) or {}).get('small') is not False) else ''}> <b>{_e(n)}</b></label>" for n in rows)
        + "<p class=help>A tick counts only when the library is Managed above. " + _e(small_files_floor_words())
        + " <a href='/profiles'>Profiles</a> shows it.</p>") if rows else ""


def wiz_presets_offered(cfg):
    """step 3 offers the presets only to a new setup: the first start's config, or one with no Radarr/Sonarr yet"""
    cfg = cfg or {}
    return bool(cfg.get("_seeded_by")) or not _wiz_insts(cfg)


def wizard_apply_preset(draft, cfg, key):
    """the draft with one preset's starting choices filled in (pure; ValueError for a preset that isn't one, or a
    config that isn't new). Files, Lossless and Languages; the anime preset also picks Managed (anime) for each library
    step 3 suggests it for. Every other pick stays as it is"""
    if key not in WIZ_PRESET_KEYS:
        raise ValueError("pick one of the presets")
    if not wiz_presets_offered(cfg):
        raise ValueError("the presets are for a new setup: your config's choices stay as they are")
    d = copy.deepcopy(draft or {})
    d.update(preset=key, files=key if key in WIZ_FILES else "small", lossless=key != "smallest", originals="no", started=True)
    if key == "originals":
        libs = d.setdefault("libs", {})
        for n, app in wiz_anime_libs(d, cfg):
            libs.setdefault(n, {"app": app, "add": False, "profiles": [], "profiles_set": False})["mode"] = "anime"
    return d


def wiz_preset_undid(before, typed, after):
    """what a preset changed of the answers sent with it, in words, and whether step 3 has to be shown again for it: with
    an answer about originals or lossless, or one the owner had just changed. before, typed, after: the draft as it was,
    with the form's answers, and with the preset filled in"""
    now_ = {"files": {"small": "the best encoders, still small", "keep": "big files kept",
                      "smallest": "the smallest files"}, "originals": {"yes": "yes", "no": "no", "mixed": "mixed"},
            "lossless": {True: "on", False: "off"}}
    names = {"files": "what kind of files", "originals": "non-English originals", "lossless": "keep lossless audio"}
    ks = [k for k in names if after.get(k) != typed.get(k)]
    return (", ".join(f"{names[k]} (now {now_[k].get(after.get(k), 'not set')})" for k in ks),
            any(k != "files" or typed.get(k) != (before or {}).get(k) for k in ks))


def wiz_anime_libs(draft, cfg):
    """the libraries step 3 suggests Managed (anime) for (by their name): [(name, app)]. The anime preset sets them;
    with none, that preset is the same as Best encoders, still small and step 3 says so (1.1.1)"""
    out = []
    try:
        for n, app, here in wizard_libraries(draft or {}, cfg or {}):
            sg = wiz_suggest_here(n, app, here, cfg or {})
            if sg and sg[0] == "anime":
                out.append((n, app))
    except Exception:                        # noqa: BLE001  an odd draft: no suggestion, as before
        return []
    return out


# the anime preset's line when no library here is named anime (wiz_anime_libs found none)
WIZ_NO_ANIME = ("No library here is named anime, so this preset is the same as Best encoders, still small. To rank anime "
                "groups, pick Managed (anime) for that library below.")


def wiz_preset_picked(step, f, draft, cfg):
    """1.1.1: the preset step 3's form picked when Next was pressed, when it isn't the one step 3 holds now (the
    draft's preset), else None: Next then fills it in instead of dropping it. 1.1.3 (B3): Best encoders, still small, the one
    ticked at first, counts as picked too while nothing else on the step was: with a library or another answer picked,
    Next goes on with the owner's picks"""
    if step != 3 or not wiz_presets_offered(cfg):
        return None
    k = (f or {}).get("preset")
    cur = (draft or {}).get("preset")
    if k not in WIZ_PRESET_KEYS or k == cur:
        return None
    if k == WIZ_PRESET_KEYS[0] and cur not in WIZ_PRESET_KEYS and \
            (wiz_libs_picked(draft, cfg) or not wiz_first_preset_as_is(draft)):
        return None
    return k


def wiz_libs_picked(draft, cfg):
    """step 3's draft makes a library something other than Read only"""
    libs = (draft or {}).get("libs") or {}
    return any((libs.get(n) or {}).get("mode") not in (None, "protect") for n, _app, _h in wizard_libraries(
        draft or {}, cfg or {}))


def wiz_first_preset_as_is(draft):
    """step 3's other answers are what Best encoders, still small sets (nothing the owner changed would be lost)"""
    d = draft or {}
    return d.get("files") in (None, "", "small") and d.get("lossless") is not False and \
        d.get("originals") in (None, "", "no")


# after a preset is filled in and no library is picked yet: what is still the owner's to do (a preset picks none)
WIZ_STILL_READ_ONLY = ("Every library is still Read only: pick Managed for each one it may change, or leave it "
                       "Read only.")


def wiz_presets_html(draft, cfg):
    """step 3's "Start from a preset" fieldset (a new setup only): each preset with what it sets, and one button that
    fills step 3 in (nothing is saved until Review's Save)"""
    if not wiz_presets_offered(cfg):
        return ""
    cur = draft.get("preset") if draft.get("preset") in WIZ_PRESET_KEYS else "small"
    no_anime = not wiz_anime_libs(draft, cfg)
    opts = "".join(
        f"<label class=wchoice><input type=radio name=preset value={k}{' checked' if k == cur else ''}> <b>{_e(n)}</b>"
        + f"<span class=mut>{_e(WIZ_PRESET_SAID[k])}{' ' + _e(WIZ_NO_ANIME) if k == 'originals' and no_anime else ''}</span></label>"
        + "<details class=hfold><summary>What it sets</summary><ul class=mut>" + "".join(f"<li>{_e(w)}</li>" for w in ws)
        + "</ul></details>" for k, n, ws in WIZ_PRESETS)
    said = (f"<p class=mut>Filled in from <b>{_e(dict((k, n) for k, n, _w in WIZ_PRESETS)[draft['preset']])}</b>. "
            "Change anything below before you press Next.</p>" if draft.get("preset") in WIZ_PRESET_KEYS else "")
    return ("<fieldset class=wpreset><legend>Start from a preset</legend><p class=mut>For a new setup. A preset fills "
            "in the choices below; you can change each one, and nothing is saved until Save on the last step.</p>"
            + said + opts + "<p><button name=go value=preset>Fill in this preset</button></p></fieldset>")


def _wiz_taste(draft, ctx):
    cfg = ctx.get("cfg") or {}
    insts = _wiz_insts(cfg)
    libs = draft.get("libs") or {}
    # small, or (1.1.1: the Keep big x264 / lossless preset) keep: Lossless copies, and Keep offered on every Managed
    # library (a file itself is kept per title, the note below)
    # 1.2.5: smallest: the size-first ranking, for the libraries ticked beside it
    files = draft.get("files") if draft.get("files") in WIZ_FILES else "small"
    if files == "smallest" and not wiz_presets_offered(cfg):
        files = "small"
    lead = {"keep": WIZ_FILES_KEEP, "smallest": WIZ_FILES_SMALLEST}.get(files, WIZ_FILES_LEAD)
    orig = _wt(ctx, "originals", draft.get("originals") or "no")
    radio = lambda name, val, cur, label, why: (  # noqa: E731
        f"<label class=wchoice><input type=radio name={name} value={val}{' checked' if cur == val else ''}> "
        f"<b>{_e(label)}</b><span class=mut>{_e(why)}</span></label>")
    # what each library may be comes first (the one choice that differs per library), then Files, then Languages
    out = [wiz_presets_html(draft, cfg) + "<fieldset><legend>What may Optimizearr change in each library?</legend>",
           "",       # the help line: it depends on what is marked Suggested (below)
           "<div class=ox><table class=wmodes><tr class=whead>"
           "<th>Library</th>" + "".join(f"<th>{_e(h)}</th>" for h, _why in WIZ_PICK_IF) + "</tr>"]
    any_sugg = False
    usage = ctx.get("usage") if isinstance(ctx.get("usage"), dict) else None
    for n, app, here in wizard_libraries(draft, cfg):
        cur = _wiz_cur(insts, n, here)
        if cfg.get("_seeded_by") and cur == "tiered":
            cur = "protect"          # a first-start config: every library starts Read only, whatever it was seeded as
        name_cell = f"<td class=wlib><b>{_e(n)}</b><div class=mut>{_e(APP_NAMES.get(app, app))}</div>" \
                    f"{(ctx.get('facts') or {}).get(n) or ''}</td>"
        if cur not in WIZ_MODES:
            out.append(f"<tr>{name_cell}<td colspan=4 class=mut>{_e(inst_mode_words(insts.get(n)))} (set in "
                       "the config file)</td></tr>")
            continue
        want = (libs.get(n) or {}).get("mode") or cur
        want = _wt(ctx, f"mode~{n}", want) if _wt(ctx, f"mode~{n}", want) in WIZ_MODES else want
        lad = (insts.get(n) or {}).get("ladder") or _wiz_ladder(app, cfg)
        # the ladder a Managed library gets is the config's (the app's usual one); the choice just says Managed
        radio_ = lambda val, label: (f"<label><input type=radio aria-label='{label}: {_e(n)}' name='mode~{_e(n)}' value={val}"  # noqa: E731
                                     f"{' checked' if want == val else ''}> {label}</label>")
        no_lad = "<span class=mut>not offered for this app here</span>"
        sg = wiz_suggest_here(n, app, here, cfg)
        offered = dict(kinds_offered(n, insts.get(n) or {"app": app}))
        four_k = "uhd" in offered
        if offered.get(want) or want not in offered and want != cur:
            want = "protect"           # a grayed type (Managed on 4K) or one this library isn't offered
        any_sugg = any_sugg or bool(sg)
        pill = lambda val: (" <span class='pill p-ok'>Suggested</span>"  # noqa: E731
                            if sg and sg[0] == val else "")
        pk = "uhd" if four_k else "anime"
        out.append(f"<tr>{name_cell}"
                   f"<td data-label='Read only'>{radio_('protect', 'Read only')}{pill('protect')}</td>"
                   f"<td data-label='Language guards only'>"
                   f"{radio_('addon', 'Language guards only') + pill('addon') if _wiz_ladder(app, cfg) else no_lad}</td>"
                   f"<td data-label=Managed>" + (
                       f"<label class=mut><input type=radio aria-label='Managed: {_e(n)}' name='mode~{_e(n)}' "
                       "value=tiered disabled> Managed "
                       f"<span class=wgray>{_e(WIZ_4K_GRAY)}</span></label>"
                       if four_k else radio_('tiered', 'Managed') + pill('tiered') if lad else no_lad) + "</td>"
                   f"<td data-label='{_e(KIND_WORDS[pk])}'>"
                   + (radio_(pk, _e(KIND_WORDS[pk])) + pill(pk) if _wiz_ladder(app, cfg) else no_lad) + "</td></tr>")
        # a 4K row says why it has no Managed, suggested or not (a saved Read only one isn't suggested again)
        # a 4K row's reason is beside its grayed Managed (J9): no second line for it
        notes = [sg[1]] if sg and sg[1] and not four_k else []
        own = wiz_own_formats(usage, n) if cur != "tiered" and not four_k else []
        if own:
            notes.append(own_formats_words(own))
        for t in notes:
            out.append(f"<tr class=wwhy><td></td><td colspan=4 class=mut>{_e(n)}: {_e(t)}</td></tr>")
    n_sg = wiz_suggest_count(draft, cfg) if any_sugg else 0
    out[1] = "<p class=help>" + _e(wiz_taste_lead(n_sg, any_sugg)) + "</p>"
    out.append("</table></div>" + (f"<p><button name=go value=suggest>Use the suggestions and go on ({n_sg})</button> <span class=mut>"
                             f"Sets the {_e(plural(n_sg, 'library', 'libraries'))} marked Suggested; the others keep "
                             "their pick. Then step 4 opens. Nothing is saved until the last step.</span></p>" if n_sg else "")
               # J9: the types explained once, in the fold (what to pick each for, and what it changes)
               + kinds_help() + "</fieldset>")
    # Files: one way, said in a sentence (a lone radio button read as a choice that isn't there)
    out += [f"<fieldset><legend>Files</legend><p class=mut>For Managed libraries.</p>"
            f"<input type=hidden name=files value={files}>"
            f"<p><b>{_e(lead[0])}</b> <span class=mut>{_e(lead[1])}</span></p>"
            f"{wiz_small_ticks(draft, cfg, ctx) if files == 'smallest' else ''}"
            # the Lossless copy is the owner's call, here
            "<input type=hidden name=llshown value=1><label class=wchoice><input type=checkbox name=lossless value=on"
            f"{' checked' if _wc(ctx, 'lossless', draft.get('lossless') is not False) else ''}> "
            f"<b>{_e(WIZ_LOSSLESS[0])}</b><span class=mut>{_e(WIZ_LOSSLESS[1])}</span></label>"
            "<p class=help>Want to keep one particular big file? Later, on <a href='/upgrades'>Upgrades</a> (or Find, "
            "To fix), press <b>Stage: Keep this copy</b> on that title. That works once its library is Managed. A library "
            "that isn't Managed keeps its files as they are, whatever is set here.</p></fieldset>",
            "<fieldset><legend>Languages</legend><p class=mut>For Managed and Language guards only libraries.</p>",
            radio("originals", "no", orig, WIZ_LANG_NO[0], WIZ_LANG_NO[1]),
            radio("originals", "yes", orig, WIZ_LANG_YES[0], WIZ_LANG_YES[1]),
            radio("originals", "mixed", orig, "Leave each library as it is",
                  "Some libraries have the language guards on and some off; Settings → Libraries sets them "
                  "one by one.") if draft.get("originals") == "mixed" else "",
            "<details class=hfold><summary>More</summary>"
            f"<p><b>{_e(WIZ_LANG_NO[0])}</b>: {_e(WIZ_LANG_NO[2])}</p>"
            f"<p><b>{_e(WIZ_LANG_YES[0])}</b>: {_e(WIZ_LANG_YES[2])}</p></details></fieldset>"]
    return _wiz_form(3, "".join(out))


# a 4K library is never Managed: the 1080p ladder's HDR/DV block (-20000) would refuse what a 4K library is for
WIZ_4K_NO_MANAGED = ("4K: the 1080p ladder would block HDR. Use Managed (4K), Language guards only or Read only.")
# step 3's columns: (heading, "Pick this for ..."); the last column is Managed (4K) on a 4K library's row and Managed
# (anime) on any other's
WIZ_PICK_IF = (("Read only", KIND_PICK_IF["protect"]), ("Language guards only", KIND_PICK_IF["addon"]),
               ("Managed", KIND_PICK_IF["tiered"]),
               ("Managed (4K) or (anime)", "a 4K library (TRaSH's 2160p formats: HDR and Dolby Vision ranked) or an "
                                           "anime one (TRaSH's anime group tiers, dual audio allowed)."))
# the formats this tool builds for Language guards only: not the owner's own when its profiles score them
OWN_TOOL_FORMATS = frozenset(arrtool.ADDON_LANGUAGE + arrtool.ADDON_LANGUAGE_BLOCKS)


def wiz_own_formats(usage, n):
    """the formats library n's quality profiles already score, by name, from the last Read the profiles (the
    tool's own language guards left out), or [] when they weren't read"""
    u = ((usage or {}).get("libraries") or {}).get(n) if isinstance(usage, dict) else None
    out = []
    for p in (u or {}).get("profiles") or [] if isinstance(u, dict) else ():
        for x in (p.get("formats") or []) if isinstance(p, dict) and isinstance(p.get("formats"), list) else ():
            if isinstance(x, str) and x and x not in out and x not in OWN_TOOL_FORMATS:
                out.append(x)
    return out


def own_formats_words(own):
    """what Managed does to the formats a library already scores, said plainly (step 3, Review, the Save confirm)"""
    shown = ", ".join(own[:3]) + (f" and {len(own) - 3} more" if len(own) > 3 else "")
    return (f"its profiles already score {plural(len(own), 'format')} of their own ({shown}). They stay. Managed sets "
            "those that do the same job as its own to 0 there, each named in the plan. If Recyclarr or another tool "
            "scores these profiles, turn its scores off first. Language guards only keeps your scores.")
# names that say a library isn't films or series the ladder knows: no suggestion
WIZ_4K_PROFILE = ("This profile is for 4K. Managed's ranks are for 1080p and would refuse every HDR and Dolby Vision "
                  "release in it. Leave it unticked, and keep 4K in a Radarr or Sonarr of its own.")
WIZ_NO_SUGGEST_RX = re.compile(r"(?i)music|concert|sport|audio ?book|podcast|fitness|workout|youtube|home ?video")
WIZ_MAIN_RX = re.compile(r"(?i)(?:[a-z0-9]+[-_])?(radarr|sonarr)\Z")


def wiz_suggest(n, app, inst, cfg):
    """step 3's Suggested choice for a library -> (type, why or "") or None, from its name and config only:
    a 4K library -> Managed (4K) (the 1080p ladder would block HDR); anime -> Managed (anime) (the 1080p ladder and
    its language guards would refuse dual audio and 10-bit); a name that isn't films or series (music, sports...) ->
    none; the primary or plainly named Radarr / Sonarr -> Managed; else none. Never the 1080p ladder for 4K or anime.
    Only a hint: Read only stays picked until the owner picks"""
    inst = inst if isinstance(inst, dict) else {}
    if WIZ_NO_SUGGEST_RX.search(str(n)):
        return None
    if not _wiz_ladder(app, cfg):
        return None                    # every type but Read only builds from a ladder of the config
    if "uhd" in dict(kinds_offered(n, inst)):
        return ("uhd", WIZ_4K_NO_MANAGED[len("4K: "):])
    if _wiz_anime(n):
        return ("anime", "TRaSH's anime group tiers. The 1080p ladder and its language guards would refuse dual "
                         "audio and 10-bit releases")
    if inst.get("primary") or WIZ_MAIN_RX.match(str(n)):
        return ("tiered", "")
    return None


WIZ_TYPICAL = "Managed for your main Radarr and Sonarr, Managed (4K) or (anime) where the name says so"
WIZ_LOOK_ONLY = ("Pick Read only if you only want to look around: it changes nothing, and Settings → Libraries changes it "
                 "later.")


# step 3's lead when no library is marked Suggested: no word about a mark the page doesn't show (J9)
WIZ_TASTE_PLAIN = ("Pick what Optimizearr may change in each library. Not sure? Read only changes nothing. Nothing is "
                   "changed until you review a plan and press Apply on Changes.")
# a 4K library's grayed Managed, said beside it
WIZ_4K_GRAY = "not for 4K: use Managed (4K)"


def wiz_taste_lead(n_sg, any_sugg):
    """step 3's first help line: take the Suggested picks only when Use the suggestions would change one"""
    # 1.3.0 (U1-4): when each of the two is right, in one line; before, the page named both as the safe pick
    if n_sg:
        return (f"Suggested is the usual choice: {WIZ_TYPICAL}. {WIZ_LOOK_ONLY} A library with no Suggested mark keeps its "
                "pick.")
    if any_sugg:
        return "Each library marked Suggested is already on its suggestion. Every library keeps its pick."
    return WIZ_TASTE_PLAIN


def wiz_suggest_here(n, app, here, cfg):
    """step 3's Suggested choice for a library as the wizard offers it: wiz_suggest, but on a config the owner
    already has (not a first-start one) only for a library it doesn't hold yet: a saved type, Read only or Managed,
    was a pick, so a re-run never suggests it away"""
    insts = _wiz_insts(cfg)
    if here and not (cfg or {}).get("_seeded_by"):
        return None
    return wiz_suggest(n, app, insts.get(n) or {"app": app}, cfg)


def wiz_draft_pick(draft, cfg, n, here):
    """a library's type in the draft (step 3's pick): the draft's, else its type now (a first-start config's
    Managed starts Read only, as step 3 shows it)"""
    cur = _wiz_cur(_wiz_insts(cfg), n, here)
    if (cfg or {}).get("_seeded_by") and cur == "tiered":
        cur = "protect"
    return ((draft.get("libs") or {}).get(n) or {}).get("mode") or cur


def wiz_suggest_changes(draft, cfg):
    """[(name, app, suggested type)] Use the suggestions would change: marked Suggested on step 3 and picked
    otherwise in the draft (one already on its suggestion isn't counted: nothing changes for it)"""
    insts = _wiz_insts(cfg)
    out = []
    for n, app, here in wizard_libraries(draft, cfg):
        if _wiz_cur(insts, n, here) not in WIZ_MODES:
            continue
        sg = wiz_suggest_here(n, app, here, cfg)
        if sg and wiz_draft_pick(draft, cfg, n, here) != sg[0]:
            out.append((n, app, sg[0]))
    return out


def wiz_suggest_count(draft, cfg):
    """how many libraries Use the suggestions changes (wiz_suggest_changes)"""
    return len(wiz_suggest_changes(draft, cfg))


def _wiz_profiles(draft, ctx):
    cfg = ctx.get("cfg") or {}
    libs = draft.get("libs") or {}
    usage = ((ctx.get("usage") or {}).get("libraries") or {}) if isinstance(ctx.get("usage"), dict) else {}
    # before Read the profiles there are no tick boxes, only a names field: the words say what is on the page
    out = ["<p class=help>" + ("Tick the quality profiles your titles use: those are the ones a plan scores. The one "
                               "with the most titles is ticked for you when nothing is picked yet." if usage else
                               "Press Read the profiles to list each library's quality profiles, or type the names "
                               "of the ones your titles use below. The profiles named here are the ones a plan "
                               "scores.")
           + "</p>",
           "<div class=findpanel><h3>Read the profiles</h3><p class=help>Asks each library for its quality profiles "
           "and counts the titles on each. It only reads.</p>"
           + (_wiz_action(4, "profiles", "Read the profiles") if not usage else
              _wiz_action(4, "profiles", "Read again")) + "</div>"]
    host_warn = (f"<section class=warn><p>{_e(WIZ_NO_HOST)}: this container reads each library's key from its "
                 "appdata folder, but it doesn't know the address they answer at yet. <a "
                 "href='/wizard?step=2#host'>Step 2: Libraries</a></p></section>"
                 if wizard_host(draft, cfg) == "" else "")
    out.insert(1, host_warn)
    body = []
    ro, small = [], wiz_small_libs(draft, cfg)
    for n, app, here in wizard_libraries(draft, cfg):
        v = libs.get(n) or {}
        ci = _wiz_insts(cfg).get(n) or {}
        mode = v.get("mode") or lib_kind(ci) or ci.get("mode") or "protect"
        if mode == "protect":
            ro.append(n)
            continue
        cur = v.get("profiles") if v.get("profiles_set") else \
            [str(p) for p in ci.get("score_profiles") or []]
        u = usage.get(n) if isinstance(usage.get(n), dict) else None
        profs = [p for p in (u or {}).get("profiles") or [] if isinstance(p, dict) and p.get("name")]
        kind_ = _e(mode_words(*KIND_MODE.get(mode, (mode, None))[:1], ci.get("ladder"),
                              KIND_MODE.get(mode, (mode, None))[1]))
        body.append(f"<fieldset><legend><b>{_e(n)}</b> <span class=mut>· {_e(APP_NAMES.get(app, app))} · {kind_}"
                    f"</span></legend><input type=hidden name='pshown~{_e(n)}' value=1>")
        # the profiles are ticked once they are read, else named in the field below (J16)
        you, ticked = ("you tick here", "ticked or not") if profs else ("you name here", "named or not")
        if mode == "addon":
            body.append("<p class=help>Language guards only: its own formats and scores stay as they are. The "
                        f"language guards are scored in the profiles {you} and in every profile that already "
                        f"has format scores, {ticked}; Upgrades Allowed is left as it is.</p>")
        elif mode in ("uhd", "anime"):
            body.append(f"<p class=help>{_e(KIND_WORDS[mode])}: its own formats, profiles and qualities stay. The "
                        f"pack's formats are scored in the profiles {you} and in every profile that already has "
                        f"format scores, {ticked}; Upgrades Allowed is left as it is (a profile with it off never "
                        "upgrades: turn it on in Radarr/Sonarr if you want upgrades there).</p>")
        if profs:
            # 1.1.3 (U6-01): a 4K profile is never the one ticked for you in a Managed library
            first = next((p for p in profs if not (mode == "tiered" and p.get("uhd"))), None)
            pick = cur or ([first["name"]] if first and _int(first.get("titles")) > 0 else [])
            body.append("".join(
                f"<label class=wchoice><input type=checkbox name='pk~{_e(n)}~{k}' value='{_e(p['name'])}'"
                f"{' checked' if _wc(ctx, f'pk~{n}~{k}', p['name'] in pick) else ''}> <b>{_e(p['name'])}</b> <span class=mut>"
                f"{_e(plural(_int(p.get('titles')), 'title'))}"
                + (f", {_int(p['scored'])} formats scored already" if _int(p.get("scored")) else "") + "</span></label>"
                + (f"<p class='help {'warn' if p['name'] in pick else 'mut'}'>{_e(WIZ_4K_PROFILE)}</p>"
                   if mode == "tiered" and p.get("uhd") else "")
                for k, p in enumerate(profs[:60])))
            if not any(_int(p.get("scored")) for p in profs):
                body.append("<p class=mut>No profile has format scores yet: that's normal for a fresh library.</p>")
            other = [x for x in cur if x not in {p["name"] for p in profs}]
            body.append(f"<label>Other names <input name='ptext~{_e(n)}' maxlength=400 value='{_e(_wt(ctx, f'ptext~{n}', ', '.join(other)))}' "
                        "placeholder='comma separated'></label>")
        else:
            err = (u or {}).get("error")
            body.append((f"<div class='mut errbox'>Couldn't read the profiles; type their names below. "
                         f"{error_fix_html(err, lib=n)}</div>" if err else "")
                        + f"<label>Profile names <input name='ptext~{_e(n)}' maxlength=400 value='{_e(_wt(ctx, f'ptext~{n}', ', '.join(cur)))}' "
                          "placeholder='comma separated'><span class=fhelp>As Radarr/Sonarr names them, e.g. HD-1080p, "
                          "Ultra-HD</span></label>")
        if mode == "tiered":
            # 1.1.3 (F-01, U4-05): Managed says it too, not only the add-on types
            lang = app == "radarr" and isinstance(ci.get("features"), dict) and \
                bool(ci["features"].get("profile_language_any"))
            body.append(f"<p class=help>Managed: the profiles {you} are scored, and so is every other profile "
                        f"that already has format scores, {ticked}. Apply sets each one's scores, "
                        + ("minimum, cutoff and language" if lang else "minimum and cutoff") + ". A 4K profile you don't "
                        + ("tick" if profs else "name") + " is left alone.</p>")
        if n not in small:
            body.append(wiz_size_suggestion(n, app, mode, ci))
        body.append("</fieldset>")
    if ro and not body:
        # nothing to pick: no Read the profiles card, a plain notice and the two ways on
        return ("<section class=info><p>Nothing to pick here: every library is Read only, and only the other "
                "types have their profiles scored.</p><p><a class='btn small' href='/wizard?step=3'>‹ Back to step "
                "3</a></p></section>" + host_warn
                + _wiz_form(4, wiz_name_fold(ro, "Read only library isn't scored", "Read only libraries aren't scored"),
                            next_label="Skip this step"))
    if ro:
        body.append(wiz_name_fold(ro, "Read only library isn't scored", "Read only libraries aren't scored",
                                  "Make one Language guards only or Managed on step 3 to pick its profiles."))
    if not body:
        body.append("<p class=mut>No libraries yet: go back a step and add one.</p>")
    return "".join(out) + _wiz_form(4, "".join(body))


def wiz_size_suggestion(n, app, mode, ci):
    """1.1.0 (backlog 22A): at first setup, the suggested Bluray-1080p preferred size for a Managed Radarr or Sonarr
    library, as a proposal the owner stages himself on Profiles after setup (a link to the filled-in form; the wizard
    never writes it). '' when the library's config already sets that preferred size: never offered over it; nor with the
    Smallest files preset (1.3.0)"""
    v = suggested_preferred()
    if v is None or small_files_on(dict(ci or {}, app=app)) or mode != "tiered" or app not in ("radarr", "sonarr") or config_sets_preferred(ci):
        return ""
    href = page_url("/profiles", suggest_size=n) + "#qs-" + n
    return ("<p class=help>Suggested after setup: a preferred size for Bluray-1080p of "
            f"{v:g} MB per minute.</p><p class=mut>That is about {v * 120 / 1000:.0f} GB for a 2-hour movie.</p>"
            "<p class=mut>It only breaks ties between releases that score the same. Nothing is set for you: "
            f"<a href='{_e(href)}'>stage it on Profiles</a> (the form is filled in) after setup.</p>")


def wiz_name_fold(names, one, many, note=""):
    """a list of library names folded under one line ("12 Read only libraries aren't scored"), one name a line"""
    return (f"<details class=hfold><summary>{len(names)} {_e(one if len(names) == 1 else many)}</summary><ul>"
            + "".join(f"<li>{_e(n)}</li>" for n in names) + "</ul>" + (f"<p class=mut>{_e(note)}</p>" if note else "")
            + "</details>")


def queue_trackers_words(removals_on):
    """what queue cleaning does to a private tracker's torrent, the same on wizard steps 5 and 6 and the Queue page:
    it only lists until its removals are turned on"""
    return (("Queue cleaning removes stuck downloads: a removed torrent stops seeding, which hurts your ratio on a "
             "private tracker." if removals_on else
             "Queue cleaning only lists stuck downloads until you turn removals on. If you do, a removed torrent stops "
             "seeding, which hurts your ratio on a private tracker.")
            + " List those trackers and their torrents always stay.")


def wiz_folder_note(b, cur, sug):
    """1.0.7: step 5's row for a connected app whose Folders are blank and could be filled in: the suggestion, and the
    card where it waits pre-filled (saved there, by its own Save…)"""
    if b not in FOLDER_CARDS or not isinstance(sug, dict):
        return ""
    hits = []
    for sv in arrtool.block_confs({b: cur}, b) if isinstance(cur, (dict, list)) else []:
        sn = str(sv.get("name") or b)
        x = sug.get(sn if b != "qbit" or sn == "qbit" else f"qbit~{sn}")
        if isinstance(x, dict) and x.get("map") and not sv.get("path_map"):
            hits.append("; ".join(f"{a} = {c}" for a, c in x["map"].items()))
    if not hits:
        return ""
    return (f"<p class=help>Folders: these look like the same folder: use <code>{_e(' | '.join(hits))}</code>? "
            f"<a href='/settings?tab=integrations&amp;open={_e(b)}#int-{_e(b)}'>It waits filled in on its card →</a>"
            "</p>")


def _wiz_apps(draft, ctx):
    cfg = ctx.get("cfg") or {}
    det = ctx.get("detected") if isinstance(ctx.get("detected"), dict) else None
    found = {a["block"]: a for a in (det or {}).get("apps") or [] if isinstance(a, dict)
             and a.get("block") in WIZARD_APP_BLOCKS}
    chosen = draft.get("apps") or {}
    out = []
    try:
        new, _forms, err = wizard_preview(draft, cfg)
    except Exception:                                   # noqa: BLE001  the note is only a hint
        new, err = None, True
    if not err:
        out.append(wiz_noprofile_note(new))
    nohost = wizard_host(draft, cfg) == ""
    if _wiz_static(cfg):
        out.append("<section class=info><p>" + conn_static_html("apps", "type the address of each app you use below")
                   + " Its other settings are on <a href='/settings?tab=integrations'>Settings → Integrations</a> after "
                   "Save.</p></section>")
        if _wiz_insts(cfg):
            out.append("<div class=findpanel><h3>Suggest from Radarr and Sonarr</h3><p class=help>Reads the download "
                       "clients and connections your Radarr and Sonarr already have (their address only: never a user "
                       "name or password) and asks each one who it is.</p>"
                       + _wiz_action(5, "detect", "Suggest addresses" if not det else "Suggest again") + "</div>")
    else:
        if nohost:
            out.append(f"<section class=warn><p>{_e(WIZ_NO_HOST)}: the apps are looked for at the server's address. "
                       "<a href='/wizard?step=2#host'>Step 2: Libraries</a></p></section>")
        out.append("<div class=findpanel><h3>Look for apps</h3><p class=help>Finds qBittorrent, Transmission, Deluge, "
                   "rTorrent, SABnzbd, NZBGet, Plex, Jellyfin, Emby, Tautulli, Seerr and Bazarr on this server by "
                   "asking each usual address who it is, and other apps that share their work (Byparr, "
                   "Recyclarr, Cleanuparr, Huntarr, Unpackerr, cross-seed and more). "
                   "It never reads their files and never sends a password.</p>"
                   + helpers_html(det, cfg)
                   + _wiz_action(5, "detect", "Look for apps" if not det else "Look again") + "</div>")
    body = ["<span id=apps></span>"]
    arr_kinds = set(ctx.get("arr_dl_kinds") or [])
    for title, blocks in INTEGRATION_GROUPS[:3]:
        body.append(f"<h3 class=igrp>{_e(title)}</h3>" + (f"<p class='mut igwhat'>{_igwhat(title)}</p>"
                                                           if title in INTEGRATION_GROUP_WHAT else "")
                    + "<table class=wapps>")
        for b in blocks:
            name = INTEGRATION_EDITORS[b][0]
            cur = cfg.get(b)
            if b in DL_CARD_KINDS and not (cur or b in found or b in chosen or b in arr_kinds):
                continue     # Transmission, Deluge, rTorrent: offered when an arr uses one (or it is found or set)
            connected = isinstance(cur, dict) and cur.get("url") or isinstance(cur, list)
            if connected:
                cell = wiz_connected_addr(b, cur, any(r.get("kind") == b for r in ctx.get("key_rows") or []), ctx,
                                          draft)
            else:
                cell = wiz_app_cell(b, found.get(b), chosen.get(b), cfg, dict(ctx, draft=draft), nohost, det)
            cell += wiz_row_keys(b, ctx, bool(connected), b in chosen,
                                 moved=bool(connected) and b in wizard_readdr(draft, cfg))
            cell += wiz_folder_note(b, cur, ctx.get("folder_sug"))
            body.append(f"<tr id='app-{_e(b)}'><td><b>{_e(name)}</b><div class=mut>"
                        f"{_e(INTEGRATION_WHAT.get(b, ''))}</div></td><td>{cell}</td></tr>")
        body.append("</table>")
    # the picks the key fields follow are the draft's: a pick changed on the page shows its field after Update (the
    # hidden copy of Next comes first in the form, so Enter still means Next)
    body.append("<p class='wupd mut'><button name=go value=update>Update</button> Keeps this step's "
                "picks and keys and stays here (a Bazarr server's key field shows once its address is picked).</p>"
                "<p class=help>Each row that takes a key has its field from the start: pick or type the app's address, "
                "type its key, and press Next, Back or Update. The key is saved for that address (a blank field changes "
                "nothing) and is never shown again. After Save, <a href='/settings?tab=keys'>Settings → "
                "Keys</a> tests and changes them.</p>")
    hidden = [INTEGRATION_EDITORS[b][0] for b in DL_CARD_KINDS
              if not (cfg.get(b) or b in found or b in chosen or b in arr_kinds)]
    if hidden:
        body.append("<p class=mut>Use " + _e(" or ".join([", ".join(hidden[:-1]), hidden[-1]] if len(hidden) > 1
                                                   else hidden)) +
                    "? Add it on <a href='/settings?tab=integrations'>Settings → Integrations</a>. It shows here once "
                    "Radarr or Sonarr lists it as a download client.</p>")
    torrent = any(cfg.get(k) for k in TORRENT_BLOCKS) or any(k in chosen or k in found for k in TORRENT_BLOCKS) or \
        _wiz_static(cfg)
    if torrent:
        t = _wt(ctx, "trackers", draft.get("trackers") or ("none" if ctx.get("no_trackers") else ""))
        sugg = [x for x in ctx.get("indexers") or [] if isinstance(x, str)][:60]
        priv = set(ctx.get("private_indexers") or ())
        picked = set(draft.get("tracker_list") or [])
        fresh = not draft.get("trackers")               # nothing answered yet: tick what Prowlarr marks private
        tl = _wt(ctx, "tracker_list", "\n".join(x for x in draft.get("tracker_list") or [] if x not in sugg))
        pub = set(ctx.get("public_indexers") or ()) - priv

        ty = ctx.get("typed") if isinstance(ctx.get("typed"), dict) else {}
        # a refused step: the ticks by the names they were beside (the numbers may have moved since)
        was = {v: f"trk~{k[5:]}" in ty for k, v in ty.items() if k.startswith("trkn~")}

        def tick(k, x):
            on = x in picked or (fresh and x in priv)
            on = was.get(x, on) if was else _wc(ctx, f"trk~{k}", on)
            return (f"<input type=hidden name='trkn~{k}' value='{_e(x)}'><label class=nw><input type=checkbox "
                    f"name='trk~{k}'{' checked' if on else ''}> {_e(x)}"
                    + (" <span class='pill p-warn'>private</span>" if x in priv else "") + "</label> ")
        # the private ones first (ticked for you), then those whose privacy isn't known (unticked); the public ones,
        # with no ratio to keep, folded away. Each keeps its number, so the step reads the same ticks
        order = sorted(enumerate(sugg), key=lambda kx: (kx[1] not in priv, kx[0]))
        ticks = "".join(tick(k, x) for k, x in order if x not in pub)
        pubs = [(k, x) for k, x in order if x in pub]
        if pubs:
            opened = any(x in picked for _k, x in pubs)
            ticks += (f"<details class=wpub{' open' if opened else ''}><summary>Public indexers (no ratio to keep) "
                      f"<span class=mut>{len(pubs)}</span></summary>" + "".join(tick(k, x) for k, x in pubs)
                      + "</details>")
        body.append(
            "<fieldset><legend>Private trackers?</legend><p class=help>" + _e(PRIVATE_TRACKERS_ASK) + "</p>"
            f"<label class=wchoice><input type=radio name=trackers value=none{' checked' if t == 'none' else ''}> "
            "<b>No private trackers</b></label>"
            f"<label class=wchoice><input type=radio name=trackers value=list{' checked' if t == 'list' else ''}> "
            "<b>Yes, these:</b></label>"
            + (f"<div class=wticks>{ticks}</div><p class=mut>Your indexers, as Radarr and Sonarr name them; the ones "
               "Prowlarr marks private or semi-private are ticked for you, and those it doesn't mark either way are "
               "listed with them, unticked. Others:</p>" if sugg else "")
            + "<textarea name=tracker_list rows=2 cols=40 maxlength=5000 "
            f"aria-label='Private tracker indexer names, one a line'>{_e(tl)}</textarea>"
            "<p class=mut>The indexer's name as Radarr or Sonarr show it (Settings → Indexers), one per line, e.g. "
            "MyTracker (Prowlarr). "
            "Ticking or typing one picks Yes, these.</p>"
            + "<p class=mut>Leave both unpicked to decide later (Setup keeps asking).</p>"
            f"<p class=mut>{WEEK_GB_ASK} It is on Settings → Schedule, the upgrade search's row: GB a week.</p></fieldset>")
    return "".join(out) + _wiz_form(5, "".join(body))


WIZ_CUSTOM_PORT = "On a custom port? Type its address, e.g. http://192.168.1.10:{port}"
# J3: every step-5 row has one shape: "Address", then its key field(s)
WIZ_ADDR_LABEL = "<span class=kl>Address</span>"
# 1.0.5 (J3): what a new address for a library or app already in the config changes, said on its step and on Review
WIZ_ADDR_AFFECTS = ("The next checks use the new address. Nothing else changes (its other settings and its key's name "
                    "stay). A key saved for the old address isn't sent to the new one until it is saved for it.")


def wiz_connected_addr(b, cur, has_keys, ctx=None, draft=None):
    """step 5's address line for an app already in the config. One server (1.0.5, J3): its address in a field, the
    same field a new app has, saved in the draft with the step (Next, Back, Update) and written by Save through the
    Settings card's form (its address only); a changed one says what it was and what changes. Several servers (a
    list): their addresses as text and where each is changed. The one "Connected" pill sits on its key
    (wiz_key_field); an app with no key field here has it on this line"""
    pill = "" if has_keys else " <span class='pill p-ok'>Connected</span>"
    if isinstance(cur, dict) and cur.get("url"):
        ctx = ctx or {}
        name = INTEGRATION_EDITORS[b][0]
        now = str(cur.get("url") or "").rstrip("/")
        moved = ((draft or {}).get("appaddr") or {}).get(b)
        val = _wt(ctx, f"appurl~{b}", moved or now)
        field = f"<input name='appurl~{b}' value='{_e(val)}' maxlength=200 aria-label='{_e(name)} address'>"
        if moved and moved != now:
            note = (f"<span class=fhelp><span class='pill p-find'>changed</span> was {_e(now)}. Save keeps the new "
                    "one; the next checks use it and nothing else changes."
                    + (" Its key goes to the new address only once it is saved for it (below)."
                       if any(r.get("kind") == b for r in ctx.get("app_slots") or []) else "") + "</span>")
            pill = ""
        else:
            note = "<span class=fhelp>In the config now. Moved? Type its new address here. Save keeps it.</span>"
        return f"<label class=waddr>{WIZ_ADDR_LABEL} {field}{pill}</label>{note}"
    urls = [str(c.get("url")) for c in (cur if isinstance(cur, list) else [cur])
            if isinstance(c, dict) and c.get("url")]
    return (f"<div class=waddr>{WIZ_ADDR_LABEL} <span class=wurl>{_e(', '.join(urls))}</span>{pill}"
            " <span class='mut wchg'><span class=wdot>· </span>change each on <a class=nw href='/settings?tab=integrations'>"
            "Settings → Integrations</a> after Save</span></div>")


def wiz_found_xs(row, cfg):
    """the addresses step 5 offers for one app from the last Look for apps (a static connection looks around nowhere:
    only what an arr's own settings name is suggested)"""
    return [x for x in _found_addresses(row) if not _wiz_static(cfg) or x.get("via")] if isinstance(row, dict) else []


def wizard_preselect(draft, detected, cfg):
    """after Look for apps: each app it found that isn't in the config and wasn't offered before is picked in the
    draft at its first address (Bazarr: each address found), as the radios show it, so its key field is there at
    once. An app already offered once (looked) keeps what was picked for it, Not now included. -> the new draft"""
    d = copy.deepcopy(draft or {})
    apps, looked = dict(d.get("apps") or {}), set(d.get("looked") or [])
    for a in (detected or {}).get("apps") or [] if isinstance(detected, dict) else []:
        b = a.get("block") if isinstance(a, dict) else None
        if b not in WIZARD_APP_BLOCKS or b in looked or (cfg or {}).get(b) or \
                b == "prowlarr" and not _wiz_static(cfg):
            continue
        xs = [x["address"].rstrip("/") for x in wiz_found_xs(a, cfg)]
        if not xs:
            continue
        looked.add(b)
        if b not in apps:
            apps[b] = (xs[:INTEGRATION_MANY_MAX] if len(xs) > 1 else xs[0]) if b in WIZARD_MANY else xs[0]
    d["apps"], d["looked"], d["started"] = apps, sorted(looked), True
    return wizard_clean({"draft": d})["draft"]


def wiz_app_cell(b, row, chosen, cfg, ctx, nohost, det):
    """step 5's cell for one app not in the config yet: the addresses Look for apps found (radios; a tick box each for
    a block that may be several servers, Bazarr), "Use another address" with a field (the static rows' checks), and
    Not now. With nothing found, the field alone, beside why (not found, its folder didn't answer, no address yet)"""
    name = INTEGRATION_EDITORS[b][0]
    # a static connection looks around nowhere: only what an arr's own settings name is suggested
    xs = wiz_found_xs(row, cfg)
    many = b in WIZARD_MANY
    picked = chosen if isinstance(chosen, list) else [chosen] if isinstance(chosen, str) and chosen else []
    found_addrs = [x["address"] for x in xs]
    other = _wt(ctx, f"appurl~{b}", next((u for u in picked if u not in found_addrs), ""))
    port = URL_EXAMPLE_PORT.get(b, 8080)
    # 6.2: the example is words beside the field, never gray text in it that reads as an address
    field = f"<input name='appurl~{b}' value='{_e(other)}' maxlength=200 aria-label='{_e(name)} address'>"
    eg = f"<span class=fhelp>e.g. http://192.168.1.10:{port}</span>"
    ver = lambda x: ((f" <span class=mut>{_e(x.get('version'))}</span>" if x.get("version") else "")  # noqa: E731
                     + (f" <span class=mut>(also answers at {_e(x['also'])})</span>"
                        if isinstance(x.get("also"), str) else "") + suggested_html(x))
    libs = [n for n, _a, _h in wizard_libraries(ctx.get("draft") or {}, cfg)] if many else []
    served = (ctx.get("draft") or {}).get("bazarr_libs") or {}

    def serves(slot, addr):
        """the libraries one Bazarr serves, folded: the summary names them ("serves: radarr, sonarr · change"), the
        tick boxes inside (its subtitles count for those; none ticked for you, and the fold is open while none is),
        then that server's key field. A typed address gets them once it is in the draft (after Update or Next)"""
        if not libs or not addr:
            return ""
        on = [n for n in libs if _wc(ctx, f"bzlib~{slot}~{n}", n in (served.get(addr) or []))]
        summ = (f"serves: {_e(', '.join(on))} <span class=mut>· change</span>" if on else
                "serves: no library yet <span class=mut>· pick</span>")
        keys = "".join(wiz_key_field(r, WIZ_ROW_KEY_PREFIX["pick"], (ctx.get("key_errs") or {}).get(r["env"], ""))
                       for r in ctx.get("app_slots") or [] if r.get("kind") == b and r.get("url") == addr)
        return (f"<details class=wserve{'' if on else ' open'}><summary>{summ}</summary><div class=wserves>" + " ".join(
            f"<label class=nw><input type=checkbox name='bzlib~{slot}~{_e(n)}'{' checked' if n in on else ''}> "
            f"{_e(n)}</label>" for n in libs) + "</div></details>" + (f"<div class=wkeys>{keys}</div>" if keys else ""))
    if xs and many:
        return (f"<div class=waddr>{WIZ_ADDR_LABEL}</div>" + "".join(f"<label class=wchoice><input type=checkbox name='appk~{b}~{k}'"
                        f"{' checked' if _wc(ctx, f'appk~{b}~{k}', x['address'] in picked) else ''}> Use {_e(x['address'])}{ver(x)}</label>"
                        + serves(k, x["address"] if x["address"] in picked else "") for k, x in enumerate(xs))
                + f"<label class=wchoice>Another address: {field}{eg}</label>"
                + serves("t", other if other in picked else "")
                + "<span class=mut>Each one ticked or typed is its own server, with its own key. None: not now.</span>")
    if xs:
        cur = _wt(ctx, f"app~{b}", next((str(k) for k, x in enumerate(xs) if x["address"] in picked),
                                        "other" if other else ""))
        cur = "" if cur == "skip" else cur
        opts = "".join(
            f"<label class=wchoice><input type=radio name='app~{b}' value={k}{' checked' if cur == str(k) else ''}>"
            f" Use {_e(x['address'])}{ver(x)}</label>" for k, x in enumerate(xs))
        return (f"<div class=waddr>{WIZ_ADDR_LABEL}</div>" + opts
                + f"<label class=wchoice><input type=radio name='app~{b}' value=other"
                f"{' checked' if cur == 'other' else ''}> Use another address: {field}{eg}</label>"
                f"<label class=wchoice><input type=radio name='app~{b}' value=skip{' checked' if not cur else ''}> "
                "Not now</label>")
    if b == "prowlarr" and not _wiz_static(cfg):
        # a local connection reads Prowlarr from its appdata folder, key included (Settings → Keys has no slot for
        # it then), so there is no address to type
        return wiz_prowlarr_cell(ctx.get("found"), nohost, ctx.get("prowlarr_read"))
    if _wiz_static(cfg):
        why = ""
    elif row:
        why = "<span class=mut>Its folder is there, but it didn't answer on its usual address.</span>"
    elif nohost:
        why = "<span class=mut>No server address yet: set it on step 2.</span>"
    elif det and det.get("available") is False:
        why = "<span class=mut>Not looked for yet: press Look again.</span>"
    else:
        why = "<span class=mut>Not found" + ("" if det else " yet") + ".</span>"
    hint = ("" if _wiz_static(cfg) else f" {WIZ_CUSTOM_PORT.format(port=port)}")
    return ((f"<div class=wwhy>{why}</div>" if why else "")
            + f"<label class=waddr>{WIZ_ADDR_LABEL} {field}</label>"
            + (f"<span class=fhelp>e.g. http://192.168.1.10:{port}; blank: not now</span>" if _wiz_static(cfg) else
               f"<span class=fhelp>Blank: not now.{_e(hint)}</span>")
            + (serves("t", other if other in picked else "") if many else ""))


def wiz_prowlarr_cell(found, nohost, read=False):
    """step 5's Prowlarr row for a local connection, in the same states as the others: found at its appdata folder
    (Find libraries on step 2 asked it), there but not answering, not found, or no server address yet. Its key is
    read from that folder, so there is nothing to type. read: the last Apps check read Prowlarr, so it is Connected
    already (whether or not Find libraries ran in this wizard)"""
    why = " <span class=mut>Its key is read from its appdata folder: nothing to type.</span>"
    if nohost:
        return "<span class=mut>No server address yet: set it on step 2.</span>" + why
    if read:
        return ("<span class='pill p-ok'>Connected</span> <span class=mut>The Apps check reads it already. Its key "
                "comes from its appdata folder, so there is nothing to type.</span>")
    if not isinstance(found, dict) or found.get("error"):
        return "<span class=mut>Not looked for yet: Find libraries on step 2 reads it.</span>" + why
    rows = [r for r in found.get("found") or [] if isinstance(r, dict) and not r.get("archived")
            and (r.get("app") == "prowlarr" or "prowlarr" in str(r.get("name") or "").lower())]
    ok = next((r for r in rows if r.get("answering")), None)
    if ok:
        return (f"<span class='pill p-ok'>Found</span> at its appdata folder {_e(ok.get('name'))}"
                + (f", {_e(ok.get('address'))}" if ok.get("address") else "")
                + (f" <span class=mut>{_e(ok.get('version'))}</span>" if ok.get("version") else "") + why)
    if rows:
        return (f"<span class=mut>Its appdata folder {_e(rows[0].get('name'))} is there, but it didn't answer"
                + (f" at {_e(rows[0].get('address'))}" if rows[0].get("address") else "") + ".</span>" + why)
    return "<span class=mut>Not found.</span>" + why


# step 5's key field per app row: a key typed there goes with the step's form (Next, Back, Update)
WIZ_ROW_KEY_PREFIX = {"pick": "appkey~", "cfg": "cfgkey~"}
WIZ_KEY_SAVED = {"saved": ("p-ok", "Saved ✓"), "env": ("p-ok", "from the container's variable"),
                 "moved": ("p-warn wkmove", "saved for another address: type it again"),
                 "unset": ("p-warn", "not saved yet")}
# an app not picked yet: its key field is there from the start, saved for the address picked in its row
WIZ_KEY_UNPICKED = "Saved for this address when you press Next"
WIZ_KEY_PLACEHOLDER = "paste its key"
# a key field whose key is saved already: the key is never shown back, so the field says it is there (1.0.6 M18)
WIZ_KEY_SAVED_PLACEHOLDER = "paste to replace (saved)"
WIZ_USER_SAVED_PLACEHOLDER = "type to replace (saved)"


def wiz_key_placeholder(r, user=False):
    """a step-5 key field's gray placeholder: what to type, or, when a key is saved for it already, that it is (the
    key itself is never shown back)"""
    if r.get("state") == "saved":
        return WIZ_USER_SAVED_PLACEHOLDER if user else WIZ_KEY_SAVED_PLACEHOLDER
    return "its user name" if user else WIZ_KEY_PLACEHOLDER


def wiz_key_field(r, prefix, err="", connected=False):
    """one key's single-line field in its app's row: its name, the state (a saved key is never shown back) and, when
    it was refused, why. Never a value. connected: the app is in the config already, so a saved key that its last
    test didn't refuse is the row's one "Connected" pill (a refused one: "saved, refused", red: broken, H3)"""
    user = r.get("login") and str(r.get("env", "")).endswith("_USER") or str(r.get("label") or "").endswith("user name")
    tested = (r.get("test") or {}).get("ok") if isinstance(r.get("test"), dict) else None
    if connected and r.get("state") == "saved":
        # "more": a second field of the same app (a login's password): one Connected per row
        pill = ("<span class='pill p-bad'>saved, refused</span>" if tested is False else
                "" if connected == "more" else "<span class='pill p-ok'>Connected</span>")
    elif r.get("state") == "unpicked":
        pill = f"<span class=mut>{_e(WIZ_KEY_UNPICKED)}</span>"
    elif r.get("state") == "unset" and key_is_optional(dict(r, labels=[r.get("label") or ""])):
        cls, what = key_state_words(dict(r, labels=[r.get("label") or ""]))
        pill = f"<span class={'bad' if cls == 'bad' else 'mut'}>{_e(what)}</span>"
    else:
        cls, what = WIZ_KEY_SAVED.get(r.get("state"), ("p-warn", "not saved yet"))
        pill = f"<span class='pill {cls}'>{_e(what)}</span>"
    lbl = str(r.get("label") or r["env"])
    app_ = INTEGRATION_EDITORS[r["kind"]][0].split(" (")[0] if r.get("kind") in INTEGRATION_EDITORS else ""
    if app_ and lbl.lower().startswith(app_.lower() + " "):
        lbl = lbl[len(app_) + 1:]                # the row names its app: "API key", "Token", "User name" (J3)
        lbl = lbl[:1].upper() + lbl[1:]
    if r.get("kind") in WIZARD_MANY and r.get("url"):
        lbl = f"API key for {r['url']}"          # one per server: its address says which
    if r.get("state") == "env":
        # 4.10: the container's variable wins over a saved key, so there is nothing to type here
        return (f"<div class=wkey><span class=kl>{_e(lbl)}</span> {pill} <span class='mut kenv'>"
                f"{_e(key_container_words(r))}</span>" + (f"<div class='bad errbox' role=alert>"
                                                          f"{conn_test_html(err, r.get('kind'))}</div>" if err else "")
                + "</div>")
    return (f"<div class=wkey><label><span class=kl>{_e(lbl)}</span> <input type={'text' if user else 'password'} "
            f"name='{prefix}{_e(r['env'])}' autocomplete={'off' if user else 'new-password'} spellcheck=false "
            f"maxlength=512 size=36 aria-label='{_e(lbl)} ({_e(r['env'])})' placeholder='"
            f"{wiz_key_placeholder(r, user)}'>"
            f"</label> {pill}" + (f"<div class='bad errbox' role=alert>{conn_test_html(err, r.get('kind'))}</div>"
                                  if err else "") + "</div>")


def wiz_row_keys(b, ctx, connected, picked, moved=False):
    """the key fields of one app's row on step 5: for an app in the config, its keys as Settings → Keys has them (saved
    through the Keys gate); for one picked in the draft, the keys the saved config will name (the step-5 key gate).
    moved: an app in the config that the draft gives a new address: its keys as at that address (the step-5 key
    gate, saved for the new address; one saved for the old address says so). An app picked with no key says so;
    one not picked shows nothing"""
    errs = ctx.get("key_errs") or {}
    if connected and moved:
        rows = [r for r in ctx.get("app_slots") or [] if r.get("kind") == b]
        if not rows:
            return ""
        return "<div class=wkeys>" + "".join(wiz_key_field(r, WIZ_ROW_KEY_PREFIX["pick"], errs.get(r["env"], ""))
                                             for r in rows) + "</div>"
    if connected:
        rows = [r for r in ctx.get("key_rows") or [] if r.get("kind") == b]
        rows = [dict(r, label=" / ".join(r.get("labels") or [r["env"]])) for r in rows]
        prefix = WIZ_ROW_KEY_PREFIX["cfg"]
    elif picked:
        if b in WIZARD_MANY:
            return ""                     # each server's key sits under it, in the cell (wiz_app_cell)
        rows = [r for r in ctx.get("app_slots") or [] if r.get("kind") == b]
        prefix = WIZ_ROW_KEY_PREFIX["pick"]
    else:
        # not picked yet: its key field from the start (the same field a pick gets), saved once an address is
        # picked in the row
        rows = [r for r in ctx.get("app_slots_unpicked") or [] if r.get("kind") == b]
        if not rows:
            # NZBGet, Transmission, Deluge, rTorrent: no field on this step, so the row says where their login goes
            return f"<div class=wkeys><span class=mut>{WIZ_LOGIN_LATER}</span></div>" if b in WIZ_LOGIN_CARD else ""
        return "<div class=wkeys>" + "".join(wiz_key_field(r, WIZ_ROW_KEY_PREFIX["pick"], errs.get(r["env"], ""))
                                             for r in rows) + "</div>"
    if b == "prowlarr" and not _wiz_static(ctx.get("cfg") or {}):
        return ""                         # its key is read from its appdata folder (the cell says so)
    if not rows:
        if connected:
            return ""
        return ("<div class=wkeys><span class=mut>" + (
            WIZ_LOGIN_LATER if b in WIZ_LOGIN_CARD else
            "No key needed." if ctx.get("app_slots") is not None else "") + "</span></div>")
    return "<div class=wkeys>" + "".join(
        wiz_key_field(r, prefix, errs.get(r["env"], ""), connected=(k and "more" or True) if connected else False)
        for k, r in enumerate(rows)) + "</div>"


# what a report needs besides being turned on, said beside its tick box on step 6
WIZ_JOB_NEEDS = {"integrity-scan": Html("It needs your media mounted in this container (the Compose file's /host/media "
                                   "line; on Unraid's template, fill in its empty Media share path) and "
                                   "Folders on <a href='/settings?tab=general#folders'>Settings → General</a> naming "
                                   "where Radarr and Sonarr's folders are mounted here. Without them, it scans nothing.")}


WIZ_JOBS_LEAD = "This wizard doesn't turn on anything that changes your library:"


def _wiz_jobs(draft, ctx):
    cfg = ctx.get("cfg") or {}
    final = set(cfg) | set(draft.get("apps") or {})
    picked = set(draft.get("jobs") or [])
    on = [n for n in ("fleet", "audit", "upgrade-report", "import-check", "storage-audit", "queue-clean")
          if _wiz_job_on(cfg, n)]
    qc_on = queue_removals_on(cfg)
    reads = [job_label(n)[0] + (" (report only)" if n == "queue-clean" else "") for n in on
             if not (n == "queue-clean" and qc_on)]
    out = ["<p class=help>These already run on their own and only read: " + _e(", ".join(reads)) + "."
           + (" Queue cleaning runs too, and removes stuck downloads." if "queue-clean" in on and qc_on else "")
           + "</p><h3>More reports you can turn on</h3><table>"]
    for n, need in WIZARD_JOBS:
        if need and not any(b in final for b in need.split("|")):
            continue
        if not turn_on_ok(n):
            continue
        name, why = job_label(n)
        # J10: the sentence with its links (To fix → …, Undo an apply), as Settings → Schedule shows it
        why_h = ((marked_html(JOB_WORDS[n]) + (" The box is on Settings → Schedule." if n in APPLY_TICK else ""))
                 if n in JOB_WORDS else _e(why)) + (" " + WIZ_JOB_NEEDS[n] if n in WIZ_JOB_NEEDS else "")
        # one layout for every row: a report already on has its box ticked and grayed (the wizard only turns
        # reports on; Settings → Schedule turns one off), so the rows line up on a re-run
        if _wiz_job_on(cfg, n):
            out.append(f"<tr><td><label class=wchoice><input type=checkbox checked disabled "
                       f"aria-label='{_e(name)}: on'> <b>{_e(name)}</b> <span class='pill p-ok'>on</span>"
                       f"<span class=mut>{why_h} Already on; <a href='/settings?tab=schedule'>Settings → "
                       "Schedule</a> turns it off.</span></label></td></tr>")
            continue
        out.append(f"<tr><td><label class=wchoice><input type=checkbox name='job~{_e(n)}'"
                   f"{' checked' if n in picked else ''}> <b>{_e(name)}</b><span class=mut>{why_h}</span>"
                   "</label></td></tr>")
    try:
        sweep_on = service_config(cfg)["jobs"].get("sweep", {}).get("enabled") is True
    except (ValueError, KeyError, AttributeError, TypeError):
        sweep_on = False
    out.append("</table><section class=info>" + help_list(
        [settings_links_html(
            "The upgrade search is on; Save leaves it as it is (Settings → Schedule turns it off)." if sweep_on else
            f"The upgrade search stays off for now: {SWEEP_GATE_WORDS}. It is the part that grabs releases, so it "
            "waits until the formats are in place; Settings → Schedule has its switch."),
         "Removing stuck downloads, deleting on Leaving Soon, quarantine and the torrent clients' buttons: each is "
         "turned on from its own page, when you decide."],
        lead=WIZ_JOBS_LEAD) + "</section>"
        # J10: what a static connection leaves out of the upgrade search's checks, on its own amber line
        + (f"<section class=warn><p>{_e(arrtool.STATIC_GUARDS_WORDS)}</p></section>" if _wiz_static(cfg) else ""))
    return _wiz_form(6, "".join(out))


def wiz_save_warnings(new):
    """what a Save would leave undone, said before Save: every library Read only (nothing is planned) and the
    libraries still on the example's address -> HTML lines with a link to the step"""
    insts = {n: i for n, i in ((new or {}).get("instances") or {}).items() if isinstance(i, dict)}
    out = []
    if insts and all(i.get("mode") in (None, "protect") for i in insts.values()):
        out.append("Every library is Read only: nothing will be planned or changed. "
                   "<a href='/wizard?step=3'>Step 3: What you want</a>")
    con = (new or {}).get("connection") if isinstance((new or {}).get("connection"), dict) else {}
    if con.get("method") == "local" and not con.get("host"):
        out.append("The server's address isn't set, so nothing can be read after Save (the libraries, profiles and "
                   "apps are read there). <a href='/wizard?step=2#host'>Step 2: Libraries</a>")
    ex = [n for n, i in sorted(insts.items()) if wiz_example_url(str(i.get("url") or ""))]
    if ex:
        out.append((_e(", ".join(ex)) if len(ex) <= WIZ_NAMES_SHOWN else f"{len(ex)} libraries")
                   + (" still uses" if len(ex) == 1 else " still use") + " the example address: "
                   "right only when Radarr and Sonarr share a Docker network with this container. "
                   "<a href='/wizard?step=2'>Step 2: Libraries</a>"
                   + (wiz_name_fold(ex, "library", "libraries") if len(ex) > WIZ_NAMES_SHOWN else ""))
    return out


def wiz_noprofile_note(new):
    """a note (never a refusal) for each Managed library of the wizard's preview with no quality profile picked:
    its plan would score nothing. Step 5 and Review show it; Next and Save still go on"""
    noprof = [n for n, i in sorted(((new or {}).get("instances") or {}).items())
              if isinstance(i, dict) and i.get("mode") == "tiered" and not i.get("score_profiles")]
    if not noprof:
        return ""
    one = len(noprof) == 1
    who = _e(", ".join(noprof)) if len(noprof) <= WIZ_NAMES_SHOWN else f"{len(noprof)} libraries"
    return (f"<section class=warn><p>{who} {'is' if one else 'are'} Managed but no quality profile is picked, so "
            f"{'its plan' if one else 'their plans'} will score nothing. <a href='/wizard?step=4'>Step 4: Profiles "
            "→</a></p>" + (wiz_name_fold(noprof, "library", "libraries") if len(noprof) > WIZ_NAMES_SHOWN else "")
            + "</section>")


def wiz_step2_why(draft, ctx):
    """why step 2 is amber in the step bar (wiz_warn_steps), in a few words, or '' when it isn't: Review says it, so
    nobody finishes with the problem unexplained"""
    cfg = ctx.get("cfg") or {}
    un = wiz_unreached(draft, ctx)
    if un:
        return f"{plural(len(un), 'library', 'libraries')} couldn't be read at the last Apps check"
    lk = ctx.get("lib_keys") or {}
    bad = [n for n, k in lk.items() if isinstance(k, dict) and (k.get("state") in ("unset", "moved")
                                                                 or k.get("test") is False)]
    if bad:
        return f"{plural(len(bad), 'library', 'libraries')} {'has' if len(bad) == 1 else 'have'} no working key"
    if wizard_host(draft, cfg) == "":
        return "the server's address is blank"
    return ""


def wiz_review_step2_note(draft, ctx):
    """Review's amber line when step 2 still needs the owner, with the way back to it"""
    why = wiz_step2_why(draft, ctx)
    return (f"<section class=warn><p>Step 2 still needs you: {_e(why)}. <a href='/wizard?step=2'>‹ Back to step 2"
            "</a></p></section>" if why else "")


def _wiz_review(draft, ctx):
    cfg = ctx.get("cfg") or {}
    new, forms, err = wizard_preview(draft, cfg)
    words = wizard_words(draft, cfg, ctx.get("no_trackers"))
    out = [wiz_review_step2_note(draft, ctx)]
    if err:
        k = wizard_err_step(err, draft, cfg)
        out.append(f"<section class=bad role=alert><p>This can't be saved yet: {_e(err)}</p><p><a class='btn small' "
                   f"href='/wizard?step={k}'>Go to step {k}: {_e(WIZARD_STEPS[k - 1][2])}</a></p></section>")
    if not err:
        out.append(wiz_noprofile_note(new))
    for w in wiz_save_warnings(new) if not err else []:
        out.append(f"<section class=warn><div>{w}</div></section>")
    if ctx.get("staged") and words and not err:
        # only when there is something to save (J7); its Discard comes back to this step (B3)
        out.append(wiz_staged_note(ctx.get("staged_n"), back="/wizard?step=7"))
    if words:
        saved = wiz_saved_envs(ctx.get("key_rows"), ctx.get("app_slots"))
        out.append("<h3>What Save changes</h3>" + wizard_groups_html(
            wizard_groups(draft, cfg, ctx.get("no_trackers"), saved, usage=ctx.get("usage"),
                          asked={r.get("kind") for r in ctx.get("app_slots") or [] if r.get("login_asked")})))
    else:
        out.append("<p>Nothing to change: the config already says all of this.</p>")
    out.append(ctx.get("look") or "")                    # wiz_look_section: what the picked types mean for the files
    rows = wizard_diff(cfg, new) if forms and not err else []
    if rows:
        g_ = wizard_groups(draft, cfg, ctx.get("no_trackers"), set(), usage=ctx.get("usage"))
        real = ("the lists above have the real ones" if g_["apps"] or g_["trackers"] or g_["addrs"] else
                "the list above has the real ones" if g_["modes"] or g_["libs"] else "")
        out.append("<details class=hfold><summary>The config change, line by line <span class=mut>(addresses "
                   "shown as host-1, host-2…" + ("; " + real if real else "") + ")</span></summary><table><tr><th>setting"
                   "</th><th>now</th><th>after Save</th></tr>" + "".join(
                       f"<tr><td><code>{_e(r['key'])}</code></td><td>{_e(diff_value_words(r['key'], r['old']))}</td>"
                       f"<td>{_e(diff_value_words(r['key'], r['new']))}</td></tr>" for r in rows) + "</table></details>")
    if words:
        out.append("<h3>What happens on Save</h3>" + WIZ_SAVE_STEPS)
    can = not err and not ctx.get("staged") and bool(words)
    # Save… goes to the confirm page (the server checks everything again there and on the final Save)
    save = (f"<form method=post action='{WIZARD_POST}' class=inline><input type=hidden name=step value=7>"
            "<button class=pri name=go value=save" + ("" if can else " disabled") + ">Save…</button></form>")
    if not err and not words:
        # nothing to save: the way on is back to Setup (the wizard closes as Not now does; nothing is written)
        save = post_form(WIZARD_POST, {"step": 7, "go": "dismiss", "to": "setup"}, "Done: back to Setup", "pri")
    return ("".join(out) + f"<div class='wnav saverow'>{post_form(WIZARD_POST, {'step': 7, 'go': 'back'}, '‹ Back')} "
            f"{save}</div>")


def wiz_saved_envs(key_rows, app_slots):
    """the key variables that have a key Save will use: the config's (Settings → Keys' states), then step 5's slots
    over them (an app given a new address: its key's state at THAT address, so one saved for the old address isn't
    counted as saved)"""
    st = {r["env"]: r.get("state") for r in key_rows or () if isinstance(r, dict) and r.get("env")}
    st.update({r["env"]: r.get("state") for r in app_slots or () if isinstance(r, dict) and r.get("env")})
    return {e for e, v in st.items() if v in ("saved", "env")}


def wizard_err_step(err, draft, cfg):
    """the wizard step a refusal belongs to: the step of the form that raised it (wizard_preview). A text that didn't
    come from a form is placed by its words: a profile -> 4, an app or tracker -> 5, a report -> 6, else 2"""
    if getattr(err, "step", None) in range(2, 7):
        return err.step
    e = str(err).lower()
    if "profile" in e:
        return 4
    if any(INTEGRATION_EDITORS[b][0].lower() in e for b in WIZARD_APP_BLOCKS) or "tracker" in e:
        return 5
    if "job" in e or "report" in e:
        return 6
    if "mode" in e or "ladder" in e or "guard" in e:
        return 3
    return 2


def render_wizard(i, draft, ctx, msg="", err=""):
    """one step of the setup wizard (i 1..7)"""
    i = i if isinstance(i, int) and 1 <= i <= 7 else 1
    if not ctx.get("auth"):
        i = 1
    body = {1: lambda: _wiz_welcome(ctx), 2: lambda: _wiz_libraries(draft, ctx), 3: lambda: _wiz_taste(draft, ctx),
            4: lambda: _wiz_profiles(draft, ctx), 5: lambda: _wiz_apps(draft, ctx), 6: lambda: _wiz_jobs(draft, ctx),
            7: lambda: _wiz_review(draft, ctx)}[i]()
    body = (ctx.get("opening") or "") + body            # wizard_opening's words, on the page the wizard opens at
    return _wiz_page(i, body, msg, err, refresh=5 if i == 7 and ctx.get("look_busy") else False, warn=wiz_warn_steps(draft, ctx) if i > 2 else frozenset())


def wizard_confirm_body(draft, cfg, noted=False, saved_envs=(), usage=None, asked=()):
    words = wizard_words(draft, cfg, noted)
    try:
        new, _forms, err = wizard_preview(draft, cfg)
    except Exception:                                   # the confirm page still shows; the save checks again
        new, err = None, True
    warn = "".join(f"<div class=warn>{w}</div>" for w in wiz_save_warnings(new)) if not err else ""
    lines = wizard_groups_summary(wizard_groups(draft, cfg, noted, saved_envs, usage, asked)) if words else []
    return ("<h2>Save the setup?</h2>" + warn + "<ul class=wwords>" + "".join(f"<li>{_e(w)}</li>" for w in lines)
            + "</ul>" + confirm_lines(
                does="Optimizearr's own settings are saved in one go. Then it reads your libraries (the Apps check, "
                     "the library audit and Upgrades) and makes a plan.",
                keeps="Nothing is sent to Radarr or Sonarr until you press Apply on Changes.",
                undo="the old settings are kept: <a href='/settings?tab=general#config-backups'>Settings → General → "
                     "Config backups</a> rolls them back."))


def read_only_libs(cfg):
    """(Read only library names, managed library names) from the config: the audit, and so Trends and the weekly
    report, skips the first (arrtool's model.protected: mode "protect")"""
    ro, managed = [], []
    for n, c in ((cfg or {}).get("instances") or {}).items():
        if config_library(n, c):
            (ro if c.get("mode") == "protect" else managed).append(n)
    return ro, managed


# what a page says where the audit (and so Trends and the weekly report) skipped Read only libraries
RO_NOT_SCORED_HTML = ("Read only libraries aren't scored. <a href='/upgrades'>Upgrades</a>, <a href='/apps'>Apps</a> "
                      "and <a href='/queue'>Queue</a> still work on them.")


def wizard_unscored(svc, managed):
    """the managed libraries whose quality profiles carry no format score yet (a fresh Radarr/Sonarr), from
    the last Apps check: [(library, [profile names])]. A library the check didn't read is left out"""
    live = live_quality_profiles(svc)
    out = []
    for n in managed or ():
        rows = live.get(n)
        if not rows:
            continue
        c = ((svc.cfg or {}).get("instances") or {}).get(n) or {}
        want = [str(x) for x in c.get("score_profiles") or []] if isinstance(c, dict) else []
        mine = [r for r in rows if not want or r["name"] in want]
        if mine and not any(r["scored"] for r in mine):
            out.append((n, [r["name"] for r in mine][:5]))
    return out


def render_wizard_done(st, state, mm, keys=None, managed=None, plan=None, unscored=None, library=None):
    """after Save: the first look (Apps check and audit running, then what the audit found), the keys still
    missing and what is left. plan: {"busy", "rc", "libraries"} (the plan the Save queued); unscored:
    wizard_unscored(); library: wiz_library_section()"""
    jobs = st.get("jobs") or {}
    # the storage check has its own section below, so the audit's result never waits for it
    busy = [n for n in WIZARD_FIRST_LOOK if n != "storage-audit" and ((jobs.get(n) or {}).get("running") or
                                                                  (jobs.get(n) or {}).get("queued"))]
    plan = plan or {}
    unscored = dict(unscored or ())
    out = ["<section class=ok id=msg role=status><h2>Saved</h2><p>The config is saved. Nothing was sent to an app. "
           "The old one is kept: <a href='/settings?tab=general#config-backups'>Settings → General → Config backups</a> "
           "rolls it back.</p></section>"]
    if busy:
        out.append("<section class=info><h2>Reading your libraries…</h2><p>" + _e(", ".join(
            job_label(n)[0] for n in busy)) + " running. This page reloads until they're done.</p></section>")
    else:
        a = st.get("audit") or {}
        libs = a.get("libraries") or {}
        scored = [n for n, v in libs.items() if not v.get("protected")]
        ro = [n for n, v in libs.items() if v.get("protected")]
        mis = sum(_int(libs[n].get("misscored")) for n in scored)
        causes = collections.Counter()
        for r in ((mm or {}).get("instances") or {}).values() if isinstance(mm, dict) else ():
            for x in (r or {}).get("rows") or [] if isinstance(r, dict) else ():
                if isinstance(x, dict) and x.get("cause"):
                    causes[x["cause"]] += 1
        # the audit skips Read only libraries, so a count over none of them is "not checked", never a 0
        ro_p = ("<p class=mut>" + (f"Not checked: {_e(', '.join(ro[:10]))} (Read only). " if scored else "")
                + RO_NOT_SCORED_HTML + "</p>") if ro else ""
        if scored and all(n in unscored for n in scored):
            # profiles that carry no scores at all: a 0 is no all-clear, and a count (1.2.0) is only every ranked file,
            # since the formats aren't there yet. Review's count by name is the one that says something
            out.append("<section><h2>What it found</h2><p>Nothing is scored yet: " + _e("; ".join(
                f"{n}: {', '.join(unscored[n]) or 'its profiles'}" for n in scored[:6])) + " carry no format scores, "
                "so no file can score wrong today. The plan sets up the formats and scores.</p>" + ro_p
                + "</section>")
        elif scored:
            line = f"{plural(mis, 'file')} would score wrong today"
            if causes:
                top, c = causes.most_common(1)[0]
                line += f", mostly because: {arrtool.MISMATCH_CAUSES.get(top, top)} ({c})"
            out.append(f"<section><h2>What it found</h2><p>{_e(line)}.</p>"
                       + ("<p><a href='/mismatches'>See them on Mis-scored files →</a></p>" if mis else "") + ro_p
                       + "</section>")
        elif libs:
            out.append("<section><h2>What it found</h2><p>Files that would score wrong: not checked, every library is "
                       f"Read only.</p>{ro_p}</section>")
        else:
            out.append("<section><h2>What it found</h2><p class=mut>The audit hasn't saved a result yet; Status shows "
                       "it when it has.</p></section>")
    lib_sec, sbusy = library or ("", False)
    out.append(lib_sec)
    # a key saved for an address the Save changed is as missing as one never saved
    need = [r for r in keys or [] if r.get("state") in ("unset", "moved")
            and not (r.get("state") == "unset" and key_is_optional(r) and not r.get("login_asked"))]
    if need:
        out.append("<section class=warn><h2>Keys still needed</h2><p>Nothing that needs these can read its app "
                   "until the key is saved:</p><ul>" + "".join(
                       f"<li><a href='/settings?tab=keys#key-{_e(r['env'])}'>{_e(' / '.join(r.get('labels') or []))}"
                       f"</a> <code>{_e(r['env'])}</code>"
                       + (" <span class=mut>saved for the old address: save it again</span>"
                          if r.get("state") == "moved" else "") + "</li>" for r in need[:30]) + "</ul></section>")
    if managed is not None and not managed:
        # every library Read only: the plan has nothing to change, so it isn't the next step
        out.append("<section class=info><h2>Optimizearr only watches</h2><p>Every library is Read only: its checks and "
                   "reports run, and nothing is changed. When you want it to set formats and scores, make one library "
                   "Managed (<a href='/wizard?step=3'>wizard step 3</a>) and name its quality profile "
                   "(<a href='/wizard?step=4'>step 4</a>).</p></section>")
    elif plan.get("busy") or "rc" not in plan:
        out.append("<section><h2>Next: review the plan on Changes</h2><p>A plan is being made: it lists every format "
                   "and score it would set in your libraries. Nothing changes until you press Apply there."
                   + (" This page reloads until it is ready." if plan.get("busy") else "") + "</p>"
                   "<p><a class=btn href='/changes'>Open Changes →</a></p></section>")
    elif plan.get("rc") == 0:
        libs = [x for x in plan.get("libraries") or [] if isinstance(x, dict) and _int(x.get("changes"))]
        total = sum(_int(x.get("changes")) for x in libs)
        what = (f"{plural(total, 'change')} in {', '.join(str(x.get('instance')) for x in libs[:6])}" if total
                else "nothing to change")
        # UI-FIRSTRUN-5.3: the first plan holds most of itself back until the file marker is live
        if any(isinstance(x.get("rollout"), dict) and x["rollout"].get("held") for x in libs):
            what += f". This is part 1 of 2: {PART1_NEXT[:1].lower() + PART1_NEXT[1:].rstrip('.')}"
        out.append(f"<section><h2>Next: review the plan on Changes</h2><p>The plan is ready: {_e(what)}. Read it and "
                   "its Estimate on Changes. Nothing changes until you press Apply there.</p>"
                   f"<p><a href='{WIZARD_MAP_PATH}'>{SETUP_MAP_WORDS} →</a></p>"
                   "<p><a class=btn href='/changes#plan'>Read the plan →</a></p></section>")
    else:
        out.append("<section class=warn><h2>Next: the plan</h2><p>The plan stopped before it was ready: Changes shows "
                   "why, with Run plan to try again.</p><p><a class=btn href='/changes#plan'>Open Changes →</a>"
                   "</p></section>")
    vbusy = False
    if "verify" in ((state or {}).get("started") or ()):
        sec, vbusy = wizard_verify_section(st, state)
        out.append(sec)
    # numbered as Setup numbers them: the steps not needed here have no number, the rest run 1 … N
    na = st.get("setup_na") or {}
    left, n = [], 0
    for k, ok, h in st.get("checklist") or []:
        if k in na or k in SETUP_OPTIONAL:
            continue
        n += 1
        if not ok:
            left.append((n, k, h))
    if left:
        # the library step says why it is still open (right after the wizard it would read as done)
        out.append("<section><h2>Still to do</h2><ol>" + "".join(
            f"<li value={i}><a href='{_e(SETUP_STEP_PAGE.get(k, '/setup'))}'>{_e(SETUP_STEPS.get(k, (k, ''))[0])}</a>"
            + (f" <span class=mut>{_e(h)}</span>" if k == "config edited" else "") + "</li>"
            for i, k, h in left) + "</ol><p><a href='/setup'>Setup</a> keeps this list, with the same numbers.</p>"
            "</section>")
    return page("Setup wizard", "".join(out), refresh=10 if busy or sbusy or plan.get("busy") or vbusy else False,
                h1="Setup wizard: done", current="/wizard")


def wizard_verify_section(st, state):
    """the done page's config check (the wizard queued it): checking now, passed or not yet, and what the upgrade
    search does then (its own rules: on, Report only, its safety checks). -> (html, still running)"""
    v = (st.get("jobs") or {}).get("verify") or {}
    sw = st.get("sweep") or {}
    sched = f"<a class=nw href='{schedule_href('sweep')}'>Settings → Schedule</a>"
    if sweep_report_only_now(sw):
        then = "the upgrade search waits while all changes are paused (Settings → General)."
    elif sw.get("enabled"):
        then = "the upgrade search starts once it passes (it still waits for its safety checks)."
    else:
        then = f"the upgrade search is off: once the check passes, turning it on in {sched} starts it."
    done_at, last = parse_iso((state or {}).get("done_at")), parse_iso(v.get("last"))
    ran = last is not None and (done_at is None or last >= done_at)
    if v.get("running") or v.get("queued") or not ran:
        return (f"<section class=info id=wiz-verify><h2>Checking your config now</h2><p>The config check runs after "
                f"the plan, reading only; {then}</p></section>", True)
    if v.get("rc") == 0:
        if sweep_report_only_now(sw):
            nxt = "The upgrade search waits while all changes are paused (Settings → General)."
        elif sw.get("enabled"):
            nxt = ("The upgrade search starts by itself, as soon as its safety checks allow: "
                   "<a href='/search#sweep'>Search</a> shows it.")
        else:
            nxt = f"The upgrade search is off: turn it on in {sched} when you want it."
        return f"<section class=ok id=wiz-verify><h2>Config check passed</h2><p>{nxt}</p></section>", False
    if setup_waiting(v.get("summary")) == "none":
        return (f"<section class=info id=wiz-verify><h2>No config check needed</h2><p>{NOTHING_TO_CHECK} It runs by "
                "itself once you make one Managed and press Apply.</p></section>", False)
    if setup_waiting(v.get("summary")):
        return (f"<section class=info id=wiz-verify><h2>The config check waits for Apply</h2>"
                f"<p>{_e(setup_waiting_said(v['summary']))} The check runs again by itself after Apply. The upgrade "
                "search waits until it passes.</p></section>", False)
    return ("<section class=warn id=wiz-verify><h2>The config check didn't pass yet</h2><p>That is usual before the "
            "plan is applied: after Apply on Changes it runs again by itself, and every night. The upgrade search "
            "waits until it passes. <a href='/system/logs?job=verify'>Config check log</a></p></section>", False)

# ---- the setup wizard's map: the formats a library already has and what the plan does with each (backlog 34).
# Read-only: it reads the plan file the Changes page reads (arrtool's ladder_map), and links to the controls that
# already exist (Keep mine separate, Keep it scored, Move a group, Score override). No form, no write.
WIZARD_MAP_PATH = "/wizard?map=1"
# a format's fate (arrtool.ladder_map) -> (the column's word, the sentence)
WIZ_MAP_FATES = {
    "renamed": ("Renamed", "Becomes the ladder's {to}. The ladder's conditions and scores replace yours."),
    # review 5 (A4): Changes counts this change as "updated" (its summary's formats updated): the same word here
    # review 6 (F2 9): plain words, "Already the ladder's format", never "The ladder's format of this name"
    "replaced": ("Updated", "Already the ladder's format. The plan brings it up to date with the ladder."),
    "ladder": ("Kept", "Already the ladder's. No change."),
    "fixed": ("Kept", "Kept, with one fix: {why}."),
    "deleted": ("Deleted", "Deleted: {why}."),
    "held_delete": ("Held", "Would be deleted, but deleting unused formats is off. It stays."),
    "held_shape": ("Held", "Stays: its conditions don't look like this tool's old format of that name."),
    # 1.1.10: a format that isn't this tool's is never renamed or rewritten: it stops scoring beside the ladder's
    "beside": ("Set to 0", "Stays as it is, but scores 0: the ladder's {to} does the same job."),
    "kept_choice": ("Kept", "Kept as it is, as you chose."),
    "zeroed": ("Kept", "Stays, scored 0 in the scored profiles, as you chose."),
    "kept_scored": ("Kept", "Stays and still scores releases. Its points add to or take away from the ladder's."),
    "kept": ("Kept", "Stays as it is. It scores nothing."),
}
WIZ_MAP_ORDER = ("Renamed", "Updated", "Set to 0", "Deleted", "Held", "Kept")


def wizard_map_libraries(cfg):
    """the libraries the map page can say something about: in the saved config, a library (config_library) that
    isn't Read only. Setup links the map only while there is one (decision 5)"""
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    return [n for n, c in insts.items() if isinstance(c, dict) and config_library(n, c)
            and c.get("mode") not in (None, "protect")]


def wiz_map_fate(f):
    """(word, sentence) for one ladder_map row; a fate this page doesn't know is shown as Kept, never guessed"""
    fate = f.get("fate") if isinstance(f, dict) else None
    word, t = WIZ_MAP_FATES.get(fate) or ("Kept", "Stays as it is.")
    why = str(f.get("why") or "").strip().rstrip(".") if isinstance(f, dict) else ""
    m = re.match(r"superseded by '(.+)'\Z", why)
    if m:
        why = f"the ladder's {m.group(1)} replaces it"
    if fate == "fixed" and not why:
        t = "Kept, with a fix to its conditions."
    if fate == "replaced" and why:
        # review 5 (C7, fix 2), review 6 (F2 9): what the plan changes, a sentence on its own
        t = f"Already the ladder's format. The plan changes it: {why}."
    if fate == "deleted" and not why:
        t = "Deleted."
    if fate == "ladder" and not wiz_map_no_change(f):
        # review 3 (B6): already the ladder's format, but a profile's score for it changes ("600 → 800" beside it)
        # review 7 (5): labeled Kept (Changes counts the format as kept), so the line says why a score still moves
        # review 8 (8): the label above says Kept: the line says why, without the word again
        t = "The format is already the ladder's. Only its score in the profiles changes."
    return word, t.format(to=str((f or {}).get("to") or "the ladder's format"), why=why)


def same_score_words(val, n, total=None):
    """one score every listed profile shares, as one line, the same on the formats map and Changes (review 7, 5):
    "600 in all 3 profiles", "-500 in 2 of 4 profiles" (total: the profiles the library scores, when known), "1 in
    both profiles" (review 6, F1-9: two are "both", never "all 2")"""
    if isinstance(total, int) and total > n:
        return f"{val} in {n} of {total} profiles"
    return f"{val} in both profiles" if n == 2 else f"{val} in all {n} profiles"


def one_score_words(val, name, total=None):
    """a score only one of the library's profiles gives, in same_score_words' form with that profile named (review 8,
    8): "2,150 in 1 of 4 profiles (1080p)"; just "1080p: 2,150" when the library's profile count isn't known or is 1"""
    if isinstance(total, int) and not isinstance(total, bool) and total > 1:
        return f"{val} in 1 of {total} profiles ({name})"
    return f"{name}: {val}"


def wiz_map_line_html(line):
    """one formats-map score line as HTML. The score stays whole on its line (white-space nowrap), and a profile
    named after it ("2,150 in 1 of 4 profiles (1080p)", review 8) may go to the next line instead of spilling into
    the next column (final check, 2026-12-19)"""
    head, sep, tail = line.rpartition(" (")
    if sep and line.endswith(")") and re.search(r" in 1 of \d+ profiles\Z", head):
        return f"<span class=wsl>{_e(head)}</span> ({_e(tail)}"
    return f"<span class=wsl>{_e(line)}</span>"


def wiz_map_scores(scores, total=None):
    """a format's scores as lines: "HD-1080p: 100 → 0", "not scored" when it has none. Review 2 (18): when every
    profile has the same score (and the same change), one line says it once ("-10,000 in all 3 profiles"). total: the
    profiles the library scores (the map's "profiles"), so a score in some of them says "2 of 4" """
    out, same = [], []
    for x in scores or ():
        if not (isinstance(x, list) and len(x) == 3 and isinstance(x[1], int)):
            continue
        after = "deleted" if x[2] is None else (fmt_n(x[2]) if isinstance(x[2], int) else "?")
        val = fmt_n(x[1]) + ("" if x[2] == x[1] else f" → {after}")
        out.append(f"{x[0]}: {val}")
        same.append(val)
    if len(same) > 1 and len(set(same)) == 1:
        return [same_score_words(same[0], len(same), total)]
    if len(same) == 1:
        return [one_score_words(same[0], out[0][:-len(same[0]) - 2], total)]
    return out or ["not scored"]


def wiz_map_no_change(f):
    """is this ladder_map row one the plan leaves exactly as it is (already the ladder's, every score the same)? Those
    rows fold behind a count on the map page (review 2, item 18)"""
    if not isinstance(f, dict) or f.get("fate") != "ladder":
        return False
    return all(isinstance(x, list) and len(x) == 3 and x[1] == x[2] for x in f.get("scores") or ())


def wiz_map_rollout(ro, file_only):
    """the 1.0.9 two-round rollout for one library, one fact a line ([] when it isn't in a round)"""
    ro = ro if isinstance(ro, dict) else {}
    later = "round 2" if ro.get("held") else "this plan"
    lines = []
    if ro.get("stage") == "P1" and ro.get("update"):
        # a library past the 1.0.9 rollout whose update adds formats that rely on the marker: no "round 2" here
        later = "the next plan" if ro.get("held") else "this plan"
        lines = (["New formats in this update rely on the file marker.",
                  "Run plan again on Changes. The plan checks the file marker first.",
                  "Then Apply adds them."]
                 if ro.get("held") else
                 ["New formats in this update rely on the file marker.",
                  "The file marker was checked on your library. This plan adds them."])
    elif ro.get("stage") == "P0":
        lines = ["This plan is round 1 of 2.",
                 f"Round 1 adds only {arrtool.FILE_MARKER_CF} (0 points). It marks files on disk.",
                 "Apply it, then run plan again.",
                 "Round 2 makes the changes listed here."]
    elif ro.get("stage") == "P1" and ro.get("held"):
        lines = ["Round 1 is applied.",
                 "Round 2 waits: run plan again on Changes. The plan checks the file marker first.",
                 "Round 2 makes the changes listed here."]
    elif ro.get("stage") == "P1":
        lines = ["This plan is round 2 of 2. The file marker was checked on your library."]
    if file_only:
        lines.append(f"File-only formats score files on disk, never a release. {later.capitalize()} adds them.")
    return lines


def render_wizard_map(pd, cfg, busy=False, plan_at=None, plan_rc=None, applied=False):
    """/wizard?map=1: per library, the formats it already has and what the plan does with each (kept, updated,
    renamed, deleted, held), what the ladder adds (with the file-only formats of the 1.0.9 rollout's round 2), and
    which profiles get Upgrades Allowed turned on. Then where to change it: links to the existing controls only"""
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    lead = ["<ul class=wwords>", "<li>What the plan would do with the formats your libraries already have.</li>",
            "<li>Nothing has changed yet: the plan only reads.</li>",
            "<li>Nothing is sent until you press Apply on Changes.</li>"]
    if applied:
        lead.append("<li>A plan was applied before. This shows the newest plan.</li>")
    out = ["".join(lead) + "</ul>"]
    if plan_at:
        # the page's normal date style ("today 10:55 · 3 h ago", the full date on hover), a plain line
        out.append(f"<p class=mut>Plan made {when_rel_html(plan_at, datetime.datetime.now())}.</p>")
    managed = wizard_map_libraries(cfg)
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict)]
    # A5: a plan made before this page could read it (1.0.10 and older) has no map: one notice at the top, not the
    # same sentence in every library's card
    stale = [str(x.get("instance")) for x in libs if x.get("mode") != "protect" and not isinstance(x.get("map"), dict)]
    if stale and not busy:
        out.append("<section class=info><h2>Make a new plan to see this map</h2><ul class=wwords>"
                   "<li>The newest plan is older than this page, so it can't show how your formats line up.</li>"
                   f"<li>Not shown: {_e(', '.join(stale[:10]))}.</li>"
                   "<li>A new plan only reads. Nothing is sent until you press Apply.</li></ul>"
                   "<p><a class=btn href='/changes#plan'>Make a new plan on Changes →</a></p></section>")
    if busy:
        out.append("<section class=info><h2>A plan is being made…</h2><p>This page reloads until it is ready."
                   "</p></section>")
    elif not managed:
        out.append("<section class=warn><h2>Nothing is managed yet</h2><ul class=wwords>"
                   "<li>Every library is Read only, so the plan changes no format.</li>"
                   "<li>Make one library Managed on <a href='/wizard?step=3'>wizard step 3</a>.</li>"
                   "<li>Name its quality profile on <a href='/wizard?step=4'>step 4</a>.</li></ul></section>")
    elif plan_rc not in (None, 0) or (pd or {}).get("error"):
        out.append("<section class=warn><h2>The plan didn't finish</h2><p>Changes shows why, with Run plan to try "
                   "again.</p><p><a class=btn href='/changes#plan'>Open Changes →</a></p></section>")
    elif not libs:
        out.append("<section><h2>No plan yet</h2><p>Run plan on Changes. It only reads.</p>"
                   "<p><a class=btn href='/changes#plan'>Open Changes →</a></p></section>")
    shown = 0
    for lib in libs if not busy else ():
        n = str(lib.get("instance"))
        if lib.get("mode") == "protect":
            continue
        c = insts.get(n) if isinstance(insts.get(n), dict) else {}
        head = (f"<section id='map-{_e(fmt_slug(n))}'><h2>{_e(n)} <span class=mut>"
                f"{_e(mode_words(lib.get('mode'), c.get('ladder'), lib.get('pack')))}</span></h2>")
        m = lib.get("map")
        if lib.get("unproven"):
            out.append(head + f"<p class=warn>{_e(arrtool.unproven_words(n, lib, False))}.</p><p><a class=btn "
                       "href='/changes'>Open Changes →</a></p></section>")
            continue
        if not isinstance(m, dict):
            continue                                    # said once, in the notice at the top
        shown += 1
        fmts = [f for f in m.get("formats") or [] if isinstance(f, dict) and f.get("name")]
        map_total = len(m["profiles"]) if isinstance(m.get("profiles"), list) else None
        file_only = [str(x) for x in m.get("file_only") or []]
        added = [str(x) for x in m.get("added") or [] if str(x) not in file_only]
        sec = [head]
        ro = wiz_map_rollout(lib.get("rollout"), file_only)
        if ro:
            sec.append("<ul class=wwords>" + "".join(f"<li>{_e(t)}</li>" for t in ro) + "</ul>")
        words = [(f, *wiz_map_fate(f)) for f in fmts]
        counts = collections.Counter(w for _f, w, _t in words)
        if fmts:
            sec.append("<h3>Your formats</h3><ul class=wwords>" + "".join(
                f"<li>{_e(plural(counts[w], 'format'))}: {_e(w.lower())}</li>" for w in WIZ_MAP_ORDER if counts[w])
                + (f"<li class=mut>{_e(plural(_int(m.get('more')), 'more format'))} not listed.</li>"
                   if _int(m.get("more")) else "") + "</ul>")
            rows, same_rows = [], []
            for w in WIZ_MAP_ORDER:
                for f, fw, t in words:
                    if fw != w:
                        continue
                    name = str(f["name"])
                    fate = f.get("fate")
                    if fate in ("renamed", "deleted"):
                        # review 3 (B6): the cell names where to choose; the choices are said once, under the tables
                        ch = (f"<a href='/changes#{_e(fmt_anchor(pd, n, name))}' title='Let the tool take it over, or "
                              f"Keep mine separate'>Choose on Changes →</a>" if fmt_anchor(pd, n, name) != "formats"
                              else "")
                    elif fate == "kept_scored":
                        ch = (f"<a href='/changes#{_e(fmt_anchor(pd, n, name))}' title='Keep it scored as it is, or "
                              "Stop scoring it'>Choose on Changes →</a>")
                    elif fate == "beside":
                        ch = "<a href='/changes#whose' title='Keep it scored as it is'>Choose on Changes →</a>"
                    elif fate == "held_delete":
                        ch = "<a href='/changes#add'>Delete unused formats: a decision on Changes</a>"
                    else:
                        ch = ""
                    sc = "<br>".join(wiz_map_line_html(x) for x in wiz_map_scores(f.get("scores"), map_total))
                    if wiz_map_no_change(f) and not ch:
                        # review 2 (18): a row the plan doesn't touch is one line: its name and its score
                        same_rows.append(f"<tr><td>{_e(name)}</td><td>{sc}</td></tr>")
                        continue
                    rows.append(f"<tr><td>{_e(name)}</td><td>{sc}</td><td><b>{_e(fw)}</b><br>{_e(t)}</td>"
                                f"<td>{ch}</td></tr>")
            if rows:
                # the formats the plan changes (or that have a note) first, then the ones it leaves alone, folded
                # review 3 (B6): every library's table has the same column widths, so the cards line up
                sec.append("<table class=wmap><colgroup class=wmcols><col class=wm-f><col class=wm-s><col class=wm-d>"
                           "<col class=wm-c></colgroup><tr><th>Format</th><th>Score now → after</th><th>What the plan does"
                           "</th><th>Change it</th></tr>" + "".join(rows) + "</table>")
            if same_rows:
                sec.append(f"<details class=wsame{'' if rows else ' open'}><summary>"
                           f"{_e(plural(len(same_rows), 'format'))} kept, no change "
                           "<span class=mut>(already the ladder's)</span></summary>"
                           "<table class='wmap wmap1'><tr><th>Format</th><th>Score</th></tr>"
                           + "".join(same_rows) + "</table></details>")
        else:
            sec.append("<p>This library has no formats of its own yet.</p>")
        if added:
            sec.append(f"<h3>The ladder adds {_e(plural(len(added), 'format'))}</h3><ul class=wwords>"
                       + "".join(f"<li>{_e(x)}</li>" for x in added[:60])
                       + (f"<li class=mut>and {len(added) - 60} more</li>" if len(added) > 60 else "") + "</ul>")
        ro_ = lib.get("rollout") if isinstance(lib.get("rollout"), dict) else {}
        # round 1 adds the marker alone (said in the lines above); the rest of the file-only formats wait for round 2
        fo = [x for x in file_only if not (ro_.get("held") and x == arrtool.FILE_MARKER_CF)]
        if fo:
            sec.append(f"<h3>File-only formats {'round 2 adds' if ro_.get('held') else 'it adds'} ({len(fo)})</h3>"
                       "<ul class=wwords>" + "".join(f"<li>{_e(x)}</li>" for x in fo) + "</ul>")
        up = [str(x) for x in m.get("upgrades_on") or []]
        if up:
            sec.append("<h3>Upgrades Allowed turned on</h3><ul class=wwords>"
                       + "".join(f"<li>{_e(x)}</li>" for x in up)
                       + "<li class=mut>A profile with it off is never searched for upgrades.</li></ul>")
        out.append("".join(sec) + "</section>")
    ro_libs = [str(x.get("instance")) for x in libs if x.get("mode") == "protect"]
    if ro_libs and not busy:
        out.append("<p class=mut>Read only, so not planned: " + _e(", ".join(ro_libs[:10])) + ".</p>")
    if shown:
        out.append("<section id=map-change><h2>Change it before Apply</h2><ul class=wwords>"
                   "<li>A format of yours the plan sets to 0: Keep it scored as it is, on <a href='/changes#whose'>Changes</a>. "
                   "Its points then add to the ladder's.</li><li>A format of yours your settings hand over: "
                   "Let the tool take it over, or Keep mine separate, on <a href='/changes#own-formats'>Changes</a>.</li>"
                   "<li>A format you didn't build: Keep it scored as it is, or Stop scoring it, on "
                   "<a href='/changes#formats'>Changes</a>.</li>"
                   "<li>Move a release group to another rank: try it on <a href='/what-if'>What if</a>, then Move a "
                   "group on <a href='/changes#add'>Changes</a>.</li>"
                   "<li>Change one format's score: Score override on <a href='/changes#add'>Changes</a>.</li>"
                   "<li>Then run plan again on Changes. This page shows the new plan.</li></ul>"
                   "<p><a class=btn href='/changes#plan'>Read the plan on Changes →</a></p></section>")
    out.append("<p><a href='/wizard?done=1'>← Back to the wizard's summary</a></p>")
    # the heading is the words of the links that lead here (Setup, the wizard's summary)
    # review 3 (B6): Setup's Steps link here, so the Steps tab is the one marked (not "Setup wizard")
    return page("Setup wizard", "".join(out), refresh=10 if busy else False,
                h1=SETUP_MAP_WORDS, current="/setup", doc_title=SETUP_MAP_WORDS)


LOG_EXTRA = ("sweep", "service", "plan", "apply", "page-write", "cfcache")
LOG_LINES = 400
# verify, plan and apply: when the newest run is longer than LOG_LINES, the page shows that run whole from its =====
# line, up to LOG_RUN_CAP lines (read from the last LOG_RUN_BYTES of the file): a failing library is never cut off
LOG_WHOLE_RUN = ("verify", "plan", "apply")
LOG_RUN_CAP = 2000
LOG_RUN_BYTES = 512 * 1024
# logs that aren't one job's runs (the service's own lines, the page's writes, the cookie cache): no "last run"
# advice above them and no Tasks row to open
LOG_NO_RUNS = ("service", "page-write", "cfcache")
# the logs Changes' Run plan and Apply write: their advice points to Changes, not Tasks
LOG_CHANGES = ("plan", "apply")
# the logs that aren't a job's: their names on the Logs page (a job's is its Tasks name, job_label)
LOG_LABELS = {"service": "Service (the scheduler and the page)", "plan": "Plan", "apply": "Apply",
              "page-write": "Page buttons that change something", "cfcache": "Cloudflare cookie cache"}


def log_label(n):
    """a log's name on the Logs page: a job's Tasks name, or the name of the service's own logs"""
    return LOG_LABELS.get(n) or job_label(n)[0]


LOG_FIND_MIN = 20       # a log with fewer lines than this shows no find box or Every line / Errors only filter


def log_names():
    return tuple(JOB_ORDER) + LOG_EXTRA


def render_tasks(st, anchors=None, q=None):
    """/system/tasks: every job with its result, last and next run, run time and Run now (as Sonarr's System → Tasks)"""
    # a job's summary names its files as the container sees them (/config/...): on Unraid's local connection, one
    # line says which host folder that is (the template's, as About says next to each path)
    host = (f"<p class=mut id=config-folder>Paths under <code>/config</code> (a backup's folder, a log) are inside "
            f"the container: on Unraid <code>/config</code> is <code>{_e(UNRAID_CONFIG_DIR)}</code> by default.</p>"
            if st.get("connection") == "local" else "")
    rb = st.get("run_batch") if isinstance(st.get("run_batch"), dict) else None
    mp = st["jobs"].get("mover-pause") or {}
    # the block's own settings aren't in st: one that is set up shows as soon as it is on
    jobs = {n: j for n, j in st["jobs"].items() if n != "mover-pause" or not mover_job_hidden(
        st.get("connection") == "static", mp.get("enabled"), mp.get("last"), None)}
    return page("Tasks", render_sweep_task(st) + run_all_row(st.get("run_all")) + run_queue_html(st.get("run_queue"), rb) +
                render_jobs(jobs, st.get("now"), log_links=True,
                                                         configured=st.get("configured"),
                                                         fix_counts=st.get("to_fix"), anchors=anchors,
                                                         old_n=(st.get("run_all") or {}).get("old")
                                                         if isinstance(st.get("run_all"), dict) else None,
                                                         view=tasks_view(q),
                                                         notes={"fleet": st.get("fleet_note") or ""}) + host
                + zone_note("Run times and next runs"),
                refresh=(10 if st.get("run_queue") else 30)
                if st.get("run_queue") or any(j.get("running") or j.get("queued") for j in st["jobs"].values())
                else False)


LOG_RUN_RX = re.compile(r"^===== (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):\d\d ")
# 1.3.0 (F16-1, F16-2): whole words, so a title such as "The Terror" is no error; KeyError and the like by their capital
LOG_ERROR_RX = re.compile(r"\berrors?\b|(?-i:\b[A-Z]\w*(?:Error|Exception)\b)|\bfail(?:s|ed|ing|ures?)?\b|\btraceback\b|"
                          r"\bexceptions?\b|\brefused\b|\babort(?:s|ed)?\b|safety stop|\btimed out\b|\bcrashed\b|\bheld:|"
                          r"(?-i:\bSTOP: |^Killed\b)|\bnot reachable\b|\bcould(?: not|n't)\b|\bpermission denied\b|"
                          r"\bHTTP (?:Error )?[45]\d\d\b|^\s+formats: .*\b(?:missing|unexpected): ", re.I)
# the time in front of a line: a job's (hour:minute:second) or the service's own (month-day hour:minute)
LOG_STAMP_RX = re.compile(r"^(?:\d\d-\d\d )?\d\d:\d\d(?::\d\d)? ")
LOG_Q_RX = re.compile(r"^[^\x00-\x1f\x7f]{1,100}\Z")
# not an error, though the words match: a count of none ("652 parser checks, 0 failures") and a problem that cleared
# ("RESOLVED apply from the page failed: resolved after 2 h")
_LOG_ZERO_FAIL_RX = re.compile(r"(?<![\d.,])0 (?:health )?(?:fail\w*|errors?\b(?:\(s\))?|not reachable\b)", re.I)
_LOG_RESOLVED_RX = re.compile(r"(?:^|\s)RESOLVED\s")


def log_line_is_error(ln):
    """does a log line read as an error (red, and kept by Errors only)?"""
    t = LOG_STAMP_RX.sub("", str(ln))
    return not _LOG_RESOLVED_RX.search(t) and bool(LOG_ERROR_RX.search(_LOG_ZERO_FAIL_RX.sub("", t)))


def log_run_ids(lines):
    """each run's ===== line in lines -> its anchor, in order (run-YYYYMMDD-HHMM; a second run in the same minute
    gets -2): the ids log_view gives, the ones Tasks' dots link to. -> [(line index, anchor)]"""
    out, seen = [], collections.Counter()
    for i, ln in enumerate(lines or []):
        m = LOG_RUN_RX.match(str(ln))
        if m:
            a = "run-{}{}{}-{}{}".format(*m.groups())
            seen[a] += 1
            out.append((i, a + (f"-{seen[a]}" if seen[a] > 1 else "")))
    return out


def log_line_count(path):
    """how many lines a log file holds (as splitlines counts them); 0 when it can't be read"""
    n, last = 0, b""
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                n += chunk.count(b"\n")
                last = chunk[-1:]
    except OSError:
        return 0
    return n + (1 if last and last != b"\n" else 0)


def log_lines_shown(path, job, count=True):
    """the lines the log page shows -> (lines, how many earlier lines of the file it leaves out). The last LOG_LINES
    lines; for verify, plan and apply, when their newest run is longer than that, the whole run from its ===== line
    (at most LOG_RUN_CAP lines), so the libraries at its top are never cut off. count=False: the earlier lines
    aren't counted (0)"""
    whole = job in LOG_WHOLE_RUN
    lines = tail(path, LOG_RUN_CAP + 1, LOG_RUN_BYTES) if whole else tail(path, LOG_LINES)
    if whole and len(lines) > LOG_RUN_CAP:
        lines = lines[-LOG_RUN_CAP:]
    elif whole and lines:
        try:
            cut_mid = os.path.getsize(path) > LOG_RUN_BYTES
        except OSError:
            cut_mid = False
        if cut_mid:
            lines = lines[1:]           # the read started inside a line: its first line is cut in two
    if whole and len(lines) > LOG_LINES:
        heads = log_run_ids(lines)
        start = heads[-1][0] if heads else 0
        lines = lines[start:] if len(lines) - start > LOG_LINES else lines[-LOG_LINES:]
    return lines, (max(0, log_line_count(path) - len(lines)) if count else 0)


LOG_FIND_BYTES = 40 * 1024 * 1024       # a search over all logs reads at most this much, the newest files first
LOG_RUN_ID_RX = re.compile(r"run-\d{8}-\d{4}(?:-\d{1,3})?\Z")


def log_copies(path):
    """a log file and its older copies (RotatingLog), the newest first"""
    return [p for p in [path] + [f"{path}.{i}" for i in range(1, LOG_KEEP + 1)] if os.path.isfile(p)]


def log_file_lines(path, q=""):
    """every line of one log file; [] when it can't be read, or when q isn't in it anywhere"""
    try:
        with open(path, "rb") as fh:
            text = fh.read(2 * LOG_MAX).decode("utf-8", errors="replace")
    except OSError:
        return []
    return text.splitlines() if not q or q.lower() in text.lower() else []


def log_matches(path, level="", q="", most=LOG_LINES):
    """1.3.0 (F16-4): the newest lines of one file that hold q (and read as errors) -> ([(the run's ===== line or "", its
    anchor or "", the line)], oldest first, whether there are more). A line is compared as the page shows it, with its
    secrets blanked: a search never tells whether a key is in there"""
    lines, ql, out, clean = log_file_lines(path, q), q.lower(), [], lambda x: SECRET_RX.sub("[redacted]", no_names(x))
    ids = log_run_ids(lines)
    for i in range(len(lines) - 1, -1, -1):
        while ids and ids[-1][0] > i:
            ids.pop()
        ln = lines[i]
        if not ln.strip() or ids and ids[-1][0] == i or ql not in ln.lower() or level == "error" and not log_line_is_error(ln):
            continue
        ln = clean(ln)
        if ql in ln.lower():
            if len(out) >= most:
                return out[::-1], True
            out.append((clean(lines[ids[-1][0]]) if ids else "", ids[-1][1] if ids else "", ln))
    return out[::-1], False


def log_find(path, level="", q=""):
    """a log's lines for the filtered view: the matches of the file and its older copies, at most LOG_LINES, each run's
    ===== line above its own -> (lines, the matches, whether there are more)"""
    got, more = [], False
    for p in log_copies(path):
        if len(got) >= LOG_LINES:
            more = more or bool(log_matches(p, level, q, 0)[1])
            break
        rows, cut = log_matches(p, level, q, LOG_LINES - len(got))
        got, more = rows + got, more or cut
    out, head = [], ""
    for h, _a, ln in got:
        if h and h != head:
            out.append(h)
        head = h
        out.append(ln)
    return out, len(got), more


def log_one_run(path, run):
    """one run whole, from the file or an older copy (at most LOG_RUN_CAP lines, its last ones) -> [line]"""
    for p in log_copies(path) if LOG_RUN_ID_RX.match(str(run)) else ():
        lines = log_file_lines(p)
        ids = log_run_ids(lines)
        for k, (i, a) in enumerate(ids):
            if a == run:
                rows = lines[i:ids[k + 1][0] if k + 1 < len(ids) else None]
                while rows and not rows[-1].strip():
                    rows.pop()
                rows = rows[:1] + rows[1:][-(LOG_RUN_CAP - 1):]
                return [SECRET_RX.sub("[redacted]", no_names(x)) for x in rows]
    return []


def log_find_all(d, q):
    """the Logs list's search: every log and its older copies, the file written last first, at most LOG_LINES matches and
    LOG_FIND_BYTES read -> ([(log name, run's ===== line, anchor, line)], newest first, whether something was left out)"""
    files = []
    for n in log_names():
        for p in log_copies(os.path.join(d, f"{n}.log")):
            try:
                st_ = os.stat(p)
            except OSError:
                continue
            files.append((-st_.st_mtime, n, p, st_.st_size))
    out, left, more = [], LOG_FIND_BYTES, False
    for _at, n, p, size in sorted(files):
        if len(out) >= LOG_LINES or size > left:
            more = True
            continue
        left -= size
        rows, cut = log_matches(p, q=q, most=LOG_LINES - len(out))
        more = more or cut
        out += [(n, h, a, ln) for h, a, ln in rows[::-1]]
    return out, more


def log_find_form(q):
    """the search box above the Logs list"""
    return ("<form method=get action='/system/logs' class=filters><label class=sr for=laq>Find in all logs</label>"
            f"<input type=search id=laq name=q maxlength=100 value='{_e(q)}' placeholder='find in all logs'><button>Find</button>"
            + (" <a href='/system/logs'>Clear</a>" if q else "") + "</form>")


def log_find_html(d, q):
    """the Logs list's search result: each hit with its log, its run and a link to that run whole"""
    rows, more = log_find_all(d, q)
    said = (f"<p class='mut logshow'>{count_words(len(rows), 'line')} in all logs and their older copies "
            f"{'contain' if len(rows) != 1 else 'contains'} “{_e(q)}”, the newest file first."
            + (" There may be more: not everything was read. Search inside one log for the rest." if more else "") + "</p>")
    if not rows:
        return said + "<section class=empty><h2>No line matches</h2><p>Try fewer or other words.</p></section>"
    out = []
    for n, h, a, ln in rows:
        href = page_url("/system/logs", job=n, run=a or None, q=None if a else q)
        when = " ".join(h.split()[1:3])[:16] if h else ""
        out.append(f"<tr><td><a href='{_e(href)}'>{_e(log_label(n))}</a>" + (f"<div class=mut>{_e(when)}</div>" if when else "")
                   + f"</td><td><code{' class=lerr' if log_line_is_error(ln) else ''}>{_e(ln[:300])}</code></td></tr>")
    return said + "<section><table class=logfind><tr><th>log</th><th>line</th></tr>" + "".join(out) + "</table></section>"


def log_shown_anchors(state_dir, names):
    """{job: the run anchors its log page shows now}: Tasks' dots link only to these"""
    d = os.path.join(state_dir, "logs")
    return {n: {a for _, a in log_run_ids(log_lines_shown(os.path.join(d, f"{n}.log"), n, count=False)[0])}
            for n in names}


def log_view(lines, level="", q=""):
    """a log's lines for the page: each run's ===== line gets an anchor (run-YYYYMMDD-HHMM, the one Tasks' dots link
    to); level=error keeps lines that read as errors, q= lines containing that text (case ignored). A run's =====
    line stays when any of its lines is kept. -> (html, lines kept)"""
    out, kept, head, head_out = [], 0, None, True
    ids = dict(log_run_ids(lines))
    want = log_line_is_error if level == "error" else (lambda x: True)
    ql = q.lower()
    for i, ln in enumerate(lines):
        if i in ids:
            head, head_out = f"<span class=lrun id='{ids[i]}'>{_e(ln)}</span>", False
            if not (level or q):
                out.append(head)
                head_out = True
            continue
        if not want(ln) or (ql and ql not in ln.lower()):
            continue
        if head and not head_out:
            out.append(head)
            head_out = True
        cls = " class=lerr" if log_line_is_error(ln) else ""
        out.append(f"<span{cls}>{_e(ln)}</span>")
        kept += 1
    return "\n".join(out), kept


def log_what_to_do(job, lines, j=None):
    """above a log whose last run went wrong: what to do, in words, from its last error line (a refused key, an app
    that didn't answer, a config check that failed, a bug), with the links to where it is fixed. One "What to do"
    section: it names each app the log says wasn't reachable and where to fix it (log_next_steps), and is
    log_next_steps' own section when the last run has no error line. The service's own log (and the page's writes,
    the cookie cache) aren't runs of a job: nothing is said above them. A RESOLVED line and "0 failures" aren't errors.
    Plan and apply are Changes' runs: their advice and button point there, not to Tasks. j: the job's view: while it runs,
    or when its last run neither failed nor needs setup, nothing is said, whatever words its log holds"""
    if job in LOG_NO_RUNS or isinstance(j, dict) and (j.get("running") or job_pill(
            job, dict(j, queued=False, waits_setup=False))[0] not in ("failed", "setup", "never")):
        return ""
    run = []
    for ln in lines or []:
        if LOG_RUN_RX.match(str(ln)):
            run = []
        else:
            run.append(str(ln))
    errs = [x for x in run if log_line_is_error(x)]
    if not errs:
        # the newest run only: an earlier run's FAIL or unreachable app is not what to do after a run that passed
        return log_next_steps(job, run)
    on_changes = job in LOG_CHANGES
    again = ("run plan again on <a href='/changes#plan'>Changes</a>" if on_changes else
             "run it again from <a href='/system/tasks#job-" + _e(job) + "'>Tasks</a>")
    last = LOG_STAMP_RX.sub("", errs[-1]).strip()
    app = job_error_app(job, last)
    ew = error_words(last, app)
    tm = _JOB_LIMIT_RX.search(last) if "TIMED OUT:" in last else None
    if tm:
        # the time limit stopped it, not an error: where the limit is set (as job_timeout_fold says it above), and the log
        # line itself as the last error
        mins = tm.group(1) or tm.group(2)
        where = (f"on <a href='{_e(job_limit_url(job))}'>Settings → Schedule</a>" if schedule_job_known(job) and job != "sweep"
                 else f"in the config file (service.jobs.{_e(job)}.timeout_min)")
        what = (f"It was stopped after {_e(mins)} minutes, its time limit: not an error. The lines below show how far "
                f"it got. If it needs longer (a large library can), raise the limit {where}, then {again}.")
        return (f"<section class=warn><p><b>What to do:</b> {what}</p><p class=mut>Last error: "
                f"<code>{_e(last[:ERR_DETAIL_MAX])}</code></p><p>"
                + ("<a class='btn small' href='/changes#plan'>Open Changes →</a>" if on_changes else
                   f"<a class='btn small' href='/system/tasks#job-{_e(job)}'>Open it on Tasks →</a>") + "</p></section>")
    if looks_like_bug("\n".join(errs)) or any(LOG_STAMP_RX.sub("", x).startswith("Traceback") for x in errs) or ew.kind == "bug":
        what = ("It stopped on an error inside Optimizearr itself: a bug, not a setting. <a href='/system/about#support'>"
                f"Download the support bundle</a> and open an issue. First {again}; it may pass.")
    elif job == "verify" and _NO_TITLE_RX.search(last) and not any(re.search(r"\bFAIL\b", str(x)) for x in run):
        what = NO_TITLE_FIX
    elif job == "verify" and ew.kind in ("said", "unknown"):
        what = ("A test release didn't score as expected: usually a format or score was edited in Radarr/Sonarr. Press "
                "<a href='/system/tasks#job-drift'>Check for edits</a>, then <a href='/changes#plan'>Run plan and "
                "Apply</a> on Changes puts it back. The "
                "config check runs again after Apply.")
    elif ew.kind not in ("said", "unknown"):
        # the class's own words and links (a refused key, no answer, a web page, a full disk …)
        what = f"<span class=errp>{_e(ew.said)}{' ' + ew.fix if ew.fix else ''}</span> Then {again}."
    else:
        what = f"Read the last red lines below; when it is fixed, {again}."
    down = "".join(f"<p>{x}</p>" for x in log_down_steps(run))
    btn = ("<a class='btn small' href='/changes#plan'>Open Changes →</a>" if on_changes else
           f"<a class='btn small' href='/system/tasks#job-{_e(job)}'>Open it on Tasks →</a>")
    return (f"<section class=warn><p><b>What to do:</b> {what}</p>{down}<p class=mut>Last error: "
            f"<code>{_e(plain_error(last)[:ERR_DETAIL_MAX])}</code></p>"
            f"<p>{btn}</p></section>")


LOG_UNREACHABLE_RX = re.compile(r"(?i)not reachable:\s*([A-Za-z0-9_.-]{1,60}(?:,\s*[A-Za-z0-9_.-]{1,60}){0,9})")


def log_down_steps(lines):
    """each app the log's tail says was not reachable, with where to fix it"""
    out = []
    names = []
    for ln in (lines or [])[-200:]:
        m = LOG_UNREACHABLE_RX.search(str(ln))
        if m:
            names += [x.strip() for x in m.group(1).split(",") if x.strip() and x.strip() not in names]
    for n in names[:5]:
        out.append(f"{_e(n)} didn't answer: check its address and key on <a href='/settings?tab=libraries#lib-"
                   f"{_e(urllib.parse.quote(n, safe='-_.'))}'>Settings → Libraries</a>, and whether it runs "
                   "(<a href='/apps'>Apps</a>).")
    return out


def log_next_steps(job, lines):
    """under a log that ends in a failure, what to do next (a failed config check, an app that didn't answer);
    "" when the log names neither"""
    tail_ = (lines or [])[-200:]
    out = log_down_steps(tail_)
    if job == "verify" and any(re.search(r"\bFAIL\b", str(ln)) for ln in tail_):
        out.append("A format or score in Radarr/Sonarr differs from your config: someone edited it in Radarr/Sonarr, or the last "
                   "plan wasn't applied. <a href='/changes#plan'>Changes → Run plan</a> shows the difference, and "
                   "Apply puts your values back.")
    return ("<section class=warn><h2>What to do</h2>" + "".join(f"<p>{x}</p>" for x in out) + "</section>") \
        if out else ""


# "How to read this log": the markers every log has, then the config check's (verify, plan and apply print them) and
# the plan's (plan and apply)
LOG_LEGEND_RUNS = ("<li><b>=====</b> with a date and time starts a run; <b>=====</b> or <b>##</b> with a library's "
                   "or a title's name starts that part of the run.</li>")
LOG_LEGEND_ALL = ("<li><b>note:</b> for your information. <b>STOP:</b> the command refused or gave up, and says why. "
                  "<b>CRASHED:</b> it stopped on an error in Optimizearr itself.</li>")
LOG_LEGEND_CHECK = ("<li><b>[ok]</b> a test release scored as expected. <b>[FAIL]</b> it didn't: the next line lists "
                    "the formats it got, the ones missing and the ones it shouldn't have. <b>??</b> it couldn't be "
                    "checked.</li>")
LOG_LEGEND_PLAN = ("<li><b>CF</b> = custom format. <b>CREATE CF</b> / <b>UPDATE CF</b> / <b>DELETE CF</b> = a "
                   "custom format the plan would add, change or delete. <b>!!</b> = a "
                   "format that would be deleted while a profile still scores it.</li>"
                   "<li>\"dry run (add --apply)\" and \"apply with: …\" are the command line's hints. On the page "
                   "the button does that.</li>")
LOG_CHECK_MARKS = ("verify", "plan", "apply")


def log_legend(job):
    """the "How to read this log" fold for one log: only the markers that log can hold"""
    return ("<details class=logkey><summary>How to read this log</summary><ul>"
            + ("<li>Each line starts with its date and time (month-day hour:minute).</li>" if job in LOG_NO_RUNS
               else LOG_LEGEND_RUNS) + LOG_LEGEND_ALL
            + (LOG_LEGEND_CHECK if job in LOG_CHECK_MARKS else "")
            + (LOG_LEGEND_PLAN if job in LOG_CHANGES else "") + "</ul></details>")


def log_last_result(job, j):
    """above a log: the job's last result, as its Tasks row says it (a pill, then the result in plain words with the
    links to where it is fixed: job_failed_html / job_result_html), from the service's jobs"""
    if not isinstance(j, dict):
        return ""
    kind, pill = job_pill(job, j)
    when = f" {_when(j.get('last'))}" if j.get("last") else ""
    said = (job_failed_html(job, j) if kind in ("failed", "setup", "fixed") else
            job_result_html(j.get("summary")) if j.get("summary") else "")
    # "Its log" is the page this is on: its words stay, not a link to itself
    said = re.sub(r"<a href='/system/logs\?job=" + re.escape(_e(job)) + r"(?:&amp;[^'<>]*)?'>([^<]*)</a>", r"\1",
                  str(said))
    return f"<div class=lastres><p class=pans><b>Last result:</b> {pill}{when}</p>{said}</div>"


def render_logs(state_dir, job=None, now=None, level="", q="", jobs=None, run=""):
    """/system/logs: one row per log, and a search over all of them (?q=); ?job=NAME its last lines (redacted, as
    everywhere; for verify, plan and apply the newest run whole: log_lines_shown), ?level=error and ?q= to narrow them, over
    the whole log and its older copies; ?run= one run whole"""
    d = os.path.join(state_dir, "logs")
    q = q if isinstance(q, str) and LOG_Q_RX.match(q) else ""
    if job and run and (one := log_one_run(os.path.join(d, f"{job}.log"), run)):
        name = log_label(job)
        body = (f"<p class=mut><a href='/system/logs'>All logs</a> · One run of the {_e(name)} log"
                + (f", its last {count_words(len(one) - 1, 'line')}" if len(one) >= LOG_RUN_CAP else ", whole")
                + f". <a class=nw href='{_e(page_url('/system/logs', job=job))}'>The newest lines →</a></p>" + log_legend(job)
                + f"<section><pre class=full>{log_view(one)[0]}</pre></section>")
        return page(f"Log: {name}", body, h1=f"Logs · {name}")
    if job:
        level = "error" if level == "error" else ""
        # where the log ends before it is read: the page script's live tail starts there (a line written meanwhile
        # may show twice, never not at all)
        at = log_stream_at(os.path.join(d, f"{job}.log"))
        lines, earlier = log_lines_shown(os.path.join(d, f"{job}.log"), job)
        while lines and not str(lines[0]).strip():
            lines = lines[1:]                    # A6: the log box never starts with a blank line
        name = log_label(job)
        if not lines and job == "sweep":
            # the upgrade search has no Run now on Tasks: it runs by itself once it is on
            body = ("<p class=mut><a href='/system/logs'>All logs</a></p><section class=empty><h2>Nothing logged yet"
                    "</h2><p>The upgrade search hasn't saved a log yet. If it is off, turn it on under "
                    f"<a class=nw href='{schedule_href('sweep')}'>Settings → Schedule</a>; once it is on, the first lines "
                    "appear here after its first batch. <a href='/search#sweep'>Upgrade search</a> shows what it "
                    "is doing now.</p></section>")
            return page(f"Log: {name}", body, h1=f"Logs · {name}")
        last = ((jobs or {}).get(job) or {}).get("last") if isinstance((jobs or {}).get(job), dict) else None
        if not lines and last:
            # it ran (Tasks says when), but its log holds nothing now: say that, not "run it" (round 26)
            body = (f"<p class=mut><a href='/system/logs'>All logs</a></p><section class=empty><h2>Nothing logged"
                    f"</h2><p>Its last run ({when_rel_html(last, now or datetime.datetime.now())}) left no lines "
                    "here: the log was cleared or rotated.</p></section>")
            return page(f"Log: {name}", body, h1=f"Logs · {name}")
        if not lines:
            how = ("<a href='/changes#plan'>Run plan on Changes</a>, then come back here." if job in LOG_CHANGES else
                   "it adds its first lines when it has something to say." if job in LOG_NO_RUNS else
                   f"<a href='/system/tasks#job-{_e(job)}'>run it from Tasks</a>, then come back here.")
            body = (f"<p class=mut><a href='/system/logs'>All logs</a></p><section class=empty><h2>Nothing logged yet"
                    f"</h2><p>{_e(name)} hasn't saved a log yet: {how}</p></section>")
            return page(f"Log: {name}", body, h1=f"Logs · {name}")
        found, kept, more = log_find(os.path.join(d, f"{job}.log"), level, q) if level or q else (lines, 0, False)
        html_ = log_view(found, level, q)[0]
        # the filter showing now is marked (a filled pill, aria-current) and said in words
        pills = quick_filters([(w, page_url('/system/logs', job=job, level=v or None, q=q or None), v)
                               for v, w in (("", "Every line"), ("error", "Errors only"))], level)
        showing = (f"<p class='mut logshow'>Showing {'errors only' if level else 'every line'}"
                   + (f" that contains “{_e(q)}”" if q else "")
                   + "." + ((f" The newest {LOG_LINES} lines" if more else f" {count_words(kept, 'line')}")
                            + " in the whole log and its older copies" + ("; older ones are left out." if more else ".")
                            if level or q else "") + "</p>")
        form = (f"<form method=get action='/system/logs' class=filters><input type=hidden name=job value='{_e(job)}'>"
                + ("<input type=hidden name=level value=error>" if level else "")
                + f"<label class=sr for=lq>Find in this log</label><input type=search id=lq name=q maxlength=100 "
                f"value='{_e(q)}' placeholder='find in this log'><button>Find</button>"
                + (f" <a href='{_e(page_url('/system/logs', job=job, level=level or None))}'>Clear</a>" if q else "")
                + "</form>")
        run_long = job in LOG_WHOLE_RUN and len(lines) > LOG_LINES
        # whole only when the run's own ===== line is the first one shown; a run longer than the page reads (2,000
        # lines or 512 KB) has its top cut, and says so
        run_whole = run_long and bool(LOG_RUN_RX.match(str(lines[0])))
        span = (f"its newest run, whole ({count_words(len(lines), 'line')})" if run_whole else
                f"the last {count_words(len(lines), 'line')} of its newest run (its top is not shown)" if run_long else
                f"the last {count_words(len(lines), 'line')}")
        cut = (f" {count_words(earlier, 'earlier line')} not shown." if earlier else "")
        # how a line or a run starts is in the "How to read this log" fold below, said once
        body = (log_last_result(job, (jobs or {}).get(job)) + log_what_to_do(job, lines, (jobs or {}).get(job)) +
                f"<p class=mut><a href='/system/logs'>All logs</a> · {span} of the {_e(name)} log ({_e(job)}.log), "
                f"newest at the bottom.{cut} <a class=nw href='#log-end'>Newest line ↓</a></p>"
                + log_legend(job)
                # a short log is read at a glance: no find box or filter (a link with ?q= or ?level= still shows them)
                + (pills + showing + form if len(lines) >= LOG_FIND_MIN or level or q else "")
                # the page script adds the lines written from here on (only with no filter: a filtered view stays as read)
                + (f"<section><pre class=full>{html_}</pre>"
                   + ("" if level or q else f"<span hidden id=live-log data-job='{_e(job)}' data-at='{_e(at)}'></span>")
                   # 1.1.2 (F1-06): where Newest line ↓ lands (live-log.mjs opens a plain view there)
                   + "<span id=log-end></span></section>" if kept or not (level or q) else
                   "<section class=empty><h2>No line matches</h2><p>Nothing in the whole log and its older copies"
                   + (" reads as an error" if level else "") + (f" contains “{_e(q)}”" if q else "")
                   + ".</p></section>"))
        return page(f"Log: {name}", body, h1=f"Logs · {name}")
    if q:
        return page("Logs", log_find_form(q) + log_find_html(d, q))
    rows, empty = [], []
    for i, n in enumerate(log_names()):
        p = os.path.join(d, f"{n}.log")
        nm = log_label(n)
        idn = f" <span class=mut>{_e(n)}.log</span>" if nm != n else ""
        # 1.1.2 (F1-06): each log's last result as Tasks' pill says it; a failed one first
        j = (jobs or {}).get(n) if isinstance((jobs or {}).get(n), dict) else None
        try:
            kind, pill = job_pill(n, j) if j else ("", "<span class=mut>-</span>")
        except Exception:                        # noqa: BLE001  an odd job view only loses its pill
            kind, pill = "", "<span class=mut>-</span>"
        try:
            st_ = os.stat(p)
        except OSError:
            # every job's log is listed: one that hasn't written yet is gray, after the others
            empty.append(f"<tr class=mut><td><a class=mut href='/system/logs?job={_e(n)}'>{_e(nm)}</a>{idn}</td>"
                         f"<td>{pill}</td><td>nothing yet</td><td>-</td></tr>")
            continue
        when = datetime.datetime.fromtimestamp(st_.st_mtime).isoformat(timespec="seconds")
        rows.append((0 if kind in ("failed", "setup") else 1, i,
                     f"<tr><td><a href='/system/logs?job={_e(n)}'>{_e(nm)}</a>{idn}</td><td>{pill}</td>"
                     f"<td>{when_text(when, now)}</td><td>{st_.st_size / 1024:.0f} KB</td></tr>"))
    rows = [r[2] for r in sorted(rows)]
    rows += empty if rows else []
    body = (log_find_form("") + "<section><table><tr><th>log</th><th>last result</th><th>last updated</th><th>size</th></tr>"
            + "".join(rows) +
            "</table><p class=mut>Each log keeps about 5 MB and three old copies. Keys and tokens are blanked.</p>"
            "</section>" if rows else "<section class=empty><h2>No logs yet</h2><p>Each job saves one when it "
            "first runs.</p></section>")
    return page("Logs", body)


def state_db_words(sd):
    """the About page's Find's title index line: SQLite and its mode, or that Find reads the last audit's list"""
    if not isinstance(sd, dict):
        return "not checked"
    if not sd.get("ok"):
        return "not in use: Find reads the last audit's list"
    if not sd.get("wal"):
        return f"SQLite. {statedb.LOCAL_STORAGE_WORDS}"
    return "SQLite database (write-ahead log)" + ("" if sd.get("fts") else ", title search without FTS5")


def about_time(x):
    """the page's usual date form ("Dec 18 14:31"); text that isn't a time stays as it is"""
    d = local_dt(x)
    if not d:
        return when_plain(x)
    return f"{MONTHS[d.month - 1]} {d.day} {d:%H:%M}"


def state_dir_health(path):
    """About's read of the state folder (owner, 2026-12-19: "can't save its own state" links here): {"free": bytes free
    on its file system or None, "writable": True / False, or None when it can't be told, "failed": why the service's
    own last save failed, or None}. "failed" is the very check the "state not writable" alert makes
    (STATE_WRITE_ERRORS: a save that failed, a full or read-only disk); "writable" is the folder's permissions only
    (os.access: root passes it, and it can't see a full disk, so the page says "permissions allow saving", never
    "can be written"). Read-only: it writes nothing, and a failed read is "unknown", never an error"""
    out = {"free": None, "writable": None, "failed": None}
    p = str(path or "")
    if not p:
        return out
    try:
        out["free"] = int(shutil.disk_usage(p).free)
    except (OSError, ValueError, TypeError):
        pass
    try:
        out["writable"] = bool(os.path.isdir(p) and os.access(p, os.W_OK | os.X_OK))
    except (OSError, ValueError, TypeError):
        pass
    with STATE_WRITE_LOCK:
        bad = sorted(STATE_WRITE_ERRORS.items())
    if bad:
        out["failed"] = str(bad[0][1])[:120]
    return out


def state_health_html(h):
    """About's free space and the state folder's write check, after its path (h: state_dir_health's): a save that
    failed first (the alert's own check), else what the permissions allow"""
    if not isinstance(h, dict):
        return ""
    free = h.get("free")
    free_w = (f"{size_text(free)} free" if isinstance(free, (int, float)) and not isinstance(free, bool)
              else "free space unknown")
    w = h.get("writable")
    if h.get("failed"):
        can = f"<span class=warn>saving failed: {_e(h['failed'])}</span>"
    else:
        can = ("<span class=ok>permissions allow saving</span>" if w is True else
               "<span class=warn>permissions don't allow saving</span>" if w is False else
               "<span class=mut>writable: unknown</span>")
    return f" <span class=sfh>· {_e(free_w)} · {can}</span>"


# 1.3.0 (U3-6): what acts differently since a version, for someone who changed nothing: at most ACTS_MAX lines, each
# (what, the page that shows it, its name). Set with the version that ships it; the changelog has everything else
ACTS_MAX = 3
ACTS_DIFFERENTLY = {
    "1.3.0": (("The upgrade search, when it is on, can search up to 20 more titles a day.",
               "/settings?tab=schedule&open=sweep#job-sweep-pace", "Extra searches a day"),
              ("Queue cleaning, when it removes, takes a proven fake episode at its first look, without strikes.",
               "/settings?tab=rules", "Queue cleaning rules"),
              ("Leaving Soon always takes out a title that somebody watches or requests, whatever its rules say.",
               "/leaving-soon", "Leaving Soon")),
}


def acts_differently_html(version):
    """the lines for this version as a list, or """""
    rows = ACTS_DIFFERENTLY.get(str(version), ())[:ACTS_MAX]
    return ("<p>Acts differently now:</p><ul>" + "".join(
        f"<li>{_e(what)} <a class=nw href='{_e(href)}'>{_e(name)} →</a></li>" for what, href, name in rows) + "</ul>") if rows else ""


def render_about(st, info):
    """System → About. Review 5 (A7): this page loads no script on purpose. It holds the support bundle's form
    (BUNDLE_POST), and the owner's decision 6 (1.1.0) keeps script off any page with it (NO_SCRIPT_RX). So its search
    box keeps the server's words ("Find a title", no "/" hint): without script the box finds titles
    and release names only, and says just that. Not an early capture. (It has no About this page chip either, by an
    earlier choice: test_status_labels, "About this page" on About)"""
    v = st.get("versions") or {}
    vj_ = (st.get("jobs") or {}).get("verify") or {}
    # the SHAs (for a bug report) go in the fold under the table, not after every value
    # on Unraid's local connection a /config path is also said as the host folder the template mounts there
    on_host = (lambda p: f" (on Unraid: {host_config_path(p)} by default)"   # noqa: E731
               if st.get("connection") == "local" and host_config_path(p) else "")
    rows = (("Optimizearr", f"{v.get('tool')}"),
            ("Release-group data", f"{v.get('data_version')}"),
            ("Config", f"{info.get('config')}{on_host(info.get('config'))}"),
            # owner, 2026-12-19: its free space and its write check (state_dir_health), beside the path
            ("State folder", Html(_e(f"{info.get('state')}{on_host(info.get('state'))}"
                                     + (f", {st['state_mb']} MB" if st.get("state_mb") is not None else ""))
                                  + state_health_html(info.get("state_health")))),
            ("Find's title index", state_db_words(st.get("state_db"))),
            ("Connection to Radarr and Sonarr", CONNECTION_WORDS.get(str(st.get("connection") or "api"),
                                                            str(st.get("connection") or "api"))),
            ("Login", re.sub(r"^Login: ", "", access_note())),
            # A15: the relative style every other time on these pages uses (the exact time on hover)
            ("Last config check passed", Html(when_rel_html(st["verify_passed"], st.get("now") or datetime.datetime.now())
                                              + (" <span class=warn>· the settings changed since: "
                                                 "<a href='/system/tasks#job-verify'>check again</a></span>"
                                                 if st.get("verify_stale") else ""))
             # 1.1.6 (S5-3): a failed check takes verified.json away, not the time the last one passed
             if st.get("verify_passed") else Html(
                 when_rel_html(vj_["passed"], st.get("now") or datetime.datetime.now())
                 + (f" <span class=warn>· {_e(setup_waiting_said(vj_['summary']))} <a href='/changes'>Changes →</a></span>"
                    if update_waiting_words(vj_.get("summary")) else
                    " <span class=warn>· the last one failed: <a href='/system/tasks#job-verify'>see why</a></span>"
                    if job_failing("verify", vj_) else "")) if vj_.get("passed") else "never"),
            ("Python", info.get("python")),
            ("Server time", f"{about_time(st.get('now'))} {zone_name()}".strip()
             + (" (no zone set, or TZ is not a zone name)" if zone_is_utc() else "")))
    acts = acts_differently_html(v.get("tool"))
    get_help = ("<section id=help><h2>Get help</h2><p>Found a bug or have a question? " + ext_link(ISSUES_URL, "Open an issue on GitHub") +
                ". The <a href='#support'>Support "
                "bundle</a> below builds a redacted .zip to attach. Read it before you share it.</p>"
                + lost_login_fold(info) + "</section>")
    support = ("<section><h2>Support the project</h2><p class=mut>Optimizearr is free. If it saves you time, you "
               "can chip in: " + ", ".join(ext_link(u, t) for t, u in SUPPORT_LINKS) + ".</p></section>")
    upd = f"<tr><th>Updates</th><td>{update_html(info.get('update_check'), info.get('update'))}</td></tr>"
    # its own h1, the name the footer, Help and Settings → Keys use; the Tasks · Logs · About tabs stay
    return page("About", "<section class=about><img class=about-logo src='/logo.svg' alt='Optimizearr' width=220>"
                "<table class=facts>" +
                "".join(f"<tr><th>{_e(k)}</th><td>{x if isinstance(x, Html) else _e(x)}</td></tr>" for k, x in rows) +
                upd + "</table>" + zone_note() + "<details class=hmore><summary>Checksums (for a bug report)</summary><ul class=cksum>"
                f"<li>Optimizearr: {_e(v.get('tool_sha'))}</li><li>Release-group data: {_e(v.get('data_sha'))}</li>"
                f"<li>Config: {_e(v.get('config_sha'))}</li></ul></details>"
                + (f"<details class=hmore><summary>New in {_e(v.get('tool'))}</summary>{acts}</details>" if acts else "")
                + "</section>" + get_help
                + support_bundle_html(info.get("bundle")) + support,
                h1="About and support", doc_title="About and support")


def lost_login_fold(info):
    """About's lost-login fold, by the login the page has now (info["auth"], Service.auth_kind): the secrets.json
    steps only for a password; the container variable for OPTIMIZEARR_TOKEN; nothing when there is no login"""
    auth = info.get("auth")
    if auth == "password" and info.get("setup_code"):
        body = lost_password_html(info.get("setup_code"), info.get("secrets"))
    elif auth == "token":
        body = token_lost_html()
    else:
        return ""
    return ("<details class=hfold id=lost-password><summary>Lost the page password?</summary>" + body
            + "</details>")


def support_bundle_html(on):
    """About's Support bundle: a redacted .zip for an issue report (only on a page that has a login)"""
    if not on:
        return ("<section id=support><h2>Support bundle</h2><p class=mut>Offered once the page has a login: set a "
                "password on <a href='/settings?tab=login'>Settings → Login</a>.</p></section>")
    return ("<section id=support><h2>Support bundle</h2>" + help_list(
        ["The config, with keys, passwords, host names, tracker names and IP addresses replaced.",
         "Versions, each job's last result, the output of the last config check and of Edits in Radarr or Sonarr, "
         "and the end of each log, redacted.",
         # L9 (1.0.6): no file names in the words (the names stay on hover)
         Html("It never holds <span title='secrets.json'>your saved keys</span> or any key. Read it before you "
              "share it.")],
        lead="A .zip for an issue report:") + f"<form method=post action='{BUNDLE_POST}' data-download><label><input "
            "type=checkbox name=titles> <span>Include library titles <span title='overlay.json'>(and your "
            "style lists: Keep, Efficient)</span></span></label> <button>Download "
            "support bundle</button></form><p class=mut>Then " + ext_link(ISSUES_URL, "open an issue on GitHub") + " and attach it.</p></section>")


# where About and Help send bug reports and questions. A plain link: the page never sends anything there
ISSUES_URL = "https://github.com/brahhhndon/optimizearr/issues"
# About's donation links, the same as .github/FUNDING.yml. Plain links: the page never loads anything from them.
SUPPORT_LINKS = (("Buy Me a Coffee", "https://buymeacoffee.com/brahhhndon"),
                 ("thanks.dev", "https://thanks.dev/u/gh/brahhhndon"))


