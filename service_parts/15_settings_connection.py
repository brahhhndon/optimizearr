# ------------------------------------------------- Settings → General → Connection: the cache, mover and parity checks
# One row per check: "read it from <path>" (the connection key arrtool's local_guards reads) or "this server has
# none: don't wait for it" (the check's name in sweep.skip_guards). The save (section host_guards) can set only those
# three path keys and add or take out only those three names; every other guard (the download queue, disks,
# indexers, arr health) is never skippable from the page. Adding a skip is a red danger confirm with a tick box the
# service checks (docs/write-gates.md, "General → Connection: safety checks").
# guard -> (connection key, the row's name, what stops being checked when skipped, the template's mount, its default)
HOST_GUARD_ROWS = collections.OrderedDict((
    ("cache", ("cache_pool", "Cache pool", "how full the download cache pool is, so the search could fill it",
               "Download cache pool", "/host/cache")),
    ("mover", ("mover_pid", "Mover", "whether Unraid's mover is running, so the search could grab while files move "
               "to the array", "Host /var/run", "/host/run/mover.pid")),
    ("parity", ("mdstat", "Parity check", "whether a parity check, parity sync or disk clear is running (the search could slow it down) or an "
                "array disk is disabled (another failed disk could lose files)",
                "", "/proc/mdstat")),
))
# cfg_stamp: every Settings form carries it (render_config_tab adds it; the save checks it before this form's own)
HOST_GUARD_FORM_KEYS = frozenset({"section", "confirmed", "understood", "cfg_stamp"} |
                                 {f"g_{g}" for g in HOST_GUARD_ROWS} |
                                 {f"p_{g}" for g in HOST_GUARD_ROWS})
HOST_GUARDS_UNDERSTOOD = "I understand the upgrade search stops checking these before it searches"


def host_guard_conf(cfg):
    """{guard: {"path", "skipped"}} as the config has them now"""
    cfg = cfg if isinstance(cfg, dict) else {}
    con = cfg.get("connection") if isinstance(cfg.get("connection"), dict) else {}
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    skip = sw.get("skip_guards") if isinstance(sw.get("skip_guards"), list) else []
    return {g: {"path": str(con.get(r[0]) or ""), "skipped": g in skip} for g, r in HOST_GUARD_ROWS.items()}


def host_guard_path_error(g, path):
    """why a typed path can't be read for this check in this container, else None"""
    if not _APPDATA_RX.match(path) or "/../" in path + "/" or "//" in path:
        return "a full path, e.g. " + HOST_GUARD_ROWS[g][4]
    mount = HOST_GUARD_ROWS[g][3]
    fix = (f" (fill in the template's {mount} path: {TEMPLATE_EDIT_WORDS}, then restart the container)"
           if mount else "")
    try:
        if g == "cache" and not os.path.isdir(path):
            return f"{path} isn't there in this container" + fix
        if g == "cache":
            why = arrtool.pool_problem(path)
            if why:
                # 1.0.7: the guard would only wait on it (an empty folder read as "OK, 5% full" before)
                return f"this path isn't a pool: {why}" + fix
        if g == "mover":
            run = os.path.dirname(path)
            if not os.path.isdir(run):
                return f"{run} isn't there in this container" + fix
            if not os.listdir(run):
                return f"{run} is empty in this container" + fix
        if g == "parity" and not os.path.isfile(path):
            return f"{path} isn't there in this container"
    except OSError as e:
        return f"{path} can't be read: {e.strerror or e}"
    return None


