# ------------------------------------------------------------------ the media server cards (Plex, Jellyfin, Emby)
# 1.0.5: each card says first what it is for: the libraries check and the date fix
MS_CHECK_JOB_WORDS = {"plex": "Plex check", "jellyfin": "Jellyfin check", "emby": "Emby check"}


def ms_card_lead(name):
    """what a media server card is for, in two lines: the libraries check, then the date fix and the problem it fixes"""
    t = INTEGRATION_EDITORS[name][0]
    return ("<div class=mslead><p class=help><b>What this card is for</b></p>" + help_list([
        Html(f"<b>Libraries check</b>: checks that {_e(t)} sees the same files as Radarr and Sonarr (titles "
             f"{_e(t)} is missing, old paths after a rename, lost watched marks). It only reads, once a week."),
        Html("<b>Date fix</b>: an upgrade or a re-import makes a title jump to the top of Recently Added as if it "
             "were new. The date fix puts its original date added back. It changes nothing until you turn it on.")])
            + "</div>")


# How does it log in?: the ways each server's client really signs in (arrtool.PlexClient, MediaServerClient), as
# (value, label, what the field below it is). A way the client doesn't have is never offered: neither server takes a
# user name and password here, and neither works without its secret
MS_LOGIN_CHOICES = {
    "plex": (("token", "A token", "Plex's X-Plex-Token, from your Plex account"),),
    "jellyfin": (("key", "An API key", "made in Jellyfin under Dashboard → API Keys"),),
    "emby": (("key", "An API key", "made in Emby under Settings → Advanced → API Keys"),),
}
MS_LOGIN_ONLY = {
    "plex": "Plex is always read with a token: there is no user name and password login here, and no way in without "
            "one.",
    "jellyfin": "Jellyfin is always read with an API key: a user name and password isn't a way in here, and the "
                "User field above only picks whose view is read.",
    "emby": "Emby is always read with an API key: a user name and password isn't a way in here, and the User field "
            "above only picks whose view is read.",
}


def ms_login_html(name, cur, key_note, key_forms, env_rows, on, env_open=False):
    """How does it log in? on a media server card: a radio per way in (MS_LOGIN_CHOICES; only what the client really
    does), the fields of the one picked (its key field: the Keys gate, never shown back), and the variable's name in
    an Advanced fold with its own Save… (only that field is read: part=login)"""
    opts = MS_LOGIN_CHOICES[name]
    radios = "<div class=lgopts>" + "".join(
        f"<label class=lgl><input type=radio class='lgc lg-{v}' name='lg-{_e(name)}' value={v}"
        f"{' checked' if i == 0 else ''}> <span>{_e(lbl)} <span class=mut>({_e(what)})</span></span></label>"
        for i, (v, lbl, what) in enumerate(opts)) + "</div>"
    fields = "".join(f"<div class='lgf lgf-{v}'>" + key_note + key_forms + "</div>" for v, _l, _w in opts[:1])
    adv = ""
    if env_rows:
        adv = (f"<details class='hmore flat lgadv'{' open' if env_open else ''}><summary>Advanced: the variable's "
               "name</summary>"
               "<form method=post action='/settings/config'><input type=hidden name=section value=integration>"
               f"<input type=hidden name=block value='{_e(name)}'><input type=hidden name=part value=login>"
               + "<p class=help>Only if you set the secret on the container yourself under another name. Saving "
               "it here never shows or moves the secret.</p>" + "".join(env_rows) + _pw_field()
               + "<div class=saverow><button>Save…</button></div></form></details>")
    return (f"<div class=mslogw id='int-{_e(name)}-login'><fieldset class=mslogin><legend>How does it log in?</legend>"
            + radios
            + help_line(MS_LOGIN_ONLY[name])
            + (fields if on else help_line("Type its address above and press Save…: the next page asks for the secret."))
            + adv + "</fieldset></div>")


def ms_lib_label(lib, ls_for):
    """a library's tick box words: its kind, the Radarr/Sonarr libraries whose folders are in it, Leaving Soon's"""
    bits = ["movies" if lib["type"] == "movie" else "TV"]
    if lib.get("feeds"):
        bits.append("fed by " + ", ".join(lib["feeds"]))
    elif lib.get("feeds") is not None:
        bits.append("no Radarr or Sonarr folder in it")
    if ls_for:
        bits.append("Leaving Soon's library for " + ", ".join(ls_for))
    return " · ".join(bits)


def ms_ls_used(cfg, name, spelled=False, leave_out=()):
    """{library ref, lower case: [Radarr/Sonarr libraries]} that Leaving Soon puts in its collection on this server
    (spelled: the ref as the config spells it; leave_out: names that are no library here, which the card doesn't list:
    APPS-6. A save's own check counts every entry)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    ls = cfg.get("leaving_soon") if isinstance(cfg.get("leaving_soon"), dict) else {}
    libs = ls.get("libraries") if isinstance(ls.get("libraries"), dict) else {}
    out = {}
    for n, v in libs.items():
        if str(n).startswith("_") or n in leave_out or not isinstance(v, dict) or v.get("section") in (None, ""):
            continue
        try:
            srv = arrtool.ls_lib_server(cfg, v)
        except Exception:                                # noqa: BLE001  only words on the card
            continue
        if srv == name:
            ref = str(v["section"]).strip()
            out.setdefault(ref if spelled else ref.lower(), []).append(str(n))
    return out


def datefix_unticked(cfg, known_all):
    """1.0.7: [(server, library, [the Radarr/Sonarr libraries that feed it])] for each library an arr feeds that a
    media server's saved date fix list leaves out (only once a list is saved: before that the card ticks them)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    out = []
    for srv in MS_SECTION_CARDS:
        b = cfg.get(srv)
        val = b.get("sections") if isinstance(b, dict) else None
        known = (known_all or {}).get(srv) if isinstance(known_all, dict) else None
        if not isinstance(val, list) or not val or not isinstance(known, dict) or not known.get("feeds_known"):
            continue
        have = {str(x).strip().lower() for x in val}
        for lib in (known.get("libs") or [])[:40]:
            if lib.get("feeds") and lib["title"].strip().lower() not in have and \
                    not (lib.get("key") and lib["key"].lower() in have):
                out.append((srv, lib["title"], list(lib["feeds"])[:4]))
    return out


def ms_libraries_html(name, cur, known, typed, ls_used):
    """Libraries the date fix may change: every library the server has (from its last check; known:
    media_known_libraries' entry, None when not read yet), each labeled with the Radarr/Sonarr libraries that feed
    it, as tick boxes (sections~N); with none chosen yet the fed ones come ticked. Names the server can't list are typed
    in a fold (sections). Its own form: Save libraries… reads only <block>.sections (part=sections), through the same
    config save (confirm page, model check, the old file kept). Never tied to Leaving Soon: that has its own list"""
    t = INTEGRATION_EDITORS[name][0]
    head = (f"<div class=mslibs id='int-{_e(name)}-libs'><h4>Libraries the date fix may change</h4>"
            + help_line(Html(f"Tick the {_e(t)} libraries whose dates the date fix may put back. Leaving Soon picks "
                             f"its libraries on <a href='{_e(LS_LIBRARIES_HREF)}'>its own list</a>: you don't need "
                             "it for the date fix.")))
    val = cur.get("sections") if isinstance(cur, dict) else None
    libs = (known or {}).get("libs") if isinstance(known, dict) else None
    if isinstance(val, dict):
        named = [str(k) for k in val if not str(k).startswith("_")]
        return (head + help_line("Set per library in the config file (each name → the libraries it serves). Change "
                                 "it there. Chosen now: " + (", ".join(named) or "none") + ".") + "</div>")
    vals = ([str(x) for x in val] if isinstance(val, list) else [])
    if "sections" in (typed or {}):
        vals_typed = [x.strip() for x in str(typed["sections"]).splitlines() if x.strip()]
    else:
        vals_typed = None
    lower = {x.strip().lower(): x for x in vals}
    rows, matched = [], set()
    fresh = not vals                      # nothing chosen yet: the fed libraries come ticked
    for i, lib in enumerate((libs or [])[:40]):
        ref = lower.get(lib["title"].strip().lower()) or (lib["key"] if lib["key"] and lib["key"] in vals else None)
        if ref is not None:
            matched.add(ref)
        on_ = ref is not None or (fresh and bool(lib.get("feeds")))
        ls_for = ls_used.get(lib["title"].strip().lower(), []) + (ls_used.get(lib["key"], []) if lib["key"] else [])
        feeds_ = lib.get("feeds") if (known or {}).get("feeds_known") else None
        rows.append(f"<label class=tick><input type=checkbox name='sections~{i}' value='{_e(ref or lib['title'])}'"
                    f"{' checked' if on_ else ''}> <b>{_e(lib['title'])}</b> <span class=mut>"
                    f"{_e(ms_lib_label(dict(lib, feeds=feeds_), ls_for))}</span></label>")
    other = vals_typed if vals_typed is not None else [x for x in vals if x not in matched]
    note = ""
    if libs is None:
        note = (f"<p class=warn>{'No library chosen yet, and ' if fresh else ''}{_e(t)}'s libraries aren't read "
                f"yet. The libraries check reads them (it only reads): <a href='{_e(ms_datefix_page(name))}'>check "
                f"{_e(t)} now</a>, then come back here. Or type them below"
                + (": until one is saved, the date fix saves nothing" if fresh else "") + ".</p>")
    elif not libs:
        note = (f"<p class=warn>{_e(t)} listed no movie or TV library at its last check. Type them below, or check "
                f"<a href='{_e(ms_datefix_page(name))}'>{_e(t)}</a> again.</p>")
    elif not (known or {}).get("feeds_known"):
        note = (("<p class=warn>No library chosen yet: tick them below, then press Save libraries…. Until then the "
                 "date fix saves nothing.</p>" if fresh else "")
                + help_line("Which Radarr or Sonarr library feeds each one shows after the next "
                            f"{MS_CHECK_JOB_WORDS[name]}."))
    elif fresh and not any(x.get("feeds") for x in libs):
        note = (f"<p class=warn>No {_e(t)} library holds a Radarr or Sonarr folder as this machine sees them: check "
                f"Folders above ({_e(t)}'s path = this machine's path), then check {_e(t)} again. Or tick them "
                "yourself.</p>")
    elif fresh:
        note = ("<p class=warn>No library chosen yet: the ones Radarr or Sonarr feed are ticked for you. Press Save "
                "libraries… to keep them. Until then the date fix saves nothing.</p>")
    else:
        # 1.0.7: a fed library the saved list leaves out is offered, never ticked for the owner
        note = "".join(f"<p class=warn>{_e(title)} is fed by {_e(', '.join(feeds))} but not ticked: add it? Tick it "
                       "below and press Save libraries….</p>"
                       for _s, title, feeds in datefix_unticked({name: cur}, {name: known}))
    fold_open = " open" if other or libs is None or not libs else ""
    fold = (f"<details class='hmore flat mstyped'{fold_open}><summary>"
            + (f"Libraries {_e(t)} can't list: type them" if libs else "Type the libraries' names") + "</summary>"
            f"<label>One a line, as {_e(t)} names them<br><textarea name=sections rows=2 cols=40 spellcheck=false>"
            f"{_e(chr(10).join(other))}</textarea></label></details>")
    return (head + note
            + "<form method=post action='/settings/config'><input type=hidden name=section value=integration>"
            f"<input type=hidden name=block value='{_e(name)}'><input type=hidden name=part value=sections>"
            + (f"<fieldset class=mspicks><legend class=sr>{_e(t)}'s libraries</legend>" + "".join(rows)
               + "</fieldset>" if rows else "")
            + fold + _pw_field() + "<div class=saverow><button>Save libraries…</button></div></form></div>")


def datefix_parts_html(parts):
    """a checklist, each line marked done (✓ green), failed (✗ red, False) or still to do (○ amber, None: K17), in
    words a screen reader says too"""
    if not parts:
        return ""
    look = {True: ("wok", "✓", "done"), False: ("wno", "✗", "failed"), None: ("wtodo", "○", "not yet")}
    return ("<ul class='help wneeds'>" + "".join(
        f"<li class={look[ok][0]}><span aria-hidden=true>{look[ok][1]}</span> "
        f"<span class=sr>{look[ok][2]}: </span>{h}</li>" for ok, h in
        ((True if ok else None if ok is None else False, h) for ok, h in parts)) + "</ul>")


def ms_datefix_parts(name, cur, keys, df, now=None):
    """the date fix's checklist on a media server card: [(ok, html)] in order: the server answers, its login works,
    libraries chosen, a snapshot taken, the job on. Each one not done says its one fix, with its link: None for a step
    still to do, False only for a check that failed (K17). Read from the config, the key's last test and what the
    jobs left (ms_datefix_state); nothing is read from the server"""
    t = _e(INTEGRATION_EDITORS[name][0])
    snap_job, fix_job, check_job = MS_DATEFIX_JOBS[name]
    df = df if isinstance(df, dict) else {}
    page = _e(ms_datefix_page(name))
    secret = "token" if name == "plex" else "API key"
    key = next((r for r in keys or [] if isinstance(r, dict)), None)
    tested = (key or {}).get("test") if isinstance((key or {}).get("test"), dict) else {}
    check_ok = bool(df.get("check_at")) and not df.get("check_failed")
    out = []
    # 1. reachable: the libraries check read it, or the key's last test reached it
    if check_ok or tested.get("ok") is True:
        out.append((True, f"{t} answers" + (f": the {_e(MS_CHECK_JOB_WORDS[name])} read it "
                                            f"{when_text(df['check_at'], now)}." if check_ok else
                                            ": its key test reached it.")))
    elif df.get("check_failed"):
        out.append((False, f"The last {_e(MS_CHECK_JOB_WORDS[name])} couldn't read {t}: "
                           f"<a href='{_e(page_url('/system/logs', job=check_job))}'>read its log</a>, check the "
                           "address above, then check again."))
    else:
        out.append((None, f"Not checked yet: <a href='{page}'>check {t} now</a> (it only reads)."))
    # 2. its login works
    login = f"#int-{_e(name)}-login"
    if not key or key.get("state") not in ("saved", "env"):
        out.append((None, f"No {secret} saved yet: <a href='{login}'>paste it under How does it log in?</a>."))
    elif tested.get("ok") is False:
        out.append((False, f"The {secret} was refused at its last test: <a href='{login}'>paste a new one</a>."))
    elif tested.get("ok") is True:
        out.append((True, f"Its {secret} works."))
    elif check_ok:
        out.append((True, f"Its {secret} works: the {_e(MS_CHECK_JOB_WORDS[name])} read {t} with it."))
    else:
        out.append((None, f"The {secret} is saved, not tested yet: <a href='{login}'>press Test</a>."))
    # 3. libraries chosen
    secs = arrtool.plex_sections_conf(cur) if isinstance(cur, dict) else {}
    if secs:
        names = list(secs)
        out.append((True, "Libraries chosen: " + _e(", ".join(names[:6]) + (" …" if len(names) > 6 else "")) + "."))
    else:
        out.append((None, f"No library chosen: <a href='#int-{_e(name)}-libs'>tick them below</a>."))
    # 4. a snapshot of the dates taken (and the nightly one on, so new titles' dates are kept)
    if df.get("snapshot_at"):
        line = (f"Dates remembered: the snapshot ran {when_text(df['snapshot_at'], now)} "
                f"({_int(df.get('snapshot_items'))} titles).")
        if not df.get("snap_on"):
            line += (f" Its nightly run is off: <a href='{schedule_href(snap_job)}'>turn it on</a> so new titles' "
                     "dates are kept too.")
        out.append((True, line))
    else:
        out.append((None, f"No snapshot of the dates yet: <a href='{page}'>take one on its page</a> (it only reads), "
                           f"or <a href='{schedule_href(snap_job)}'>turn the nightly snapshot on</a>."))
    # 5. the date fix on its schedule: the owner's own switch, behind its danger confirm
    if df.get("job_on"):
        out.append((True, f"The date fix runs on its own: <a class=nw href='{schedule_href(fix_job)}'>Settings → Schedule</a>."))
    else:
        out.append((None, f"The date fix isn't on: turn it on in <a class=nw href='{schedule_href(fix_job)}'>Settings → "
                           "Schedule</a> (a red confirm page asks first). Read its dry run on "
                           f"<a href='{page}'>its page</a> first."))
    return out


def ms_datefix_html(name, cur, keys, df, now=None):
    """the date fix's part of a media server card: its checklist (ms_datefix_parts) under its heading"""
    parts = ms_datefix_parts(name, cur, keys, df, now)
    done = sum(1 for ok, _h in parts if ok)
    return (f"<div class=msdf id='int-{_e(name)}-datefix'><h4>Date fix: ready? <span class=mut>{done} of "
            f"{len(parts)} done</span></h4>" + datefix_parts_html(parts) + "</div>")


def card_reach_pill(keys, now=None):
    """live review (system-19): a set-up card the Apps check doesn't read (Plex, Tautulli, Seerr, Bazarr) says whether
    it answered lately too, as a download client's card does: from its saved keys, the latest of a job that read one
    (key_last_read) or a Test that passed -> "Answered 2 h ago"; a last test that failed and nothing read since ->
    "Last check failed"; nothing known -> "Not checked yet". Nothing is read here"""
    best = None                                     # (at, ok)
    for r in keys or []:
        if not isinstance(r, dict):
            continue
        rd = r.get("read") if isinstance(r.get("read"), dict) else None
        t = r.get("test") if isinstance(r.get("test"), dict) else None
        for at, ok in ((rd or {}).get("at"), True), ((t or {}).get("at"), (t or {}).get("ok")):
            if at and ok in (True, False) and local_dt(at) and (best is None or str(at) > str(best[0])):
                best = (at, ok)
    if best is None:
        return ("<span class='pill p-mut' title='No job has read it and no Test has run since its key was saved'>"
                "Not checked yet</span>")
    if not best[1]:
        return "<span class='pill p-bad' title='Its last Test failed, and no job has read it since'>Last check failed</span>"
    ago = rel_time(best[0], now or datetime.datetime.now())
    return ("<span class='pill p-ok' title='Its last Test, or the last job that read it'>Answered"
            + (f" {_e(ago)}" if ago else "") + "</span>")


def _integration_card(name, cur, hit, pre, names=None, keys=None, switches=None, rule_on=None, typed=None,
                      local=False, known=None, after="", check=None, public=None, arr_libs=None, checks=None,
                      libs=None, datefix=None, ls_used=None, folders=None, arr_roots=None, split="", switch=""):
    """typed: {field: text} a refused Save… sent back, shown in the fields again (never a key: only what
    typed_card_values kept). local: the connection reads apps from appdata (Prowlarr's address and key come from
    there). known: media_known_sections (the Libraries field's suggestions). after: more of the card under its form
    (Leaving Soon's libraries). public: the indexers Prowlarr marks public (left out of the private-trackers ticks).
    A media server card (1.0.5): libs is media_known_libraries (each library the server has and what feeds it; with
    none, the names the last check read come from known), datefix ms_datefix_state (its checklist), ls_used the
    libraries Leaving Soon uses there. split: split_state_line's line; switch: a switch of the card's own (quarantine's)"""
    title, fields = INTEGRATION_EDITORS[name]
    typed = typed if isinstance(typed, dict) else {}
    what = INTEGRATION_WHAT.get(name, "")
    if cur is not None and not isinstance(cur, dict):
        # several servers (Add another…, or the setup wizard's Bazarrs): a row each with its own fields, key fields,
        # test and Remove this server…, then Add another… and Remove X… for the whole list
        return _integration_list_card(name, cur, keys, arr_libs, checks, switches, folders)
    cur = cur or {}
    rows = []
    # 1.0.5: a media server card is laid out in parts: what it is for, its connection, how it logs in, the date fix
    ms_card = name in MS_SECTION_CARDS
    env_rows = []
    # 5.18: Prowlarr read from its appdata folder has nothing to set: Details, no key note, the address folded
    appdata = name == "prowlarr" and local and not cur.get("url")
    dflts = INTEGRATION_DEFAULTS.get(name) or {}
    if name in INTEGRATION_LEAD:
        lead = INTEGRATION_LEAD[name]
        if name == "queue_clean" and rule_on:
            # the job's remove tick is on: "Removals stay off" would be false (1.F65)
            lead = Html("Removals are on: Settings → <a href='" + schedule_href("queue-clean") + "'>Schedule</a> → "
                        "Queue cleaning removes the downloads these rules flag on its runs. Turn them off there.")
        if name in arrtool.TORRENT_WRITE_KINDS:            # what is sent follows the card's own writer switch
            # 6.F14: the switch is drawn only once the card has an address: before that there is nothing "below"
            lead += (" Its torrent buttons are on: each one asks before it changes a torrent. Turn them off below."
                     if isinstance(cur, dict) and cur.get("writes") is True else
                     " Only reads are sent until you turn its buttons on below."
                     if isinstance(cur, dict) and cur.get("url") else
                     " Only reads are sent. Once it is saved with an address, a button to turn its torrent buttons "
                     "on appears on this card.")
        rows.append(help_line(lead))
    if name == "queue_clean":
        # 1.0.7: a download the arr can't link to a title, said plainly (a rule, not a setting)
        rows.append(f"<p class='mut qcnotitle'>{_e(QC_NO_TITLE_WORDS)}</p>")
    for key, kind, label, lim in fields:
        if ms_card and kind == "sections":
            continue                     # the date fix's own area (ms_libraries_html), with its own Save libraries…
        # a media server card's variable names go in its How does it log in? → Advanced fold (ms_login_html); every
        # other card's in its form's own closed Advanced fold (R3: the owner never has to pick a name)
        out_rows = env_rows if kind == "env" else rows
        val = _edit_get(cur, key)
        if key == "url" and pre and not val:
            val = pre
        if key in typed:
            # typed text is shown as it was typed, never parsed again: a refused path map is exactly the text
            # the save couldn't read
            val = (typed[key] if kind in ("path_map", "paths", "sections") else
                   typed[key].splitlines() if kind in ("list", "names") and typed[key] else
                   (True if typed[key] == "on" else False if typed[key] == "off" else None) if kind == "bool" else
                   typed[key] or None)
        fid = f"{name}-{key.replace('.', '-')}"
        try:
            dv = _edit_get(dflts, key)
        except (AttributeError, TypeError):
            dv = None
        if kind == "bool":
            sel = "on" if val is True else "off" if val is False else "default"
            dword = f"default ({'on' if dv else 'off'})" if isinstance(dv, bool) else "default"
            # under "What may be removed" a category's "Remove: " goes without saying
            shown = (label[len("Remove: "):].capitalize() if name in INTEGRATION_FIELD_GROUPS
                     and label.startswith("Remove: ") else label)
            out_rows.append(f"<label>{_e(shown)} <select name='{_e(key)}' id='{_e(fid)}'>" + "".join(
                f"<option value={o}{' selected' if o == sel else ''}>{_e(dword if o == 'default' else o)}</option>"
                for o in ("default", "on", "off")) + "</select>"
                + field_help(integration_field_help(name, key, kind, dv) or (lim if isinstance(lim, str) else ""))
                + "</label>")
        elif kind == "path_map":
            sug = (folders or {}).get(name)
            blank = not val and key not in typed
            if blank and sug and sug.get("map"):
                val = dict(sug["map"])           # pre-filled, saved only by this card's Save… (a config save)
            out_rows.append(folder_hint_html(name, sug, blank, [] if blank else folder_problems(
                name, val if isinstance(val, dict) else {}, arr_roots or ()), title))
            out_rows.append(f"<label>{_e(label)}<br><textarea name='{_e(key)}' rows=3 cols=60 spellcheck=false>"
                        f"{_e(val if isinstance(val, str) else path_map_text(val))}</textarea>"
                        + field_help(f"One folder a line, e.g. /downloads = /mnt/user/downloads. Blank: {title} sees "
                                    "the same paths as this machine.") + "</label>")
        elif kind == "paths":
            # 7.F11: what the folders are for, in plain words
            out_rows.append(f"<label id='{_e(fid)}'>{_e(label)}<br><textarea name='{_e(key)}' rows=2 cols=60 "
                        "spellcheck=false>"
                        f"{_e(chr(10).join(str(x) for x in val) if isinstance(val, list) else val if isinstance(val, str) else '')}</textarea>"
                        + field_help("Other folders that hold your torrents' files, as this machine sees them (e.g. "
                                    "/mnt/user/data/torrents). They are searched for copies of a torrent's files "
                                    "that share its disk space (hardlinks), on top of the folders in the path map. "
                                    "Usually blank.") + "</label>")
        elif kind == "sections":
            if isinstance(val, dict):
                out_rows.append(help_line(f"{label.split(' (')[0]}: set per library in the config file (each name → "
                                      "the libraries it serves); change it there."))
                continue
            vals = ([str(x) for x in val] if isinstance(val, list) else
                    [x.strip() for x in val.splitlines() if x.strip()] if isinstance(val, str) else [])
            seen = [t for t, _k in (known or {}).get(name) or [] if t.lower() not in {x.lower() for x in vals}]
            # none picked yet: said in words, so the gray example in the empty field doesn't read as filled in; only on
            # a card with an address (on one not set up yet, a warning about its libraries reads as a problem)
            if not vals and isinstance(cur, dict) and cur.get("url"):
                how = "tick your libraries below" if seen else f"type each of your {_e(title)} libraries on a line"
                out_rows.append(f"<p class=warn>No library yet: {how}, then Save…. Until then the date fix saves "
                            "nothing.</p>")
            out_rows.append(f"<label id='{_e(fid)}'>{_e(label)}<br><textarea name='{_e(key)}' rows=2 cols=40 "
                        f"spellcheck=false>{_e(chr(10).join(vals))}</textarea>"
                        + field_help("The date fix and Leaving Soon's collection change only these. Blank: none "
                                    "(watch history still reads every movie and TV library).") + "</label>"
                        + (f"<fieldset class=picks><legend>In {_e(title)} at its last check: tick to add</legend>"
                           + "".join(f"<label class=tick><input type=checkbox name='{_e(key)}~{i}' value='{_e(t)}'> "
                                     f"{_e(t)}</label>" for i, t in enumerate(seen[:30])) + "</fieldset>"
                           if seen else ""))
        elif kind == "list":
            # 1.0.5 (D105): a plain list of names, one a line (the subtitle check's languages)
            dl = dv if isinstance(dv, list) else []
            out_rows.append(f"<label id='{_e(fid)}'>{_e(label)}<br><textarea name='{_e(key)}' rows=2 cols=30 "
                            f"spellcheck=false placeholder='{_e(chr(10).join(map(str, dl)) + ' (default)' if dl else '')}'>"
                            f"{_e(chr(10).join(str(x) for x in val) if isinstance(val, list) else val or '')}"
                            "</textarea>" + field_help(integration_field_help(name, key, kind, dv)) + "</label>")
        elif kind == "names":
            # a tracker Prowlarr marks public has no ratio to keep: never offered as a private one, only named
            pub_ = set(public or ())
            seen_ = [x for x in (names or []) if x not in (val or [])]
            known_ = [x for x in seen_ if x not in pub_]
            pubs_ = [x for x in seen_ if x in pub_]
            bare_ = lambda x: re.sub(r' [(]Prowlarr[)]$', '', x)   # noqa: E731
            out_rows.append(f"<label id='{_e(fid)}'>{_e(label)}<br><textarea name='{_e(key)}' rows=3 cols=60 "
                        f"spellcheck=false>{_e(chr(10).join(val or []))}</textarea>"
                        + field_help(
                            "Torrents already stay seeding when qBittorrent marks them private or Prowlarr lists "
                            "their indexer as private. List a private tracker here when it isn't in Prowlarr, so "
                            "queue cleaning only takes its downloads off Radarr/Sonarr's queue. "
                            + integration_field_help(name, key, kind, dv)) + "</label>"
                        # the legend says where the names come from, so a tick box shows the bare name
                        + ("<fieldset class=picks><legend>Seen in your queues and Prowlarr: tick to add</legend>"
                           + "".join(f"<label class=tick><input type=checkbox name='{_e(key)}~{i}' value='{_e(x)}'> "
                                     f"{_e(bare_(x))}</label>"
                                     for i, x in enumerate(known_[:30])) + "</fieldset>"
                           if known_ else
                           # every seen name public: nothing to list; the private ones already listed: say that
                           "<p class='mut emptyl'>Nothing to list: every tracker seen in your queues and Prowlarr is public."
                           "</p>" if pubs_ and all(x in pub_ for x in (names or [])) else
                           "<p class=mut>Every private tracker seen in your queues and Prowlarr is already listed."
                           "</p>" if pubs_ else "")
                        + (f"<p class=mut>Public, not offered (Prowlarr marks them public, no ratio to keep): "
                           f"{_e(', '.join(bare_(x) for x in pubs_[:30]))}"
                           + (f" and {len(pubs_) - 30} more" if len(pubs_) > 30 else "") + ".</p>"
                           if pubs_ else ""))
        elif isinstance(val, dict):
            # queue_clean.strikes may be a number for each kind of problem ({"default": 3, "stalled": 5}; Import
            # writes it so): shown, with no field, so a save leaves it as it is
            out_rows.append(help_line(f"{label}: set for each kind of problem in the config file ("
                                      + ", ".join(f"{str(k).replace('_', ' ')} {v}" for k, v in val.items()
                                                  if not str(k).startswith("_")) + "); change it there.").replace(
                                "<span ", f"<span id='{_e(fid)}' ", 1))        # 1.2.10: the search box opens the card here
        else:
            env = kind == "env"
            # 6.2: no gray example that reads as a value: the example is the line under the field. A number's
            # default is its gray placeholder, "3 (default)" (1.0.5)
            extra = " pattern='[A-Z][A-Z0-9_]{1,63}' autocomplete=off spellcheck=false" if env else ""
            if kind == "int":
                extra = " type=number" + number_limits(*lim, _edit_get(cur, key)) + (
                    default_placeholder(dv) if isinstance(dv, int) and not isinstance(dv, bool) else "")
            # a variable field asks for a NAME, said in the label; the secret itself goes on Settings → Keys
            shown_lbl = ("Name for its " + label[len("Variable with its "):]) if env and \
                label.startswith("Variable with its ") else label
            out_rows.append(f"<label id='{_e(fid)}'>{_e(shown_lbl)} <input name='{_e(key)}' value='{_e('' if val is None else val)}' "
                        f"size={40 if kind in ('url', 'rpc_url') else 32 if key in INTEGRATION_BLANK else 20}{extra}>"
                        + field_help(integration_field_help(name, key, kind, dv, local=local))
                        # 1.3.0 (X4-2): the placeholder names the default only while the field is empty
                        + (f"<span class='mut dfl'>Default: {dv:,}</span>" if kind == "int" and is_number(dv) and
                           val is not None and str(val) != str(dv) else "") + "</label>")
    if name in INTEGRATION_FIELD_GROUPS:
        # a long card's fields in groups, each under its own heading (every field lands in exactly one group)
        off = len(rows) - len(fields)
        byk = {f[0]: rows[off + i] for i, f in enumerate(fields)}
        rows = rows[:off] + [f"<fieldset class=qcg><legend>{_e(g)}</legend>" + "".join(byk.pop(k) for k in ks if k in byk)
                             + "</fieldset>" for g, ks in INTEGRATION_FIELD_GROUPS[name]] + list(byk.values())
    rule = name in INTEGRATION_RULES
    # set up once it has an address (a block with only a variable in it is not a working integration)
    on = bool(cur) and (rule or not any(k == "url" for k, *_ in fields) or bool(cur.get("url")))
    if rule and cur and name == "leaving_soon" and rule_on is not None:
        # from both switches: Leaving Soon itself, then its deleting (ls_rule_state)
        st = rule_on if rule_on in LS_RULE_PILL else "on" if rule_on is True else "off"
        if st == "off" and not (cur.get("libraries") if isinstance(cur, dict) else None):
            pill = "<span class='pill p-mut'>Off: no library set</span>"
        else:
            pill = f"<span class='pill {LS_RULE_PILL[st][0]}'>{_e(LS_RULE_PILL[st][1])}</span>"
    elif rule and cur:
        # live review (system-21): two pill families on Rules: on / off first for a card that acts (queue cleaning's
        # removals, Leaving Soon, Keep it fixed), Default / Custom for a card of limits
        # 1.3.0 (X4-2): custom only when a value differs from its default, with how many
        n_ = len(rule_changes(name, cur))
        own = f"{plural(n_, 'rule')} changed" if n_ else "default rules"
        pill = (f"<span class='pill p-ok'>Removals on · {own}</span>" if rule_on else
                f"<span class='pill p-mut'>Removals off · {own}</span>") if rule_on is not None else \
            f"<span class='pill p-ok'>Custom · {n_} changed</span>" if n_ else "<span class='pill p-mut'>Default</span>"
    elif on and name in MS_SECTION_CARDS and not arrtool.plex_sections_conf(cur):
        # an address and no library picked: its date fix and snapshot save nothing yet (amber: a step to do)
        # "Connected" only when the last Apps check didn't fail (the address alone is no connection)
        bad = isinstance(check, dict) and not check.get("ok")
        pill = (f"<span class='pill p-find'>{'Set up' if bad else 'Connected'} · libraries not picked</span>"
                + (client_check_pill(check) if isinstance(check, dict) else card_reach_pill(keys)))
    elif on:
        pill = "<span class='pill p-ok'>Configured</span>" + (client_check_pill(check) if isinstance(check, dict)
                                                              else card_reach_pill(keys))
    elif name == "prowlarr" and local:
        pill = "<span class='pill p-ok'>Read from appdata</span>"
    elif cur and not rule:
        pill = "<span class='pill p-mut'>No address</span>"
    elif hit and _found_addresses(hit):
        pill = "<span class='pill p-find'>Found on this server</span>"
    elif hit:
        # 1.F24: a folder that didn't answer is not an app waiting to be added
        pill = "<span class='pill p-mut'>Folder found, no answer</span>"
    elif rule and name in RULE_DEFAULT_CARDS and name != "queue_clean":
        # 1.0.5 (D105): nothing saved yet: the defaults the fields show are what the job uses
        pill = "<span class='pill p-mut'>Default</span>"
    elif name == "queue_clean":
        # 1.F65: no block is not "Off": its default rules sort the Queue page; only removals are off
        # the Schedule job's remove tick reads the defaults too (arrtool falls back to them): say so when it is on
        pill = ("<span class='pill p-ok'>Removals on · default rules</span>" if rule_on else
                "<span class='pill p-mut'>Removals off · default rules</span>")
        rows.insert(0, help_line("No rules are saved yet, so the defaults shown here are used: they already sort the "
                                 "Queue page. Saving any one rule here (Save…) turns the Queue page's bulk Remove on"
                                 # §9.3 (1.0.6): "removals stay off" is the card's lead already, not said twice
                                 + (". The Queue cleaning job removes by these defaults now (Settings → Schedule)."
                                    if rule_on else ".")))
    else:
        pill = "<span class='pill p-mut'>" + ("Off" if rule else "Not set up") + "</span>"
    found = ""
    if hit and not on:
        xs = _found_addresses(hit)
        nf = len(hit.get("folders") or [])
        if xs and nf > len(xs):
            # two folders (bazarr, bazarr-4k) and one address that answered: the other isn't folded in silently
            found += (f"<span class=ifound>{nf} folders named like it ({_e(', '.join(hit.get('folders') or []))}), "
                      f"{len(xs)} answered: enter the other's address yourself"
                      + (" (several Bazarrs: the setup wizard, or the config file)" if name == "bazarr" else "")
                      + ".</span>")
        if xs:
            found += "".join(
                f"<span class=ifound>Found at <code>{_e(x['address'])}</code>"
                + (f" <span class=mut>({_e(x.get('version'))})</span>" if x.get("version") else "")
                + suggested_html(x)
                + (" <span class=ok>address filled in below: press Save…</span>" if pre == x["address"] else
                   f" <a class='btn small' href='/settings?tab=integrations&amp;use={_e(name)}"
                   + (f"&amp;at={i}" if i else "") + f"#int-{_e(name)}'>Use this address</a>") + "</span>"
                for i, x in enumerate(xs[:6]))
        else:
            found = (f"<span class=ifound>A folder named {_e(', '.join(hit.get('folders') or []))} is in the appdata "
                     "share, but it didn't answer on its usual port: enter its address below.</span>")
    # 4-8: rTorrent at scgi:// takes no login, so there is no secret to paste
    scgi = name == "rtorrent" and str((cur or {}).get("url") or "").lower().startswith("scgi://")
    env_keys = [k for k, kind, *_x in fields if kind == "env"]
    key_note = ("" if name in INTEGRATION_RULES or appdata else
                help_line("scgi:// takes no login: there is no password to save for it.") if scgi else
                # the name rule itself is said once, in the section's lead; a card says only its own next step
                # (6.F4: "Name for its …", the fields' own word)
                # R3: no name to pick: Save…'s confirm page asks for the secret itself
                # S12: "Press Save…: the next page asks for its key or login" is said once, in the tab's intro
                help_line(("Paste the secret itself in the field below." if keys and any(
                    r.get("state") not in ("saved", "env") for r in keys) else
                           "To change a saved secret, paste the new one in its field below." if keys else "")))
    open_ = " open" if pre or name == v_open_card() else ""
    # a refused Save… comes back with this card open: its error here too, beside the fields
    ferr = (getattr(PAGE_FLASH, "v", None) or ("", ""))[1] if name == v_open_card() else ""
    ferr = f"<p class=bad>{_e(ferr)}</p>" if ferr else ""
    # 3.F1 / 3.F7: a passing test or a save comes back to this card open: its result here too, not only at the top
    fok = (getattr(PAGE_FLASH, "v", None) or ("", ""))[0] if name == v_open_card() and not ferr else ""
    ferr += f"<p class=ok role=status>{_e(fok)}</p>" if fok else ""
    env_open = any(typed.get(k) for k in env_keys)
    if not ms_card and env_rows:
        # R3: the names the secrets are kept under are made for the owner; one of their own goes here
        rows.append(f"<details class='hmore flat lgadv' id='int-{_e(name)}-names'{' open' if env_open else ''}>"
                    "<summary>Advanced: a name of your own for its secrets</summary><p class=help>Only if you set "
                    "the secret on the container yourself under another name. Blank: Optimizearr makes the name, "
                    "and never shows or moves the secret.</p>" + "".join(env_rows) + "</details>")
        env_rows = []
    if ms_card and not on and env_rows:
        # no address saved yet: the variable's name is saved with the address (its own Save… needs one first)
        rows.append(f"<details class='hmore flat lgadv'{' open' if env_open else ''}><summary>Advanced: the "
                    "variable's name</summary>" + "".join(env_rows) + "</details>")
        env_rows = []
    form = ("<form method=post action='/settings/config'><input type=hidden name=section value=integration>"
            f"<input type=hidden name=block value='{_e(name)}'>" + "".join(rows) + _pw_field() +
            f"<div class=saverow><button>{_e(RULE_SAVE_WORDS.get(name, 'Save…'))}</button></div></form>")
    if appdata:
        form = (help_line("Read from its appdata folder: the local connection reads Prowlarr's address and key "
                          "there, so there is nothing to set.")
                + f"<details class='hmore flat'{' open' if typed else ''}><summary>Use a different address"
                "</summary>" + form + "</details>")
    if ms_card:
        # what it is for, its connection, how it logs in, then the date fix: its checklist and its libraries
        secret = "token" if name == "plex" else "API key"
        ms_note = help_line(f"Paste the {secret} below, then press Save and test." if keys else
                            f"Press Save…: the next page asks for the {secret}.")
        mlibs = (libs or {}).get(name) if isinstance(libs, dict) else None
        if mlibs is None and (known or {}).get(name):
            # an older check's names only (no folders): offered, with nothing to say what feeds them
            mlibs = {"libs": [{"title": t_, "type": k_, "key": "", "feeds": []} for t_, k_ in known[name]],
                     "feeds_known": False}
        body = (ms_card_lead(name) + form
                + ms_login_html(name, cur, ms_note, inline_key_forms(keys or [], card=name), env_rows, on,
                                env_open)
                + (ms_datefix_html(name, cur, keys, (datefix or {}).get(name))
                   + ms_libraries_html(name, cur, mlibs, typed, ls_used or {}) if on else
                   help_line("Once its address is saved, the date fix's checklist and the libraries it may change "
                             "show here.")))
    else:
        body = form + after + key_note + inline_key_forms(keys or [], card=name)
    return (f"<details class=icard id='int-{_e(name)}'{open_}><summary><span class=iname>{_e(title)}</span>{pill}"
            # K20: Queue cleaning already runs on its defaults: Edit, not Set up
            f"<span class='btn small iact'>{'Edit' if on or name in RULE_DEFAULT_CARDS else 'Details' if appdata else 'Set up'}"
            f"</span>{ICARD_CLOSE}"
            f"<span class=iwhat>{_e(what)}</span>"
            f"{found}</summary>{ferr}" + (f"<p>{split}</p>" if split else "") + body +
            _client_test_form(name, cur) +
            (_many_add_form(name, arrtool.block_confs({name: cur}, name), arr_libs)
             if name in MANY_BLOCKS and cur.get("url") else "") + switch +
            "".join(render_writer_switch(sw, bool((switches or {}).get(sw)),
                                         removals_on=rule_on if name == "queue_clean" else None)
                    for sw, (card, *_r) in PAGE_SWITCHES.items() if card == name and switches is not None
                    # a client's switch shows once its block is set up (a switch alone isn't a client)
                    and (name not in arrtool.TORRENT_WRITE_KINDS or (isinstance(cur, dict) and cur.get("url")))) +
            # K19: Remove <app>… is the card's last thing, after a line
            ("<div class='keyforms irm'>" + post_form(CONFIG_POST, {"section": "integration_remove", "block": name},
                                                      f"Remove {title}…", "small del",
                                                      aria=f"Remove {title} from the config") + "</div>"
             if cur.get("url") and not rule else "")
            + "</details>")