def host_guards_form(f, cfg):
    """the form's rows -> {guard: ("read", path) | ("none", "")}, checked: only the three rows' fields, a choice of
    read or none, and a path only with the local connection. ValueError says what is wrong"""
    extra = sorted(str(k) for k in f if k not in HOST_GUARD_FORM_KEYS)
    if extra:
        raise ValueError("the safety checks form sets only the cache, mover and parity checks: "
                         + ", ".join(extra[:5]) + " refused; nothing was changed")
    method = str(((cfg or {}).get("connection") or {}).get("method") or "static")
    cur = host_guard_conf(cfg)
    want = collections.OrderedDict()
    for g in HOST_GUARD_ROWS:
        choice = f.get(f"g_{g}")
        path = str(f.get(f"p_{g}") or "").strip()
        if choice is None:
            if path:
                raise ValueError(f"{HOST_GUARD_ROWS[g][1]}: pick Check it, reading: or This server has none")
            continue
        if choice not in ("read", "none"):
            raise ValueError(f"{HOST_GUARD_ROWS[g][1]}: read or none")
        if choice == "read" and path and path != cur[g]["path"]:       # a path sent back unchanged isn't re-checked
            if method != "local":
                raise ValueError(f"{HOST_GUARD_ROWS[g][1]}: a path is Read only with the local connection "
                                 "(Method above)")
            bad = host_guard_path_error(g, path)
            if bad:
                raise ValueError(f"{HOST_GUARD_ROWS[g][1]}: {bad}")
        if choice == "none" and path and path not in (cur[g]["path"], HOST_GUARD_ROWS[g][4]):
            # 1.2.10 (F17-1): a path typed beside the other button was dropped without a word
            raise ValueError(f"{HOST_GUARD_ROWS[g][1]}: you typed the path {path}, but This server has none is picked. "
                             f"Pick Check it, reading: or put the path back to {cur[g]['path'] or 'empty'}")
        want[g] = (choice, path if choice == "read" else "")
    if not want:
        raise ValueError("pick Check it, reading: or This server has none for a check; nothing was changed")
    return want


def host_guards_adding(f, cfg):
    """the checks this save turns off (none now, not skipped before): the danger confirm names them"""
    try:
        want = host_guards_form(f, cfg)
    except ValueError:
        return []
    cur = host_guard_conf(cfg)
    return [g for g, (c, _p) in want.items() if c == "none" and not cur[g]["skipped"]]


def host_guards_mutation(f, cfg):
    """Settings → General → Connection: safety checks. Sets only connection.cache_pool / mover_pid / mdstat and adds
    or takes out only "cache", "mover" and "parity" in sweep.skip_guards; every other key of both blocks is kept"""
    want = host_guards_form(f, cfg)

    def mutate(c):
        con = c.get("connection") if isinstance(c.get("connection"), dict) else None
        sw = c.get("sweep") if isinstance(c.get("sweep"), dict) else None
        skip = list((sw or {}).get("skip_guards") or []) if isinstance((sw or {}).get("skip_guards"), list) else []
        for g, (choice, path) in want.items():
            if choice == "none":
                if g not in skip:
                    skip.append(g)
                continue
            skip = [x for x in skip if x != g]
            if path:
                con = collections.OrderedDict(con or {})
                con[HOST_GUARD_ROWS[g][0]] = path
        if con is not None:
            c["connection"] = con
        if skip:
            sw = collections.OrderedDict(sw or {})
            sw["skip_guards"] = skip
        elif sw is not None:
            sw.pop("skip_guards", None)
        if sw is not None:
            c["sweep"] = sw
    # only the rows this save changes are named (the form sends all three back)
    cur = host_guard_conf(cfg)
    words = []
    for g, (choice, path) in want.items():
        name = HOST_GUARD_ROWS[g][1].lower()
        if choice == "none" and not cur[g]["skipped"]:
            words.append(f"{name} check off (this server has none)")
        elif choice == "read" and (cur[g]["skipped"] or (path and path != cur[g]["path"])):
            words.append(f"{name} check read from {path or cur[g]['path'] or 'its path'}")
    return mutate, "the upgrade search's safety checks: " + ("; ".join(words) or "no change")


def host_guards_confirm_text(adds, what):
    """the danger confirm when a save turns one of the three checks off: what stops being checked, and the undo"""
    return ("<h2>Stop waiting for these checks?</h2><p>The upgrade search will no longer check:</p><ul>"
            + "".join(f"<li><b>{_e(HOST_GUARD_ROWS[g][1])}</b>: {_e(HOST_GUARD_ROWS[g][2])}.</li>" for g in adds)
            + "</ul><p>Pick this only if the server has no such thing (no cache pool, no mover, no Unraid parity), "
            "or you accept the search running while it works.</p>" + confirm_lines(
                does=f"This saves {_e(what)}. The upgrade search then runs without waiting for the checks above.",
                keeps="The download queue, disk, indexer and Radarr/Sonarr health checks stay on.",
                undo="pick <b>Check it, reading:</b> again on Settings → General → Safety checks. The old settings are kept: "
                     "Settings → General → Config backups rolls them back."))


def conn_static_guards_off(f, cfg):
    """Settings → General → Connection switched to Static from another method: the cache, mover and parity checks
    not skipped already, which stop because a static connection can't read them (the same effect as ticking This
    server has none on Safety checks, so the same danger confirm and tick box)"""
    if (f or {}).get("section") != "connection" or (f or {}).get("conn_method") != "static":
        return []
    if str((((cfg or {}).get("connection") or {}) if isinstance((cfg or {}).get("connection"), dict) else {})
           .get("method") or "static") == "static":
        return []
    cur = host_guard_conf(cfg)
    return [g for g in HOST_GUARD_ROWS if not cur[g]["skipped"]]


def conn_static_confirm_text(adds, what):
    """the danger confirm when a Connection save to Static stops checks the local connection read: what stops being
    checked, and the undo"""
    return ("<h2>Switch to Static and stop these checks?</h2><p>A static connection can't read the server's cache "
            "pool, mover or parity check, so the upgrade search will no longer check:</p><ul>"
            + "".join(f"<li><b>{_e(HOST_GUARD_ROWS[g][1])}</b>: {_e(HOST_GUARD_ROWS[g][2])}.</li>" for g in adds)
            + "</ul><p>Pick Static only if the server has no such thing (it isn't Unraid), or you accept the search "
            "running while they work.</p>" + confirm_lines(
                does=f"This saves {_e(what)}. The upgrade search then runs without waiting for the checks above.",
                keeps="The download queue, disk, indexer and Radarr/Sonarr health checks stay on.",
                undo="set Method back to <b>Local</b> on Settings → General → Connection. The old settings are kept: "
                     "Settings → General → Config backups rolls them back."))


MEDIA_MOUNT = "/host/media"             # where the Unraid template mounts the media share (read-only)
# guard -> (what this container must see, the template's field and the host side to put in it)
GUARD_SEES = {"cache": ("/host/cache", "Download cache pool", "your download cache pool, e.g. /mnt/cache"),
              "mover": ("/host/run", "Host /var/run", "/var/run"),
              "parity": ("/proc/mdstat", "", "")}


def container_has(path):
    """a cheap stat: is this fixed path there in this container (a folder, or /proc/mdstat)? Never reads a file"""
    try:
        return os.path.isdir(path) or (path == "/proc/mdstat" and os.path.exists(path))
    except (OSError, ValueError):
        return False


def container_readable(path):
    """a saved Folders right-hand side: there and readable (a stat and an access check, no listing)"""
    try:
        return os.path.isdir(path) and os.access(path, os.R_OK | os.X_OK)
    except (OSError, ValueError):
        return False


def guard_sees_words(g, dflt):
    """one Safety checks row: what this container can see for it, and the template step when it can't"""
    path, field, host = GUARD_SEES[g]
    if container_has(path):
        return f"{path} is mounted ✓" if g != "parity" else "/proc/mdstat is there ✓"
    if g == "parity":
        return ("/proc/mdstat isn't there: this server has no Unraid parity (or the container can't see it), so "
                "pick This server has none")
    return (f"{path} isn't mounted in this container: on Unraid, Docker → optimizearr → Edit → Show more settings → "
            f"{field} → {host}, Apply. Then come back and Save with {dflt}")