INSTANCE_APPS = ("radarr", "sonarr")
# the ladder each app usually takes first in the Mode choices (when the config has it)
LADDER_FIRST = {"radarr": "standard", "sonarr": "tv"}
MODE_WORDS = {"protect": "Read only", "tiered": "Managed", "addon": "Language guards only",
              "ladder": "Managed, own ladder"}


# a ladder as the page names it: "standard" is the movie ladder, so "Standard" names only the profile variant
LADDER_WORDS = {"standard": "movie", "tv": "TV"}


def ladder_words(ladder):
    return LADDER_WORDS.get(str(ladder), str(ladder))


def mode_words(mode, ladder=None, pack=None):
    """a library mode in the page's words: Read only, Managed, Language guards only, Managed (4K), Managed (anime).
    A Managed library on the usual movie or TV ladder is plain "Managed"; only a ladder of the config's own is named"""
    if mode == "addon" and pack:
        return KIND_WORDS.get(pack, f"Language guards only, {pack} pack")
    w = MODE_WORDS.get(mode)
    if not w:
        return str(mode or "not in the config")
    return f"{w} ({ladder} ladder)" if mode == "tiered" and ladder and ladder not in LADDER_WORDS else w


# 1.1.3 (U6-04): the rank pages (Ladder, Ranks, Preferences, Titles by style) when the only libraries this tool ranks
# are Managed (4K) or Managed (anime): those ranks shown, read only, never "Make one Managed"
PACK_RANK_ROLES = {"tier": "Release groups", "hdr": "HDR and Dolby Vision", "edition": "Editions", "audio": "Audio",
                   "repack": "Repacks", "version": "Versions", "bonus": "Small bonuses", "penalty": "Lowered",
                   "block": "Refused or pushed down"}