def downloads_pool(svc, pools):
    """{"here": the torrent client's download folder as this container sees it, "pool": the pool it is on (one of
    pools), or "share": True when it is there but on no pool seen (a user share)}; {} when it can't be told. From the
    torrent check's folder-detect.json (its save paths) and the client's Folders, else their suggestion"""
    sd = getattr(svc, "state_dir", None)
    det = read_json_or_none(os.path.join(sd, arrtool.FOLDER_DETECT_REPORT)) if isinstance(sd, str) else None
    cl = (det or {}).get("clients") if isinstance(det, dict) else None
    for _cid, x in (cl or {}).items() if isinstance(cl, dict) else ():
        if not isinstance(x, dict):
            continue
        pm = x.get("set") if isinstance(x.get("set"), dict) and x.get("set") else x.get("proposal")
        for sp in (x.get("save_paths") or [])[:12] if isinstance(x.get("save_paths"), list) else []:
            here = arrtool._map_path(str(sp), pm) if isinstance(pm, dict) and pm else None
            if not here or not container_readable(here):
                continue
            for p in pools or []:
                try:
                    st = os.stat(here).st_dev
                    same = f"{os.major(st)}:{os.minor(st)}" == p.get("dev")
                except (OSError, ValueError, TypeError):
                    same = False
                if arrtool._under(here, [p["path"]]) or same:
                    return {"here": here, "pool": p["path"]}
            return {"here": here, "share": True}
    return {}


def pool_candidates_html(v, read_ok=False):
    """1.0.7: under the cache row, the pools this container can see (arrtool.pool_candidates: its mount table) and,
    when the torrent client's download folder is known here, which of them downloads land on. Words only: the owner
    types the path"""
    pools = [p for p in v.get("pools") or [] if isinstance(p, dict) and p.get("path")]
    dl = v.get("dl_pool") if isinstance(v.get("dl_pool"), dict) else {}
    bits = []
    if pools:
        bits.append("Pools this container can see: " + ", ".join(
            f"<code>{_e(p['path'])}</code> <span class=mut>({_e(p.get('fs') or '')}"
            + ("" if p.get("whole") else ", a folder in a pool") + ")</span>" for p in pools[:8]) + ".")
    elif not read_ok:            # a check that reads fine needs no mount advice
        bits.append("This container sees no pool mounted yet: on Unraid, Docker → optimizearr → Edit → Download "
                    "cache pool → your pool's path (Main → Pool Devices names it, e.g. /mnt/cache_dl), "
                    "Apply.")
    if dl.get("pool"):
        bits.append(f"Downloads land on <code>{_e(dl['pool'])}</code> (the torrent client saves to "
                    f"<code>{_e(dl.get('here') or '')}</code>, on the same pool): that is the path to read.")
    elif dl.get("share"):
        bits.append(f"The torrent client saves to <code>{_e(dl.get('here') or '')}</code>, in a user share: Unraid "
                    "puts new files on that share's pool first (Shares → the share → Primary storage), so read "
                    "that pool.")
    return "<p class='help gsees'>" + " ".join(bits) + "</p>" if bits else ""


def sweep_waits_now_html(v):
    """1.1.2 live review (system-1): one line naming every check the upgrade search waits on now (the words Status,
    Setup and Upgrade search use), above the rows; "" when none says wait"""
    w = [str(x) for x in v.get("sweep_waits") or [] if x]
    if not w:
        return ""
    return (f"<p class='help warn'>The upgrade search waits now on: {_e(' · '.join(w))}. "
            "<a class=nw href='/search#safety'>Safety checks →</a></p>")


def render_host_guards_form(v):
    """the cache, mover and parity rows under Connection: read it from a path, or this server has none"""
    method = v.get("method") or "static"
    if method == "static":
        # E35: one fact a line (the arrtool words, split at their sentences), not one long sentence
        lines = [x.rstrip(".") + "." for x in arrtool.STATIC_GUARDS_WORDS.split(". ")]
        return ("<section id=safety-checks><h2>Safety checks</h2>" + sweep_waits_now_html(v) + help_list(
            lines + ["The cache, mover and parity checks need the Local method under Connection."]) + "</section>")
    conf = v.get("host_guards") or host_guard_conf({})
    state = v.get("guard_state") or {}
    rows = []
    for g, (key, name, _what, mount, dflt) in HOST_GUARD_ROWS.items():
        c = conf.get(g) or {}
        skipped = bool(c.get("skipped"))
        s = state.get(g) if isinstance(state.get(g), dict) else {}
        # the words the pills use (guard_pill): "says wait", "couldn't check", "not used here"
        said = {"ok": "OK", "wait": "says wait", "n/a": "not used here", "error": "couldn't check"}.get(
            str(s.get("state")), str(s.get("state")))
        now = ("not used here: this server has none" if skipped else
               "no path set yet, so the upgrade search waits" if guard_not_set_up(s) and not c.get("path") else
               f"couldn't check, so the upgrade search waits ({friendly_error(s.get('detail'))})"
               if guard_not_set_up(s) else
               f"{said}: {friendly_error(s.get('detail'))}" if s.get("state") else "not read yet")
        where = (f" The Unraid template mounts it from its {mount} path." if mount else "")
        sees = container_has(GUARD_SEES[g][0])
        # an empty box with a gray placeholder looks filled in but saves "no path set": prefill the usual value when
        # its folder is there, else say it in words beside the box
        val = c.get("path") or (dflt if sees and not skipped else "")
        path_in = (f" <input name=p_{g} size=28 maxlength=250 value='{_e(val)}' "
                   # K8b: the usual value is a help line under the box, not words beside the next radio
                   f"aria-label='{_e(name)}: path'>" + ("" if val else f"<span class=fhelp>Usual value: "
                                                        f"<code>{_e(dflt)}</code></span>")
                   if method == "local" else " (over SSH)")
        # K8: a check that read fine needs no mount advice (it reads the path it was given); one that makes the
        # upgrade search wait is said in amber, its fix (the template's mount) under it
        read_ok = not skipped and s.get("state") == "ok"
        waits = not skipped and (guard_not_set_up(s) or s.get("state") in ("wait", "error"))
        ncls = "'help warn'" if waits else "help"
        seen = guard_sees_words(g, dflt) if method == "local" and not (read_ok and not sees) else ""
        # "Now:" first, so the problem shows before the choices; the id is what Setup's and Upgrade search's
        # Fix links point at (highlighted by :target)
        pools = pool_candidates_html(v, read_ok) if g == "cache" and method == "local" else ""
        rows.append(f"<fieldset class=hguard id=guard-{g}><legend>{_e(name)}</legend>"
                    f"<p class={ncls}>Now: {_e(now)}.{_e(where)}</p>"
                    + (f"<p class='help gsees'>{_e(seen)}.</p>" if seen else "") + pools +
                    f"<div class=hgread><label class=tick><input type=radio "
                    f"name=g_{g} value=read{'' if skipped else ' checked'}> <span>Check it, reading:</span></label>"
                    f"{path_in}</div>"
                    f"<label class=tick><input type=radio name=g_{g} value=none{' checked' if skipped else ''}> <span>"
                    "This server has none (the search won't wait for it)</span></label></fieldset>")
    return ("<section id=safety-checks><h2>Safety checks</h2>" + sweep_waits_now_html(v)
            + "<p class=help>The upgrade search waits while the cache pool is "
            "filling, the mover runs or a parity check runs. A check it can't read makes it wait too, so pick one "
            "for each row. The download queue, disk, indexer and Radarr/Sonarr health checks are always on.</p>"
            "<form method=post action='/settings/config'><input type=hidden name=section value=host_guards>"
            + "".join(rows) + _pw_field() + "<div class=saverow><button>Save safety checks…</button></div></form></section>")


# 1.0.7: Look for apps' other apps (arrtool.DETECT_HELPERS): no card, one line each on what Optimizearr does next to
# them; "warn" ones would fight a Managed library or double a job
SYNC_FIGHT = ("It syncs custom formats and quality profiles too. On a Managed library the two would rewrite the same "
              "formats and scores, each undoing the other: keep that library Read only here, or stop its sync there.")