def pack_ladders(svc):
    """[{"library", "kind", "until", "rows": [(format, score, group)]}] for each Managed (4K) or (anime) library, best
    first, from the config alone (its score overrides included); [] when the config doesn't build"""
    out = []
    try:
        model = svc.load_model()
        for n, c in model.c["instances"].items():
            if not isinstance(c, dict) or c.get("mode") != "addon" or c.get("pack") not in KIND_WORDS:
                continue
            R = svc._built(model, n)[1]
            role = {f.get("name"): f.get("role") for f in (((model.d.get("packs") or {}).get(c["pack"]) or {})
                                                           .get("formats") or []) if isinstance(f, dict)}
            rows = [(k, s, PACK_RANK_ROLES.get(role.get(k), "Language guards")) for k, s in R["scores"].items()
                    if isinstance(s, int) and s]
            out.append({"library": n, "kind": c["pack"], "until": R["thresholds"].get("cutoffFormatScore"),
                        "rows": sorted(rows, key=lambda r: -r[1])})
    except (arrtool.Abort, OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return out


def no_managed_html(packs, shows, more=""):
    """a rank page with no Managed library to show -> html. shows: what the page is for; packs: pack_ladders"""
    if not packs:
        return (f"<section class=empty><h2>No Managed library yet</h2><p>{shows} None is Managed yet. Make one Managed on "
                f"<a href='/settings?tab=libraries'>Settings → Libraries</a>{more}.</p></section>")
    out = [f"<section class=info><p>{shows} "
           + " ".join(f"<b>{_e(p['library'])}</b> is {_e(KIND_WORDS[p['kind']])}: it uses TRaSH's "
                      f"{'4K' if p['kind'] == 'uhd' else 'anime'} formats, which can't be reordered here." for p in packs)
           + " Leave the type as it is: plain Managed is for 1080p films and series.</p></section>"]
    for p in packs:
        out.append(f"<section><h2>{_e(p['library'])}: what its formats score</h2><p class=mut>Read only. A release's score "
                   "is the sum of the formats it matches.</p><table><tr><th>Format</th><th>Score</th><th>Kind</th></tr>"
                   + "".join(f"<tr><td>{_e(k)}</td><td>{s:,}</td><td class=mut>{_e(g)}</td></tr>" for k, s, g in p["rows"])
                   + "</table></section>")
    return "".join(out)


def no_ladder_words(insts, asked, shown):
    """WHO-ANIME-2: a rank page asked for a library it has no ladder for (an anime or 4K one, a Read only one, a name
    that isn't there): why, and whose ladder is shown instead (HTML), or "" when it shows the one asked for"""
    asked = str(asked or "")
    if not asked or asked == shown or not arrtool.INSTANCE_NAME_RX.match(asked):
        return ""
    i = (insts or {}).get(asked)
    why = (f"<b>{_e(asked)}</b> has no x265 ladder: it is {_e(inst_mode_words(i))}." if isinstance(i, dict) else
           f"There is no library named <b>{_e(asked)}</b>.")
    return (f"<section class=info id=noladder><p>{why}"
            + (f" <b>{_e(shown)}</b> is shown instead." if shown else "") + "</p></section>")


def inst_mode_words(i):
    """mode_words of a library's config block"""
    i = i if isinstance(i, dict) else {}
    return mode_words(i.get("mode"), i.get("ladder"), i.get("pack"))


def lib_kind(i):
    """a library's type as the wizard and Settings → Libraries offer it, from its config block; None when its mode
    is set in the config file only (a ladder of its own, an unknown pack)"""
    i = i if isinstance(i, dict) else {}
    m, pk = i.get("mode"), i.get("pack")
    if m == "protect" and pk is None:
        return "protect"
    if m == "tiered" and pk is None:
        return "tiered"
    if m == "addon":
        return {None: "addon", "uhd": "uhd", "anime": "anime"}.get(pk)
    return None


def kind_caveats(kind, app):
    return list(KIND_CAVEATS.get(kind) or []) + ([KIND_CAVEAT_SONARR_ANIME] if kind == "anime" and app == "sonarr"
                                                 else [])


def kind_value(kind, ladder=None):
    """a library type as the Mode select's and the wizard Save's value: protect, addon, tiered:LADDER, addon:uhd,
    addon:anime"""
    mode, pack = KIND_MODE[kind]
    return f"tiered:{ladder}" if mode == "tiered" else f"addon:{pack}" if pack else mode


def parse_kind_value(v, ladders):
    """a Mode select's value -> (mode, ladder, pack), or None when it isn't one"""
    v = str(v or "")
    if v in ("protect", "addon"):
        return (v, None, None)
    if v.startswith("tiered:") and v[7:] in ladders:
        return ("tiered", v[7:], None)
    if v in ("addon:uhd", "addon:anime"):
        return ("addon", None, v[6:])
    return None


def kind_refusal(n, i, mode, pack, cfg):
    """why library n (config block i) can't take this type, or None. The 1080p ladder never goes on a 4K library;
    the 4K pack only on a 4K one (by name, "uhd": true, or 4K profiles); the anime pack not on a 4K one; a pack needs
    formats for the app; Language guards only and the packs build their guards from one of the config's ladders"""
    i = i if isinstance(i, dict) else {}
    bare = {k: v for k, v in i.items() if k != "pack"}
    if mode == "tiered" and (arrtool.is_4k_conf(n, i) or library_is_4k(n, bare)):
        return f"{n}: {WIZ_4K_NO_MANAGED}"
    if pack == "uhd" and not library_is_4k(n, bare):
        return (f"{n}: Managed (4K) is for a 4K library (its name says 4K, UHD or 2160p, or the profiles it scores do); "
                "the 4K pack would refuse SDR Blu-ray encodes in a 1080p library. Use Managed for 1080p")
    if pack == "anime" and library_is_4k(n, bare):
        return f"{n}: Managed (anime) uses TRaSH's 1080p anime tiers; for a 4K library use Managed (4K) or Read only"
    if pack is not None:
        pk = (tiers_data().get("packs") or {}).get(pack) if isinstance(tiers_data().get("packs"), dict) else None
        if not isinstance(pk, dict) or i.get("app") not in (pk.get("apps") or []):
            return f"{n}: no {pack} pack for {APP_NAMES.get(i.get('app'), i.get('app'))} in this version"
    if mode == "addon" and not any(not str(x).startswith("_") for x in ((cfg or {}).get("ladders") or {})):
        return f"{n}: the config has no ladder to build the language guards from"
    return None


def kinds_offered(n, i):
    """[(kind, disabled reason or "")] for library n's Mode choice: a 4K library gets Read only, Language guards only
    and Managed (4K), with Managed grayed; any other Read only, Language guards only, Managed and Managed (anime)"""
    k4 = library_is_4k(n, {k: v for k, v in (i or {}).items() if k != "pack"}) or arrtool.is_4k_conf(n, i or {})
    if k4:
        return [("protect", ""), ("addon", ""), ("tiered", WIZ_4K_NO_MANAGED), ("uhd", "")]
    return [("protect", ""), ("addon", ""), ("tiered", ""), ("anime", "")]


def kinds_help(intro="", pick=True):
    """"What do these types do?": each type the Mode choice offers, with its "Pick this for" line (left out on the
    wizard's step 3, which lists it above the table) and its "What it changes" line (7.8: each said once, in words,
    no raw scores), then one line on what is set in the config file only, with the docs linked"""
    return ("<details class=what><summary>What do these types do?</summary>" + intro + LADDER_NOTE + "<dl>"
            + "".join(f"<dt>{_e(KIND_WORDS[k])}</dt>"
                      + (f"<dd><i>Pick this for</i> {_e(KIND_PICK_IF[k])}</dd>" if pick and KIND_PICK_IF.get(k) else "")
                      + f"<dd><i>What it changes:</i> {_e(KIND_DOES[k])}</dd>"
                      for k in LIB_KINDS)
            + "</dl><p class=mut>Managed (4K) is offered only for a 4K library, where plain Managed is grayed: its "
            "1080p ladder would refuse HDR and Dolby Vision. Managed (anime) is offered for any other library. Two "
            "things are set in the config file only: a ladder of the library's own, and score changes for one "
            "library (<a href='/help#read-only-and-managed'>Help</a>, <a href='" + REPO_URL + "/blob/main/docs/"
            "tiers.md#4k-and-anime-packs-opt-in' target=_blank rel=noopener>4K and anime packs ↗</a>).</p></details>")


KIND_DOES = {
    "protect": "no formats or profiles. Reports still read it. The page's Search buttons still work, and a search can "
               "bring a better copy that replaces a file.",
    "addon": "adds up to seven language guard formats and scores them in the profiles you name and in every profile "
             "that already has format scores. A dub or a release not in the original language is refused. Dual "
             "audio is ranked lower. Its own formats and scores stay as they are.",
    "tiered": "sets this tool's custom formats and scores (x265 first) in the profiles you name, after you review a "
              "plan and press Apply on Changes. Your own formats stay. One that does the same job as "
              "one of this tool's is set to 0 there, each named in the plan. Turn off the scores Recyclarr or any other "
              "tool sets in these profiles. Naming and the "
              "upgrade search have their own steps.",
    "uhd": "adds TRaSH's 2160p formats and scores them: Dolby Vision and HDR ranked above SDR, then the remux, UHD "
           "Blu-ray and WEB groups, audio as a tie-breaker. SDR Blu-ray encodes and Dolby Vision without an HDR10 "
           "layer are refused. Its own formats, profiles and qualities stay.",
    "anime": "adds TRaSH's anime formats and scores them: Blu-ray and web group ranks, v2 and later fixes over v1. "
             "Raws, low-quality groups and dub-only releases are refused. Dual audio and uncensored are ranked a "
             "little higher. Its own formats, profiles and qualities stay. In Sonarr, set each series' type to "
             "Anime.",
}
MODE_HELP = kinds_help()


def libraries_mode_select(n, m, ladders):
    """Settings → Libraries' Mode choice for one library (m: settings_view's modes entry): the types kinds_offered
    gives it, Managed once per ladder of the config (the app's usual one, and another only when the config already
    uses it), a grayed type with its reason, and the Suggested type's line. A staged pick shows as picked"""
    pm, pl, pp = m.get("staged") or (m.get("mode"), m.get("ladder"), m.get("pack"))
    picked = lib_kind({"mode": pm, "pack": pp}) or m.get("kind")
    usual = LADDER_FIRST.get(m.get("app"))
    lads = [l for l in ladders_for(m.get("app"), ladders) if l == usual or l == m.get("ladder") or l == pl
            or usual not in ladders]
    opts, notes = [], []
    for kind, why in m.get("offered") or ():
        if kind == "tiered":
            for l in lads:
                sel = picked == "tiered" and (pl or lads[0]) == l
                # plain "Managed"; the ladder is named only when this library is offered more than one
                lw = f"Managed ({ladder_words(l)} ladder)" if len(lads) > 1 else "Managed"
                opts.append(f"<option value='tiered:{_e(l)}'{' selected' if sel else ''}"
                            f"{' disabled' if why and not sel else ''}>{_e(lw)}"
                            f"{' (1080p only, not for 4K)' if why else ''}</option>")
        else:
            v = kind_value(kind)
            v = v if v.isalpha() else f"'{_e(v)}'"
            # 3.8: Read only grayed while Leaving Soon is on and lists it (the save would be refused, the other
            # picks lost); the reason, with its link, under the select
            off_ = kind == "protect" and m.get("ls_listed") and picked != "protect"
            opts.append(f"<option value={v}{' selected' if picked == kind else ''}{' disabled' if off_ else ''}>"
                        f"{_e(KIND_WORDS[kind])}{' (not while Leaving Soon lists it)' if off_ else ''}</option>")
        if why:
            notes.append(why)
    sg = libraries_suggest(n, m)
    # 2.F10: a library saved as Read only (not by the first start) was left so on purpose: no suggestion pulls at it
    if sg and m.get("mode") == "protect" and not m.get("staged") and not m.get("seeded"):
        sg = None
    out = f"<select name='mode_{_e(n)}' aria-label='{_e(n)} mode'>{''.join(opts)}</select>"
    if sg and sg[0] != picked:
        # 2.11: a hint, not a state: a neutral pill (green is for OK). M31 (1.0.6): amber when the type picked now
        # works against the library (Managed's 1080p ladder on a 4K or anime library refuses what it holds)
        tone = "p-warn" if picked == "tiered" else "p-mut"
        out += (f"<div class='mut fhelp'><span class='pill {tone}'>Suggested</span> {_e(KIND_WORDS[sg[0]])}: "
                f"{_e(sg[1])}</div>")
    # a grayed type's reason only while the row could pick it (a 4K library already on Managed (4K) needs no
    # "use Managed (4K)")
    # with a suggestion shown, it is the row's one line: the grayed type's reason is in "What do these types do?"
    said = bool(sg and sg[0] != picked)
    for w in notes if picked not in ("uhd",) and not said else ():
        out += f"<div class='mut fhelp'>{_e(w)}</div>"
    if m.get("anime") and picked == "tiered" and m.get("language_guards", True) and not said:
        out += ("<div class='mut fhelp'>anime: dual audio is refused while language guards is ticked; Managed (anime) "
                "is suggested</div>")
    if m.get("staged"):
        out += (f"<div><a class='pill p-run' href='/changes'>staged on Changes</a> <span class=mut>now "
                f"{_e(mode_words(m.get('mode'), m.get('ladder'), m.get('pack')))}</span></div>")
    return out


def libraries_ls_note(n, m):
    """K10: why Read only is grayed for a library Leaving Soon uses: one muted line, under the row's per-title copies
    (the select itself says Managed), or "" """
    pm, _pl, pp = m.get("staged") or (m.get("mode"), m.get("ladder"), m.get("pack"))
    picked = lib_kind({"mode": pm, "pack": pp}) or m.get("kind")
    if not m.get("ls_listed") or picked == "protect":
        return ""
    return (f"<div class='mut fhelp'>Can't switch to Read only while Leaving Soon uses {_e(n)}: take it out on "
            f"<a class=nw href='{_e(LS_LIBRARIES_HREF)}'>Settings → Rules</a> first.</div>")


def libraries_suggest(n, m):
    """Settings → Libraries' Suggested type for a library -> (kind, why) or None: a 4K library -> Managed (4K), an
    anime-named one -> Managed (anime); only a hint, nothing is picked for the owner"""
    offered = {k for k, why in m.get("offered") or () if not why}
    if "uhd" in offered:
        return ("uhd", "a 4K library: the 4K pack ranks HDR and Dolby Vision instead of the 1080p ladder")
    if m.get("anime") and "anime" in offered:
        return ("anime", "the 1080p ladder and language guards would refuse dual audio and 10-bit releases")
    return None


def ladders_for(app, ladders):
    """the config's ladders in Mode order: the one LADDER_FIRST names for this app first, the rest as they were"""
    first = LADDER_FIRST.get(app)
    return sorted(ladders, key=lambda l: l != first) if first in ladders else list(ladders)


FOUND_OTHER = {"lidarr": "found and read on its own (queue checks, integrity scan, Lidarr report, Apps). It is never "
                         "a library here and is only read, except Import this edition… on Queue",
               "readarr": "only read, for the cross-seed and Remove Completed checks. Never changed",
               "whisparr": "shown on Apps, only read",
               "prowlarr": "never a library here. Its indexers show on Indexers, and its own card is on Settings → "
                           "Integrations"}
# 3.F30: where each app Find libraries lists apart is set up or shown
FOUND_OTHER_LINKS = {"lidarr": (("/apps", "Apps"),),
                     "readarr": (("/apps", "Apps"),),
                     "whisparr": (("/apps", "Apps"),),
                     "prowlarr": (("/indexers", "Indexers"),
                                  ("/settings?tab=integrations&open=prowlarr#int-prowlarr", "Settings → Integrations"))}


def found_addable(r, configured):
    """(may it be added, why not) for one row of `arrtool.py discover`"""
    n = str(r.get("name") or "")
    if n in configured or r.get("configured"):
        return False, "already a library"
    if r.get("archived"):
        return False, "an archived folder"
    if r.get("duplicate_of"):
        return False, f"the same app as {r['duplicate_of']}"
    if not r.get("answering"):
        return False, "doesn't answer" + (f": {r['error']}" if r.get("error") else "")
    if r.get("holyarrs"):
        return False, (f"this is HolyArrs, not {APP_NAMES.get(r.get('app'), 'Radarr or Sonarr')}: Optimizearr can read "
                       "it but never changes anything in it, and no setting changes that")
    if not arrtool.INSTANCE_NAME_RX.match(n) or ".." in n or n.startswith("_"):
        return False, "its folder name can't be a library name"
    return True, ""


def find_new_count(found, modes):
    """how many Radarr and Sonarr the last Find libraries saw that aren't libraries yet (0 when none or unknown)"""
    if not isinstance(found, dict):
        return 0
    have = set((modes or {}).keys())
    return sum(1 for r in found.get("found") or [] if isinstance(r, dict) and r.get("app") in INSTANCE_APPS
               and not r.get("configured") and str(r.get("name")) not in have and not r.get("duplicate_of")
               and not r.get("archived"))


def render_find_libraries(v):
    """Settings → Libraries → Find libraries: what the local or SSH discovery finds (a GET that only reads), the Radarr
    and Sonarr not in the config with a tick box each, and Add ticked… (the config confirm page; read only, mode
    protect). Lidarr, Readarr and Prowlarr are listed for information."""
    head = "<h3>Find libraries on this server</h3>"
    if v.get("static"):
        return ("<div class=findpanel>" + head + "<p class=help>" + conn_static_line(
            "add each one by its address under Add one by hand") + "</p></div>")
    found, err = v.get("found"), v.get("found_error")
    # 3.F30: which of what it finds can be added, said before the list
    what = ("<p class=help>Looks for every Radarr, Sonarr, Lidarr, Readarr and Prowlarr in the appdata share and asks "
            "each for its version. It only reads. Only a Radarr or Sonarr can be added as a library: you tick which. "
            "The other apps it finds are listed apart, with where each is set up.</p>")
    btn = "<a class=btn href='/settings?tab=libraries&amp;find=1#find'>Find libraries →</a>"
    if err:
        return f"<div class=findpanel>{head}{what}{btn}<div class='warn errbox'>Find libraries: {error_fix_html(err)}</div></div>"
    if not isinstance(found, dict):
        n_new = find_new_count(v.get("found_cached"), v.get("modes"))
        note = (f" <b>{_e(plural(n_new, 'library', 'libraries'))} found, not added yet</b>" if n_new else "")
        return f"<div class=findpanel>{head}{what}{btn}{note}</div>"
    again = ("<a class=btn href='/settings?tab=libraries&amp;find=fresh#find'>Find again</a>"
             f" <span class=mut>Found {when_text(found.get('at'))}; reused for {DISCOVER_TTL // 60} minutes.</span>")
    if found.get("error"):
        return (f"<div class=findpanel>{head}{again}<div class='warn errbox'>Discovery failed: {error_fix_html(found['error'])}"
                "</div></div>")
    rows = [r for r in found.get("found") or [] if isinstance(r, dict)]
    configured = set((v.get("modes") or {}).keys())
    arrs = [r for r in rows if r.get("app") in INSTANCE_APPS and not r.get("configured")
            and str(r.get("name")) not in configured]
    have = sorted(str(r.get("name")) for r in rows if r.get("app") in INSTANCE_APPS and
                  (r.get("configured") or str(r.get("name")) in configured))
    other = [r for r in rows if r.get("app") not in INSTANCE_APPS]
    n_new = find_new_count(found, v.get("modes"))
    out = ["<div class=findpanel>" + head + (f"<p class=help><b>{_e(plural(n_new, 'library', 'libraries'))} "
           "found, not added yet</b></p>" if n_new else "")
           # 3.F30: said with the results too
           + "<p class=help>Only a Radarr or Sonarr can be added as a library. Other apps found are listed apart, "
           "below.</p>" + again + "</div>"]
    if arrs:
        trs, n_ok = [], 0
        for r in arrs:
            n = str(r.get("name") or "")
            ok, why = found_addable(r, configured)
            n_ok += ok
            box = (f"<input type=checkbox name='add~{_e(n)}' checked aria-label='add {_e(n)}'>"
                   f"<input type=hidden name='add_app~{_e(n)}' value='{_e(r.get('app'))}'>" if ok else
                   f"<input type=checkbox disabled aria-label='{_e(n)}: {_e(why)}'>")
            trs.append(f"<tr><td>{box}</td><td><b>{_e(n)}</b></td><td>{_e(r.get('app'))}"
                       + (f" <span class=mut>{_e(r.get('version'))}</span>" if r.get("version") else "")
                       + f"</td><td><code>{_e(r.get('address'))}</code></td><td class={'ok' if ok else 'mut'}>"
                       + (_e("answers") if ok else _e(why)) + "</td></tr>")
        out.append("<form method=post action='" + CONFIG_POST + "'><input type=hidden name=section "
                   "value=instance_add_many><table><tr><th><span class=sr>add</span></th><th>folder</th><th>app</th>"
                   "<th>address</th><th>status</th></tr>" + "".join(trs) + "</table>"
                   + (_pw_field() + " <button>Add ticked…</button>" if n_ok else "")
                   + "</form>" + help_list(
                       ["Its lists show on Wanted and Apps, and its Search buttons work. Nothing else is changed in "
                        "it until you make it managed above.",
                        f"Its key is read from its folder. At most {FIND_ADD_MAX} at once.",
                        "Nothing is sent to Radarr/Sonarr from here."],
                       lead="Each ticked one is added as Read only."))
    else:
        out.append("<p class=mut>Every Radarr and Sonarr found is already a library.</p>")
    if have:
        out.append(f"<p class=mut>Already libraries: {_e(', '.join(have))}.</p>")
    if other:
        # 3.F30: apart from the Radarr and Sonarr, each with a link to where it is set up
        out.append("<h4>Other apps found <span class=mut>(not libraries: can't be added here)</span></h4><ul>" + "".join(
            f"<li><b>{_e(r.get('name'))}</b> <span class=mut>{_e(r.get('app') or 'unknown app')}"
            + (f" {_e(r.get('version'))}" if r.get("version") else "") + "</span>: "
            + (_e("an archived copy: never read or used for any check") if r.get("archived") else
               _e(FOUND_OTHER.get(str(r.get("app")), "not a Radarr or Sonarr: not a library here"))
               + "".join(f" · <a href='{_e(h)}'>{_e(w)}</a>" for h, w in FOUND_OTHER_LINKS.get(str(r.get("app")), ()))
               + ("" if r.get("answering") else " <span class=mut>(doesn't answer)</span>")) + "</li>" for r in other)
            + "</ul>")
    return "".join(out)


def render_instance_forms(v):
    """Settings → Libraries: add a Radarr/Sonarr, or remove one (a confirm page each; only this tool's config)"""
    modes = v.get("modes") or {}
    static = v.get("static")
    # 3.13: a library another setting still names gets those places as links instead of a Remove… that would be
    # refused (as Apps' Stop checking… does); a refusal comes back to its row, the reason there too
    ferr = (getattr(PAGE_FLASH, "v", None) or ("", ""))[1]
    rm = "".join(f"<tr id='rmlib-{_e(n)}'><td><b>{_e(n)}</b> "
                 + ("<span class='pill p-mut'>archived copy</span> " if is_archived(n, modes) else "")
                 + f"<span class=mut>{_e(APP_NAMES.get(m.get('app'), m.get('app') or ''))}, "
                 f"{_e(mode_words(m.get('mode'), m.get('ladder'), m.get('pack')))}</span>"
                 # K12: why Remove… is off is one muted line under the name; the right column holds only the button
                 + ("<div class='mut why'>Off: still named in " + ", ".join(
                     f"<a href='{_e(h_)}'>{_e(w_)}</a>" if h_ else _e(w_) for w_, h_ in m["refs"][:6])
                    + ". Take it out there first.</div>" if m.get("refs") else "")
                 + (f"<p class=bad>{_e(ferr)}</p>" if ferr and v.get("remove") == n else "") + "</td><td class=act>"
                 + (post_form(CONFIG_POST, {"section": "instance_remove", "instance": n}, "Remove…", "small del", aria=f"Remove {n}…")
                    if not m.get("refs") else "")
                 + "</td></tr>" for n, m in modes.items()) if len(modes) > 1 else ""
    addr = ("Address <input name=new_url size=28 required><span class=fhelp>e.g. http://192.168.1.10:7878</span>"
            if static else
            "Address override <input name=new_url size=28 placeholder='blank: the discovered one'>")
    # R3: its API key is asked for on Add…'s confirm page; a name of the owner's own goes in a closed fold
    key = ("<p class=help>Its API key is asked for on the next page.</p>"
           "<details class='hmore flat lgadv'><summary>Advanced: a name of your own for its key</summary>"
           "<label>Name for its API key <input name=new_key_env size=20 pattern='[A-Z][A-Z0-9_]{1,63}' "
           "autocomplete=off spellcheck=false><span class=fhelp>Only if you set the key on the container yourself. "
           "Blank: made from the library's name (radarr-4k: RADARR_4K_API_KEY).</span></label></details>"
           ) if static else ""
    return ("<section id=find><h2>Add or remove a library</h2>" + render_find_libraries(v) +
            "<details class=hfold><summary>Add one by hand</summary><form method=post action='" + CONFIG_POST +
            "'><input "
            "type=hidden name=section value=instance_add><label>Name <input name=new_name size=16 required "
            "maxlength=60 pattern='[A-Za-z0-9][A-Za-z0-9_.\\-]*'><span class=fhelp>e.g. radarr-4k</span></label>"
            "<label>App <select "
            "name=new_app><option>radarr</option><option>sonarr</option></select></label><label>" + addr +
            "</label>" + key + _pw_field() + "<p class=help>A new library starts Read only.</p><div class=saverow>"
            "<button>Add…</button></div></form>" + help_list(
                ["Make it managed above once its key is saved and the Apps check reaches it."] +
                ([] if static else ["With discovery the name must be Radarr/Sonarr's folder in the appdata share."]) +
                ["Nothing is sent to Radarr/Sonarr from here."]) + "</details>" +
            (f"<details class=hfold{' open' if v.get('remove') in modes else ''}><summary>Remove a library</summary>"
             f"<table class=rmlib>{rm}</table><p class=help>Takes the "
             "library out of Optimizearr's config only (a confirm page says what stops). Refused while another "
             "setting still names it.</p></details>" if rm else "") +
            "</section>")


# 1.0.5 (D105): Settings → Libraries → "Read only libraries: what may still reach them". The protect-mode exceptions
# (AGENTS.md "Protect mode") as tick boxes, one row per read-only Radarr/Sonarr library. Adding a library to any of them
# is a red danger confirm naming the library and what it lets through (tick box `understood`, checked by the
# service); taking one out is a plain save. Nothing is ticked by default and no code path ticks one: only the form.
# key -> (column word, config key as the docs name it, what it lets through, on one line)
RO_EXCEPTIONS = (
    ("rename", "Renames", 'instances.<name>.rename ("rename": true)',
     "the naming fix and Rename… may rename its files (names only: nothing is deleted or re-downloaded)"),
    ("quality_repair", "Quality label fix", "quality_repair.rename_only_libraries",
     "To fix's Set to 1080p… and repair-quality may change a file's quality label (needs Renames)"),
    ("sweep", "Upgrade search", "sweep.protected_libraries",
     "the upgrade search may search its missing titles and titles below their cutoff (searches only, its formats "
     "and profiles stay as they are)"),
    ("queue_clean", "Queue cleaning", "queue_clean.protected_libraries",
     "queue cleaning may remove stuck downloads from its queue, blocklist them and search again (once its removals "
     "are on)"),
)
RO_EXCEPTION_KEYS = tuple(k for k, *_x in RO_EXCEPTIONS)
RO_EXCEPTIONS_URL = "/settings?tab=libraries#ro-exceptions"
RO_EXCEPTIONS_UNDERSTOOD = "I understand this lets these changes reach a Read only library"
_RO_LIST_PATH = {"quality_repair": ("quality_repair", "rename_only_libraries"),
                 "sweep": ("sweep", "protected_libraries"), "queue_clean": ("queue_clean", "protected_libraries")}


def ro_exception_libraries(cfg):
    """the libraries the exceptions form offers: every Radarr/Sonarr library in protect mode, in config order"""
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    return [n for n, i in insts.items() if isinstance(i, dict) and i.get("app") in INSTANCE_APPS and
            i.get("mode") == "protect" and library_name_ok(n)]


def _ro_list(cfg, key):
    blk, k = _RO_LIST_PATH[key]
    b = (cfg or {}).get(blk)
    v = b.get(k) if isinstance(b, dict) else None
    return [str(x) for x in v] if isinstance(v, list) else []


def ro_named_others(cfg):
    """Radarr/Sonarr libraries in the config that aren't read only but one of the lists still names (made Managed
    since): their row only takes them out"""
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    named = {x for k in _RO_LIST_PATH for x in _ro_list(cfg, k)}
    ro = set(ro_exception_libraries(cfg))
    return [n for n, i in insts.items() if n in named and n not in ro and isinstance(i, dict) and
            i.get("app") in INSTANCE_APPS and library_name_ok(n)]


def ro_exceptions_now(cfg):
    """{library: {exception key: on, "_ro": read only}} for the libraries the form shows: every read-only one, then
    any other library a list still names"""
    insts = (cfg or {}).get("instances") or {}
    out = {}
    for n in ro_exception_libraries(cfg) + ro_named_others(cfg):
        row = {"rename": insts[n].get("rename") is True, "_ro": insts[n].get("mode") == "protect"}
        for k in _RO_LIST_PATH:
            row[k] = n in _ro_list(cfg, k)
        out[n] = row
    return out


def ro_exceptions_form(f, cfg):
    """the posted ticks -> {library: {key: on}} for the libraries the form showed (roxshown~NAME); refused in words for
    a library that isn't a read-only Radarr/Sonarr any more, a field the form never has, or a quality label fix
    without renames"""
    offered = set(ro_exception_libraries(cfg)) | set(ro_named_others(cfg))
    now_ = ro_exceptions_now(cfg)
    insts = (cfg or {}).get("instances") or {}
    want = {}
    for k in f:
        k = str(k)
        if k.startswith("roxshown~"):
            n = k[len("roxshown~"):]
            if n not in offered:
                why = ("isn't in the config any more" if not isinstance(insts.get(n), dict) else
                       "isn't Read only any more (its exceptions apply only to a Read only library)")
                raise ValueError(f"{n} {why}: reload the page; nothing was changed")
            # a library that isn't read only keeps its Renames as they are (no box for it on its row)
            want[n] = {x: (now_[n][x] if x == "rename" and not now_[n]["_ro"] else False) for x in RO_EXCEPTION_KEYS}
    for k, v in f.items():
        k = str(k)
        if not k.startswith("rox~"):
            continue
        parts = k.split("~", 2)
        if len(parts) != 3 or parts[1] not in RO_EXCEPTION_KEYS or parts[2] not in want or v != "on":
            raise ValueError("no such tick box on this form: reload the page; nothing was changed")
        if not now_[parts[2]]["_ro"] and not now_[parts[2]][parts[1]]:
            raise ValueError(f"{parts[2]} isn't Read only: these exceptions can only be added to a Read only "
                             "library; nothing was changed")
        want[parts[2]][parts[1]] = True
    if not want:
        raise ValueError(STALE_FORM)
    for n, row in want.items():
        if row["quality_repair"] and not row["rename"] and now_[n]["_ro"]:
            raise ValueError(f"{n}: the quality label fix needs Renames ticked too (it renames the file after it "
                             "changes its label)")
    return want


def ro_exceptions_adding(f, cfg):
    """[(library, key)] the post turns on that are off now (the danger confirm's list); [] on a bad form"""
    try:
        want = ro_exceptions_form(f, cfg)
    except ValueError:
        return []
    now_ = ro_exceptions_now(cfg)
    return [(n, k) for n, row in want.items() for k in RO_EXCEPTION_KEYS if row[k] and not now_[n][k]]


def ro_exceptions_mutation(f, cfg):
    """Settings → Libraries → Read only libraries: the exceptions -> (mutate, what). Only the ticked libraries' own
    entries change: a name a list holds that this form doesn't show (a Lidarr, a library taken out by hand) stays"""
    want = ro_exceptions_form(f, cfg)
    now_ = ro_exceptions_now(cfg)
    changes = [(n, k, row[k]) for n, row in want.items() for k in RO_EXCEPTION_KEYS if row[k] != now_[n][k]]
    if not changes:
        raise NothingToSave()
    label = {k: w for k, w, *_x in RO_EXCEPTIONS}

    def mutate(c):
        insts = c.get("instances") or {}
        for n, k, on in changes:
            if k == "rename":
                i = insts.get(n)
                if not isinstance(i, dict) or on and i.get("mode") != "protect":
                    raise ValueError(f"{n} isn't a Read only library any more: nothing was changed")
                if on:
                    i["rename"] = True
                else:
                    i.pop("rename", None)
                continue
            blk, key = _RO_LIST_PATH[k]
            if c.get(blk) is not None and not isinstance(c.get(blk), dict):
                raise ValueError(f"{blk} is not a block in the config: edit it in instances.json")
            b = c.get(blk) if isinstance(c.get(blk), dict) else collections.OrderedDict()
            cur = [x for x in (b.get(key) if isinstance(b.get(key), list) else []) if x != n]
            if on:
                cur.append(n)
            if cur:
                b[key] = cur
            else:
                b.pop(key, None)
            if b or blk in c:
                if b or blk != "quality_repair":
                    c[blk] = b
                else:
                    c.pop(blk, None)          # the block holds only this list: no empty block left behind
    what = "; ".join(f"{n}: {label[k]} {'on' if on else 'off'}" for n, k, on in changes)
    return mutate, "Read only library exceptions: " + what


def ro_exceptions_confirm_text(adding, what):
    """the red confirm for adding a library to a protect-mode exception: each library and what it lets through"""
    by = {k: x for k, *x in RO_EXCEPTIONS}
    rows = "".join(f"<li><b>{_e(n)}</b>: {_e(by[k][0])}: {_e(by[k][2])}.</li>" for n, k in adding)
    return ("<h2>Let changes reach a Read only library?</h2><p>A Read only library is one this tool only reads. This "
            "save lets these changes through:</p><ul>" + rows + "</ul>" + confirm_lines(
                does="From the next run or button press, the changes listed reach these libraries, each behind its "
                     "own button or job switch as usual. Nothing changes by saving this.",
                keeps="Everything else stays Read only: no formats, profiles or naming settings are saved to these "
                      "libraries, and nothing is deleted from them by this.",
                undo="untick the box on Settings → Libraries and save (no confirm needed to take one out).",
                detail="<p>The config keys:</p><ul>" + "".join(
                    f"<li><code>{_e(by[k][1])}</code></li>" for k in dict.fromkeys(k for _n, k in adding))
                       + "</ul>" + CONFIG_SAVED_DETAIL + "<p class=mut>" + _e(what) + "</p>"))


def render_ro_exceptions(v):
    """Settings → Libraries: the protect-mode exceptions, a row per read-only library (none: a line saying so)"""
    rows_ = v.get("ro_exceptions") if isinstance(v.get("ro_exceptions"), dict) else {}
    head = ("<section id=ro-exceptions><h2>Read only libraries: what may still reach them</h2>"
            "<p class=mut>A Read only library is only read. Tick what may still reach one.<br>Each change keeps its "
            "own button, job switch and confirm. Adding one asks first on a red confirm page.</p>")
    if not rows_:
        return ""                              # no read-only library: nothing to let through
    body = ""
    for n, row in rows_.items():
        # a library made Managed since: only the boxes still ticked, to take it out of those lists
        cells = "<td>" + "".join(
            f"<label class=tick><input type=checkbox name='rox~{k}~{_e(n)}'"
            f"{' checked' if row.get(k) else ''} aria-label='{_e(n)}: {_e(w)}'> {_e(w)}</label>"
            for k, w, *_x in RO_EXCEPTIONS if row.get("_ro") or (row.get(k) and k != "rename")) + "</td>"
        note = "" if row.get("_ro") else "<div class='mut fhelp'>Not Read only now: untick to take it out.</div>"
        body += (f"<tr><td><input type=hidden name='roxshown~{_e(n)}' value=1><b>{_e(n)}</b>{note}</td>{cells}</tr>")
    extra = v.get("ro_others") or []
    return (head + "<form method=post action='/settings/config'><input type=hidden name=section "
            f"value=ro_exceptions><table class='libs rox'><tr><th>Library</th><th>May still reach it</th></tr>{body}"
            "</table>"
            + help_list([f"{w}: {x}." for _k, w, _c, x in RO_EXCEPTIONS]
                        + ([f"Also listed in the config file and kept as they are: {', '.join(extra)}."]
                           if extra else []),
                        lead="What each lets through:")
            + _pw_field() + "<div class=saverow><button>Save exceptions…</button></div></form></section>")


# the config blocks that can name a library, said as the page calls them (Remove's refusal)
# where a config block names a library, said in words, and the page that shows it (None: only the config file holds
# it). config_refs only reports these blocks
CONFIG_REF_WHERE = {
    "sweep": ("the upgrade search's Read only libraries (Settings → Libraries → Read only libraries)",
              RO_EXCEPTIONS_URL),
    "queue_clean": ("Queue cleaning's protected libraries (Settings → Rules)",
                    "/settings?tab=rules&open=queue_clean#int-queue_clean"),
    "quality_repair": ("the quality label fix's Read only libraries (Settings → Libraries → Read only libraries)",
                       RO_EXCEPTIONS_URL),
    "leaving_soon": ("Leaving Soon's libraries (Settings → Rules)", "/settings?tab=rules&open=leaving_soon#ls-libraries"),
    "watch_audit": ("watch-audit's Keep / Efficient rules (watch_audit.variant_rules in the config file)",
                    schedule_url("watch-audit")),
    "bazarr": ("the libraries Bazarr serves (Settings → Integrations)", "/settings?tab=integrations&open=bazarr#int-bazarr"),
    "sub_audit": ("sub-audit's libraries (sub_audit in the config file)",
                  schedule_url("sub-audit")),
    "detect_deletions": ("the deleted file check's libraries (detect_deletions.instances in the config file)",
                         schedule_url("detect-deletions")),
    "fleet": ("the app check's skip list or 4K pairs (fleet in the config file)",
              schedule_url("fleet")),
    "plex": ("Plex's sections (Settings → Integrations)", "/settings?tab=integrations&open=plex#int-plex"),
    "jellyfin": ("Jellyfin's sections (Settings → Integrations)", "/settings?tab=integrations&open=jellyfin#int-jellyfin"),
    "emby": ("Emby's sections (Settings → Integrations)", "/settings?tab=integrations&open=emby#int-emby"),
}


def leaving_soon_off(cfg):
    """Leaving Soon isn't on: its entry for a library does nothing (the shipped example named radarr and sonarr there)"""
    ls = (cfg or {}).get("leaving_soon") if isinstance(cfg, dict) else None
    return isinstance(ls, dict) and ls.get("enabled") is not True


OWN_LIBRARY_SETTINGS = (("sweep", "own_score_under", "its number for the Your own scores search"),
                        ("sweep", "hold_hdr", "its hold on files with HDR"),
                        ("sweep", "hold_lossless", "its hold on files with lossless sound"),
                        ("import_check", "library_language", "its language"))


def own_library_settings(cfg, name, drop=False):
    """1.2.10 (K3-2): the settings that are one library's own (OWN_LIBRARY_SETTINGS), in words, as the config has them for
    library name. drop: they are taken out of cfg too: a library added later under that name would take them on"""
    out = []
    for top, key, words in OWN_LIBRARY_SETTINGS:
        b = cfg.get(top) if isinstance(cfg, dict) else None
        d = b.get(key) if isinstance(b, dict) else None
        if isinstance(d, dict) and name in d and not str(name).startswith("_"):
            out.append(words)
            if drop:
                d.pop(name)
                if not d:
                    b.pop(key)
    return out


def library_goes_with(cfg, name):
    """what config_library_out takes out beside the library itself, in words for the confirm: " with its language and ...", or "" """
    ls = cfg.get("leaving_soon") if isinstance(cfg, dict) else None
    own = own_library_settings(cfg, name)
    if leaving_soon_off(cfg) and isinstance(ls.get("libraries"), dict) and name in ls["libraries"]:
        own.append("its Leaving Soon rules (Leaving Soon is off)")
    return (", with " + ", ".join(own[:-1]) + (" and " if len(own) > 1 else "") + own[-1]) if own else ""


def config_library_out(c, name):
    """library name out of the config c, as Remove… and Stop checking both do it: with its own number and language, and its
    entry in a Leaving Soon that is off"""
    (c.get("instances") or {}).pop(name, None)
    if leaving_soon_off(c) and isinstance(c["leaving_soon"].get("libraries"), dict):
        c["leaving_soon"]["libraries"].pop(name, None)
    own_library_settings(c, name, drop=True)


def config_refs(cfg, name):
    """where the config names library name outside its own instances entry: ["queue_clean.protected_libraries",
    "leaving_soon.libraries.radarr", ...]. Only the fields that hold library names (the config check reads each one
    as a library): sweep / queue_clean protected_libraries, quality_repair.rename_only_libraries, leaving_soon.libraries'
    keys, watch_audit.variant_rules[].libraries, bazarr's instances (one block or a list), sub_audit's instances keys
    and skip_instances, detect_deletions.instances, fleet.skip and fleet.pairs (both sides), and the instances a
    plex / jellyfin / emby sections object lists under each section. A free string that happens to equal the name
    (a qBittorrent category in a category move, a Plex section called the same, fleet.baseline's app keys) is not a
    reference. Nor is a library's own number or language (own_library_settings): they go with it, and Add a library takes out
    what an older version left behind"""
    cfg = cfg if isinstance(cfg, dict) else {}
    out = []

    def blk(k):
        b = cfg.get(k)
        return b if isinstance(b, dict) else {}

    def in_list(v, path):
        if isinstance(v, list) and name in v:
            out.append(path)

    def in_keys(v, path):
        if isinstance(v, dict) and name in v and not str(name).startswith("_"):
            out.append(f"{path}.{name}")
    in_list(blk("sweep").get("protected_libraries"), "sweep.protected_libraries")
    in_list(blk("queue_clean").get("protected_libraries"), "queue_clean.protected_libraries")
    in_list(blk("quality_repair").get("rename_only_libraries"), "quality_repair.rename_only_libraries")
    in_keys(blk("leaving_soon").get("libraries"), "leaving_soon.libraries")
    rules = blk("watch_audit").get("variant_rules")
    for i, r in enumerate(rules if isinstance(rules, list) else []):
        if isinstance(r, dict):
            in_list(r.get("libraries"), f"watch_audit.variant_rules[{i}].libraries")
    bz = arrtool.block_raw(cfg, "bazarr")
    for i, b in enumerate(bz):
        if isinstance(b, dict):      # a list's servers are named by their place, as the file has them
            in_list(b.get("instances"), f"bazarr[{i}].instances" if b.get("name") or len(bz) > 1 else
                    "bazarr.instances")
    in_keys(blk("sub_audit").get("instances"), "sub_audit.instances")
    in_list(blk("sub_audit").get("skip_instances"), "sub_audit.skip_instances")
    in_list(blk("detect_deletions").get("instances"), "detect_deletions.instances")
    in_list(blk("fleet").get("skip"), "fleet.skip")
    pairs = blk("fleet").get("pairs")
    if isinstance(pairs, dict):
        in_keys(pairs, "fleet.pairs")
        out.extend(f"fleet.pairs.{k}" for k, v in pairs.items() if v == name and not str(k).startswith("_"))
    for kind in ("plex", "jellyfin", "emby"):
        sc = blk(kind).get("sections")
        if isinstance(sc, dict):
            out.extend(f"{kind}.sections.{k}" for k, v in sc.items()
                       if not str(k).startswith("_") and isinstance(v, list) and name in v)
    return sorted(set(out))


def config_refs_where(cfg, name, removing=False):
    """config_refs as [(words, link or None)], one per block, in config_refs' order. removing: what still stands in
    Remove…'s way (1.1.3, E-01: a Leaving Soon that is off doesn't: Remove… and Stop checking take its entry out too)"""
    out = []
    for r_ in config_refs(cfg, name):
        top = re.split(r"[.\[]", r_, maxsplit=1)[0]
        if removing and top == "leaving_soon" and leaving_soon_off(cfg):
            continue
        w_ = CONFIG_REF_WHERE.get(top, (f"the {top.replace('_', ' ')} settings", None))
        if w_ not in out:
            out.append(w_)
    return out


def config_refs_refusal(cfg, name, then="remove it here", removing=False):
    """Remove…'s refusal while another block of the config still names library name (config_refs), or "". Stop
    checking says the same; Add a library says it for a name a list still holds (a library added under it would
    take that setting on: a protected list, Leaving Soon...)"""
    tops = [w_ for w_, _ in config_refs_where(cfg, name, removing)]
    if not tops:
        return ""
    return f"{name} is still named in {', '.join(tops[:6])}: take it out there first, then {then} (nothing was changed)"


def library_name_ok(name):
    """a library name the config takes (arrtool.INSTANCE_NAME_RX, no '..', not '_...')"""
    return bool(arrtool.INSTANCE_NAME_RX.match(str(name))) and ".." not in str(name) and not str(name).startswith("_")


def instance_add_mutation(f, cfg):
    """Settings → Libraries → Add a library: one Radarr or Sonarr, read-only (mode protect) to start, with the example's
    features for its app. Only Optimizearr's own config is written; the arr is not contacted here."""
    name, app, url = f.get("new_name", "").strip(), f.get("new_app", ""), f.get("new_url", "").strip().rstrip("/")
    insts = (cfg or {}).get("instances") or {}
    if not arrtool.INSTANCE_NAME_RX.match(name) or ".." in name or name.startswith("_"):
        raise ValueError("name: letters, digits and . _ - (such as radarr_4k)")
    if name in insts:
        raise ValueError(f"{name}: there is already a library of that name")
    why = config_refs_refusal(cfg, name, then="add it here")
    if why:
        raise ValueError(why)
    if app not in INSTANCE_APPS:
        raise ValueError("app: radarr or sonarr")
    if len(insts) >= 30:
        raise ValueError("at most 30 libraries")
    static = (((cfg or {}).get("connection") or {}).get("method") or "static") == "static"
    typed_url_check("address", url)
    if url and not _url_ok(url):
        raise ValueError("address: an http(s) address such as http://192.168.1.10:7878")
    if static and not url:
        raise ValueError("address: a static connection needs the library's address")
    env = f.get("new_key_env", "").strip()
    if not env:
        # R3: the name is made for the owner: the library's own default, or the next one nothing else uses
        env = free_key_env(cfg, default_key_env(name))[0] if static else default_key_env(name)
    if static and (not arrtool._ENV_NAME.match(env) or arrtool._ENV_DENY.match(env)):
        raise ValueError("key variable: capital letters, digits and _ (such as RADARR_4K_API_KEY)")
    if static:
        why = key_env_taken(cfg, env, name)
        if why:
            raise ValueError(why)
    entry = collections.OrderedDict([("app", app), ("mode", "protect")])
    primary = not any(isinstance(o, dict) and o.get("app") == app and o.get("primary") for o in insts.values())
    entry.update(example_instance_defaults(app, primary=primary, uhd=library_is_4k(name, entry)))
    entry["mode"] = "protect"
    if static:
        entry["url"], entry["api_key_env"] = url, env
    elif url:
        entry["discovery_url"] = url

    def mutate(c):
        own_library_settings(c, name, drop=True)
        c.setdefault("instances", collections.OrderedDict())[name] = copy.deepcopy(entry)
    left = own_library_settings(cfg, name)
    how = (f"its key is kept under {env} (paste it below, or later on Settings → Keys)" if static else
           "the name must be its folder in the appdata share, which is where its key is read")
    return mutate, (f"add the {app} library {name} at {url or 'its discovered address'}, Read only "
                    f"until you make it managed; {how}" + (f". Taken out first, from an earlier library of that name: {' and '.join(left)}"
                                                           if left else ""))


def default_key_env(name):
    """the key variable a new library gets when its field is left blank: RADARR_4K_API_KEY for radarr_4k"""
    return re.sub(r"[^A-Z0-9_]", "_", str(name).upper()) + "_API_KEY"


def env_name_ok(v):
    """a variable a key may be read from: arrtool._ENV_NAME and not arrtool._ENV_DENY"""
    return isinstance(v, str) and bool(arrtool._ENV_NAME.match(v)) and not arrtool._ENV_DENY.match(v)


# the endings a key variable's name has: a suggestion keeps the one its field's own variable has
_ENV_SUFFIXES = ("_API_KEY", "_PASSWORD", "_TOKEN", "_USER", "_URLS", "_URL", "_KEY")


def free_key_env(cfg, dflt, manual=(), taken=()):
    """a variable for a new consumer that nothing in cfg (arrtool.key_env_user), the wizard's hand-added libraries
    (manual) or taken uses: dflt itself when it is valid and free, else <base>_2<suffix>, <base>_3<suffix>, ... ->
    (name, dflt_is_free)"""
    used = {m.get("env") for m in manual or () if isinstance(m, dict)} | set(taken or ())

    def free(v):
        return env_name_ok(v) and v not in used and arrtool.key_env_user(cfg, v) is None
    dflt = str(dflt or "X_API_KEY")
    if free(dflt):
        return dflt, True
    suf = next((x for x in _ENV_SUFFIXES if dflt.endswith(x) and len(dflt) > len(x)), "_API_KEY")
    base = re.sub(r"[^A-Z0-9_]", "_", dflt[:-len(suf)].upper() if dflt.endswith(suf) else dflt.upper()) or "X"
    if not re.match(r"[A-Z]", base):
        base = "LIB_" + base                    # a variable starts with a letter (a library named 4k2)
    base = base[:64 - len(suf) - 4]
    for v in [base + suf] + [f"{base}_{k}{suf}" for k in range(2, 100)]:
        if free(v):
            return v, False
    return f"{base}_{len(used) + 100}{suf}"[:64], False


def key_env_words(user, cfg, manual=()):
    """who uses a variable already, in a sentence: "radarr's key variable" (a library), else "the variable of the
    Prowlarr API key" (an app's slot), else "the token variable of a notification target (ntfy)" """
    insts = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    if user in insts or any(isinstance(m, dict) and str(m.get("name")) == user for m in manual or ()):
        return f"{user}'s key variable"
    if str(user).startswith("Notifications: "):
        what = str(user)[len("Notifications: "):].split(" ", 1)
        return f"the {what[-1]} variable of a notification target ({what[0]})"
    return f"the variable of the {user}"


def key_env_taken(cfg, env, name, manual=(), dflt=None, blank=True, filled=False):
    """why name (a library, an app's card or a notification target) can't read its key from env, or "": a configured
    library, any other block of the config (Prowlarr, SABnzbd, Plex, a client, a notification target...) or another
    hand-added library of the wizard (manual: the draft's rows) already uses it, and a key saved for env is used by
    all of them: one variable, one consumer. The caller leaves the consumer's own block out of cfg. dflt: the
    variable its blank field gets (default_key_env(name) for a library); blank: a blank field gets dflt; filled: env
    came from a blank field. The hint names dflt only when it is a valid variable nothing uses, else a free one"""
    user = arrtool.key_env_user(cfg, env)
    if user is None:
        user = next((str(m.get("name")) for m in manual or () if isinstance(m, dict) and m.get("env") == env), None)
    if user is None:
        return ""
    dflt = default_key_env(name) if dflt is None else dflt
    pick, dflt_free = free_key_env(cfg, dflt, manual, taken=(env,))
    if isinstance(filled, str):                 # no field to type in (the wizard's servers): its own words
        return f"{name}: {filled}, and {env} is already {key_env_words(user, cfg, manual)}; give that one another " \
               "variable first"
    head = (f"{name}: a blank variable field takes {env}, and {env} is already " if filled else
            f"{name}: {env} is already ")
    return (head + key_env_words(user, cfg, manual) + f"; give {name} its own (" +
            (f"leave the field blank for {pick})" if blank and dflt_free and not filled else
             f"type another variable name, such as {pick})"))


def block_key_env_check(cfg, name, cur, new, changed, filled):
    """an Integrations card's save (and the setup wizard's apps): every variable this block reads a key, token, user
    name or password from that is new here (a field changed, or filled in by default, or the block newly given an
    address) must be one no library, other app or notification target uses. The block's own fields (qBittorrent's
    key, user name and password) don't count against each other. -> raises ValueError"""
    title, fields = INTEGRATION_EDITORS[name]
    others = {k: v for k, v in (cfg or {}).items() if k != name}
    newly = bool(isinstance(new, dict) and new.get("url")) and not (isinstance(cur, dict) and cur.get("url"))
    pairs = []
    for key, kind, _label, _lim in fields:
        if kind != "env":
            continue
        v = _edit_get(new, key) if isinstance(new, dict) else None
        if v is None and newly:
            v = IMPLICIT_KEY_ENV.get((name, key))
        if isinstance(v, str) and v and (key in changed or newly):
            pairs.append((key, v))
    for key, v in pairs:
        why = key_env_taken(others, v, title, dflt=env_placeholder(name, key),
                            blank=key == "api_key_env" and name in DEFAULT_KEY_ENV,
                            filled=filled and key == "api_key_env")
        if why:
            raise ValueError(why)
    if pairs:
        why = own_key_env_clash(name, new, newly)
        if why:
            raise ValueError(why)


KEY_SLOT_FIELDS = ("api_key_env", "token_env")     # a block's key or token variable
LOGIN_SLOT_FIELDS = ("user_env", "pass_env")       # a block's user name or password variable


def own_key_env_clash(name, blk, newly=False):
    """a block that reads both a key and a user name or password (qBittorrent: api_key_env with user_env /
    pass_env) may not read two of them from one variable: the key would be sent as the password, or the user name as
    the key. -> the refusal's words, or "" """
    if not isinstance(blk, dict):
        return ""
    title, fields = INTEGRATION_EDITORS[name]
    labels = {key: label for key, kind, label, _lim in fields if kind == "env"}
    vals = {}
    for key in labels:
        v = _edit_get(blk, key)
        if v is None and newly:
            v = IMPLICIT_KEY_ENV.get((name, key))
        if isinstance(v, str) and v:
            vals[key] = v
    for k in KEY_SLOT_FIELDS:
        for u in LOGIN_SLOT_FIELDS:
            if k in vals and vals.get(u) == vals[k]:
                return (f"{title}: {labels[u][0].lower() + labels[u][1:]} and {labels[k][0].lower() + labels[k][1:]} "
                        f"are both {vals[k]}; one variable holds one secret, so give each its own (nothing was changed)")
    return ""


FIND_ADD_MAX = 20              # libraries one Find libraries confirm adds


def instance_add_many_mutation(f, cfg):
    """Settings → Libraries → Find libraries → Add ticked: the ticked Radarr/Sonarr discovery found, each added exactly
    as Add a library adds one (read only, mode protect; same name rule, same caps), in one config write. Only
    Optimizearr's own config is written; no arr is contacted here."""
    if (((cfg or {}).get("connection") or {}).get("method") or "static") == "static":
        raise ValueError("finding libraries needs the local connection (this server uses a fixed address list): "
                         "add each one by its address")
    picks = sorted(k[4:] for k, v in f.items() if k.startswith("add~") and v == "on")
    if not picks:
        raise ValueError("tick at least one library: nothing was changed")
    if len(picks) > FIND_ADD_MAX:
        raise ValueError(f"at most {FIND_ADD_MAX} libraries at once: nothing was changed")
    work, muts, said = copy.deepcopy(cfg or {}), [], []
    for n in picks:
        app = f.get(f"add_app~{n}", "")
        if not library_name_ok(n):
            raise ValueError(f"the folder {n} can't be a library name (letters, digits and . _ - only, as discovery "
                             "names a library after its folder): rename that folder in the appdata share; nothing "
                             "was changed")
        m, _what = instance_add_mutation({"new_name": n, "new_app": app}, work)   # the same checks, in turn
        m(work)
        muts.append(m)
        left = own_library_settings(cfg, n)
        said.append(f"{n} ({app}" + (f"; taken out first, from an earlier library of that name: {' and '.join(left)}" if left else "") + ")")

    def mutate(c):
        for m in muts:
            m(c)
    return mutate, (f"add {len(picks)} {'library' if len(picks) == 1 else 'libraries'} discovery found, each Read "
                    f"only until you make it Managed: {', '.join(said)}. Each key is read from its "
                    "folder in the appdata share")


def instance_remove_mutation(f, cfg):
    """Settings → Libraries → Remove: one library out of Optimizearr's own config. Refused while another block still
    names it (each would fail or act on nothing), and for the last library. The arr itself is not touched."""
    name = f.get("instance", "")
    insts = (cfg or {}).get("instances") or {}
    if name not in insts or not config_library(name, insts.get(name)):
        raise ValueError("no such library")
    if sum(1 for k, v in insts.items() if config_library(k, v)) <= 1:
        raise ValueError("the last library can't be removed")
    why = config_refs_refusal(cfg, name, removing=True)
    if why:
        raise ValueError(why)
    i = insts[name]

    def mutate(c):
        config_library_out(c, name)
    return mutate, (f"remove {name} ({APP_NAMES.get(i.get('app'), i.get('app') or '?')}, {inst_mode_words(i)}) from "
                    f"Optimizearr's config{library_goes_with(cfg, name)}. Every "
                    "job stops reading it: the upgrade search, queue checks, audits and reports. Nothing changes in "
                    "Radarr/Sonarr itself, and its backups, journal and Keep/Efficient entries in overlay.json stay "
                    "(unused) so adding it back picks them up")


# Schedule rows that write on their own once on: turning one on goes through a red danger confirm with a tick box
# (the service refuses without it); turning one off is an ordinary save
# 7.11: what Repair imports does, one sentence on its Schedule row and on its turn-on confirm: it renames files, and
# only in the libraries it may write to (arrtool's repair_recent_imports skips read-only ones)
REPAIR_IMPORTS_DOES = ("changes Radarr/Sonarr: sets the release group of recent imports that lost it, then renames "
                       "those files, in every library that isn't Read only")
SCHEDULE_WRITERS = ("sweep", "repair-imports", "plex-addedat", "leaving-soon", "media-addedat", "detect-deletions",
                    "mover-pause", "space-pause", "indexer-retest")
SCHEDULE_WRITER_DOES = {
    "sweep": ("looks for a better copy of your titles, a few at a time, all day. When it finds one, Radarr or Sonarr "
              "downloads it and replaces the file you have"),
    "repair-imports": REPAIR_IMPORTS_DOES,
    "plex-addedat": "changes Plex: puts original added dates back after upgrades",
    "leaving-soon": "changes the Leaving Soon collection in your media server",
    "media-addedat": "changes Jellyfin/Emby: puts original added dates back after upgrades",
    "detect-deletions": "sends Radarr/Sonarr's Refresh for titles that lost files (at most 20 a run), in Read only libraries too",
    "mover-pause": "stops and starts seeding torrents on the cache around the Unraid mover",
    "space-pause": "stops downloading torrents while free space is low and starts them again when it is back",
    # both its switches: on, it looks; its own tick (indexer_retest_apply) lets it send. Turned on with that tick on
    # already, it sends from its next run: both confirms then give it the tick's words, never these
    "indexer-retest": ("looks whether a library's failing indexers hold up the upgrade search. It sends nothing until its "
                       "own box is ticked too. Then it asks Radarr or Sonarr to test that library's indexers again"),
    "qc_apply": "removes downloads from the queue (and the download client) when its rules allow, every run. A "
                "torrent's downloaded files are deleted with it unless it is still seeding or shared",
    # an APPLY_JOBS job turned on while its "apply" is already true starts writing at once
    "queue-clean": "removes downloads from the queue (and the download client) when its rules allow, every run. A "
                   "torrent's downloaded files are deleted with it unless it is still seeding or shared",
    "qbit-tag": "tags torrents in the torrent clients whose buttons are on, every run",
    "qbit-signals": "tags torrents in the torrent clients whose buttons are on, every run",
    "qbit-category": "changes finished torrents' categories in the torrent clients whose buttons are on, every run",
    # 1.0.5: the upgrade search's fix lanes (sweep.lanes.<lane>, sweep_lanes_turning_on): searches only
    "sweep.lanes.language": ("searches files whose name marks the wrong audio language, a few a day, so Radarr or "
                             "Sonarr downloads a right-language copy and replaces the file. Only searches: nothing is "
                             "deleted, and the searches count toward the upgrade search's limits"),
    "sweep.lanes.hdr": ("searches 4K files with Dolby Vision and no HDR10 fallback, SDR or generated HDR, a few a day, "
                        "so Radarr or Sonarr downloads a clean HDR copy and replaces the file. Only searches: nothing "
                        "is deleted, and the searches count toward the upgrade search's limits"),
    "sweep.lanes.badfile": ("searches files the import check found broken, a few a day, so Radarr or Sonarr downloads "
                            "another copy and replaces the file. Only searches: nothing is deleted, and the searches "
                            "count toward the upgrade search's limits"),
    # 1.2.0: search by the owner's own scores: its searches a day, and a library's number (new or raised)
    "sweep.lanes.own_score": ("searches files that score under the number you set for their library, a few a day, so "
                              "Radarr or Sonarr may download a release that scores higher and replace the file. Only "
                              "searches: nothing is deleted, and the searches count toward the upgrade search's "
                              "limits"),
    "sweep.own_score_under": ("sets which files the Your own scores search looks for: every monitored file that "
                              "scores under the number. Radarr or Sonarr may download a release that scores higher "
                              "and replace the file. Only searches: nothing is deleted"),
    # their Schedule write ticks (APPLY_TICK_KEY)
    "indexer_retest_apply": ("asks Radarr or Sonarr, by itself, to test all indexers of a library again when their failures "
                             "hold up the upgrade search and Prowlarr is ready. Each test costs one request at each of "
                             "its indexers. At most once an hour a library, and after 3 tests in a row that didn't "
                             "help it stops for 24 hours. An indexer that passes is used again at once; one "
                             "that fails again may be left alone for longer, for example 3 hours instead of 1. No file and no setting changes"),
    "qbit_tag_apply": "tags torrents in the torrent clients whose buttons are on, every run",
    "qbit_signals_apply": "tags torrents in the torrent clients whose buttons are on, every run",
    "qbit_category_apply": "changes finished torrents' categories in the torrent clients whose buttons are on (with "
                           "category moves on (Settings → Rules → Torrent jobs)), every run",
}
EARLY_FAKES_DOES = (f"deletes an imported episode that is proven a fake into Sonarr's Recycle Bin, at most {arrtool.EARLY_FAKES_DAY_MAX} a "
                    "day, and blocklists its release")
SCHEDULE_WRITER_DOES["early-fakes"] = EARLY_FAKES_DOES       # its turn-on line, when its switch is on
SCHEDULE_UNDERSTOOD = "I understand these run on their own and change things without asking each time"
# Schedule's write tick for qbit-tag, qbit-signals and qbit-category (service.jobs.<job>.apply): (label, what else it
# needs). Ticking one is a writer turned on: the Schedule's danger confirm
APPLY_TICK = {
    "qbit-tag": ("add the tags (unticked: it only lists what it would tag, in its log)",
                 "Unticked, each run lists what it would tag in its [[log:qbit-tag|log]] and changes nothing. Tags "
                 "go only into a torrent client whose buttons are on ([[integ|Settings → Integrations]], on its "
                 "card). Undo: [[fix:torrents|To fix → Torrent clients: torrents to tidy]], one Undo per run."),
    "qbit-signals": ("add the tags (unticked: it only lists what it would tag, in its log)",
                     "Unticked, each run lists what it would tag in its [[log:qbit-signals|log]] and changes "
                     "nothing. Tags go only into a torrent client whose buttons are on ([[integ|Settings → "
                     "Integrations]], on its card). Undo: [[fix:torrents|To fix → Torrent clients: torrents to "
                     "tidy]], one Undo per run."),
    "qbit-category": ("change the categories (unticked: it only lists what it would move, in its log)",
                      "Unticked, each run lists what it would move in its [[log:qbit-category|log]] and changes "
                      "nothing. Undo: [[fix:torrents|To fix → Torrent clients: torrents to tidy]], one Undo per "
                      "run."),
    "indexer-retest": ("test the indexers again (unticked: it only says when it would)",
                       "Unticked, each run says in its [[log:indexer-retest|log]] and on [[indexers|Indexers]] what it "
                       "would test, and sends nothing. Ticked, a library is tested at most once an hour. After 3 tests "
                       "in a row that didn't help, it is left alone for 24 hours. It needs Prowlarr. There is nothing "
                       "to undo: untick it to stop."),
}
# what qbit-category's tick also needs, said under it only once its checklist (writer_parts_html) isn't showing
APPLY_TICK_NEEDS = {"qbit-category": "It moves torrents only in a torrent client whose buttons are on ([[integ|Settings "
                                     "→ Integrations]], on its card), by the rules on their own card ([[catmoves|"
                                     "Settings → Rules → Category moves]])."}
# mover-pause and space-pause have no page switch of their own: what else they need, said on their Schedule row
PAUSE_JOB_NEEDS = {
    "mover-pause": "It needs: (1) a torrent client with its buttons on (Settings → Integrations, on its card); "
                   "(2) mover pause set up and turned on (Settings → Rules → Torrent jobs).",
    "space-pause": "It needs: (1) a torrent client with its buttons on (Settings → Integrations, on its card); "
                   "(2) space pause turned on (Settings → Rules → Torrent jobs).",
}
# 3.5: said on the row once the block is finished (writer_setup_state)
PAUSE_JOB_SET_UP = "Set up in the config file: it acts only in the torrent clients whose buttons are on."
PAUSE_JOB_KEYS = {          # the row's How to set it up link goes to the guide: no bare docs path on the page
    "mover-pause": "qbit_writes.mover_pause with enabled: true and its cache_map",
    "space-pause": "qbit_writes.space_pause with enabled: true and its floor",
    "qbit-category": "qbit_writes.category_moves with enabled: true and its rules",
}
# 3.5: the three torrent writers a config-file block finishes setting up: (what is missing, in words; the guide's
# section). Not set up, the row says so in gray ("does nothing yet") instead of looking active
WRITER_SETUP_GUIDE = {
    "mover-pause": (PAUSE_JOB_NEEDS["mover-pause"], "mover-pause-unraid"),
    "space-pause": (PAUSE_JOB_NEEDS["space-pause"], "pause-torrents-when-space-is-low-space-pause"),
    "qbit-category": ("It needs: (1) a torrent client with its buttons on (Settings → Integrations, on its card); "
                      "(2) a rule for category moves, and category moves turned on (Settings → Rules → Torrent jobs).", "category-moves-qbit-category"),
}
DL_CLIENTS_GUIDE_URL = REPO_URL + "/blob/main/docs/download-clients.md"


def writer_setup_state(cfg):
    """{job: True when its config block is finished} for WRITER_SETUP_GUIDE's jobs: a torrent client's buttons on
    and the block turned on (mover pausing: with a cache_map; category moves: with a rule; space pause: with a way to
    tell the free space). Read from the config, and space pause's path here; a block that can't be read counts as not
    set up"""
    cfg = cfg if isinstance(cfg, dict) else {}
    out = {}
    for n, conf, need in (("mover-pause", arrtool.mover_pause_conf, "cache_map"),
                          ("space-pause", arrtool.space_pause_conf, None),
                          ("qbit-category", arrtool.category_moves_conf, "rules")):
        try:
            c = conf(cfg)
            out[n] = bool(c.get("enabled")) and bool(torrent_job_clients(cfg, n)) and (need is None or bool(c.get(need))) and \
                not (n == "space-pause" and arrtool.space_pause_blind(cfg)) and \
                not (n == "qbit-category" and category_circle_words(cfg))
        except (TypeError, ValueError, AttributeError):
            out[n] = False
    return out


WRITER_BLOCK_WORDS = {      # (the config block's name in words, what else it needs to do anything)
    "mover-pause": ("Mover pause (Settings → Rules → Torrent jobs)", "cache_map",
                    "no cache map (the folders on the cache) yet"),
    "space-pause": ("Space pause (Settings → Rules → Torrent jobs)", None, ""),
    "qbit-category": ("Category moves (Settings → Rules → Torrent jobs)", "rules",
                      "no rules"),
}
WRITER_BLOCK_KEY = {"mover-pause": "mover_pause", "space-pause": "space_pause", "qbit-category": "category_moves"}


def writer_setup_parts(cfg):
    """1.0.5: each of a torrent writer's two requirements, met or not, from the config: {job: [(ok, html), ...]}.
    (1) a torrent client with its buttons on, named; (2) its qbit_writes block turned on and complete"""
    cfg = cfg if isinstance(cfg, dict) else {}
    integ = "<a href='/settings?tab=integrations'>Settings → Integrations</a>"

    def client(n):
        # 1.3.0 (F19-6): only the clients this job can change: Transmission has no categories to move
        names = [INTEGRATION_EDITORS[k][0] if k in INTEGRATION_EDITORS else k for k in torrent_job_clients(cfg, n)]
        what = "A torrent client with categories (qBittorrent, Deluge or rTorrent) and" if n == "qbit-category" else \
            "A torrent client with"
        return ((True, "A torrent client with its buttons on: " + _e(", ".join(names)) + ".") if names else
                (False, f"{what} its buttons on: none yet. Turn them on in {integ}, on the client's card."))
    qw = cfg.get("qbit_writes") if isinstance(cfg.get("qbit_writes"), dict) else {}
    out = {}
    for n, (label, need, need_words) in WRITER_BLOCK_WORDS.items():
        b = qw.get(WRITER_BLOCK_KEY[n])
        b = b if isinstance(b, dict) else {}
        key = f"qbit_writes.{WRITER_BLOCK_KEY[n]}"
        if b.get("enabled") is not True:
            # S7: plain words; the exact config key in title=
            blk = (False, f"{_e(label)}: off (<span title='{_e(key)}.enabled'>not turned on there yet</span>).")
        elif need and not b.get(need):
            blk = (False, f"{_e(label)}: on, but it has <span title='{_e(key)}.{_e(need)}'>{_e(need_words)}</span>.")
        else:
            blk = (True, f"{_e(label)}: on.")
        out[n] = [client(n), blk]
        if n == "space-pause" and blk[0]:
            blind = space_pause_blind_words(cfg)
            out[n].append((not blind, blind or "A way to tell how much space is free."))
        elif n == "qbit-category" and blk[0] and category_circle_words(cfg):
            out[n].append((False, f"It moves nothing: {_e(category_circle_words(cfg))}."))
    return out


def writer_parts_html(parts):
    """the requirements as a list, each marked met (green ✓) or still to do (amber ○, K17b: a step not set up yet
    isn't a failure, so never the red ✗), in words a screen reader says too"""
    if not parts:
        return ""
    return ("<ul class='help wneeds'>" + "".join(
        f"<li class={'wok' if ok else 'wtodo'}><span aria-hidden=true>{'✓' if ok else '○'}</span> "
        f"<span class=sr>{'done' if ok else 'not yet'}: </span>{h}</li>" for ok, h in parts) + "</ul>")


def writer_not_set_up_html(n, parts=None):
    """3.5: a torrent writer whose config block isn't finished: gray words, the guide's section, its keys folded.
    1.0.5: with the config's parts, each requirement says whether it is met"""
    what, anchor = WRITER_SETUP_GUIDE[n]
    guide = (f"<a href='{_e(DL_CLIENTS_GUIDE_URL)}#{_e(anchor)}' target=_blank rel=noopener>How to set it up ↗</a>")
    # 1.0.7: its switch (and mover pause's settings) are on the page now
    guide = (f"<a href='/settings?tab=rules#{'mover-pause' if n == 'mover-pause' else 'int-torrent_jobs'}'>Settings → "
             f"Rules → Torrent jobs</a> · {guide}")
    if parts:
        return (f"<div class='mut wsetup'><b>Not set up: does nothing yet.</b> It needs "
                f"{'both' if len(parts) < 3 else 'all'} of these: {guide}"
                f"{writer_parts_html(parts)}</div>")
    what = _e(what).replace("Settings → Integrations", "<a href='/settings?tab=integrations'>Settings → "
                                                       "Integrations</a>", 1)
    return f"<div class='mut wsetup'><b>Not set up: does nothing yet.</b> {what} {guide}</div>"


# L10c (1.0.6): an Integrations or Rules card's summary is one control: its Edit / Set up button, which reads Close
# while the card is open; no fold chevron beside it as well
ICARD_CLOSE = "<span class='btn small iact iclose'>Close</span>"


# 7.17: the torrent jobs' sentence (JOB_BLURB, also on Tasks) points to Settings → Schedule; on Schedule itself the box
# is right below it
APPLY_SELF_REF = "report only until its tick on Settings → Schedule is ticked"
APPLY_BELOW = "only reports until you tick the box below"


def schedule_next_words(when, now=None):
    """a job's next run as one clock style (6.F11): "today 07:40", "tomorrow 03:05", "Sun 07:40" within the week,
    else "Dec 21 07:40"; "" when unknown"""
    d = local_dt(when)
    if not d:
        return ""
    nd = local_dt(now) if now and not isinstance(now, datetime.datetime) else now or datetime.datetime.now()
    nd = nd or datetime.datetime.now()
    days = (d.date() - nd.date()).days
    if 1 < days < 7:
        return f"{WEEKDAYS[d.weekday()].title()} {d:%H:%M}"
    return short_when(d, nd)


def schedule_run_line(n, j, on, now=None, shown=None):
    """5.F3: a Schedule row's last run (its pill, when, linked to the job's log) and its next run. shown: the run
    anchors the job's log page shows now (log_shown_anchors): the link goes to the run only when it is there (or the
    next minute's, as run_dots reads it), else to the job's log. None: always to the run"""
    if not isinstance(j, dict):
        return ""
    kind, pill = job_pill(n, j)
    if not on and not j.get("last") and kind not in ("running", "queued"):
        return ""                         # off and never run: nothing to say beside the unticked box
    parts = []
    if j.get("last") and kind not in ("running", "queued"):
        a_ = shown_run_anchor(j["last"], shown)
        log = page_url("/system/logs", job=n) + (f"#{a_}" if a_ else "")
        parts.append(f"last run: {pill} <a href='{_e(log)}'>{when_text(j['last'], now)}</a>")
    elif kind in ("running", "queued"):
        parts.append(f"now: {pill} <a href='{_e(page_url('/system/logs', job=n))}'>log</a>")
    else:
        parts.append("last run: not yet")
    nxt = schedule_next_words(j.get("next"), now) if on else ""
    parts.append(f"next: {_e(nxt)}" if nxt else "next: off" if not on else "")
    return "<div class='mut jrun'>" + " · ".join(x for x in parts if x) + "</div>"


# the keys and labels writers_turned_on uses for the same ticks (Roll back… and the Schedule say the same)
APPLY_TICK_KEY = {"qbit-tag": "qbit_tag_apply", "qbit-signals": "qbit_signals_apply",
                  "qbit-category": "qbit_category_apply", "indexer-retest": "indexer_retest_apply"}
APPLY_TICK_LABEL = {"qbit-tag": "Tag torrents: set the tags",
                    "qbit-signals": "Tag dead and unlinked torrents: set the tags",
                    "qbit-category": "Move finished torrents' category",
                    "indexer-retest": "Test failing indexers again: send the tests"}


def _effective_config(cfg):
    """a config as the tool uses it, for the confirm's diff: the service's jobs with their defaults filled in (a
    job's "enabled": true that is its default, or a time that is, reads the same written or not)"""
    c = copy.deepcopy(cfg) if isinstance(cfg, dict) else {}
    try:
        jobs = service_config(c)["jobs"]
    except ValueError:
        return c
    # a job with no "enabled" is on (the sweep: off), so a save that drops an "enabled": true says nothing
    for n, spec in jobs.items():
        if isinstance(spec, dict):
            spec["enabled"] = spec.get("enabled") is True if n == "sweep" else spec.get("enabled") is not False
    sv = c.get("service") if isinstance(c.get("service"), dict) else {}
    c["service"] = dict(sv, jobs=jobs)
    return c


def config_changes(path, mutate, effective=False):
    """what a Settings save would change: [(dotted key, old, new)], with no line for a value that only moves between
    written and default (the same job time, a blank text that was not set). None when the config can't be read"""
    try:
        with open(path) as fh:
            cur = json.load(fh)
        new = copy.deepcopy(cur)
        mutate(new)
    except Exception:
        return None
    a, b = _flat_config(cur), _flat_config(new)
    ea, eb = _flat_config(_effective_config(cur)), _flat_config(_effective_config(new))
    blank = lambda x: None if x == "" else x  # noqa: E731
    same = lambda x, y: json.dumps(blank(x), sort_keys=True) == json.dumps(blank(y), sort_keys=True)  # noqa: E731
    out = []
    for k in sorted(set(a) | set(b)):
        if same(a.get(k), b.get(k)):
            continue
        if k.startswith("service.jobs.") and same(ea.get(k), eb.get(k)):
            continue
        if effective and k.startswith("service.jobs."):       # the words say what the job does, default or not
            out.append((k, ea.get(k), eb.get(k)))
        else:
            out.append((k, a.get(k), b.get(k)))
    return out


def config_change_lines(path, mutate, cap=12):
    """Settings' confirm: what a save would change, as "key: old → new" lines (values redacted; at most cap), [] when
    nothing would, or None when the config can't be read to tell"""
    ch = config_changes(path, mutate)
    if ch is None:
        return None

    def v(x):
        return "(not set)" if x is None else arrtool.redact(json.dumps(x, ensure_ascii=False))[:80]
    out = [f"{k}: {v(a)} → {v(b)}" for k, a, b in ch[:cap]]
    if len(ch) > cap:
        out.append(f"and {len(ch) - cap} more")
    return out


# the confirm's lead lines name a setting in the page's words, not its config key
CONFIG_KEY_WORDS = {"url": "address", "discovery_url": "address", "mode": "mode", "ladder": "ladder",
                    "score_profiles": "quality profiles to score", "features.language_guards": "language guards",
                    "api_key_env": "key variable", "app": "app", "enabled": "on", "at": "time", "every_hours": "every",
                    "weekday": "day", "apply": "remove downloads", "base_url": "status page address",
                    "digest_at": "daily digest", "quiet_hours": "quiet hours for notifications", "targets": "notification targets",
                    "allowed_hosts": "other host names", "ui_theme": "theme", "update_check": "new-release check",
                    "connection.host": "server address", "quiet_hours_sweep": "quiet hours (no searches)",
                    "batch_sweep": "titles a batch", "pause_sweep": "wait between batches",
                    "max_searches_per_day_sweep": "searches a day",
                    # 1.0.5: sweep.lanes.<lane>, as the Schedule row and Upgrade search name them (SWEEP_LANE_WORDS)
                    **{f"lanes.{k}_sweep": f"{w} searches a day" for k, w in SWEEP_LANE_WORDS.items()},
                    "own_score_under_sweep": "your numbers (search files that score under)",
                    "hold_hdr_sweep": "hold files with HDR", "hold_lossless_sweep": "hold files with lossless sound"}


def _config_labels():
    """{config path: the page's name for it} for the settings a form names one by one (Integrations' fields, the
    torrent clients' buttons)"""
    labels = {}
    for blk, (title, fields) in INTEGRATION_EDITORS.items():
        for key, _kind, label, _lim in fields:
            labels[f"{blk}.{key}"] = f"{title}: {label}"
        labels[blk] = title
    labels["qbit_writes.enabled"] = "qBittorrent's buttons"
    for k in arrtool.TORRENT_WRITE_KINDS:
        labels[f"{k}.writes"] = f"{arrtool.DL_CLIENT_LABELS[k]}'s buttons"
    labels["queue_clean.remove_from_client"] = "Queue cleaning: remove torrents from the client too, with their files"
    labels["queue_clean.remove_imported_fakes"] = "Queue cleaning: remove imported fake episodes"
    labels["queue_clean.remove_left_behind"] = "Queue cleaning: remove torrents it had to leave behind"
    labels["queue_clean.slow_blocklist"] = "Queue cleaning: blocklist slow torrents and search again"
    # 1.3.0 (F19-7): the torrent jobs' cards
    labels.update({f"qbit_writes.{sub}.{k}": f"{name}: {w}" for sub, name, fields in (
        ("mover_pause", "Mover pause", [x[1:] for x in MOVER_PAUSE_FIELDS] + [("cache_map", "Cache map"), ("schedule", "The mover's "
                                                                                                        "schedule")]),
        ("space_pause", "Space pause", [x[1:] for x in SPACE_PAUSE_FIELDS] + [("path", "Download folder")]),
        ("category_moves", "Category moves", [("rules", "Rules")])) for k, w in fields})
    # L10a (1.0.6): queue cleaning's settings with no field on Rules, named as the fields beside them are (an
    # import's map showed "Slow min kbps: 100 KB/s" and "Categories metadata stuck")
    qc = INTEGRATION_EDITORS["queue_clean"][0]
    labels.update({f"queue_clean.{k}": f"{qc}: {w}" for k, w in QC_EXTRA_WORDS.items()})
    return labels


QC_EXTRA_WORDS = {"slow_window_minutes": "Slow: speed measured over (minutes)",
                  "categories.metadata_stuck": "Remove: stuck fetching metadata",
                  "categories.low_availability": "Remove: low availability"}


def config_key_name(k, labels=None):
    """one config setting's path in the page's words, for Config backups' Diff ("Audit: time", "radarr: address",
    "Notifications: ntfy topic"); the path itself goes on hover"""
    labels = _config_labels() if labels is None else labels
    k = str(k)
    parts = k.split(".")
    words = lambda x: camel_words(str(x).replace(".", " "))  # noqa: E731
    if k in labels:
        return labels[k]
    if parts[0] == "instances" and len(parts) >= 3:
        rest = ".".join(parts[2:])
        return f"{parts[1]}: {CONFIG_KEY_WORDS.get(rest) or words(rest)}"
    if parts[0] == "instances" and len(parts) == 2:
        return f"Library {parts[1]}"
    if k.startswith("service.jobs.") and len(parts) >= 4:
        rest = ".".join(parts[3:])
        return f"{job_label(parts[2])[0]}: {CONFIG_KEY_WORDS.get(rest) or words(rest)}"
    if k.startswith("service.jobs.") and len(parts) == 3:
        return f"{job_label(parts[2])[0]} (its schedule)"
    if parts[0] == "sweep" and len(parts) >= 2:
        rest = ".".join(parts[1:])
        if parts[1] == "own_score_under" and len(parts) > 2:
            return f"Upgrade search: search files that score under, in {'.'.join(parts[2:])}"
        if parts[1] in arrtool.SWEEP_HOLDS.values() and len(parts) > 2:
            return f"Upgrade search: {CONFIG_KEY_WORDS[parts[1] + '_sweep']}, in {'.'.join(parts[2:])}"
        return f"Upgrade search: {CONFIG_KEY_WORDS.get(rest + '_sweep') or CONFIG_KEY_WORDS.get(rest) or words(rest)}"
    if parts[0] in ("notify", "service", "connection") and len(parts) >= 2:
        rest = ".".join(parts[1:]) if parts[0] != "connection" else k
        w = CONFIG_KEY_WORDS.get(rest) or words(".".join(parts[1:]))
        return f"{config_area(k)}: {w}"
    if len(parts) >= 2:
        return f"{config_area(k)}: {words('.'.join(parts[1:]))}"
    return config_area(k)


def integration_default(key):
    """an Integrations or Rules field's default (INTEGRATION_DEFAULTS), or None when it has none to name"""
    blk, _, rest = str(key or "").partition(".")
    d = _edit_get(INTEGRATION_DEFAULTS.get(blk) or {}, rest) if rest else None
    return None if d == "" or isinstance(d, dict) else d


def rule_changes(name, cur):
    """1.3.0 (X4-2): the settings of an Integrations or Rules block that differ from their defaults -> their keys. A value
    with no known default counts when it holds something; notes (_…) and the writer switches, which say their own state, don't"""
    d = _flat_config(INTEGRATION_DEFAULTS.get(name) or {})
    return [k for k, v in sorted(_flat_config(cur if isinstance(cur, dict) else {}).items())
            if k and not any(p.startswith("_") for p in k.split(".")) and (name, k) not in WRITER_SWITCH_KEYS
            and (v != d[k] if k in d else v not in (None, "", [], {}, False))]


# the service settings that say where something is, never a default somebody changed
DEFAULTS_SKIP = ("bind", "allowed_hosts", "trusted_proxy", "url_base", "exec_prefix")


def changed_from_defaults(cfg):
    """1.3.0 (X4-3): the settings that differ from their defaults -> [{"key", "live", "backup": the default}], as Diff's
    rows, redacted the same way; None when the config can't be read. Only settings with a default: addresses, keys, folders,
    notification targets and the libraries (each one's mode and ranks are set up, not changed) are left out"""
    cfg = cfg if isinstance(cfg, dict) else {}
    rows, sc = [], Scrubber()

    def add(key, live, dflt):
        if live != dflt:
            leaf = key.rsplit(".", 1)[-1]
            rows.append({"key": key, "live": sc.config({leaf: live})[leaf], "backup": dflt})
    try:
        now, own = service_config(cfg), service_config({})
    except ValueError:
        return None
    for n, spec in own["jobs"].items():
        cur, on = now["jobs"].get(n) or {}, (lambda x: x.get("enabled") is True if n == "sweep" else x.get("enabled") is not False)  # noqa: B023
        add(f"service.jobs.{n}.enabled", on(cur), on(spec))
        if n != "sweep":
            add(f"service.jobs.{n}.at", sched_when_words(cur), sched_when_words(spec))
        for k in ("apply", "timeout_min", "per_night"):
            add(f"service.jobs.{n}.{k}", cur.get(k) or None, spec.get(k) or None)
    a, b = (_flat_config({k: v for k, v in x.items() if k != "jobs" and k not in DEFAULTS_SKIP}) for x in (now, own))
    for k in sorted(set(a) | set(b)):
        add(f"service.{k}", a.get(k), b.get(k))
    for blk, d in INTEGRATION_DEFAULTS.items():
        have = _flat_config(cfg[blk]) if isinstance(cfg.get(blk), dict) else {}
        for k, dv in sorted(_flat_config(d).items()):
            if k in have and (blk, k) not in WRITER_SWITCH_KEYS:
                add(f"{blk}.{k}", have[k], dv)
    for blk, k in sorted(WRITER_SWITCH_KEYS):
        add(f"{blk}.{k}", _switch_on(cfg, blk, k), _switch_on({}, blk, k))
    sw = cfg["sweep"] if isinstance(cfg.get("sweep"), dict) else {}
    if sw.get("pause") is not None:                          # kept in seconds, set in minutes
        add("sweep.pause", f"{_minutes(sw['pause'])} min", f"{SWEEP_PACE_DEFAULTS['pause_min']} min")
    for k, dv in (("batch", SWEEP_PACE_DEFAULTS["batch"]),
                  ("max_searches_per_day", None), ("max_gb_per_week", None), ("extra_searches_per_day", SWEEP_PACE_DEFAULTS["extra_searches_per_day"]),
                  ("root_free_margin_gb", SWEEP_PACE_DEFAULTS["root_free_margin_gb"])):
        add(f"sweep.{k}", dv if sw.get(k) is None else sw[k], dv)
    for lane in SWEEP_SET_LANES:
        add(f"sweep.lanes.{lane}", sweep_lane_now(sw, lane), 0)
    for k in SWEEP_GUARD_OFF_WORDS:
        add(f"sweep.{k}", sw.get(k) is not False, True)
    nt = cfg["notify"] if isinstance(cfg.get("notify"), dict) else {}
    add("notify.digest_at", nt.get("digest_at") or "08:00", "08:00")
    add("notify.weekly_at", nt.get("weekly_at") or "Sun 09:00", "Sun 09:00")
    add("notify.quiet_hours", nt.get("quiet_hours") or None, None)
    add("report_only.enabled", arrtool.report_only_conf_on(cfg), False)
    return rows


def no_default(key):
    """1.F67: a config key whose blank has no default to fall back on (an address, a list of names, an Integrations
    field with no default value): "not set", never "not set (default)". A Variable field (its blank takes the name
    shown in it), a yes/no and a field the card says a blank means something for keep "(default)" """
    parts = str(key or "").split(".")
    if parts[0] == "instances" and len(parts) >= 3:
        return parts[-1] in ("url", "discovery_url", "score_profiles")
    if parts[0] not in INTEGRATION_EDITORS or len(parts) < 2:
        return False
    rest = ".".join(parts[1:])
    kind = next((k for f_, k, *_x in INTEGRATION_EDITORS[parts[0]][1] if f_ == rest), None)
    if kind is None or kind in ("env", "bool") or rest in INTEGRATION_BLANK:
        return False
    return _edit_get(INTEGRATION_DEFAULTS.get(parts[0]) or {}, rest) is None


def config_change_words(path, mutate, cap=8):
    """the confirm's lead: what a save changes in the page's words ("radarr: address http://a → http://b", "Audit:
    time 04:00 → 05:00", "Queue cleaning rules: Strikes before removal 3 → 5"), at most cap lines. The raw keys go in
    the Details fold under it. None when the config can't be read"""
    ch = config_changes(path, mutate, effective=True)
    if ch is None:
        return None
    labels = _config_labels()

    def val(x, key=""):
        if key.endswith(".mode") and x in ("protect", "tiered"):
            return "Read only" if x == "protect" else "managed"
        if key in SCHED_LANE_KEYS and x in (None, 0):
            return "off"
        if x is None or x == "":
            d = integration_default(key)                  # 1.3.0 (F17-7): "14 (default)", not only that it is the default
            return "not set" if no_default(key) else "not set (default)" if d is None else f"{val(d)} (default)"
        if isinstance(x, bool):
            return "on" if x else "off"
        if key == "qbit_writes.category_moves.rules" and isinstance(x, list):
            return ", ".join(f"{r.get('from')} to {r.get('to')}" + (f" after {r['min_hours']} h" if "min_hours" in r else "")
                             for r in x if isinstance(r, dict))[:300] or "none"
        if isinstance(x, list):
            return ", ".join(str(i) for i in x)[:80] or "none"
        return arrtool.redact(str(x) if not isinstance(x, dict) else json.dumps(x, ensure_ascii=False))[:80]
    out, seen = [], set()
    for k, a, b in ch:
        parts = k.split(".")
        if k in labels:
            name = labels[k]
        elif parts[0] == "instances" and len(parts) >= 3:
            if parts[2] not in ("url", "discovery_url", "mode", "ladder", "score_profiles", "features"):
                if parts[1] in seen:
                    continue
                seen.add(parts[1])
                out.append(f"{parts[1]}: library settings (see Details)")
                continue
            name = f"{parts[1]}: {CONFIG_KEY_WORDS.get('.'.join(parts[2:]), '.'.join(parts[2:]))}"
        elif parts[0] == "instances" and len(parts) == 2:
            out.append(f"{parts[1]}: " + ("added" if a is None else "taken out" if b is None else "changed"))
            continue
        elif k.startswith("service.jobs.") and len(parts) >= 4:
            name = f"{job_label(parts[2])[0]}: {CONFIG_KEY_WORDS.get(parts[3], parts[3])}"
        elif parts[0] == "sweep" and len(parts) >= 2:
            # the upgrade search's own quiet hours, batch and pace, not the notifications' words
            rest = ".".join(parts[1:])
            name = (config_key_name(k, labels) if parts[1] in ("own_score_under", *arrtool.SWEEP_HOLDS.values()) else
                    f"Upgrade search: {CONFIG_KEY_WORDS.get(rest + '_sweep', rest)}")
        elif parts[0] in ("notify", "service", "connection", "sweep"):
            name = CONFIG_KEY_WORDS.get(".".join(parts[1:]) if parts[0] != "connection" else k,
                                        ".".join(parts[1:]) or parts[0])
        else:
            name = k
        out.append(f"{name}: {val(a, k)} → {val(b, k)}")
    if len(out) > cap:
        out = out[:cap] + [f"and {len(out) - cap} more (see Details)"]
    return out


def queue_removals_on(cfg):
    """queue-clean's removals (service.jobs.queue-clean.apply) are on in this config"""
    try:
        return (service_config(cfg or {})["jobs"].get("queue-clean") or {}).get("apply") is True
    except ValueError:
        return False


def schedule_turning_on(f, cfg):
    """the writers a Schedule save would turn on, in order: [(key, label)]. Off to on only; turning off is safe"""
    try:
        cur = service_config(cfg)["jobs"]
    except ValueError:
        cur = service_config({})["jobs"]
    out = []
    for n in SCHEDULE_WRITERS:
        if n in cur and f.get(f"en_{n}") == "on" and (cur[n] or {}).get("enabled") is not True:
            sends = n == "indexer-retest" and (cur[n] or {}).get("apply") is True and \
                (f.get(f"apshown_{n}") != "1" or f.get(f"ap_{n}") == "on")       # its tick stays on
            out.append((APPLY_TICK_KEY[n] if sends else n, job_label(n)[0]))
    if "queue-clean" in cur and f.get("qc_apply") == "on" and (cur["queue-clean"] or {}).get("apply") is not True:
        out.append(("qc_apply", "Queue cleaning: remove downloads"))
    for n in APPLY_TICK:
        if n in cur and f.get(f"apshown_{n}") == "1" and f.get(f"ap_{n}") == "on" and \
                (cur[n] or {}).get("apply") is not True:
            # the write tick of a job this save leaves off: it writes nothing until the job is turned on
            off = f.get(f"en_{n}") != "on" and (cur[n] or {}).get("enabled") is not True
            out.append((APPLY_TICK_KEY[n], APPLY_TICK_LABEL[n] + (" (its job is off: this takes effect when you turn "
                                                                  "it on)" if off else "")))
    for n in APPLY_JOBS:
        # off to on while its apply is already true (in the file, or its tick here): it writes from now on
        spec = cur.get(n) or {}
        new_apply = f.get("qc_apply") == "on" if n == "queue-clean" else \
            f.get(f"ap_{n}") == "on" if f.get(f"apshown_{n}") == "1" else spec.get("apply") is True
        if n in SCHEDULE_WRITERS:               # its own switch is listed above, whatever its tick says
            continue
        if n in cur and f.get(f"en_{n}") == "on" and spec.get("enabled") is False and new_apply and \
                spec.get("apply") is True:      # a tick turned on here is listed by its own key above
            out.append((n, job_label(n)[0]))
    # 1.0.7: Keep it fixed's job off to on while a switch is on: it changes things from its next run
    if "keep-fixed" in cur and f.get("en_keep-fixed") == "on" and (cur["keep-fixed"] or {}).get("enabled") is False \
            and keep_fixed_any_on(cfg):
        out.append(("keep-fixed", job_label("keep-fixed")[0]))
    if "early-fakes" in cur and f.get("en_early-fakes") == "on" and (cur["early-fakes"] or {}).get("enabled") is False \
            and _switch_on(cfg or {}, "queue_clean", "remove_imported_fakes"):
        out.append(("early-fakes", job_label("early-fakes")[0]))
    # 1.0.5: a fix lane given searches a day (it searches from the upgrade search's next batch, if that is on)
    sw_off = f.get("en_sweep") != "on" and (cur.get("sweep") or {}).get("enabled") is not True
    out += [(k, lbl + (" (the upgrade search is off: this takes effect when you turn it on)" if sw_off else ""))
            for k, lbl in own_score_turning_on(f, cfg) + sweep_lanes_turning_on(f, cfg)]
    return out


# Roll back…'s danger confirm: the writer switches outside the Schedule's jobs, in words (WRITER_SWITCH_KEYS)
ROLLBACK_SWITCH_WORDS = {
    **{("keep_fixed", k): ("Keep it fixed: " + KEEP_FIXED_INFO[k][0], KEEP_FIXED_INFO[k][1])
       for k in arrtool.KEEP_FIXED_SWITCHES},
    ("qbit_writes", "enabled"): ("qBittorrent buttons", "lets the Queue page's qBittorrent buttons change torrents"),
    ("transmission", "writes"): ("Transmission buttons", "lets the torrent buttons and jobs change Transmission's "
                                 "torrents"),
    ("deluge", "writes"): ("Deluge buttons", "lets the torrent buttons and jobs change Deluge's torrents"),
    ("rtorrent", "writes"): ("rTorrent buttons", "lets the torrent buttons and jobs change rTorrent's torrents"),
    ("qbit_writes", "mover_pause.enabled"): ("Mover pause", "stops and starts seeding torrents around the mover"),
    ("qbit_writes", "space_pause.enabled"): ("Space pause", "stops and starts downloading torrents around a free-space "
                                             "floor"),
    ("qbit_writes", "category_moves.enabled"): ("Category moves", "changes finished torrents' categories"),
    ("leaving_soon", "enabled"): ("Leaving Soon", "changes the Leaving Soon collection in your media server"),
    ("leaving_soon", "delete.enabled"): ("Leaving Soon: Delete ticked…", "offers deleting titles past their grace "
                                         "period (each one still behind its own confirm)"),
    ("leaving_soon", "plex_promote.home"): ("Leaving Soon on your Plex home", "pins the collection to your home"),
    ("leaving_soon", "plex_promote.shared_home"): ("Leaving Soon on friends' Plex home", "pins it to shared homes"),
    ("leaving_soon", "plex_promote.recommended"): ("Leaving Soon in Plex's Recommended", "pins it to Recommended"),
    ("quarantine", "enabled"): ("Quarantine", "lets the Quarantine buttons move files into the quarantine folder"),
    ("quarantine", "cleanup_enabled"): ("Quarantine: Empty expired…", "offers emptying expired quarantine folders"),
    ("queue_clean", "apply"): ("Queue cleaning: remove downloads", SCHEDULE_WRITER_DOES["qc_apply"]),
    ("leaving_soon", "allow_protected"): ("Leaving Soon on Read only libraries", "lets it act on Read only libraries"),
    ("queue_clean", "allow_protected"): ("Queue cleaning on Read only libraries", "lets it remove downloads of "
                                         "Read only libraries"),
    ("leaving_soon", "delete.allow_protected"): ("Leaving Soon: Delete ticked… on Read only libraries",
                                                 "offers deleting titles of Read only libraries"),
    ("leaving_soon", "delete.add_import_exclusion"): ("Leaving Soon: add an import exclusion",
                                                      "adds each deleted title to Radarr/Sonarr's import exclusions"),
    ("queue_clean", "change_category"): ("Queue cleaning: change category", "moves a kept torrent to its "
                                         "post-import category in the torrent client"),
    ("qbit_writes", "remove_files_to_quarantine"): ("Remove with files: to quarantine", "moves a removed torrent's "
                                                    "files into the quarantine folder"),
    ("cross_seed", "trigger_after_upgrade"): ("cross-seed after upgrades", "asks cross-seed to search each torrent "
                                              "the upgrade search brought in"),
    ("queue_clean", "remove_from_client"): ("Queue cleaning: remove torrents from the client too",
                                            "deletes a removed torrent's files in the torrent client (only torrents "
                                            "nothing "
                                            "else uses; Usenet data is never deleted)"),
    ("queue_clean", "slow_blocklist"): ("Queue cleaning: blocklist slow torrents and search again",
                                        "blocklists the release of each slow torrent it removes and searches again (only "
                                        "while Remove: slow is on; never a Usenet download)"),
    ("queue_clean", "remove_imported_fakes"): ("Queue cleaning: remove imported fake episodes", EARLY_FAKES_DOES),
    ("queue_clean", "remove_left_behind"): ("Queue cleaning: remove torrents it had to leave behind",
                                            "deletes a stalled torrent it once left in qBittorrent, with its data, blocklists the "
                                            "release and searches again"),
    ("integrity_scan", "replace_corrupt"): ("Replace file… (integrity scan)", "offers deleting a file that fails to decode and "
                                            "searching again (each one still behind its own confirm)"),
    ("sub_audit", "low_score_real_groups"): ("Low score for dubbed and unsubtitled files (Subtitle check)",
                                             "offers giving a file with a real release group the low score, so the "
                                             "upgrade search replaces it (each press behind its own confirm)")}


# 1.1.1: turning one of the upgrade search's guards off is a writer turned on (Roll back's danger confirm)
SWEEP_GUARD_OFF_WORDS = {
    "respect_handpicked": ("Upgrade search: replace hand-picked files",
                           "lets the upgrade search replace files you picked by hand in Interactive Search"),
    "respect_score_drift": ("Upgrade search: replace files that score lower than when grabbed",
                            "lets the upgrade search replace files a scoring change pushed down"),
    "respect_compact_collections": ("Upgrade search: replace compact collections",
                                    "lets the upgrade search replace titles whose files are mostly one compact group"),
    "respect_blocked": ("Upgrade search: replace blocked files",
                        "lets the upgrade search replace files a -10000 format blocks, before you check them")}


def _switch_on(cfg, block, key):
    v = cfg.get(block) if isinstance(cfg, dict) else None
    for part in key.split("."):
        v = v.get(part) if isinstance(v, dict) else None
    if (block, key) in WRITER_SWITCH_DEFAULT_ON:
        return v is not False
    return v is True


def keep_fixed_href(sw):
    """a single fix's "Keep it fixed" link: its switch on Settings → Rules → Keep it fixed"""
    return f"{KEEP_FIXED_WHERE}#sw-keep_fixed-{sw}"


# the Apps findings whose fix has a Keep it fixed switch
KEEP_FIXED_LINK_FOR = {"indexer-blocklist": "reject_blocklisted", "delay-profile": "prefer_torrent"}


def with_keep_fixed(btn, sw):
    """a To fix section's bulk button and, when it is there, the link to the switch that keeps it fixed"""
    # a link, as on Apps (V14): it opens a setting, it is not a fix to press beside Set all
    return (btn + f"<a class=kfl href='{_e(keep_fixed_href(sw))}'>Keep it fixed</a> ") if btn else ""


KEEP_FIXED_JOB_DOES = "makes the fix of each Keep it fixed switch that is on, by itself, from its next run"
SCHEDULE_WRITER_DOES["keep-fixed"] = KEEP_FIXED_JOB_DOES     # its turn-on line on the Schedule's danger confirm


def keep_fixed_any_on(cfg):
    """a Keep it fixed switch is on in this config (the job then changes things when it runs)"""
    return any(arrtool.keep_fixed_on(cfg if isinstance(cfg, dict) else {}, k) for k in arrtool.KEEP_FIXED_SWITCHES)


def keep_fixed_apply_hold(cfg, config_error=None):
    """None when the keep-fixed job may write this run (a switch that changes an arr is on); else why it only reads.
    date_fix_libraries alone needs no --apply: that change is the service's own config save, after the run"""
    if config_error:
        return "changes paused: " + str(config_error)
    if not any(arrtool.keep_fixed_on(cfg or {}, k) for k in arrtool.KEEP_FIXED_ARR_SWITCHES):
        return "report only: no Keep it fixed switch is on (Settings → Rules → Keep it fixed)"
    return None


# the switches that act less often than each run, in the confirm's words
KEEP_FIXED_PACE_WORDS = {"fake_4k_labels": ". It reads every file at most once a day",
                         "audio_language": ". It reads every file at most once a day",
                         "indexer_priorities": ". It moves priorities at most once a week"}


def keep_fixed_when_words(cfg):
    """when the keep-fixed job runs, as the Schedule says it ("daily at 04:20"), or that it is off there"""
    try:
        spec = service_config(cfg if isinstance(cfg, dict) else {})["jobs"].get("keep-fixed") or {}
    except ValueError:
        spec = service_config({})["jobs"]["keep-fixed"]
    if spec.get("enabled") is False:
        return "its job is off on Settings → Schedule, so nothing runs until you turn it on there"
    return _sched_when_words(spec)


def keep_fixed_backlog(entry):
    """a file switch's report entry -> how many files there now it would change (this run's and the next runs'),
    or None when no dry run has counted them yet"""
    if not isinstance(entry, dict) or not (isinstance(entry.get("counts"), dict) or entry.get("rows")):
        return None
    c = entry.get("counts")
    if isinstance(c, dict):
        return _int(c.get("would")) + _int(c.get("over"))
    return sum(1 for r in entry.get("rows") or [] if isinstance(r, dict) and r.get("state") in ("would", "over"))


def keep_fixed_backlog_of(state_dir, sw):
    """the last keep-fixed report's count for a file switch (keep_fixed_backlog); None for another switch, or
    without a report"""
    if sw not in KEEP_FIXED_FILE_SWITCHES or not isinstance(state_dir, str):
        return None
    rep_ = read_json_or_none(os.path.join(state_dir, arrtool.KEEP_FIXED_REPORT))
    sws = rep_.get("switches") if isinstance(rep_, dict) and isinstance(rep_.get("switches"), dict) else {}
    return keep_fixed_backlog(sws.get(sw))


def keep_fixed_files_words(sw, n):
    """a file switch's work in words: "6 files now, then new ones as they arrive, at most 25 a run" (n: the files
    there now, None when not counted yet)"""
    cap = arrtool.KEEP_FIXED_CAPS[sw]
    if n is None:
        return (f"the files there now as well as new ones, at most {cap} a run, oldest found first, until they are "
                "done (the dry run under the switch counts them after the job's next run)")
    if not n:
        return f"no file now, then new ones as they arrive, at most {cap} a run"
    runs = -(-n // cap)
    return (f"{plural(n, 'file')} now, then new ones as they arrive, at most {cap} a run"
            + (f", so the {n} there now take {runs} runs" if runs > 1 else ""))


def keep_fixed_confirm_text(sw, want, cfg=None, backlog=None):
    """Turn on… (red, with the tick box) and Turn it off… for one Keep it fixed switch. cfg: the live config, for the
    job's timing in words; backlog: a file switch's files there now (keep_fixed_backlog_of), None when not counted"""
    label, does, single, undo = KEEP_FIXED_INFO[sw]
    cap = arrtool.KEEP_FIXED_CAPS[sw]
    if want != "on":
        return (f"<h2>Turn Keep it fixed off for {_e(label)}?</h2>" + confirm_lines(
            does="It stops making this change by itself. The single fix stays a button you press.",
            keeps="What it already changed stays as it is (the Activity log lists each change, with its undo).",
            undo="turn it on again here at any time" + (" (it then starts fresh: only libraries fed after that)."
                                                         if sw == "date_fix_libraries" else "."),
            detail=f"<code>keep_fixed.{_e(sw)}</code>. " + CONFIG_SAVED_DETAIL))
    return (f"<h2>Keep it fixed: {_e(label)}?</h2><p>From its next run ({_e(keep_fixed_when_words(cfg))}"
            f"{KEEP_FIXED_PACE_WORDS.get(sw, '')}), "
            f"Optimizearr {_e(does)}. It is the same change as {_e(single)}, made without asking each time. Nothing "
            "changes by turning this on.</p>"
            + (f"<p><b>Files it would change:</b> {_e(keep_fixed_files_words(sw, backlog))}.</p>"
               if sw in KEEP_FIXED_FILE_SWITCHES else "") + confirm_lines(
                does=f"At most {cap} changes a run, each recorded in the Activity log first and read back after. "
                     "Each run that changes something sends one notice listing the changes.",
                keeps="Read only libraries, and any value someone set by hand: when a value it set is changed back "
                      "(by you, Prowlarr's sync or another tool), it leaves it alone and says so. If that happens "
                      f"{arrtool.KEEP_FIXED_REVERTS} times in a row in one library, it stops there and tells you.",
                undo=f"each change: {undo}. Turn this off here at any time.",
                detail=f"<code>keep_fixed.{_e(sw)}</code>. Its dry run is under the switch. " + CONFIG_SAVED_DETAIL))


KEEP_FIXED_FILE_SWITCHES = ("fake_4k_labels", "audio_language")     # the ones that fix the files there now too
KEEP_FIXED_STATE_WORDS = {"would": "would change", "set": "changed", "left": "left alone", "old": "already there",
                          "over": "next run (over the cap)", "wait": "next week", "error": "not changed"}


def date_fix_candidates(cfg, known):
    """the media server libraries a Radarr/Sonarr library feeds that the date fix's list (a block's sections) doesn't
    name -> [(server kind, library title, [feeding libraries])]. Only a list the owner already saved (a list, not
    empty): a server with none chosen yet, or a per-library map, is the owner's to set"""
    out = []
    for kind in ("plex", "jellyfin", "emby"):
        blk = (cfg or {}).get(kind)
        secs = blk.get("sections") if isinstance(blk, dict) else None
        k = (known or {}).get(kind)
        if not isinstance(secs, list) or not secs or not isinstance(k, dict) or not k.get("feeds_known"):
            continue
        names = {str(x).strip().lower() for x in secs}
        for lib in k.get("libs") or []:
            if lib.get("feeds") and lib["title"].strip().lower() not in names and \
                    not (lib.get("key") and lib["key"] in secs):
                out.append((kind, lib["title"], list(lib["feeds"])))
    return out


DATE_FIX_SERVER_WORDS = {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby"}
# each Keep it fixed switch that changes an arr: its single button's do (that button's re-check, RECHECK_ACTS, and the
# Apps rows' "Fixed just now"), and what it is
KEEP_FIXED_RECHECK = {"reject_blocklisted": ("indexer-reject-blocklisted", "Apps check"),
                      "prefer_torrent": ("delay-protocol", "Apps check"),
                      "indexer_priorities": ("indexer-priority", "Apps check and indexer scorecard"),
                      "fake_4k_labels": ("reslabel", "4K HDR check"),
                      "audio_language": ("replabel", "import check")}
KEEP_FIXED_CONFIG_STATE = "keep-fixed-config.json"       # the service's own record for date_fix_libraries


def _kf_cfg_state(state_dir):
    st = read_json_or_none(os.path.join(state_dir, KEEP_FIXED_CONFIG_STATE)) if isinstance(state_dir, str) else None
    st = st if isinstance(st, dict) else {}
    return {"items": st.get("items") if isinstance(st.get("items"), dict) else {},
            "reverts": st.get("reverts") if isinstance(st.get("reverts"), dict) else {},
            "stood_down": st.get("stood_down") if isinstance(st.get("stood_down"), dict) else {},
            "baseline": st.get("baseline") if isinstance(st.get("baseline"), list) else None}


def date_fix_plan(cfg, known, st, on):
    """date_fix_libraries' rows from the candidates and the record (st, changed in place): the ones there when the
    switch was turned on are the owner's (left), one it added that was taken out again is left alone (and counted),
    a server where that happened twice in a row is stood down. -> rows as the keep-fixed report's"""
    if not on:
        st["baseline"], st["reverts"], st["stood_down"] = None, {}, {}
    cands = date_fix_candidates(cfg, known)
    keys = [f"{k}:{t.strip().lower()}" for k, t, _f in cands]
    if on and st["baseline"] is None:
        st["baseline"] = sorted(set(keys))
    new_rev = set()
    rows = []
    for (kind, title, feeds), key in zip(cands, keys):
        row = {"switch": "date_fix_libraries", "library": kind, "id": title, "name": f"{title} (fed by "
               f"{', '.join(feeds)})", "before": "not ticked", "after": "ticked", "state": "would", "why": ""}
        rec = st["items"].get(key)
        if isinstance(rec, dict):
            if not rec.get("reverted"):
                rec["reverted"] = True
                st["reverts"][kind] = _int(st["reverts"].get(kind)) + 1
                new_rev.add(kind)
            row.update(state="left", why="taken off the list since this switch added it: left alone")
        elif st["baseline"] is None:
            row.update(state="old", why="not ticked now: this switch leaves it to you and adds libraries fed later")
        elif key in st["baseline"]:
            row.update(state="old", why="not ticked when this switch was turned on: your choice, left alone")
        elif kind in st["stood_down"]:
            row.update(state="left", why="this switch stopped for this server: libraries it added were taken off "
                                         f"{arrtool.KEEP_FIXED_REVERTS} times")
        rows.append(row)
    for kind in new_rev:
        if st["reverts"].get(kind, 0) >= arrtool.KEEP_FIXED_REVERTS and kind not in st["stood_down"]:
            st["stood_down"][kind] = "yes"
            for r in rows:
                if r["library"] == kind and r["state"] == "would":
                    r.update(state="left", why="this switch stopped for this server")
    todo = [r for r in rows if r["state"] == "would"]
    cap = arrtool.KEEP_FIXED_CAPS["date_fix_libraries"]
    for r in todo[cap:]:
        r.update(state="over", why=f"over this run's cap of {cap}: the next run")
    return rows


def _kf_entry(v):
    """one switch of keep-fixed-report.json as the page reads it, whatever a hand edit or an older run left: rows a
    list of dicts (state a word), stood_down a list, note a string; a 500 never comes from this file"""
    rows = v.get("rows") if isinstance(v.get("rows"), list) else []
    rows = [dict(r, state=str(r.get("state") or "")) for r in rows if isinstance(r, dict)]
    sd_ = v.get("stood_down")
    return dict(v, rows=rows, stood_down=[str(x) for x in sd_] if isinstance(sd_, list) else [],
                note=v.get("note") if isinstance(v.get("note"), str) else "")


def keep_fixed_view(svc, cfg):
    """Settings → Rules → Keep it fixed: per switch, the last report's rows and note (the dry run), the libraries it
    stood down for, and when it ran; date_fix_libraries is worked out here from the last media server checks"""
    sd = getattr(svc, "state_dir", None)
    rep_ = read_json_or_none(os.path.join(sd, arrtool.KEEP_FIXED_REPORT)) if isinstance(sd, str) else None
    rep_ = rep_ if isinstance(rep_, dict) else {}
    sws = rep_.get("switches") if isinstance(rep_.get("switches"), dict) else {}
    out = {"at": rep_.get("at") if isinstance(rep_.get("at"), str) else None,
           "switches": {k: _kf_entry(v) for k, v in sws.items() if isinstance(v, dict)}}
    try:
        st = _kf_cfg_state(sd)
        on = arrtool.keep_fixed_on(cfg, "date_fix_libraries")
        rows = date_fix_plan(cfg, media_known_libraries(sd), st, on)
        out["switches"]["date_fix_libraries"] = {"on": on, "rows": rows, "stood_down": sorted(st["stood_down"]),
                                                 "note": ""}
    except Exception:                    # noqa: BLE001  the switch still shows, without its dry run
        pass
    return out


def render_keep_fixed(v):
    """Settings → Rules → Keep it fixed: one row per switch (what it does, its switch) and its dry run under it"""
    kv = v.get("keep_fixed") if isinstance(v.get("keep_fixed"), dict) else {}
    sws = kv.get("switches") if isinstance(kv.get("switches"), dict) else {}
    switches = v.get("switches") or {}
    on_n = sum(1 for k in arrtool.KEEP_FIXED_SWITCHES if switches.get(f"keep_fixed.{k}"))
    # review 6 (F2 10): with every switch off it still reports (its dry run below): Tasks' words for that, not "Off"
    pill = (f"<span class='pill p-ok'>{on_n} on</span>" if on_n else
            f"<span class='pill p-off' title='Its switches for changes are off: it only reports what it would change'>"
            f"{WRITER_REPORTS_PILL}</span>")
    open_ = " open" if v_open_card() == KEEP_FIXED_CARD else ""
    parts = [help_line(Html(
        "Each switch makes one fix again by itself when the same problem comes back, with the same change, gate and "
        "undo as its single button. It never changes a value someone set by hand, never touches a Read only library, "
        "and each run that changes something sends one notice. The dry run under each switch is what it would do now"
        + (f" (read <span class=nw>{_when(kv.get('at'))}</span>)." if kv.get("at") else
           ": it shows after the job's first run (Settings → <a href='" + schedule_href("keep-fixed")
           + "'>Schedule</a> → Keep it fixed).")))]
    for k in arrtool.KEEP_FIXED_SWITCHES:
        sw = f"keep_fixed.{k}"
        on = bool(switches.get(sw))
        e = sws.get(k) if isinstance(sws.get(k), dict) else {}
        rows = [r for r in e.get("rows") or [] if isinstance(r, dict)]
        counts = {}
        for r in rows:
            counts[r.get("state")] = counts.get(r.get("state"), 0) + 1
        said = ", ".join(f"{n} {KEEP_FIXED_STATE_WORDS.get(st_, st_)}" for st_, n in sorted(counts.items()))
        dry = []
        if e.get("note"):
            dry.append(f"<p class=mut>{_e(e['note'])}</p>")
        synced = k == "reject_blocklisted" and any(arrtool.prowlarr_synced(r.get("name")) for r in rows)
        if synced:
            dry.append(f"<p class=warn>{_e(arrtool.PROWLARR_REJECT_FIX)}.</p>")
        if e.get("stood_down"):
            dry.append("<p class=warn>Stopped for " + _e(", ".join(str(x) for x in e["stood_down"])) + ": something "
                       f"changed its fixes back {arrtool.KEEP_FIXED_REVERTS} times."
                       + ("" if synced else " Turn it off and on again to start again.") + "</p>")
        if rows:
            dry.append("<details class='hmore flat'><summary>Dry run: " + _e(said) + "</summary><table><tr><th>where"
                       "</th><th>what</th><th>now → after</th><th>this run</th></tr>"
                       + "".join(f"<tr><td>{_e(r.get('library'))}</td><td>{_e(r.get('name'))}</td>"
                                 f"<td class=mut>{_e(_fix_words(r.get('before')))} → {_e(_fix_words(r.get('after')))}"
                                 f"</td><td>{_e(KEEP_FIXED_STATE_WORDS.get(r.get('state'), r.get('state')))}"
                                 + (f"<div class=mut>{_e(r.get('why'))}</div>" if r.get("why") else "") + "</td></tr>"
                                 for r in rows[:30])
                       + "</table>" + (f"<p class=mut>and {len(rows) - 30} more</p>" if len(rows) > 30 else "")
                       + "</details>")
        elif e:
            dry.append("<p class=mut>Dry run: nothing to change now.</p>")
        if k in KEEP_FIXED_FILE_SWITCHES and e:
            n = keep_fixed_backlog(e)
            if n is not None:
                dry.insert(0, f"<p>{'It changes' if on else 'Turned on, it changes'} "
                              f"{_e(keep_fixed_files_words(k, n))}.</p>")
        parts.append("<div class=kfrow>" + render_writer_switch(sw, on, auth=True) + "".join(dry) + "</div>")
    return (f"<details class=icard id='int-{KEEP_FIXED_CARD}'{open_}><summary><span class=iname>Keep it fixed</span>"
            f"{pill}<span class='btn small iact'>Edit</span>{ICARD_CLOSE}<span class=iwhat>Repeats a fix you "
            "already accepted, by itself, when the problem comes back.</span></summary>" + "".join(parts) + "</details>")


def writers_turned_on(old, new):
    """the writers a whole-config change (Roll back… to a backup) turns on, off to on only, in order: [(key, label,
    what it does)]. The Schedule's writer jobs, queue-clean's and qbit-tag's apply, and every WRITER_SWITCH_KEYS
    switch; turning one off is safe"""
    def jobs(c):
        try:
            return service_config(c if isinstance(c, dict) else {})["jobs"]
        except ValueError:
            return service_config({})["jobs"]
    a, b = jobs(old), jobs(new)
    out = []
    for n in SCHEDULE_WRITERS:
        if (b.get(n) or {}).get("enabled") is True and (a.get(n) or {}).get("enabled") is not True:
            sends = n == "indexer-retest" and all((c.get(n) or {}).get("apply") is True for c in (a, b))
            base, extra = writer_does(APPLY_TICK_KEY[n] if sends else n,
                                      sweep_repairs_on(new if isinstance(new, dict) else {}))
            out.append((APPLY_TICK_KEY[n] if sends else n, job_label(n)[0], f"{base}. {extra}" if extra else base))
    for n, k, lbl, does in (("queue-clean", "qc_apply", "Queue cleaning: remove downloads", SCHEDULE_WRITER_DOES["qc_apply"]),
                            ("qbit-tag", "qbit_tag_apply", "Tag torrents: set the tags",
                             SCHEDULE_WRITER_DOES["qbit-tag"]),
                            ("qbit-signals", "qbit_signals_apply", "Tag dead and unlinked torrents: set the tags",
                             SCHEDULE_WRITER_DOES["qbit-signals"]),
                            ("qbit-category", "qbit_category_apply", "Move finished torrents' category",
                             SCHEDULE_WRITER_DOES["qbit-category"]),
                            ("indexer-retest", "indexer_retest_apply", APPLY_TICK_LABEL["indexer-retest"],
                             SCHEDULE_WRITER_DOES["indexer_retest_apply"])):
        if (b.get(n) or {}).get("apply") is True and (a.get(n) or {}).get("apply") is not True:
            out.append((k, lbl, does))
        elif n not in SCHEDULE_WRITERS and (b.get(n) or {}).get("apply") is True and \
                (b.get(n) or {}).get("enabled") is not False and \
                (a.get(n) or {}).get("enabled") is False:
            # apply true on both sides, but the job turns on: it writes from now on
            out.append((n, job_label(n)[0], SCHEDULE_WRITER_DOES[n]))
    for blk, key in sorted(WRITER_SWITCH_KEYS):
        if _switch_on(new, blk, key) and not _switch_on(old, blk, key):
            lbl, does = ROLLBACK_SWITCH_WORDS.get((blk, key), (f"{blk}.{key}", ""))
            out.append((f"{blk}.{key}", lbl, does))
    # 1.0.7: Keep it fixed's job off to on while a switch is on in the new config: it changes things again
    if (b.get("keep-fixed") or {}).get("enabled") is not False and (a.get("keep-fixed") or {}).get("enabled") is False \
            and keep_fixed_any_on(new):
        out.append(("keep-fixed", job_label("keep-fixed")[0], KEEP_FIXED_JOB_DOES))
    if (b.get("early-fakes") or {}).get("enabled") is not False and (a.get("early-fakes") or {}).get("enabled") is False \
            and _switch_on(new, "queue_clean", "remove_imported_fakes"):
        out.append(("early-fakes", job_label("early-fakes")[0], EARLY_FAKES_DOES))
    # 1.0.7: Report only on before, off after: every writer that is on sends again
    if arrtool.report_only_conf_on(old if isinstance(old, dict) else {}) and \
            not arrtool.report_only_conf_on(new if isinstance(new, dict) else {}):
        out.append(("report_only", "Report only off",
                    "turns every writer that is on back on: jobs change things again and the page's buttons send"))
    # 1.1.1: the upgrade search's guards are on unless set to false; on -> off lets it replace what they hold
    for gk, (lbl, does) in SWEEP_GUARD_OFF_WORDS.items():
        def guard_on(c):
            return ((c if isinstance(c, dict) else {}).get("sweep") or {}).get(gk) is not False
        if guard_on(old) and not guard_on(new):
            out.append((f"sweep.{gk}", lbl, does))
    # each other qBittorrent server's own buttons switch (several qBittorrents: qbit[i].writes)
    was_on = {x["name"] for x in arrtool.block_confs(old if isinstance(old, dict) else {}, "qbit")
              if x.get("writes") is True}
    for x in arrtool.block_confs(new if isinstance(new, dict) else {}, "qbit"):
        if x["name"] != "qbit" and x.get("writes") is True and x["name"] not in was_on:
            out.append((f"{QBIT_SERVER_SWITCH}:{x['name']}", f"qBittorrent {x['name']}'s buttons",
                        "turns on the torrent buttons and jobs for that qBittorrent's torrents, which can remove "
                        "torrents and delete their files"))
    sw_old = (old.get("sweep") if isinstance(old, dict) else None) or {}
    sw_new = (new.get("sweep") if isinstance(new, dict) else None) or {}
    if isinstance(sw_new, dict) and sw_new.get("repair_quality") is True and \
            not (isinstance(sw_old, dict) and sw_old.get("repair_quality") is True):
        out.append(("sweep.repair_quality", "Upgrade search: repair quality", "sets the quality of recent imports"))
    up = own_score_raised(sw_old, sw_new)
    if up:
        out.append(("sweep.own_score_under", own_score_label(up), SCHEDULE_WRITER_DOES["sweep.own_score_under"]))
    for L in SWEEP_SET_LANES:
        # 1.0.5: a fix lane off (0, or not set) in today's config and given searches a day (or no limit) in the backup
        b_ = sweep_lane_now(sw_new if isinstance(sw_new, dict) else {}, L)
        if b_ != 0 and sweep_lane_now(sw_old if isinstance(sw_old, dict) else {}, L) == 0:
            out.append((f"sweep.lanes.{L}", f"Upgrade search: {sweep_lane_words(L)} ("
                        + ("no daily limit" if b_ is None else f"{b_} a day") + ")",
                        SCHEDULE_WRITER_DOES[f"sweep.lanes.{L}"]))
    return out


def rollback_danger_text(name, n, on, words=(), arr=False):
    """Roll back…'s confirm when the backup turns a writer back on: the same red confirm as Schedule's"""
    diff = ("<a href='/settings?tab=general&amp;diff=" + _e(urllib.parse.quote(name)) + "#diff'>see the diff</a>")
    return (f"<h2>Roll back to {_e(name)} and turn on jobs that change things?</h2><p>This backup turns on:</p><ul>" +
            "".join(f"<li><b>{_e(lbl)}</b>" + (f": {_e(does)}" if does else "") + "</li>" for _, lbl, does in on) +
            "</ul>" + (("<p>It also changes:</p>" + rollback_change_html(words, arr)) if words or arr else "") +
            confirm_lines(
                does=f"Optimizearr's settings go back to how they were at {_e(name)} ({plural(n, 'setting')} "
                     + ("differs" if n == 1 else "differ") + f": {diff}). The jobs above then run on their own, "
                     "without asking each time.",
                keeps="Radarr and Sonarr, your saved keys and passwords, and what a job already did stay as they are.",
                undo="today's settings are saved as a backup first, so you can roll back to them, or untick these "
                     "jobs on Settings → Schedule and save. What a job already did stays done (the Activity log lists "
                     "each change)."))


def sweep_on_turning_on(cfg):
    """Setup's "Turn on" for the upgrade search: [("sweep", label)] while it is off (the same danger confirm and tick
    box as turning it on on Schedule), [] when it is already on"""
    try:
        cur = service_config(cfg)["jobs"]
    except ValueError:
        cur = service_config({})["jobs"]
    return [] if (cur.get("sweep") or {}).get("enabled") is True else [("sweep", job_label("sweep")[0])]


# what the upgrade search does besides searching (sweep.repair_imports, on unless the config file says false): said on
# its Schedule row, on its turn-on confirm's main list and on the Repair imports row
SWEEP_REPAIRS_WORDS = ("Also repairs and renames recent imports it finds mislabeled (gives them their release group "
                       "back), even with the Repair imports job off.")
SWEEP_REPAIRS_OFF_WORDS = "Doesn't repair recent imports: that is stopped in the config file."
REPAIR_IMPORTS_SWEEP_WORDS = ("While the upgrade search is on, it does this too for the imports it finds, even with "
                              "this job off.")
# 1.1.3 (CHG-6): the job doesn't run by itself while the upgrade search is on (Service.job_spec): what Tasks shows in
# place of "off · turn on", and what Schedule adds
REPAIRS_BY_SWEEP = {"does": "done by the upgrade search", "waits": "doesn't run while the upgrade search is on"}
REPAIR_IMPORTS_WAITS_WORDS = "It doesn't run by itself while the upgrade search is on, so it isn't counted as on."
# the one undo of a Schedule save, said the same on its plain confirm and its danger confirm
SCHEDULE_UNDO = ("untick a job on Settings → Schedule and save, or <a href='/settings?tab=general#config-backups'>"
                 "Settings → General → Config backups</a> → Roll back… puts the schedule back as it was before this "
                 "save. What a job already did stays done (the Activity log lists each change).")


def writer_does(k, repairs=True):
    """what a Schedule writer does, for both of its turn-on confirms (Schedule's danger confirm and Roll back… to a
    backup): (the job's own words, what else it does or ""). The upgrade search adds its import repairs while
    sweep.repair_imports is on (repairs: sweep_repairs_on of the config being saved)"""
    return SCHEDULE_WRITER_DOES.get(k, ""), (SWEEP_REPAIRS_WORDS if k == "sweep" and repairs else "")


def sweep_repairs_on(cfg):
    """the upgrade search also repairs recent imports (sweep.repair_imports, on unless false)"""
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    return sw.get("repair_imports") is not False


def sweep_repairs_fold(on):
    """the config key that stops (or allows) the upgrade search's import repairs, folded"""
    return ("<details class=hfold><summary>Config file</summary><p class=mut>"
            + ("To stop it, set <code>sweep.repair_imports</code> to <code>false</code> in the config file."
               if on else "<code>sweep.repair_imports</code> is <code>false</code> in the config file. Take it out "
                          "to let the upgrade search repair imports again.")
            + "</p></details>")


def schedule_danger_text(on, notes=(), changes=(), repairs=True, raw=None):
    """the Schedule danger confirm's body: each writer being turned on, what it does, every other change in the same
    save (changes: config_change_words, () when not asked, or None when the config could not be read; raw: config_change_lines, the config keys, in the
    Details fold as on the plain confirm), and the undo. notes: what the owner must hear before the upgrade search
    goes on (Service.sweep_on_notes), shown when it is among them. repairs: sweep_repairs_on"""
    warn = "".join(f"<p>{_help_h(x)}</p>" for x in notes) if notes and any(k == "sweep" for k, _ in on) else ""
    sweep = any(k == "sweep" for k, _ in on)
    own_on = any(k in ("sweep.lanes.own_score", "sweep.own_score_under") for k, _ in on)
    lanes_on = own_on or any(k in SCHED_LANE_KEYS for k, _ in on)

    def does(k):
        w, extra = writer_does(k, repairs)
        return f"{_e(w)}. <b>{_e(extra)}</b>" if extra else _e(w)
    full = ("<p>Everything this save changes:</p><ul>" + "".join(f"<li>{_e(x)}</li>" for x in changes) + "</ul>"
            if changes else "")
    keys = ("<p class=mut>The config keys this save changes (the old file is kept in "
            "<code>state/config-backups</code>):</p><ul>" + "".join(f"<li><code>{_e(x)}</code></li>" for x in raw)
            + "</ul>" if raw else "")
    return ("<h2>Turn on jobs that change things?</h2><p>This save turns on:</p><ul>" + "".join(
        f"<li><b>{_e(lbl)}</b>: {does(k)}</li>" for k, lbl in on) +
        "</ul>" + full + (f"<div class='banner warn' role=note>{warn}</div>" if warn else "") + confirm_lines(
            does="These jobs run on their schedule, without asking each time, and change things in your apps.",
            keeps=("Everything not listed stays as it is." if changes is not None else
                   "The config file could not be read, so the other changes in this save could not be listed.")
                  + (" Read only libraries are not searched" + (
                      ", except the ones you listed for the upgrade search." if own_on else ".")
                     if sweep or lanes_on else ""),
            undo=Html((("clear the number or the searches a day" if own_on else "set a fix search back to blank or 0")
                       + " on Settings → Schedule and save, " if lanes_on else "")
                      + SCHEDULE_UNDO),
            detail=(sweep_repairs_fold(repairs) + "<p class=mut><code>sweep.repair_quality</code> (off unless set) "
                    "fixes encodes held as a Remux. </p>" if sweep else "") + keys +
                   ("" if keys else "Optimizearr's settings are saved. The old file is kept in "
                                    "<code>state/config-backups</code>.")))


def sweep_cost_notes(svc, mutate=None):
    """1.2.9 (M6-1): what the upgrade search will cost, said before it is turned on: searches a day, how much its files
    would be to download, what keeps the old files, and where a replaced file is gone. From stored numbers only; what isn't known
    is left out. mutate: the save being confirmed, so its own new numbers count"""
    cfg = copy.deepcopy(svc.cfg or {})
    if mutate is not None:
        try:
            mutate(cfg)
        except (KeyError, TypeError, ValueError, AttributeError):
            cfg = svc.cfg or {}
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    libs = [n for n, i in sorted((cfg.get("instances") or {}).items())
            if isinstance(i, dict) and i.get("app") in ("radarr", "sonarr") and i.get("mode") != "protect"]
    day, cap = sweep_day_ceiling(sw), sw.get("max_searches_per_day")
    day = min(day, cap) if is_number(cap) and cap > 0 else day
    said = f"It sends up to {day:,} searches a day. Each better copy it finds is a new download."
    last = {r.get("instance"): r for r in load_history(svc.state_dir, 14, svc.clock())}       # oldest first: the newest stays
    lanes, finds, days = arrtool.sweep_lanes(sw if isinstance(sw.get("lanes") or {}, dict) else {}), [], set()
    # the two lists it works through, each with its own count: a file can be in both, so they are never added up
    for lane, modes, count, words in (
            ("x264", ("tiered",), lambda r: (r.get("codec") or {}).get("x264"), "{} as x264"),
            ("cutoff", ("tiered", "addon"), lambda r: r.get("cutoff_unmet"), "{} below the wanted quality")):
        low = need = 0
        for n in libs if lanes.get(lane) != 0 else ():
            r = last.get(n) or {} if cfg["instances"][n].get("mode") in modes else {}
            files, size = r.get("files"), r.get("bytes")
            if all(is_number(x) and x > 0 for x in (count(r), files, size)):
                low, need = low + count(r), need + count(r) * size / files
                days.add(local_dt(r.get("at")))
        if low:
            finds.append(words.format(plural(int(low), "file")) + f" (about {size_text(need)})")
    if finds:
        # 1.2.11 (saved-2): the counts are the audit's, up to two weeks old
        days = [day_text(d, svc.clock()) for d in sorted(d for d in days if d)]
        when = "" if not days else f" ({days[0]})" if len(set(days)) == 1 else f" ({days[0]} to {days[-1]}, by library)"
        said += (f" At the last audit{when} you had {' and '.join(finds)}{', and a file can be both' if len(finds) == 2 else ''}. The sizes are what "
                 "replacing them all would download, by the average size of your files.")
    out, keep = [said], []
    if any(cfg.get(k) for k in ("qbit", "transmission", "deluge", "rtorrent")):
        keep.append("While a torrent still seeds the old file, that file stays on the disk too: at first more space is used, "
                    "not less.")
    inst = (svc.report("fleet") or {}).get("instances") or {}
    prot = sw.get("protected_libraries")         # Read only libraries it searches too: they aren't audited, so no size
    prot = [n for n in prot if isinstance(n, str) and n in (cfg.get("instances") or {})] if isinstance(prot, list) else []
    bare = [n for n in sorted({*libs, *prot}) if any(isinstance(x, dict) and x.get("check") == "recycle-bin" and x.get("sev") == "warn"
                                   for x in (inst.get(n) or {}).get("findings") or ())]
    if bare:
        keep.append(f"{', '.join(bare)} {'has' if len(bare) == 1 else 'have'} no Recycle Bin: a replaced file is gone for good.")
    if sw.get("root_free_guard", True):
        gb = sw.get("root_free_margin_gb", arrtool.ROOT_FREE_MARGIN_GB)
        keep.append(f"It waits while a library's disk has less than {gb} GB free, on top of Radarr's or Sonarr's own minimum "
                    "(Settings → Schedule).")
    return out + ([" ".join(keep)] if keep else [])


_SCHED_TYPED_RX = re.compile(r"^(?:(?:en|kind|at|wd|every|unit|cron|ap|apshown|to)_[a-z0-9-]{1,40}|qc_apply|sw_shown|sw_quiet|"
                             r"sw_batch|sw_pause_min|sw_max_searches_per_day|sw_extra_searches_per_day|sw_max_gb_per_week|sw_root_free_margin_gb|sw_fo_shown|sw_skip_file_only|sw_ww_shown|sw_wait_while_watching|sw_first|sw_first_shown|"
                             r"po_shown|po_per_night|ln_shown|"
                             r"ln_(?:language|hdr|badfile|own_score)|os_shown|hold_shown|(?:os|hold_hdr|hold_lossless)_[A-Za-z0-9][A-Za-z0-9._-]{0,80})\Z")


def schedule_typed_values(f, err=None):
    """{field: text} of a refused Schedule save, to draw the form again as it was typed (6.F3): only the Schedule's
    own field names, short plain values (times, numbers, days, ticks; nothing secret is on this form). err: the
    ScheduleFieldError, kept as _job and _err so its row shows the message"""
    if not isinstance(f, dict):
        return {}
    out = {k: str(x).strip()[:40] for k, x in f.items() if isinstance(k, str) and _SCHED_TYPED_RX.match(k)
           and isinstance(x, str) and not any(ord(ch) < 32 for ch in x)}
    if not out:
        return {}
    if isinstance(err, ScheduleFieldError) and schedule_job_known(err.job):
        out["_job"], out["_err"] = err.job, str(err)[:300]
    return out


class ScheduleFieldError(ValueError):
    """a Schedule save refused for one row's field (6.F3): job is the row (a JOB_ORDER job or "sweep"), so the page
    comes back with that row's group open and the message beside the field"""

    def __init__(self, msg, job):
        super().__init__(msg)
        self.job = job


def every_drawn(spec):
    """(unit, text) of a job's time between runs as its Schedule field draws it: under an hour in minutes"""
    h = float(spec.get("every_hours") or 6)
    return ("minutes", format(round(h * 60, 2), "g")) if 0 < h < 1 else ("hours", format(h, "g"))


def schedule_unpicked(n, f, spec):
    """1.2.10 (F17-1): refuses, in words, a When field of job n typed beside a button that isn't picked: it was dropped
    without a word. spec: the job as saved, which the untouched fields still say. An emptied field loses nothing"""
    unit, every = every_drawn(spec)
    said = {k: re.sub(r"\s+", " ", str(f.get(f"{k}_{n}") or "").strip()) for k in ("at", "wd", "every", "unit", "cron")}
    said["at"] = typed_hhmm(said["at"])
    was = {"at": str(spec.get("at") or "04:00"), "wd": str(spec.get("weekday") or "")[:3].lower(), "every": every,
           "unit": unit, "cron": re.sub(r"\s+", " ", str(spec.get("cron") or "").strip())}
    for kind, button, keys in (("at", "at", ("at", "wd")), ("every", "time between runs", ("every", "unit")),
                               ("cron", "cron", ("cron",))):
        if kind == f[f"kind_{n}"]:
            continue
        for k in keys:
            if f"{k}_{n}" not in f or said[k] == was[k] or not (said[k] or k == "wd"):
                continue
            raise ScheduleFieldError(
                f"{job_label(n)[0]}: you changed \u201c{button}\u201d to {said[k] or 'every day'}, but its button isn't "
                f"picked. Pick it, or put the field back to {was[k] or ('every day' if k == 'wd' else 'empty')}.", n)


def schedule_timing(n, f, spec=None):
    """a Schedule form's When for job n (kind_<n> and its fields) -> its timing ({"cron"}, {"every_hours"} or {"at"},
    with "weekday"); ScheduleFieldError in words for a value the save refuses. The save and the page's live preview
    (/ui/api/schedule-preview) both use it. spec: the job as saved: its time between runs, sent back as the field drew
    it, stays as it is, and a field typed beside a button that isn't picked is refused (schedule_unpicked)"""
    if spec is not None:
        schedule_unpicked(n, f, spec)
    if f[f"kind_{n}"] == "cron":
        line = re.sub(r"\s+", " ", f.get(f"cron_{n}", "").strip())
        try:
            cron_parse(line)
            # 1.3.0 (F17-6): a line no day ever matches; one that is saved already stays as it is
            if line != re.sub(r"\s+", " ", str((spec or {}).get("cron") or "").strip()) and \
                    cron_next(line, datetime.datetime.now()) is None:
                raise ValueError(f"cron {line} never comes: {CRON_NEVER_WORDS}")
        except ValueError as e:
            raise ScheduleFieldError(f"{job_label(n)[0]}: {e}.", n) from None
        timing = {"cron": line}
    elif f[f"kind_{n}"] == "every" and is_number((spec or {}).get("every_hours")) and \
            (f.get(f"unit_{n}"), f.get(f"every_{n}")) == every_drawn(spec):
        timing = {"every_hours": spec["every_hours"]}
    elif f[f"kind_{n}"] == "every" and f.get(f"unit_{n}") == "minutes":
        # 1.0.7: minutes, stored as hours (every_hours), as a config written by hand has it
        try:
            mins = float(f.get(f"every_{n}", ""))
        except ValueError:
            raise ScheduleFieldError(f"{job_label(n)[0]}: minutes between runs must be a number, for "
                                     "example 30.", n)
        if not 15 <= mins <= 10080:
            raise ScheduleFieldError(f"{job_label(n)[0]}: minutes between runs from 15 to 10080 (a "
                                     "week).", n)
        timing = {"every_hours": round(mins / 60, 6)}
    elif f[f"kind_{n}"] == "every":
        try:
            h = float(f.get(f"every_{n}", ""))
        except ValueError:
            raise ScheduleFieldError(f"{job_label(n)[0]}: hours between runs must be a number, for "
                                     "example 6.", n)
        if not 0.25 <= h <= 168:
            raise ScheduleFieldError(f"{job_label(n)[0]}: hours between runs from 0.25 to 168 (0.25 is "
                                     "15 minutes).", n)
        timing = {"every_hours": h}
    else:
        at = typed_hhmm(f.get(f"at_{n}", ""))
        if not _HHMM.match(at):
            raise ScheduleFieldError(f"{job_label(n)[0]}: a time like 0330 or 03:30 (24-hour clock).", n)
        timing = {"at": at}
        if f.get(f"wd_{n}"):
            if f[f"wd_{n}"] not in WEEKDAYS:
                raise ScheduleFieldError(f"{job_label(n)[0]}: pick a day of the week, or every day.", n)
            timing["weekday"] = f[f"wd_{n}"]
    return timing


CRON_NEVER_WORDS = "none of its months has that day"


def quiet_never(qh):
    """1.3.0 (F17-6): quiet hours that start and end at the same minute are never quiet (arrtool.in_quiet_hours)"""
    m = re.match(r"(\d{1,2}):(\d\d)-(\d{1,2}):(\d\d)\Z", str(qh or ""))
    return bool(m) and (int(m[1]), m[2]) == (int(m[3]), m[4])


QUIET_NEVER_WORDS = "start and end are the same, so it would never be quiet. Leave it blank for no quiet hours"


SCHEDULE_PREVIEW_PATH = "/ui/api/schedule-preview"
SCHEDULE_PREVIEW_FIELDS = ("kind", "at", "wd", "every", "unit", "cron")


def schedule_preview(job, q, now):
    """Settings → Schedule's live preview while a job's When is edited (1.1.0): what the save would make of the typed
    fields (schedule_timing, the same checks and words) and, for a time of day or a cron line, when it would run next.
    Reads nothing and saves nothing. -> {"ok": True, "words", "next"} or {"ok": False, "error"}"""
    if job not in JOB_ARGS or job == "sweep":
        return {"ok": False, "error": "not a job on Settings → Schedule"}
    q = q if isinstance(q, dict) else {}
    f = {f"{k}_{job}": str(q.get(k) or "")[:80] for k in SCHEDULE_PREVIEW_FIELDS}
    if f[f"kind_{job}"] not in ("at", "every", "cron"):
        return {"ok": False, "error": "pick at, time between runs or cron"}
    try:
        timing = schedule_timing(job, f)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if "cron" in timing:
        words = cron_words(timing["cron"])
    elif "every_hours" in timing:
        return {"ok": True, "words": f"{every_hours_words(timing['every_hours'])}, counted from its last run",
                "next": None}
    else:
        wd = timing.get("weekday") or ""
        words = f"{'every ' + wd.title() if wd else 'daily'} at {timing['at']}"
    nxt = next_run(timing, now)
    return {"ok": True, "words": words, "next": f"{nxt:%a %d %b %H:%M}" if nxt else None}


# 1.2.9 (M6-1): the space to keep free goes down to the default from here, no lower: less is for the config file
SWEEP_PACE = (("batch", 1, 50, 5), ("max_searches_per_day", 0, 5000, 0),
              ("root_free_margin_gb", arrtool.ROOT_FREE_MARGIN_GB, 50000, arrtool.ROOT_FREE_MARGIN_GB),
              ("extra_searches_per_day", 0, arrtool.EXTRA_SEARCHES, arrtool.EXTRA_SEARCHES),
              ("max_gb_per_week", 0, arrtool.WEEK_GB_MAX, 0))
SWEEP_PACE_ZERO = ("root_free_margin_gb", "extra_searches_per_day")      # a 0 of these is a number like any other, not "no limit"
# the pace fields' refusals, in the words of their labels (6.F3)
SWEEP_PACE_BAD = {"batch": "Titles a batch: a whole number from 1 to 50, or leave it blank.",
                  "max_searches_per_day": "Searches a day: a whole number from 0 to 5000, or leave it blank for no "
                                          "limit.",
                  "root_free_margin_gb": f"GB to keep free: a whole number from {arrtool.ROOT_FREE_MARGIN_GB} to 50000, "
                                         f"or leave it blank for {arrtool.ROOT_FREE_MARGIN_GB}.",
                  "extra_searches_per_day": f"Extra searches a day: a whole number from 0 (none) to {arrtool.EXTRA_SEARCHES}, or "
                                            f"leave it blank for {arrtool.EXTRA_SEARCHES}.",
                  "max_gb_per_week": f"GB a week: a whole number from 0 to {arrtool.WEEK_GB_MAX}, or leave it blank for no limit."}
_QUIET_RX = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d-([01]?\d|2[0-3]):[0-5]\d\Z")


def sweep_pace_form(f, cfg):
    """Schedule's upgrade-search row: quiet hours, titles a batch, minutes between batches and searches a
    day (and 1.0.10's skip_file_only tick) -> {sweep key: new value, or None to drop it (its default)}; only the keys
    that change. Nothing for fields the form doesn't have (an older form)"""
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    out = dict(_skip_file_only_form(f, sw), **_wait_watching_form(f, sw))
    out.update(_sweep_first_form(f, sw, cfg))
    out.update(_own_score_form(f, sw, cfg))
    out.update(_sweep_holds_form(f, sw, cfg))
    if "sw_shown" not in f:
        return out
    qh = f.get("sw_quiet", "").strip()
    if qh and not _QUIET_RX.match(qh):
        raise ScheduleFieldError("Quiet hours: two times like 23:00-07:00, or leave it blank.", "sweep")
    if quiet_never(qh) and qh != sw.get("quiet_hours"):
        raise ScheduleFieldError(f"Quiet hours: {QUIET_NEVER_WORDS}.", "sweep")
    if (qh or None) != (sw.get("quiet_hours") or None):
        out["quiet_hours"] = qh or None
    for k, lo, hi, _dflt in SWEEP_PACE:
        if k not in ("batch", "max_searches_per_day") and f"sw_{k}" not in f:
            continue                            # a form drawn before 1.2.9 (1.3.0): never read as "blank"
        raw = f.get(f"sw_{k}", "").strip()
        if not raw:
            # a saved 0 (no limit) is drawn blank, but not where 0 is a number like any other
            if sw.get(k) or k in SWEEP_PACE_ZERO and k in sw:
                out[k] = None
            continue
        if sent_back(raw, sw.get(k)):
            continue
        if not re.match(r"^\d{1,6}\Z", raw) or not lo <= int(raw) <= hi:
            raise ScheduleFieldError(SWEEP_PACE_BAD[k], "sweep")
        if int(raw) != sw.get(k):
            out[k] = int(raw)
    raw = f.get("sw_pause_min", "").strip()
    if not raw:
        if "pause" in sw:
            out["pause"] = None
    elif not sent_back(raw, sw.get("pause"), _minutes(sw.get("pause"))):
        try:
            m = float(raw)
        except ValueError:
            m = -1
        if not 1 <= m <= 1440:
            raise ScheduleFieldError("Minutes between batches: a number from 1 to 1440, or leave it blank.", "sweep")
        sec = int(round(m * 60))
        if sec != sw.get("pause"):
            out["pause"] = sec
    return out


# 1.1.2 (backlog 46): "searched first" on the upgrade search's row: sweep.library_priority {library: 1} for the one
# library picked (or taken out). The order of each turn only: the daily cap, the lanes' shares and every guard stay
# as they are. Not a writer switch, and the owner picks it (an agent never sets it for them)
SWEEP_FIRST_FILE = "_file"
SWEEP_FIRST_WORDS = ("Searched first: in each turn of the upgrade search, this library's titles go before the "
                     "others'. It changes the order only: the searches a day, each kind's share and every guard stay "
                     "as they are. The other libraries wait in a kind until this one has nothing left to search in it, "
                     "so with a long list that can take weeks. Blank: every library takes turns.")


def sweep_first_libraries(cfg):
    """the Radarr and Sonarr libraries the upgrade search may search: not Read only, or listed in
    sweep.protected_libraries (its missing and cutoff kinds, and own_score where the owner set a number)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    prot = sw.get("protected_libraries") if isinstance(sw.get("protected_libraries"), list) else []
    return [n for n, i in sorted((cfg.get("instances") or {}).items()) if isinstance(i, dict)
            and i.get("app") in ("radarr", "sonarr") and (i.get("mode") != "protect" or n in prot)
            and not str(n).startswith("_")]


def _sweep_first_now(sw):
    """the field's value for the saved sweep.library_priority: "" (none), the one library at 1, or SWEEP_FIRST_FILE
    (a shape the field can't show: several libraries, or another number, set in the config file)"""
    p = arrtool.sweep_priority(sw)
    if not p:
        return ""
    if len(p) == 1 and list(p.values()) == [1]:
        return next(iter(p))
    return SWEEP_FIRST_FILE


def _sweep_first_form(f, sw, cfg):
    """the "searched first" field -> {"library_priority": {lib: 1} or None} when it changes, else {}. As the config
    file sets it (several libraries or numbers) is kept as it is"""
    if f.get("sw_first_shown") != "1":
        return {}
    want = str(f.get("sw_first") or "").strip()
    now_ = _sweep_first_now(sw)
    if want == now_ or want == SWEEP_FIRST_FILE:
        return {}
    if not want:
        return {"library_priority": None}
    if want not in sweep_first_libraries(cfg):
        raise ScheduleFieldError("Searched first: pick one of your libraries the upgrade search searches, or leave "
                                 "it blank.", "sweep")
    return {"library_priority": {want: 1}}


def sweep_first_field(sw, libs, typed=None):
    """the upgrade search row's "searched first" pick (sweep.library_priority), with what it does"""
    libs = [str(x) for x in libs or ()]
    if not libs:
        return ""
    now_ = _sweep_first_now(sw)
    cur = str(typed.get("sw_first", "")) if typed else now_
    opts = [("", "none: every library takes turns")] + [(n, n) for n in libs]
    if now_ == SWEEP_FIRST_FILE:
        p = arrtool.sweep_priority(sw)
        opts.append((SWEEP_FIRST_FILE, "as the config file sets it: " + ", ".join(
            f"{k} {v}" for k, v in sorted(p.items(), key=lambda x: (-x[1], x[0])))))
    return ("<input type=hidden name=sw_first_shown value=1><label><select name=sw_first class=pace "
            "aria-label='library searched first'>" + "".join(
                f"<option value='{_e(v)}'{' selected' if v == cur else ''}>{_e(w)}</option>" for v, w in opts)
            + "</select> searched first</label>" + field_help(SWEEP_FIRST_WORDS, block=True))


# 1.1.2 (the owner's decision of 2026-12-21, item 10): Upgrade search (/search) → Searched first: a button per library
# that saves sweep.library_priority, and only that key. "first" puts the library ahead of every other (one more than
# the highest number set, at most arrtool.SWEEP_PRIORITY_MAX); "unfirst" takes it out. A config save as Settings'
# (a plain confirm page, the backup in state/config-backups, the model check first, a journal line before and after),
# never a writer switch: it changes the order of each turn only (no cap, share or guard)
SEARCH_FIRST_POST = "/search/first"
SEARCH_FIRST_DOS = ("first", "unfirst")
SEARCH_FIRST_BACK = "/search#searched-first"
SEARCH_FIRST_SEEN_RX = re.compile(r"^[0-9a-f]{16}\Z")
SEARCH_FIRST_STALE = ("The searched-first order changed since this page was drawn (another tab, Settings → Schedule or "
                      "the config file). Nothing was saved: look at the order again and press the button again.")


def search_first_seen(cfg):
    """the fingerprint of sweep.library_priority as the page showed it (the confirm carries it; a save over a value
    changed since is refused, SEARCH_FIRST_STALE)"""
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    raw = json.dumps(sw.get("library_priority"), sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def search_first_new(cfg, lib, do):
    """-> (the new sweep.library_priority, or None for no key; changed) for one press. ValueError (in words) for a
    library the upgrade search doesn't search, a value the config file set in another shape, or no room above 9"""
    cfg = cfg if isinstance(cfg, dict) else {}
    if do not in SEARCH_FIRST_DOS:
        raise ValueError(STALE_FORM)
    if lib not in sweep_first_libraries(cfg):
        raise ValueError("Searched first: that isn't one of your libraries the upgrade search searches. Nothing was "
                         "saved.")
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    raw = sw.get("library_priority")
    if raw is not None and not isinstance(raw, dict):
        raise ValueError("Searched first: sweep.library_priority in the config file isn't a list of libraries and "
                         "numbers. Fix it by hand; nothing was saved.")
    cur = dict(raw or {})
    p = arrtool.sweep_priority(sw)
    if do == "unfirst":
        if lib not in cur:
            return (cur or None), False
        cur.pop(lib)
        return (cur or None), True
    others = [v for k, v in p.items() if k != lib]
    top = max(others, default=0)
    if p.get(lib, 0) > top:
        return (cur or None), False                    # already ahead of every other library
    if top + 1 > arrtool.SWEEP_PRIORITY_MAX:
        raise ValueError(f"Searched first: another library is already at {arrtool.SWEEP_PRIORITY_MAX}, the highest. "
                         "Take one out first, or set the numbers in the config file. Nothing was saved.")
    cur[lib] = top + 1
    return cur, True


# 1.3.0 (M6-2, the owner's yes of 2026-12-29): Upgrade search's Try 10 titles, only while the upgrade search is off. The first
# press makes the list (arrtool's dry run: it only reads), the confirm names the titles, and its button searches exactly those,
# once: `sweep --apply --try=…`, the upgrade search itself with every check and limit. The switch stays off
SWEEP_TRY_BACK = "/search#try"
SWEEP_TRY_FRESH = 3600            # seconds a confirm's list may be old
SWEEP_TRY_KEPT = 14               # days its result shows
SWEEP_TRY_STALE = "The list changed since this page was made. Nothing was searched. Press Try 10 titles… again."


def sweep_try_refusal(svc):
    """why no try may start now, "" when one may"""
    sw, busy = svc.sweep, set(svc.queue) | {svc.running}
    if not svc.auth_on():
        return NOPASS_TIP + ". Nothing was searched."
    if svc.report_only_on():
        return REPORT_ONLY_REFUSAL
    if sw["enabled"]:
        return "The upgrade search is on, so it searches by itself. Nothing was started."
    if svc.shutdown_at is not None or getattr(svc, "config_error", None):
        return "The settings can't be read now, or Optimizearr is stopping. Nothing was searched."
    if sw["proc"] is not None:
        return "A try is running. Nothing more was started." if sw.get("trial") else \
            "The upgrade search is still ending its last batch. Try again in a few minutes. Nothing was searched."
    if busy & {"verify", "apply", "page-write"}:
        return "The config check or an Apply is running or waiting. Try again when it has finished. Nothing was searched."
    return ""


def sweep_try_list(svc):
    """the titles a try would search now, in the upgrade search's own order -> {"at", "rows"}, or {"nothing": why}. Reads only"""
    why = sweep_try_refusal(svc)
    if why:
        raise ValueError(why)
    r = svc.act_runner([sys.executable, ARRTOOL] + svc.flags() + ["sweep"], 900)
    if r.returncode != 0:
        raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="sweep"))
    d = read_json_or_none(os.path.join(svc.state_dir, arrtool.SWEEP_PREVIEW_FILE))
    rows = sweep_try_rows(d)
    if rows is None:
        raise RuntimeError("The list couldn't be read. Nothing was searched.")
    return {"at": d["at"], "rows": rows} if rows else {
        "nothing": "The upgrade search has no title to search now, so there is nothing to try."}


def sweep_try_rows(d):
    """the first titles of the last plan (state/sweep-preview.json), each once, or None when it says nothing"""
    if not isinstance(d, dict) or not isinstance(d.get("first"), list) or not isinstance(d.get("at"), str):
        return None
    out = {}
    for r in d["first"]:
        if isinstance(r, dict) and all(k in r for k in ("instance", "id", "season")) and \
                arrtool.SWEEP_TRY_RX.match(arrtool.season_key(r)):
            out.setdefault(arrtool.season_key(r), r)
    return list(out.values())[:arrtool.SWEEP_TRY_MAX]


def sweep_try_name(r):
    sn = r.get("season")
    sn = sn if isinstance(sn, int) and not isinstance(sn, bool) else None
    return title_words(r.get("title"), None if sn is not None else r.get("year"), sn)


def sweep_try_confirm(p, libs=None):
    """the confirm page: every title it searches, by name"""
    n = plural(len(p["rows"]), "title")
    trs = "".join(f"<tr><td>{_e(sweep_try_name(r))}</td><td>{_e(r['instance'])}</td><td>{_e(sweep_lane_words(r.get('lane')))}</td>"
                  f"<td class=mut>{semi_lines(str(r.get('reason') or '')[:300])}</td></tr>" for r in p["rows"])
    return render_confirm(
        "Confirm", f"<h2>Try the upgrade search on {n}?</h2><p>These are first in line. Each is searched once.</p><table><tr>"
        f"<th>title</th><th>library</th><th>kind</th><th>why</th></tr>{trs}</table>",
        SWEEP_TRY_POST, {"at": p["at"]}, f"Search {n}", SWEEP_TRY_BACK, tone="info",
        inputs="".join(f"<input type=hidden name=key value='{_e(arrtool.season_key(r))}'>" for r in p["rows"]),
        does="Radarr/Sonarr searches your indexers for each title, as the upgrade search does: with its safety checks, its pauses and "
             "your daily limits. A better release it finds is downloaded and replaces the file you have. It ends as soon as a check "
             "or a limit says wait.",
        keeps="The upgrade search stays off. Your settings and profiles stay as they are.",
        undo="Undo this search run… on the Undo page takes its downloads out of the queue while they are still on their way. A file "
             "that was already replaced stays replaced.",
        detail="<p class=mut>It runs <code>sweep --apply --try=…</code> with the titles above and nothing else. The searches are written "
               "to the upgrade search's log and count toward its limits.</p>")


def sweep_try_start(svc, at, keys):
    """the confirmed press: exactly the titles the confirm named, all still first in line, once. -> the message"""
    d = read_json_or_none(os.path.join(svc.state_dir, arrtool.SWEEP_PREVIEW_FILE))
    rows, made = {arrtool.season_key(r): r for r in sweep_try_rows(d) or ()}, local_dt(at) if at else None
    if not keys or len(keys) != len(set(keys)) or len(keys) > arrtool.SWEEP_TRY_MAX or not set(keys) <= set(rows) or \
            d.get("at") != at or not made or not 0 <= (svc.clock() - made).total_seconds() + 60 <= SWEEP_TRY_FRESH + 60:
        raise ValueError(SWEEP_TRY_STALE)
    with svc.lock:
        why = sweep_try_refusal(svc)
        if why:
            raise ValueError(why)
        now, sw = svc.clock(), svc.sweep
        if os.path.exists(svc.stop_file):
            os.remove(svc.stop_file)
        arrtool.write_json_atomic(os.path.join(svc.state_dir, SWEEP_TRY_FILE), {"at": iso(now), "rows": [
            {k: rows[key].get(k) for k in ("instance", "id", "season", "title", "year", "lane")} for key in keys]})
        sw["trial"] = True
        try:
            sw["proc"] = svc.runner.spawn(svc.flags() + ["sweep", "--apply"] + [f"--try={k}" for k in keys], svc.log("sweep"),
                                          svc.on_sweep_line)
        except OSError:
            sw["trial"] = False
            sweep_try_end(svc.state_dir, now, 1, ())
            raise
        sw["started"], sw["state"], sw["reason"] = now, "running", ""
    svc.log("service").write(f"{now:%m-%d %H:%M} a try of the upgrade search was started from the page: {plural(len(keys), 'title')}\n")
    return f"Searching {plural(len(keys), 'title')}, once. The upgrade search stays off. The result shows here."


def sweep_try_state(svc):
    """the last try -> {"at", "rows": [the title's row, with "search": its search of the history or None], "running", "why"}, or None"""
    d = read_json_or_none(os.path.join(svc.state_dir, SWEEP_TRY_FILE))
    at = local_dt(d["at"]) if isinstance(d, dict) and isinstance(d.get("at"), str) else None
    if not at or not isinstance(d.get("rows"), list) or (svc.clock() - at).days >= SWEEP_TRY_KEPT:
        return None
    running = bool(svc.sweep.get("trial") and svc.sweep["proc"] is not None)
    end = local_dt(d["done"]) if isinstance(d.get("done"), str) else None
    got = {}
    for r in recent_searches(svc.state_dir, 5000, 524288, ended=True, since=at.replace(microsecond=0)):       # newest first: its own is the oldest
        t = local_dt(r["at"])
        if running or end is None or (t and t <= end + datetime.timedelta(seconds=60)):
            got[(r["instance"], r["item"], r["season"])] = r
    rows = [dict(r, search=got.get((r["instance"], r.get("id"), str(r.get("season") if r.get("season") is not None else ""))))
            for r in d["rows"] if isinstance(r, dict) and isinstance(r.get("instance"), str)]
    return {"at": d["at"], "rows": rows, "running": running, "why": str(d.get("why") or "")[:300],
            "rc": d.get("rc"), "cut": not running and end is None}


def sweep_try_button(svc, label):
    if not svc.auth_on():
        return f"<button class=small disabled title='{_e(NOPASS_TIP)}'>{_e(label)}</button>"
    if svc.report_only_on():
        return f"<button class=small disabled title='Report only is on: nothing is searched'>{_e(label)}</button>"
    return post_form(SWEEP_TRY_POST, {}, label, "small")


def sweep_try_html(svc):
    """Upgrade search's Try 10 titles section: the offer while it is off, the run, then what each search brought"""
    st, on, n = sweep_try_state(svc), svc.sweep["enabled"], arrtool.SWEEP_TRY_MAX
    if on and not st:
        return ""
    out = [f"<section id=try><h2>Try {n} titles</h2>"]
    if not st:
        return Html("".join(out) + f"<p>Not sure about the upgrade search? Try it on {n} titles. You see their names first. It searches them "
                    "once, with every check and limit, and stays off.</p><p>" + sweep_try_button(svc, f"Try {n} titles…") + "</p></section>")
    done = sum(1 for r in st["rows"] if r["search"])
    if st["running"]:
        out.append(f"<p><span class='pill p-run'>running</span> {done} of {plural(len(st['rows']), 'title')} searched so far. It pauses "
                   "between groups of searches, as the upgrade search does.</p><p>" + post_form("/api/stop-sweep", {}, "Stop the try", "small") + "</p>")
    else:
        left = len(st["rows"]) - done
        out.append(f"<p>{when_text(st['at'])}: {done} of {plural(len(st['rows']), 'title')} searched."
                   + (f" It ended early: {_e(sweep_try_why(st['why'], st['rc']))}." if st["why"] else " Optimizearr was restarted while it ran."
                      if st["cut"] else "") + "</p>"
                   + ("<p class=mut>A title that wasn't searched was downloading already, or changed or was skipped since. The "
                      "<a href='/system/logs?job=sweep'>upgrade search log</a> says which.</p>" if left and not st["why"] and not st["cut"] else ""))
    trs = "".join(f"<tr><td>{title_link(sweep_try_name(r), r['instance'], r.get('id'), svc.libs())}<div class=mut>{_e(r['instance'])}</div></td>"
                  f"<td>{search_result_html(r['search']) if r['search'] else '<span class=mut>not searched</span>'}</td></tr>" for r in st["rows"])
    out.append(f"<table><tr><th>title</th><th>result</th></tr>{trs}</table>")
    if not st["running"]:
        out.append("<p class=mut>A download can take a while. The daily Upgrades report looks again how each one ended.</p>")
        if not on:
            out.append(f"<p><a class='btn small pri' href='{_e(schedule_url('sweep'))}'>Turn it on in Settings →</a> "
                       + sweep_try_button(svc, f"Try {n} more…") + "</p><p class=mut>To leave it off, do nothing.</p>")
    return Html("".join(out) + "</section>")


def sweep_try_why(why, rc=0):
    """why a try ended early, in words: a wait as every page says it, an error as a run's error"""
    if why in ("stopped", "it stopped on an error"):
        return {"stopped": "it was stopped"}.get(why, why)
    if rc:
        return split_said(plain_error(why))[0].rstrip(".")
    return sweep_reason_words("waiting", why)[1].rstrip(".") or why


def search_first_order_words(prio):
    """the searched-first order in words: "radarr-4k, then sonarr" or "every library takes turns" """
    p = arrtool.sweep_priority({"library_priority": prio}) if isinstance(prio, dict) else {}
    if not p:
        return "every library takes turns"
    return ", then ".join(k for k, _v in sorted(p.items(), key=lambda x: (-x[1], x[0]))) + \
        (", then every other library" if p else "")


def search_first_html(cfg):
    """Upgrade search's Searched first section: each library the upgrade search searches, whether it goes first, and
    its button (a plain confirm, then the save)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    libs = sweep_first_libraries(cfg)
    if not libs:
        return ""
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    p = arrtool.sweep_priority(sw)
    seen = search_first_seen(cfg)
    rows = []
    for n in libs:
        on = n in p
        state = (f"<span class='pill p-ok'>searched first ({_int(p[n])})</span>" if on else
                 "<span class=mut>takes turns</span>")
        label, do = ("Stop searching first…", "unfirst") if on else ("Search this library first…", "first")
        btn = (post_form(SEARCH_FIRST_POST, {"lib": n, "do": do, "seen": seen}, label, "small",
                         aria=f"{label.rstrip('…')}: {n}") if PAGE_AUTH_FN() else
               f"<button class=small disabled title='{_e(NOPASS_TIP_CONFIG)}'>{_e(label)}</button>")
        rows.append(f"<tr><td>{_e(n)}</td><td>{state}</td><td>{btn}</td></tr>")
    # live review (library-22): the libraries left out are named, so a short list never looks like a bug
    left = [n for n, i in sorted((cfg.get("instances") or {}).items()) if isinstance(i, dict)
            and i.get("app") in ("radarr", "sonarr") and n not in libs and not str(n).startswith("_")]
    left_p = (f"<p class=mut>Read only libraries aren't searched by the upgrade search, so they aren't listed: "
              f"{_e(', '.join(left))}.</p>" if left else "")
    return ("<section id=searched-first><h2>Searched first</h2><p class=mut>A library searched first goes before "
            "the others in each turn. Only the order changes: the limits and safety checks stay. In each kind of search "
            "the others wait until it has nothing left there, so with a long list that can take weeks.</p><p>Now: "
            f"{_e(search_first_order_words(sw.get('library_priority')))}.</p><table><tr><th>library</th>"
            f"<th>order</th><th></th></tr>{''.join(rows)}</table>{left_p}</section>")


def search_first_confirm(cfg, lib, do, seen):
    """the plain confirm page of one Searched first press: the order now and after, nothing sent to an app"""
    new, changed = search_first_new(cfg, lib, do)
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    before = search_first_order_words(sw.get("library_priority"))
    after = search_first_order_words(new)
    head = f"Search {lib} first?" if do == "first" else f"Stop searching {lib} first?"
    if not changed:
        body = (f"<h2>{_e(head)}</h2><p class=mut>Nothing changes: the order is already "
                f"{_e(before)}.</p>")
        return render_confirm("Nothing to save", body, SEARCH_FIRST_POST, {}, None, SEARCH_FIRST_BACK, tone="info")
    body = (f"<h2>{_e(head)}</h2><p>The order of each turn: {_e(before)} → <b>{_e(after)}</b>.</p>")
    return render_confirm(
        "Confirm", body, SEARCH_FIRST_POST, {"lib": lib, "do": do, "seen": seen},
        "Search it first" if do == "first" else "Stop searching it first", SEARCH_FIRST_BACK, tone="info",
        does="Optimizearr's config gets the new order (sweep.library_priority), and only that. The upgrade search "
             "uses it from its next turn.",
        keeps="The searches a day, each kind's share, every safety check and every other setting. Nothing is sent "
              "to Radarr or Sonarr.",
        undo=_e("Press " + ("Stop searching first…" if do == "first" else "Search this library first…") +
                " on this page, or roll back the config under Settings → General → Config backups."),
        detail="<p class=mut>Config key: sweep.library_priority. The old file is kept in state/config-backups, and "
               "the save is logged in the Activity log first.</p>")


# 1.2.9 (the owner's choice of 2026-12-28): two ticks a library, off by default: its files with HDR, or with lossless
# sound, are kept from every search for a better file (arrtool.SWEEP_HOLDS)
SWEEP_HOLD_WORDS = (
    "A file with a better quality or a better score can come without the HDR or the lossless sound you have now. Ticked, the "
    "upgrade search never looks for a better file for the library's files with it, nor for files whose picture or sound the app hasn't "
    "read yet. In a season, one such file is enough (if no episode is missing, Your own scores still looks for the others). Radarr and Sonarr can still "
    "take a release that comes by on its own. A search you start by hand and the fixes for a wrong language, poor 4K HDR and broken "
    "files can still replace such a file. In a season, that goes for the files beside it too.")


def _sweep_holds_form(f, sw, cfg):
    """the ticks -> {"hold_hdr" / "hold_lossless": {library: true} or None} for what changed. Unticked takes a library's true
    out; whatever else the block holds stays as written. {} when the form didn't show them"""
    if f.get("hold_shown") != "1":
        return {}
    out = {}
    for k in arrtool.SWEEP_HOLDS.values():
        was = sw.get(k) if isinstance(sw.get(k), dict) else {}
        new = dict(was)
        for n in sweep_first_libraries(cfg):
            if f.get(f"{k}_{n}") == "on":
                new[n] = True
            elif new.get(n) is True:
                del new[n]
        if new != was:
            out[k] = new or None
    return out


def sweep_holds_changed(a, b):
    """[(library, ["hold files with HDR on", ...])] of what differs between two sweep blocks"""
    on = [{(k, n) for k in arrtool.SWEEP_HOLDS.values() if isinstance(sw.get(k), dict) for n, v in sw[k].items() if v is True}
          for sw in (a, b)]
    out = {}
    for k, n in sorted(on[0] ^ on[1]):
        out.setdefault(n, []).append(f"{CONFIG_KEY_WORDS[k + '_sweep']} {'on' if (k, n) in on[1] else 'off'}")
    return sorted(out.items())


def sweep_holds_field(sw, libs, typed=None, strays=()):
    """a line per library with its two ticks, and what they do. strays (arrtool.sweep_hold_strays): names with a hold that
    are no library, in amber"""
    libs = [str(x) for x in libs or ()]
    if not libs:
        return ""

    def tick(k, n):
        on = f"{k}_{n}" in typed if typed else isinstance(sw.get(k), dict) and sw[k].get(n) is True
        return (f"<label><input type=checkbox class=sw name='{k}_{_e(n)}'{' checked' if on else ''}> <span>{_e(n)}: "
                f"{CONFIG_KEY_WORDS[k + '_sweep']}</span></label>")
    return ("<div id=hold-files><input type=hidden name=hold_shown value=1><b class=pacehd>Hold files with HDR or lossless sound</b>"
            + "".join(tick(k, n) for n in libs for k in arrtool.SWEEP_HOLDS.values())
            + "".join(f"<div class='warn small'>A hold is set for {_e(n)}, and there is no library called {_e(n)}: it holds nothing. "
                      "If you renamed the library, tick the hold for its new name. To end this message, take the old name out of "
                      "<code>sweep.hold_hdr</code> and <code>sweep.hold_lossless</code> in the config file.</div>" for n in strays or ())
            + field_help(SWEEP_HOLD_WORDS, block=True) + "</div>")


def schedule_save_tone(f, cfg):
    """the plain Schedule save's confirm color: amber when it turns sweep.skip_file_only, or a hold of HDR or lossless sound,
    on or off (it changes what the upgrade search does, as the other sweep switches' amber confirms; the owner's call, 1.0.10), else the
    default (None)"""
    if (f or {}).get("section") != "schedule":
        return None
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    return "warn" if _skip_file_only_form(f, sw) or _sweep_holds_form(f, sw, cfg) else None


def _skip_file_only_form(f, sw):
    """1.0.10: the sweep.skip_file_only tick (off unless set): ticked sets true, unticked takes a true out (off is
    its default); a false the file holds stays. {} when the form didn't show the tick"""
    if f.get("sw_fo_shown") != "1":
        return {}
    want, cur = f.get("sw_skip_file_only") == "on", sw.get("skip_file_only")
    if want and cur is not True:
        return {"skip_file_only": True}
    if not want and cur is True:
        return {"skip_file_only": None}
    return {}


def _wait_watching_form(f, sw):
    """1.3.0 (I5-7): the sweep.wait_while_watching tick, read as _skip_file_only_form reads its own"""
    want, cur = f.get("sw_wait_while_watching") == "on", sw.get("wait_while_watching") is True
    return {} if f.get("sw_ww_shown") != "1" or want == cur else {"wait_while_watching": True if want else None}


# Schedule's queue-cleaning tick, for someone who hasn't read the docs: what the box changes, what it removes and
# never removes, and where to look first (1.0.5)
QC_APPLY_WORDS = (
    "Unticked, it only lists stuck downloads on <a href='/queue'>Queue</a>. Ticked, each run removes them: malware, "
    "fakes, failed imports, stalled torrents and downloads Radarr/Sonarr won't import, most only after several runs in a "
    "row. It blocklists each and searches again. Never Usenet files or a torrent that shares files with another "
    "(cross-seed). Look at what Queue lists first. The rules are on "
    "<a href='/settings?tab=rules&amp;open=queue_clean#int-queue_clean'>Settings → Rules → Queue cleaning rules</a>.")


# 1.0.5 (D105): a job's time limit on its Schedule row (service.jobs.<job>.timeout_min, whole minutes). Not a writer
# switch: it only stops a run that takes longer. Blank puts the built-in limit back
JOB_LIMIT_MAX = 1440


def job_limit_now(n, spec):
    """the time limit a job runs with now, in minutes: its timeout_min, else the built-in one"""
    t = (spec or {}).get("timeout_min") if isinstance(spec, dict) else None
    return t if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else \
        JOB_TIMEOUT_MIN.get(n, JOB_TIMEOUT_DEFAULT)


def job_limit_field(n, spec, typed=None):
    """the Time limit field in a job's Change fold: the saved value, or blank with the built-in limit as a gray
    placeholder ("30 (default)")"""
    spec = spec if isinstance(spec, dict) else {}
    t = spec.get("timeout_min")
    saved = format(t, "g") if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else ""
    val = str(typed.get(f"to_{n}", "")) if isinstance(typed, dict) and typed else saved
    dflt = JOB_TIMEOUT_MIN.get(n, JOB_TIMEOUT_DEFAULT)
    lbl = _e(job_label(n)[0])
    return (f"<label id='limit-{_e(n)}'>time limit <input type=number name='to_{_e(n)}'{number_limits(1, JOB_LIMIT_MAX, t)} "
            f"class=pace value='{_e(val)}' placeholder='{dflt} (default)' aria-label='{lbl}: time limit in "
            f"minutes'> minutes</label><div class='mut fhelp'>A run that takes longer is stopped and alerts. A large "
            f"library may need more. Blank: {dflt}.</div>")


def job_limit_form(n, f, spec):
    """a Schedule post's Time limit for job n -> ("keep", None) when the form didn't send it or sent the saved value
    back, ("drop", None) for blank (the built-in limit), ("set", minutes); ScheduleFieldError for anything else"""
    if f"to_{n}" not in f:
        return "keep", None
    raw = str(f.get(f"to_{n}") or "").strip()
    cur = (spec or {}).get("timeout_min") if isinstance(spec, dict) else None
    if not raw:
        return ("drop", None) if cur is not None else ("keep", None)
    if isinstance(cur, (int, float)) and not isinstance(cur, bool) and raw == format(cur, "g"):
        return "keep", None                      # a value the file set (2000, 0.5), sent back unchanged, stays
    if not re.match(r"^\d{1,5}\Z", raw) or not 1 <= int(raw) <= JOB_LIMIT_MAX:
        raise ScheduleFieldError(f"{job_label(n)[0]}: time limit, a whole number of minutes from 1 to "
                                 f"{JOB_LIMIT_MAX}, or leave it blank for the default "
                                 f"({JOB_TIMEOUT_MIN.get(n, JOB_TIMEOUT_DEFAULT)}).", n)
    return "set", int(raw)


def posters_night_cell(spec, typed=None):
    """1.0.5: Schedule's poster row: how many missing posters a night (blank: POSTER_RUN_MAX); refreshes are said"""
    spec = spec if isinstance(spec, dict) else {}
    val = str(typed.get("po_per_night", "")) if isinstance(typed, dict) and typed else (
        str(spec["per_night"]) if _poster_night_ok(spec.get("per_night")) else "")
    return ("<input type=hidden name=po_shown value=1><label><input type=number name=po_per_night min=1 "
            f"max={arrtool.POSTER_RUN_CAP} class=pace value='{_e(val)}'{default_placeholder(arrtool.POSTER_RUN_MAX)} "
            "aria-label='new posters a night'> new posters "
            "a night</label><div class='mut fhelp'>At the default a library of 10,000 titles "
            f"has every poster in two nights. Posters it already keeps are fetched again after "
            f"{arrtool.POSTER_MAX_AGE // 86400} days, at most {arrtool.POSTER_REFRESH_MAX} a night.</div>")


# 1.0.5: the upgrade search's three fix lanes on its Schedule row (sweep.lanes.<lane>, searches a day, 0 = off). Off
# to on is a writer turned on: the Schedule's danger confirm (schedule_turning_on), and Roll back…'s (writers_turned_on)
SCHED_LANE_KEYS = tuple(f"sweep.lanes.{L}" for L in SWEEP_SET_LANES)
SCHED_LANES_WORDS = ("These only search, never delete, and count toward the upgrade search's quiet hours, titles a "
                     "batch and searches a day (under Pace).")


def _lane_bad(L):
    return (f"{sweep_lane_words(L)}: a whole number from 0 to {arrtool.SWEEP_LANE_MAX} searches a day, or leave it "
            "blank for off.")


def sweep_lane_now(sw, L):
    """a fix lane's searches a day as the config has it: an int (0 = off, also when not set) or None (null: no daily
    limit, only the config file sets that; own_score has none: there it is off)"""
    lv = (sw or {}).get("lanes") if isinstance((sw or {}).get("lanes"), dict) else {}
    if L not in lv:
        return 0
    v = lv[L]
    return v if (v is None and L != arrtool.OWN_SCORE) or arrtool._plain_int(v) else 0


def sweep_lanes_form(f, cfg):
    """Schedule's upgrade-search row: the fix lanes' searches a day -> {lane: new value, or None to take the key out
    (off, its default)}; only the lanes that change. Blank or 0 is off; a lane the config file gives no daily limit
    (null) keeps it while its field is left blank. Nothing when the form has no lane fields (an older form)"""
    if f.get("ln_shown") != "1":
        return {}
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    out = {}
    for L in SWEEP_SET_LANES:
        if L == arrtool.OWN_SCORE and f.get("os_shown") != "1":
            continue                                    # its field wasn't on the form (no library it may search)
        raw = str(f.get(f"ln_{L}", "")).strip()
        now_ = sweep_lane_now(sw, L)
        if not re.match(r"^\d{0,5}\Z", raw) or raw and int(raw) > arrtool.SWEEP_LANE_MAX:
            raise ScheduleFieldError(_lane_bad(L), "sweep")
        if not raw and now_ is None:
            continue
        want = int(raw) if raw else 0
        if want != now_:
            out[L] = want or None
    return out


def sweep_lanes_turning_on(f, cfg):
    """the fix lanes a Schedule save turns on (off -> a number of searches a day): [(key, label)]"""
    try:
        new = sweep_lanes_form(f, cfg)
    except ValueError:
        return []
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    return [(f"sweep.lanes.{L}", f"Upgrade search: {sweep_lane_words(L)} ({new[L]} a day)")
            for L in SWEEP_SET_LANES if new.get(L) and sweep_lane_now(sw, L) == 0]


# 1.2.0: search by the owner's own scores: a number a library and searches a day, side by side on the upgrade search's
# row. A new or raised number, and searches a day from 0 up, each ask first (the Schedule's danger confirm)
def own_score_libraries(cfg):
    """the libraries that search may look at: with their own formats (Language guards only, 4K, anime), or Read only
    and listed for the upgrade search. Never a Managed one"""
    inst = (cfg or {}).get("instances") if isinstance((cfg or {}).get("instances"), dict) else {}
    return [n for n in sweep_first_libraries(cfg) if inst[n].get("mode") in ("addon", "protect")
            and not inst[n].get("archived")]


def _own_score_form(f, sw, cfg):
    """the numbers -> {"own_score_under": {library: number} or None} when one changed, else {}. Blank takes a library's
    number out; whatever else the block holds stays as written"""
    if f.get("os_shown") != "1":
        return {}
    was = sw.get("own_score_under") if isinstance(sw.get("own_score_under"), dict) else {}
    new = dict(was)
    for n in own_score_libraries(cfg):
        if f"os_{n}" not in f:
            continue
        raw = str(f.get(f"os_{n}") or "").strip()
        if not raw:
            new.pop(n, None)
            continue
        if not re.match(r"^-?[0-9]{1,7}\Z", raw) or abs(int(raw)) > arrtool.OWN_SCORE_LIMIT:
            raise ScheduleFieldError(f"{n}: a whole number of points like 1600, or leave it blank for none.", "sweep")
        new[n] = int(raw)
    return {} if new == was else {"own_score_under": new or None}


def own_score_raised(old, new):
    """{library: number} of the numbers a change adds or raises: more files are searched from then on"""
    a, b = arrtool.own_score_numbers(old), arrtool.own_score_numbers(new)
    return {n: v for n, v in sorted(b.items()) if n not in a or v > a[n]}


def own_score_label(up):
    return "Upgrade search: search files that score under your number (" + ", ".join(
        f"{n}: {v:,}" for n, v in up.items()) + ")"


def own_score_turning_on(f, cfg):
    """the new and raised numbers of a Schedule save, as sweep_lanes_turning_on's list"""
    sw = (cfg or {}).get("sweep") if isinstance((cfg or {}).get("sweep"), dict) else {}
    try:
        up = own_score_raised(sw, _own_score_form(f, sw, cfg))
    except ValueError:
        return []
    return [("sweep.own_score_under", own_score_label(up))] if up else []


def own_score_cell(sw, typed=None, libs=None, counts=None):
    """the row's fields for it: a number a library with what the last search report counted, and the searches a day.
    "" without a library it may look at. counts: the search report (own_score_rows)"""
    if not libs:
        return ""
    nums, now_ = arrtool.own_score_numbers(sw), sweep_lane_now(sw, arrtool.OWN_SCORE)
    rows = {n: (v, cs) for n, v, cs in own_score_rows(counts or {})}
    out = ["<div id=own-score-fields><input type=hidden name=os_shown value=1><b class=pacehd>Your own scores</b>"
           "<div class='mut fhelp lanehd'>Search files that score under your number, in libraries that keep their own "
           "custom formats. Both a number and searches a day are needed. Turning it on asks first.</div>"]
    for n in libs:
        val = str(typed.get(f"os_{n}", "")) if typed else str(nums.get(n, ""))
        v, cs = rows.get(n) or ({}, [])
        said = "".join(f"<li>under {c['under']:,}: {plural(_int(c.get('files')), 'file')}"
                       + (f", {_int(c['held']):,} held" if _int(c.get("held")) else "")
                       + (f". One round: {plural(_int(c['searches']), 'search', 'searches')}, about "
                          f"{arrtool.plural_days(_int(c['searches']), now_ or 5)} at {now_ or 5:,} a day"
                          if _int(c.get("searches")) else "") + "</li>"
                       for c in sorted({c["under"]: c for c in cs}.values(), key=lambda c: c["under"]))
        out.append(f"<label><input type=number name='os_{_e(n)}' min=-{arrtool.OWN_SCORE_LIMIT} "
                   f"max={arrtool.OWN_SCORE_LIMIT} class=pace value='{_e(val)}' "
                   f"aria-label='{_e(n)}: search files that score under'> <span>{_e(n)}: score under</span></label>"
                   "<div class='mut fhelp'>" + (
                       f"<ul class=alist>{said}</ul>" if said else
                       f"Not counted: {_e(str(v['error'])[:160])}" if v.get("error") else
                       "The next search report counts its files.") + "</div>")
    dval = str(typed.get("ln_own_score", "")) if typed else "" if not now_ else str(now_)
    out.append(f"<label><input type=number name=ln_own_score min=0 max={arrtool.SWEEP_LANE_MAX} class=pace "
               f"value='{_e(dval)}'{default_placeholder(0)} aria-label='Your own scores: searches a day'> "
               "searches a day</label><div class='mut fhelp'>Blank or 0: off."
               " <a href='/search#own-scores'>See the files and why some are held</a></div></div>")
    return "".join(out)


# 1.0.7: "Use recommended" on the upgrade search's row: each fix lane's searches a day from what it would search now
# (the search report's fix lanes), capped; staged into the form only (the owner saves; turning one on asks first)
LANE_RECOMMENDED_CAP = {"language": 10, "hdr": 5, "badfile": 5}
LANES_RECOMMENDED_Q = "recommended"
NO_4K_WORDS = "no Managed 4K library: it would never search"


def managed_4k(cfg):
    """whether a Managed library (tiered or add-on, not read only or archived) is a 4K one ("uhd": true or the 4K
    pack): the only place the 4K HDR fix search can search"""
    for n, c in ((cfg or {}).get("instances") or {}).items() if isinstance((cfg or {}).get("instances"), dict) else ():
        if str(n).startswith("_") or not isinstance(c, dict) or c.get("archived"):
            continue
        if c.get("mode") in ("tiered", "addon") and (c.get("uhd") is True or c.get("pack") == "uhd"):
            return True
    return False


def lanes_recommended(search_rep, cfg):
    """{lane: searches a day} from the search report's fix lanes (what each would search now), each capped by
    LANE_RECOMMENDED_CAP; 0 when it would search nothing, and for 4K HDR without a Managed 4K library. {} when the
    report has no fix lanes yet"""
    fx = (search_rep or {}).get("fix_lanes") if isinstance(search_rep, dict) else None
    if not isinstance(fx, dict) or fx.get("error") or not any(isinstance(fx.get(L), dict) for L in SWEEP_FIX_LANES):
        return {}
    out = {}
    for L in SWEEP_FIX_LANES:
        n = _int((fx.get(L) or {}).get("targets")) if isinstance(fx.get(L), dict) else 0
        out[L] = 0 if L == "hdr" and not managed_4k(cfg) else min(max(n, 0), LANE_RECOMMENDED_CAP[L])
    return out


def lanes_recommended_words(rec):
    """Use recommended's values in words, one lane each, as a list: ["Wrong audio language: 2 a day", "4K HDR fix: off"]
    (the page shows them one a line)"""
    return list(f"{sweep_lane_words(L)}: " + (f"{_int(rec.get(L)):,} a day" if _int(rec.get(L)) else "off")
                for L in SWEEP_FIX_LANES)


def sweep_lanes_cell(sw, typed=None, lanes=None):
    """1.0.5: the upgrade search's row: a field per fix lane, searches a day (blank or 0: off), each with what it
    searches; the link goes to the kinds on Upgrade search. lanes (1.0.7): {"rec": lanes_recommended, "use": whether
    to fill them in, "no4k": no Managed 4K library} for Use recommended and the grayed 4K HDR lane"""
    sw = sw if isinstance(sw, dict) else {}
    lanes = lanes if isinstance(lanes, dict) else {}
    rec = lanes.get("rec") if isinstance(lanes.get("rec"), dict) else {}
    use = bool(rec) and lanes.get("use") and not typed
    out = ["<input type=hidden name=ln_shown value=1><b class=pacehd>Fix searches</b><div class='mut fhelp lanehd'>"
           f"Searches a day each (blank or 0: off, at most {arrtool.SWEEP_LANE_MAX:,}):</div>"]
    if use:
        out.append("<div class='fhelp note' role=status>Filled in with the recommended searches a day: press Save "
                   "schedule… to keep them (turning a fix search on asks first). "
                   "<a href='/settings?tab=schedule&amp;lanes=saved#job-sweep-pace'>Put back what is saved</a></div>")
    for L in SWEEP_FIX_LANES:
        now_ = sweep_lane_now(sw, L)
        val = (str(typed.get(f"ln_{L}", "")) if typed else
               (str(rec[L]) if rec.get(L) else "") if use and now_ is not None else ("" if not now_ else str(now_)))
        what = SWEEP_LANE_WHAT[L].split(". ")[0]       # the kind itself, without the sentence after it
        nolim = (" Now: no daily limit (<code>null</code> in the config file). Blank keeps it."
                 if now_ is None and not typed else "")
        # 1.0.7: no Managed 4K library: the 4K HDR lane would never search. Grayed while it is off (a disabled field
        # sends nothing, which is off: no change); one turned on keeps its field, with the words
        gray = L == "hdr" and lanes.get("no4k") and now_ == 0 and not (typed and typed.get(f"ln_{L}"))
        out.append(f"<label{' class=off' if gray else ''}><input type=number name=ln_{L} min=0 "
                   f"max={arrtool.SWEEP_LANE_MAX} class=pace value='{'' if gray else _e(val)}'"
                   f"{default_placeholder(0)}{' disabled' if gray else ''} "
                   f"aria-label='{_e(sweep_lane_words(L))}: searches a day'> {_e(sweep_lane_words(L))}</label>"
                   f"<div class='mut fhelp'>Searches {_e(what)}.{nolim}"
                   + (f" <span class=warn>{_e(NO_4K_WORDS)}.</span>" if L == "hdr" and lanes.get("no4k") else "")
                   + "</div>")
    if rec and not use:
        out.append(f"<div class='mut fhelp'><a class='btn small' href='/settings?tab=schedule&amp;lanes="
                   f"{LANES_RECOMMENDED_Q}#job-sweep-pace'>Use recommended</a> Fills in what each would search now "
                   "(Upgrade search → Fix searches):<ul class=alist>"
                   + "".join(f"<li>{_e(x)}</li>" for x in lanes_recommended_words(rec))
                   + "</ul>Nothing is saved until you press Save schedule…</div>")
    out.append(f"<div class='mut fhelp'>{_e(SCHED_LANES_WORDS)} <a href='/search#lanes'>See the kinds</a></div>")
    return "".join(out)


SWEEP_PACE_WORDS = {"batch": "titles a batch", "max_searches_per_day": "searches a day"}
# the pace fields' defaults, their gray placeholders (the sweep's own: batch 5, pause 900 s, no daily limit)
SWEEP_PACE_DEFAULTS = {"batch": 5, "pause_min": 15, "max_searches_per_day": "no limit",
                       "root_free_margin_gb": arrtool.ROOT_FREE_MARGIN_GB, "extra_searches_per_day": arrtool.EXTRA_SEARCHES}


def _minutes(sec):
    """seconds as the minutes the Schedule field shows ("15", "2.5"), "" when not set"""
    return format(round(sec / 60, 2), "g") if isinstance(sec, (int, float)) and not isinstance(sec, bool) else ""


def sweep_pace_cell(sw, typed=None, lanes=None, libs=None, strays=(), going=None):
    """Schedule's upgrade-search row: its quiet hours and pace, in the normal schedule save. typed: a refused save's
    values (6.F3), shown instead of the saved ones. Every field one width (class pace), the field first, so they line
    up on a phone too (6.F12). going: Service.sweep_progress' counts, for how long the daily numbers take"""
    sw = sw if isinstance(sw, dict) else {}
    going = going if isinstance(going, dict) else {}
    typed = typed if isinstance(typed, dict) else None

    pause_m = sw["pause"] / 60 if is_number(sw.get("pause")) else None

    def tv(key, saved):
        return str(typed.get(key, "")) if typed else saved
    return ("<div class=pacegrid><div class=pacecol><input type=hidden name=sw_shown value=1><b class=pacehd>Pace</b>"
            # 1.0.5: each number field's default is its gray placeholder ("5 (default)"); quiet hours' blank is a line
            f"<label><input name=sw_quiet class=pace value='{_e(tv('sw_quiet', sw.get('quiet_hours') or ''))}' "
            "aria-label='upgrade search quiet hours'> quiet hours</label>"
            f"<label><input type=number name=sw_batch{number_limits(1, 50, sw.get('batch'))} class=pace "
            f"value='{_e(tv('sw_batch', sw.get('batch', '')))}'{default_placeholder(SWEEP_PACE_DEFAULTS['batch'])} "
            "aria-label='titles a batch'> titles a batch</label>"
            f"<label><input type=number name=sw_pause_min{number_limits(1, 1440, pause_m, ' step=any')} class=pace "
            f"value='{_e(tv('sw_pause_min', _minutes(sw.get('pause'))))}'"
            f"{default_placeholder(SWEEP_PACE_DEFAULTS['pause_min'])} "
            "aria-label='minutes between batches'> min between batches</label>"
            f"<label><input type=number name=sw_max_searches_per_day"
            f"{number_limits(0, 5000, sw.get('max_searches_per_day'))} class=pace "
            f"value='{_e(tv('sw_max_searches_per_day', sw.get('max_searches_per_day') or ''))}'"
            f"{default_placeholder(SWEEP_PACE_DEFAULTS['max_searches_per_day'])} "
            "aria-label='searches a day'> searches a day</label>"
            "<div class='mut fhelp'>Quiet hours: two times like 23:00-07:00. Blank: no quiet hours.<br>"
            f"Searches a day is a ceiling on top of the pace: the pace above allows up to {sweep_day_ceiling(sw)} "
            "searches a day.<br>Set a lower number when your indexers have a daily API limit (each title searches "
            "every indexer of its library).</div>"
            f"<label><input type=number name=sw_extra_searches_per_day"
            f"{number_limits(0, arrtool.EXTRA_SEARCHES, sw.get('extra_searches_per_day'))} class=pace "
            f"value='{_e(tv('sw_extra_searches_per_day', '' if sw.get('extra_searches_per_day') is None else sw['extra_searches_per_day']))}'"
            f"{default_placeholder(arrtool.EXTRA_SEARCHES)} aria-label='extra searches a day'> extra searches a day</label>"
            "<div class='mut fhelp'>Missing and Cutoff unmet search 2 titles a day each. When both are done and no other kind has a "
            "title to search now, they share up to this many searches more. 0: none. A daily number of your own (the config file) stays "
            "their limit, and quiet hours, the limits above and every pause hold for these searches too."
            + (f"<br>{sweep_extra_words(going['extra'])}" if going.get("extra") else "")
            + (f"<br>Without extra searches: {'.<br>'.join(sweep_finish_words(going))}." if going.get("kinds") else "") + "</div>"
            f"<label><input type=number name=sw_max_gb_per_week{number_limits(0, arrtool.WEEK_GB_MAX, sw.get('max_gb_per_week'))} "
            f"class=pace value='{_e(tv('sw_max_gb_per_week', sw.get('max_gb_per_week') or ''))}'{default_placeholder('no limit')} "
            "aria-label='GB a week'> GB a week</label>"
            "<div class='mut fhelp'>The search waits while searches grabbed this much or more in the last 7 days, your own searches "
            "too. New releases Radarr and Sonarr grab by themselves (RSS) don't count. A size is known only after a grab, so one batch "
            "can go over it.</div>"
            f"<label><input type=number name=sw_root_free_margin_gb"
            f"{number_limits(*SWEEP_PACE[2][1:3], sw.get('root_free_margin_gb'))} class=pace "
            f"value='{_e(tv('sw_root_free_margin_gb', sw.get('root_free_margin_gb', '')))}'"
            f"{default_placeholder(SWEEP_PACE_DEFAULTS['root_free_margin_gb'])} "
            "aria-label='GB to keep free'> GB to keep free</label>"
            "<div class='mut fhelp'>" + ("The search waits while a library's disk has less free than this, on top of "
                                         "Radarr's or Sonarr's own minimum." if sw.get("root_free_guard", True) else
                                         "Not used now: the config file turns this check off "
                                         "(<code>sweep.root_free_guard</code>).") + "</div>"
            + sweep_skip_file_only_field(sw, typed) + sweep_wait_watching_field(sw, typed)
            + sweep_first_field(sw, libs, typed) + sweep_holds_field(sw, libs, typed, strays) + "</div><div class=pacecol>"
            + own_score_cell(sw, typed, (lanes or {}).get("own_libs"), (lanes or {}).get("counts"))
            + sweep_lanes_cell(sw, typed, lanes) + "</div></div>")


# 1.0.10: sweep.skip_file_only on the upgrade search's row, a tick saved with the schedule (an amber confirm, the
# owner's call: it changes what the upgrade search does, as the other sweep switches). The owner ticks it; an agent never does (AGENTS.md rule 8)
SKIP_FILE_ONLY_WORDS = (
    "Ticked, the upgrade search skips a title the last audit found scored down by a format only a stored file can "
    "carry (often your own format, such as one for MP4 files): the same release would carry the same penalty, so searching "
    "again only loops. It uses the audit's list as it is. Run audit to refresh it. Unticked, those titles are "
    "searched as before from the next run. To end the loop for good, lower or remove that format's score.")


def sweep_skip_file_only_field(sw, typed=None):
    """the tick for sweep.skip_file_only (off unless set), with what it does"""
    sw = sw if isinstance(sw, dict) else {}
    on = ("sw_skip_file_only" in typed) if typed else sw.get("skip_file_only") is True
    return ("<input type=hidden name=sw_fo_shown value=1><label><input type=checkbox class=sw name=sw_skip_file_only"
            f"{' checked' if on else ''}> <span>skip titles a search can't fix (scored down by a file-only format)</span></label>"
            + field_help(SKIP_FILE_ONLY_WORDS, block=True))


def sweep_wait_watching_field(sw, typed=None):
    """the tick for sweep.wait_while_watching (off unless set), with what it does"""
    on = ("sw_wait_while_watching" in typed) if typed else (sw if isinstance(sw, dict) else {}).get("wait_while_watching") is True
    return ("<input type=hidden name=sw_ww_shown value=1><label><input type=checkbox class=sw name=sw_wait_while_watching"
            f"{' checked' if on else ''}> <span>wait while people are watching</span></label>"
            + field_help("Ticked, the upgrade search and the integrity scan wait while Plex, Jellyfin or Emby plays a movie or an "
                         "episode. Paused and music don't count. After 4 hours the search goes on anyway, and the scan waits for "
                         "at most half of its time. A media server that doesn't answer holds nothing.", block=True))


def sweep_day_ceiling(sw):
    """the most searches a day the saved pace allows: titles a batch x batches an hour x hours outside quiet
    hours, and no more than max_searches_per_hour an hour (defaults: 5, 15 min, no quiet hours -> 480)"""
    sw = sw if isinstance(sw, dict) else {}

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
        quiet = (b - a) if a <= b else (1440 - a + b)
    return int(per_hour * (1440 - quiet) / 60)


def sweep_pace(sw):
    """1.2.10 (M5-2): what limits the upgrade search, for sweep_finish: "turns" (titles a day its batches and pauses
    allow), "searches" (a day, by its two total limits; None: no limit), "limit" (the total limit that holds, in words),
    "caps" ({kind: titles a day, None: no limit}) and "recheck" (days until a title comes up again)"""
    sw = sw if isinstance(sw, dict) else {}
    day, hour = (_int(sw.get(k)) for k in ("max_searches_per_day", "max_searches_per_hour"))
    # its open hours x the hourly limit: the ceiling of a pace nothing else limits
    by_hour = sweep_day_ceiling(dict(sw, batch=10 ** 6, pause=1)) if hour > 0 else None
    said = [(n, w) for n, w in ((day if day > 0 else None, f"{plural(day, 'search', 'searches')} a day"),
                                (by_hour, f"{plural(hour, 'search', 'searches')} an hour")) if n is not None]
    n, w = min(said) if said else (None, "")
    return {"turns": sweep_day_ceiling(dict(sw, max_searches_per_hour=None)), "searches": n, "limit": w,
            "caps": arrtool.sweep_lanes(sw), "recheck": max(1, _int(sw.get("recheck_days", 30)))}


def set_library_mode(c, n, mode, lad, pack=None):
    """a library's mode in a config: read only (protect), language guards only (addon: no ladder of its own),
    managed (tiered, with its ladder), or Managed (4K) / Managed (anime) (addon with the uhd or anime pack). A Settings
    save of the first-start config, the setup wizard's Save and a staged mode change (Changes) all go through here"""
    i = c["instances"][n]
    was, prev_pack = i.get("mode"), i.get("pack")
    i["mode"] = mode
    if mode == "protect" and was != "protect":
        i.pop("rename", None)              # 1.3.0: joined on the Naming fix; as Read only, Renames is its own red confirm
    if lad:
        i["ladder"] = lad
    elif i.get("mode") in ("protect", "addon"):
        i.pop("ladder", None)
    if mode == "addon" and pack:
        i["pack"] = pack
        if pack == "uhd" and "features" not in i:
            # the 4K template's (config/examples/extra-libraries.json): every 1080p language guard, codes included
            i["features"] = collections.OrderedDict([("language_blocks", True)])
    else:
        i.pop("pack", None)
    if mode == "tiered" and "features" not in i:
        # a library seeded bare by an older first start: the example's features, not the minimum (a 4K one
        # without the variants, an anime one without the language guards and codec rules)
        for k, val in managed_defaults(c, n).items():
            i.setdefault(k, val)
    elif (mode, pack) in (("tiered", None), ("addon", None)) and (was, prev_pack) != (mode, pack):
        # an anime library turned Managed or Language guards only: dual audio and Hi10P (x264 10-bit) are what
        # anime releases are (anime_features, the rule the first start and the wizard use)
        # 1.1.2 (R12-04): only when the features block is made here (the library's first time Managed). A block
        # kept from before (Managed → Read only → Managed) holds the owner's own choice: never reset
        if _wiz_anime(n) and "features" not in i:
            i["features"] = collections.OrderedDict()
            anime_features(n, i["features"])


# the per-title copies a Managed library may take, as Settings → Libraries ticks them (Lossless is the wizard's)
VARIANT_BOXES = ("Keep", "Efficient")


def variants_settable(n, i):
    """-> "" when Settings → Libraries may tick Keep / Efficient for library n (a config block, or settings_view's
    modes entry), else why not, in words. Managed (tiered) and not 4K only: arrtool builds no variant profile for a
    Language guards only or pack library, a Read only one is never written, and a 4K library gets no copies"""
    i = i if isinstance(i, dict) else {}
    # 1.F20: a 4K library first, whatever its mode: Managed (4K) never gets copies either, so "for a Managed library
    # only" would promise what switching can't give
    if i.get("is_4k") if "is_4k" in i else library_is_4k(n, i):
        return "Per-title copies (Keep, Efficient): none on a 4K library."
    if i.get("mode") == "protect":
        return "Per-title copies (Keep, Efficient): for a Managed library only."
    if i.get("mode") == "addon":
        return "Per-title copies (Keep, Efficient): none here. This type builds no copy of a profile."
    if i.get("mode") != "tiered":
        return "Per-title copies (Keep, Efficient): set in the config file for this type."
    if not i.get("features_ok", isinstance(i.get("features", {}), dict)):
        return "Per-title copies: its features block is changed in the file only."
    return ""


def small_files_select(n, m):
    """a Libraries row's "Files:" select (staged on Changes, never saved at once), or "" """
    s = m.get("small_files")
    if not s:
        return ""
    cur = s.get("staged") or s["value"]
    off = bool(s["why"]) and cur != "smallest"
    opts = "".join(f"<option value={k}{' selected' if k == cur else ''}{' disabled' if k == 'smallest' and off else ''}>"
                   f"{_e(w)}</option>" for k, w in SMALL_FILES_NAMES.items())
    out = (f"<div class=vkrow><label>Files: <select name='files_{_e(n)}' aria-label='{_e(n)} files'>{opts}</select>"
           "</label></div>")
    if s.get("staged"):
        out += ("<div><a class='pill p-run' href='/changes'>staged on Changes</a> <span class=mut>now "
                f"{_e(SMALL_FILES_NAMES[s['value']])}</span></div>")
    elif off:
        out += f"<div class='mut fhelp'>{_e(s['why'])}</div>"
    elif cur == "smallest":
        out += ("<div class='mut fhelp'>" + _e(small_files_floor_words()) + " See it on <a class=nw href='/profiles'>Profiles</a>, "
                "and the order on the <a class=nw href='/ladder'>Ladder</a>.</div>")
    return out


def variant_boxes(n, m):
    """a Libraries row's "Per-title copies: [ ] Keep [ ] Efficient" (saved into features.variants, used at the next
    plan), or why it has none"""
    why = variants_settable(n, m)
    if why:
        return f"<div class='mut fhelp'>{_e(why)}</div>"
    have = m.get("variants") or []
    # F17 (1.0.8): an on/off choice is a switch, as language guards is (tick boxes are for picking from a list)
    boxes = "".join(f"<label class=nw><input type=checkbox name='vk~{_e(n)}~{k}' value='{_e(v)}' class=sw aria-label='{_e(v)}: {_e(n)}'"
                    f"{' checked' if v in have else ''}> {_e(v)}</label> " for k, v in enumerate(VARIANT_BOXES))
    # 5.15: Lossless has no tick box here (the setup wizard's What you want step sets it); said when it is on, so its copy in
    # the profiles list has a choice it belongs to
    ll = ("<span class='mut fhelp'>Lossless copy: on (set in the setup wizard's What you want step).</span>"
          if "Lossless" in have else "")
    # 1.1.2 (backlog 45): which titles sit in each copy, and moving them, is on Titles by style
    which = (f" <a class=nw href='{_e(page_url(STYLES_PATH, lib=n))}'>Which titles are in each</a>"
             if have else "")
    return (f"<div class=vkrow><input type=hidden name='vkshown~{_e(n)}' value=1><span>Per-title copies:</span> {boxes}{ll}{which}</div>"
            + small_files_select(n, m))