DOUBLE_JOB = ("It searches for upgrades or cleans the queue too. Run one upgrade search and one queue cleaner: turn "
              "the same part off there, or here on Settings → Schedule.")
HELPER_WORDS = {
    "solver": ("Optimizearr can run its Cloudflare cache in front of it, so Prowlarr reuses solved cookies instead of "
               "starting a browser for every search (Settings → Integrations → Cloudflare cache).", False),
    "cfcache": ("A Cloudflare cookie cache already runs here. Run only one: Optimizearr's own (the Cloudflare cache "
                "card) or this one, which the Apps check reads when the config's cloudflare.url points at it.", False),
    "recyclarr": (SYNC_FIGHT, True), "configarr": (SYNC_FIGHT, True), "profilarr": (SYNC_FIGHT, True),
    "notifiarr": ("If its TRaSH sync is on, it syncs custom formats and quality profiles too. " + SYNC_FIGHT.split(
        ". ", 1)[1], True),
    "cleanuparr": (DOUBLE_JOB, True), "huntarr": (DOUBLE_JOB, True), "decluttarr": (DOUBLE_JOB, True),
    # 1.0.9: found by their folder only (Apps → Recommendations says more about each)
    "newtarr": (DOUBLE_JOB, True), "houndarr": (DOUBLE_JOB, True), "nudgarr": (DOUBLE_JOB, True),
    "rangarr": (DOUBLE_JOB, True), "upgradinatorr": (DOUBLE_JOB, True), "swaparr": (DOUBLE_JOB, True),
    "qbitrr": (DOUBLE_JOB, True),
    "qbit_manage": ("It tags, recategorizes and removes torrents too. Keep it for share limits and orphan clean-up, "
                    "and let one tool remove torrents.", True),
    "unpackerr": ("Queue cleaning waits for it before it calls a download waiting to be unpacked stuck (Settings → "
                  "Rules → Queue cleaning → Wait to unpack). The config's unpackerr block lets it wait while Unpackerr "
                  "is still busy.", False),
    "cross-seed": ("Queue cleaning keeps a torrent another one shares files with. The config's cross_seed block lets "
                   "Optimizearr check its link folders, and ask it to search after an upgrade (off by default).",
                   False),
}


def helpers_html(d, cfg=None):
    """Look for apps' other apps, one line each: its name, where it was found, and what Optimizearr does next to it
    (amber when the two would fight). "" when none was found"""
    hs = [h for h in (d or {}).get("helpers") or [] if isinstance(h, dict) and h.get("key") in HELPER_WORDS] \
        if isinstance(d, dict) else []
    if not hs:
        return ""
    cf = (cfg or {}).get("cloudflare") if isinstance((cfg or {}).get("cloudflare"), dict) else {}
    rows = []
    for h in hs[:12]:
        words, warn = HELPER_WORDS[h["key"]]
        if h["key"] == "solver" and (cf.get("proxy") or cf.get("url")):
            words = "The Cloudflare cache is on in front of it (Settings → Integrations → Cloudflare cache)."
        where = ", ".join([f"answered at {x.get('address')}" + (f" ({x['version']})" if x.get("version") else "")
                           for x in h.get("found") or [] if isinstance(x, dict)][:2]
                          + [f"a folder named {f}" for f in h.get("folders") or []][:2])
        # 1.0.9: one that would fight a job here is a Recommendation line (rec_line), not amber prose
        rows.append(f"<li><b>{_e(h.get('name') or h.get('title'))}</b> <span class=mut>({_e(where)})</span>: "
                    + (rec_line(words, REC_APPS_HREF) if warn else f"<span class=mut>{_e(words)}</span>") + "</li>")
    return ("<h4>Other apps on this server</h4><p class=help>No card: what Optimizearr does next to each.</p>"
            "<ul class=help>" + "".join(rows) + "</ul>")


