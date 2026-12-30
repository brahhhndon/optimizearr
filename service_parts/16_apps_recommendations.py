# ================================================================= Apps → Recommendations (1.0.9, backlog item 9)
# Other tools that do one of Optimizearr's jobs, recognized from local data only, against the curated REC_TOOLS list:
# each arr's connections and lists (the arr-settings snapshot, no secret kept), Look for apps' folders and addresses
# (APPS_SEEN_FILE), and the warnings the queue and Check for edits already wrote. Never a network lookup, never a
# write to another app: each card says what to turn off there, in that app's own settings. "This is mine, stop
# telling me" hides one (the page's own state, as To fix's Hide; journaled).
REC_APPS_HREF = "/apps#recommendations"
REC_POST = "/apps/recommendation"
REC_ID_PREFIX = "rec:"                 # a hidden recommendation in the service's ignored map (never a To fix row id)
APPS_SEEN_FILE = "apps-seen.json"      # Look for apps' other apps (DETECT_HELPERS), kept past DISCOVER_TTL
REC_GUIDE = REPO_URL + "/blob/main/docs/switching.md"


def rec_line(text, href=None, words="See Apps → Recommendations"):
    """the one way a warning with an outside cause says what to do: a labeled Recommendation line (never amber
    prose), with a link to Apps → Recommendations when another tool may be the cause"""
    return (f"<div class=recnote><b>Recommendation:</b> {_e(text)}"
            + (f" <a href='{_e(href)}'>{_e(words)}</a>" if href else "") + "</div>")


# the warnings an outside tool can cause, as the page that shows them names them
REC_WARNINGS = {
    "marked-failed": ("Queue → Titles in a grab loop: “marked failed … by another tool or by hand”", "/queue#q-grab-loops"),
    "left-queue": ("Queue → Titles in a grab loop: “left the queue with no import and no failure recorded”",
                   "/queue#q-grab-loops"),
    "double-search": ("Indexers: daily limits run out sooner (two tools search the same titles)", "/indexers"),
    "format-drift": ("To fix → Check for edits: “another tool is probably writing this library”", "/fix?area=drift"),
}
# what each kind of tool overlaps here: Optimizearr's part, the warnings it can cause, what turning it off changes,
# and the other way round (turn Optimizearr's part off instead)
REC_ROLES = {
    "queue": {"part": "queue cleaning", "warns": ("marked-failed", "left-queue"),
              "change": "Only one tool removes stuck downloads. Grab loops then name one cause, and each removal's "
                        "reason shows on Queue.",
              "instead": ("Or keep it, and turn Optimizearr's queue cleaning off",
                          schedule_url("queue-clean"))},
    "search": {"part": "upgrade search", "warns": ("double-search",),
               "change": "Each title is searched by one tool, once. Your indexers' daily limits last longer.",
               "instead": ("Or keep it, and turn Optimizearr's upgrade search off",
                           schedule_url("sweep"))},
    "formats": {"part": "Managed libraries (formats, scores and naming)", "warns": ("format-drift",),
                "change": "Formats, scores and naming stay as the plan set them. Check for edits stops finding the "
                          "same change coming back.",
                "instead": ("Or keep it, and set those libraries to Read only here", "/settings?tab=libraries")},
    "torrents": {"part": "torrent removals, tags and categories", "warns": ("left-queue",),
                 "change": "Only one tool removes or moves torrents. A download no longer leaves the queue with no "
                           "reason recorded.",
                 "instead": ("Or keep it, and leave Optimizearr's torrent changes off", "/settings?tab=schedule")},
}
# a card's part of Optimizearr that is off already: said instead of an "Or keep it, and turn … off" link
REC_OFF_WORDS = {"queue": "Optimizearr's queue cleaning is already off here.",
                 "search": "Optimizearr's upgrade search is already off here.",
                 "formats": "No library is Managed here, so Optimizearr changes no formats, scores or naming.",
                 "torrents": "Optimizearr's torrent changes are already off here."}
# the curated list: key (Look for apps' DETECT_HELPERS key where it has one), name, a pattern for folder, connection
# and address names, roles, what it is, how to turn the overlapping part off in that app, the switching guide's
# section. evidence_only: shown only while a warning it can cause is seen (Notifiarr is mostly notifications)
REC_TOOLS = collections.OrderedDict([
    ("huntarr", {"name": "Huntarr", "rx": r"huntarr", "roles": ("search", "queue"), "guide": "huntarr-newtarr-neutarr",
                 "what": "An upgrade searcher for missing and cutoff-unmet titles. Some versions also remove stalled "
                         "downloads.",
                 "how": "Stop its container, or turn off its instances for the libraries Optimizearr searches (and "
                        "its stalled-download removal, if on).",
                 "note": "Its repository was taken down in February 2026 after a security review. If you ran it, "
                         "rotate the API key of every app it held."}),
    ("newtarr", {"name": "NewtArr or NeutArr", "rx": r"newtarr|neutarr", "roles": ("search",),
                 "guide": "huntarr-newtarr-neutarr", "what": "An upgrade searcher (a Huntarr fork).",
                 "how": "Stop its container, or turn off its instances for the libraries Optimizearr searches."}),
    ("houndarr", {"name": "Houndarr", "rx": r"houndarr", "roles": ("search",), "guide": "houndarr",
                  "what": "An upgrade searcher with a web UI.",
                  "how": "Turn off Houndarr's instances for the libraries Optimizearr searches."}),
    ("nudgarr", {"name": "Nudgarr", "rx": r"nudgarr", "roles": ("search",), "guide": "nudgarr",
                 "what": "An upgrade searcher with a web UI.",
                 "how": "Turn off Nudgarr's searches for the libraries Optimizearr searches."}),
    ("rangarr", {"name": "Rangarr", "rx": r"rangarr", "roles": ("search",), "guide": "rangarr",
                 "what": "A small upgrade searcher set in one YAML file.", "how": "Stop its container."}),
    ("upgradinatorr", {"name": "Upgradinatorr", "rx": r"upgradinatorr", "roles": ("search",), "guide": "upgradinatorr",
                       "what": "A script that searches a few titles each run and tags them.",
                       "how": "Turn off its scheduled task."}),
    ("cleanuparr", {"name": "Cleanuparr", "rx": r"cleanuparr", "roles": ("queue", "search"), "guide": "cleanuparr",
                    "what": "A queue cleaner: it removes stalled, failed and malware downloads. Its Seeker searches "
                            "for upgrades.",
                    "how": "Turn off its Queue Cleaner, Malware Blocker, Download Cleaner and Seeker."}),
    ("decluttarr", {"name": "Decluttarr", "rx": r"decluttarr", "roles": ("queue", "search"), "guide": "decluttarr",
                    "what": "A queue cleaner set in one config file. It can search for missing and cutoff-unmet "
                            "titles too.",
                    "how": "Stop its container, or turn off its remove_* jobs (and search_missing, "
                           "search_unmet_cutoff if on) in its config.yaml."}),
    ("swaparr", {"name": "Swaparr", "rx": r"swaparr", "roles": ("queue",), "guide": "swaparr",
                 "what": "A small queue cleaner, one container per Radarr or Sonarr.",
                 "how": "Stop every Swaparr container (there is one per Radarr or Sonarr)."}),
    ("qbitrr", {"name": "qBitrr", "rx": r"qbitrr", "roles": ("queue", "search", "torrents"), "guide": "qbitrr",
                "what": "One process for qBittorrent, Radarr and Sonarr: stalled downloads, searches and seeding.",
                "how": "Turn off qBitrr's queue handling and searches for the libraries Optimizearr cleans and "
                       "searches."}),
    ("qbit_manage", {"name": "qbit_manage", "rx": r"qbit[_-]?manage", "roles": ("torrents",), "guide": "qbit_manage",
                     "what": "A qBittorrent manager: tags, categories, share limits and removals.",
                     "how": "Turn off its rem_unregistered, tag_nohardlinks, cat_change and tagging commands. Its "
                            "share limits can stay."}),
    ("recyclarr", {"name": "Recyclarr", "rx": r"recyclarr", "roles": ("formats",), "guide": "recyclarr--configarr",
                   "what": "Syncs TRaSH Guides formats, scores, quality sizes and naming into Radarr and Sonarr on a schedule.",
                   "how": "Take each Managed library out of Recyclarr's config, or stop its schedule."}),
    ("configarr", {"name": "Configarr", "rx": r"configarr", "roles": ("formats",), "guide": "recyclarr--configarr",
                   "what": "Syncs TRaSH Guides formats, scores and naming into Radarr and Sonarr on a schedule.",
                   "how": "Take each Managed library out of Configarr's config, or stop its schedule."}),
    ("profilarr", {"name": "Profilarr", "rx": r"profilarr", "roles": ("formats",), "guide": "profilarr",
                   "what": "Syncs formats and quality profiles from its own database.",
                   "how": "Stop Profilarr syncing the profiles Optimizearr scores (the profiles named for each "
                          "library under Settings → Libraries)."}),
    ("notifiarr", {"name": "Notifiarr", "rx": r"notifiarr", "roles": ("formats",), "guide": "", "evidence_only": True,
                   "what": "Notifications and monitoring. Its TRaSH sync (Patron only) syncs formats and profiles too.",
                   "how": "Turn off its TRaSH Guides sync for the Managed libraries. Its notifications can stay."}),
])
# a warning seen with no tool recognized for it: the generic card, in the same shape
REC_UNKNOWN = collections.OrderedDict([
    # (1.0.9 review, M3) either grab-loop warning: Queue's Recommendation line links here for both
    ("other-queue", {"name": "Something else removes downloads", "roles": ("queue",),
                     "on": ("marked-failed", "left-queue"),
                     "what": "Radarr or Sonarr says a download was marked failed through its API, or left its queue "
                             "with no import, and Optimizearr didn't do it. It may be a queue cleaner this page "
                             "doesn't recognize, a script, a download client removing it, or someone pressing Remove "
                             "in Radarr/Sonarr's own Queue.",
                     "how": "If you run another queue cleaner (Cleanuparr, Decluttarr, Swaparr, qBitrr, Huntarr), "
                            "turn its removals off there.", "guide": ""}),
    ("other-formats", {"name": "Something else changes formats or scores", "roles": ("formats",), "on": ("format-drift",),
                       "what": "Check for edits found the same format or score change coming back after it was "
                               "fixed. Another tool probably syncs these libraries.",
                       "how": "If you run Recyclarr, Configarr, Profilarr or Notifiarr's TRaSH sync, take these "
                              "libraries out of it.", "guide": ""}),
])
REC_KEYS = frozenset(REC_TOOLS) | frozenset(REC_UNKNOWN)
REC_KEY_RX = re.compile(r"^[a-z0-9_-]{1,40}\Z")
_REC_LIB_RX = re.compile(r"^[A-Za-z0-9_.-]{1,100}\Z")
# the arr-settings sections whose records may name another tool, and the page that lists them in the arr
REC_SNAP_SECTIONS = (("notifications", "connection", "Settings → Connect"),
                     ("import_lists", "import list", "Settings → Import Lists"),
                     ("download_clients", "download client", "Settings → Download Clients"))
_REC_TOOL_RX = {k: re.compile(t["rx"], re.I) for k, t in REC_TOOLS.items()}


DRIFT_WRITER_RX = re.compile(r"([A-Za-z0-9_.-]{1,100}): another tool is probably writing")


def rec_evidence(queue_rep, drift_summary=""):
    """the warnings already written that an outside tool can cause -> {warning id: {library: count}}, from the queue
    report's grab loops (why each grab left the queue) and Check for edits' last summary"""
    out = {"marked-failed": collections.Counter(), "left-queue": collections.Counter(),
           "format-drift": collections.Counter()}
    for x in (queue_rep or {}).get("grab_loops") or [] if isinstance(queue_rep, dict) else []:
        if not isinstance(x, dict):
            continue
        lib = str(x.get("instance") or "?")[:100]
        for w in x.get("why") or [] if isinstance(x.get("why"), list) else []:
            if not isinstance(w, (list, tuple)) or len(w) != 2:
                continue
            if "by another tool or by hand" in str(w[0]):
                out["marked-failed"][lib] += _int(w[1])
            elif str(w[0]).startswith("left the queue with no import"):
                out["left-queue"][lib] += _int(w[1])
    for lib in DRIFT_WRITER_RX.findall(str(drift_summary or "")):
        out["format-drift"][lib] += 1
    return {k: dict(v) for k, v in out.items() if v}


REC_NOW = datetime.timedelta(days=1)       # a loss this recent is "seen now"


def rec_last(queue_rep):
    """1.1.3 (APPS-5): when each grab-loop warning last happened, as far as the report says: {warning id: {"last": local
    time, "together": how many left in the same check}}. Nothing for one the report has no time for"""
    out = {}
    for x in (queue_rep or {}).get("grab_loops") or [] if isinstance(queue_rep, dict) else []:
        last = x.get("last") if isinstance(x, dict) and isinstance(x.get("last"), dict) else {}
        for w in x.get("why") or [] if isinstance(x, dict) and isinstance(x.get("why"), list) else []:
            t = str(w[0]) if isinstance(w, (list, tuple)) and len(w) == 2 else ""
            wid = "marked-failed" if "by another tool or by hand" in t else \
                "left-queue" if t.startswith("left the queue with no import") else ""
            if not wid:
                continue
            o, d = out.setdefault(wid, {"last": None, "together": 0, "all": True}), local_dt(last.get(t))
            if d is None:
                o["all"] = False                  # one with no time could be the last: then nothing is said
            elif o["last"] is None or d > o["last"]:
                o["last"], o["together"] = d, _int(x.get("together"))
    return {k: v for k, v in out.items() if v.pop("all") and v["last"]}


def rec_seen_words(wid, by_lib, days=7, last=None, now=None):
    """one warning's evidence in words: "seen now: 5 grabs in sonarr, 3 in radarr (last 7 days)" when it
    happened in the last day; else when it last happened (last: rec_last's) and when it drops off. No time known:
    only that it is from the last days"""
    libs = sorted(by_lib.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    if wid == "format-drift":
        return "seen now in " + ", ".join(n for n, _ in libs)
    parts = [f"{plural(c, 'grab')} in {n}" if i == 0 else f"{_int(c)} in {n}" for i, (n, c) in enumerate(libs)]
    what, now = ", ".join(parts), now or datetime.datetime.now()
    if not last:
        return f"in the last {plural(days, 'day')}: {what}"
    more = (f". {last['together']} downloads left at the same time then, so it may have been one clear-out"
            if last.get("together") and wid == "left-queue" else "")
    if now - last["last"] <= REC_NOW:
        return f"seen now: {what} (last {plural(days, 'day')}){more}"
    return (f"last seen {short_when(last['last'], now)}: {what}{more}. If it doesn't happen again, this goes away by "
            f"{day_text(last['last'] + datetime.timedelta(days=days), now)}")


def rec_found(snaps, seen):
    """{tool key: [how it was found, in words]} from local data only: each arr's connections, import lists and
    download clients (snaps: {library: its arr-settings snapshot}), and Look for apps' folders and addresses (seen:
    APPS_SEEN_FILE's {"helpers": [...]})"""
    found = collections.defaultdict(list)

    def add(k, words):
        if words not in found[k] and len(found[k]) < 6:
            found[k].append(words)
    for lib, snap in sorted((snaps or {}).items()):
        secs = snap.get("sections") if isinstance(snap, dict) and isinstance(snap.get("sections"), dict) else {}
        for sec, kind, where in REC_SNAP_SECTIONS:
            recs = secs.get(sec) if isinstance(secs.get(sec), dict) else {}
            for r in recs.values():
                if not isinstance(r, dict):
                    continue
                f_ = r.get("fields") if isinstance(r.get("fields"), dict) else {}
                texts = [str(x) for x in (r.get("name"), r.get("implementation"), r.get("host"), f_.get("url"),
                                          f_.get("host"), f_.get("baseUrl")) if isinstance(x, str)]
                for k, rx in _REC_TOOL_RX.items():
                    if any(rx.search(t) for t in texts):
                        add(k, f"a {kind} named “{str(r.get('name') or '?')[:60]}” in {lib} ({where})")
    for h in (seen or {}).get("helpers") or [] if isinstance(seen, dict) else []:
        if not isinstance(h, dict) or h.get("key") not in REC_TOOLS:
            continue
        for x in h.get("found") or [] if isinstance(h.get("found"), list) else []:
            if isinstance(x, dict) and x.get("address"):
                add(h["key"], f"it answered at {str(x['address'])[:80]} (Look for apps)")
        for f in h.get("folders") or [] if isinstance(h.get("folders"), list) else []:
            add(h["key"], f"a folder named {str(f)[:60]} in appdata (Look for apps)")
    return dict(found)


def rec_parts_on(cfg, libs):
    """{role: True when Optimizearr's own part of it is on}, from the config: queue cleaning's removals, the upgrade
    search, a Managed library, the torrent jobs' writes"""
    cfg = cfg if isinstance(cfg, dict) else {}
    jobs = ((cfg.get("service") or {}).get("jobs") or {}) if isinstance(cfg.get("service"), dict) else {}
    jobs = jobs if isinstance(jobs, dict) else {}

    def writes(n):
        try:
            return job_write_state(n, cfg)[0] is True
        except Exception:                     # noqa: BLE001  an odd config: not on
            return False
    q = writes("queue-clean")
    mine = [c for n, c in (libs or {}).items() if isinstance(c, dict) and c.get("app") in ("radarr", "sonarr")
            and c.get("mode") != "protect" and not is_archived(n, libs)]
    return {"queue": q,
            # Report only holds the upgrade search's searches too, as job_write_state holds queue cleaning's
            "search": isinstance(jobs.get("sweep"), dict) and jobs["sweep"].get("enabled") is True
            and not arrtool.report_only_conf_on(cfg),
            # a Language guards only library is made to share its app with another format tool: no overlap
            "formats": any(lib_kind(c) != "addon" for c in mine),
            "guards": any(lib_kind(c) == "addon" for c in mine),
            "torrents": q or any(writes(n) for n in ("qbit-tag", "qbit-signals", "qbit-category"))}


# a Language guards only library beside another format tool: keep the tool, and give it the guards
REC_GUARDS_KEEP = "Keep it for your Language guards only libraries."
REC_GUARDS_HOW = {
    "profilarr": "Profilarr has no list of formats to leave alone: each sync of a profile sets the guards to 0 until the next "
                 "Apply. Add these formats to its database with their scores, or leave that profile out of its sync:"}
REC_GUARDS_HOW_ANY = ("Add these guard formats to its config with their scores, or to what its score reset leaves alone, or "
                      "each sync may set them to 0:")


def app_recs(cfg, libs, queue_rep, snaps, seen, drift_summary="", hidden=(), now=None, guards=None):
    """Apps → Recommendations -> {"shown": [card], "hidden": [card], "quiet": [name]}. A recognized tool is shown when
    a part of Optimizearr it overlaps is on, or a warning it can cause is seen now (Notifiarr only then); a warning
    seen with no tool recognized for it gets the generic card. hidden: the keys the owner marked "this is mine".
    guards: {a Language guards only library: its guard formats' names}, for a format tool's card (keep it, add these).
    card: {key, name, what, how, guide, note, found, warns: [(id, label, href, seen words)], change, instead, seen}"""
    days = _int(((queue_rep or {}).get("settings") or {}).get("grab_loop_days")) if isinstance(queue_rep, dict) \
        and isinstance(queue_rep.get("settings"), dict) else 0
    ev, last = rec_evidence(queue_rep, drift_summary), rec_last(queue_rep)
    now = now or datetime.datetime.now()
    found = rec_found(snaps, seen)
    on = rec_parts_on(cfg, libs)
    hidden = set(hidden or ())
    shown, hid, quiet = [], [], []

    def card(k, t, found_by):
        roles = [r for r in t["roles"] if r in REC_ROLES]
        warns, seen_roles = [], []
        for r in roles:
            for w in REC_ROLES[r]["warns"]:
                if w in ev and r not in seen_roles:
                    seen_roles.append(r)
                if any(x[0] == w for x in warns):
                    continue
                warns.append((w, REC_WARNINGS[w][0], REC_WARNINGS[w][1],
                              rec_seen_words(w, ev[w], days or 7, last.get(w), now) if w in ev else ""))
        seen_any = bool(seen_roles)
        is_now = any(x[0] in ev and (x[0] == "format-drift" or x[0] in last and now - last[x[0]]["last"] <= REC_NOW)
                     for x in warns)
        overlap = [r for r in roles if on.get(r)]
        # the parts it overlaps here: the one a warning is seen for first, then the ones that are on; the card's
        # Overlaps here and its "Or keep it, and turn … off" links name the same parts, one link each
        both = list(dict.fromkeys(seen_roles + overlap))
        keep, only = [], False
        if "formats" in roles and on["guards"]:
            only = not on["formats"]                       # nothing is Managed: the tool stays, whole
            keep = [f"{REC_GUARDS_KEEP} {REC_GUARDS_HOW.get(k, REC_GUARDS_HOW_ANY)}"] + [
                f"{n}: {', '.join(v)}" for n, v in sorted((guards or {}).items()) if v]
        return {"keep": keep, "keep_only": only,
                "key": k, "name": t["name"], "what": t["what"], "how": t["how"], "guide": t.get("guide") or "",
                "note": t.get("note") or "", "found": found_by, "warns": warns, "seen": seen_any, "now": is_now,
                "parts": [REC_ROLES[r]["part"] for r in both],
                "change": list(dict.fromkeys(REC_ROLES[r]["change"] for r in roles)),
                # 1.0.10 (32): never "turn … off" for a part that is off already: those are said as off instead
                "instead": [REC_ROLES[r]["instead"] for r in both or roles if on.get(r)],
                "off": [r for r in both or roles if not on.get(r)]}
    covered = set()
    for k, t in REC_TOOLS.items():
        if k not in found:
            continue
        c = card(k, t, found[k])
        covered |= set(t["roles"])
        if k in hidden:
            hid.append(c)
        elif c["seen"] or ((c["parts"] or c["keep"]) and not t.get("evidence_only")):
            shown.append(c)
        else:
            quiet.append(t["name"])
    for k, t in REC_UNKNOWN.items():
        if not any(w in ev for w in t["on"]) or set(t["roles"]) & covered:
            continue
        c = card(k, t, [])
        (hid if k in hidden else shown).append(c)
    shown.sort(key=lambda c: not c["seen"])           # the ones seen now first; the curated order after that
    return {"shown": shown, "hidden": hid, "quiet": quiet}


def rec_card_html(c):
    """one recommendation as an Integrations-style card: what it is, how it was found, the warnings it can cause
    (seen now in amber), what turning it off would change, how (in that app), the other way round, and the hide"""
    pill = ("<span class='pill p-warn'>seen now</span>" if c.get("now") else
            "<span class='pill p-warn'>seen lately</span>" if c["seen"] else
            "<span class='pill p-mut'>may overlap</span>")
    k = str(c["key"])
    body = []
    if c["found"]:
        fb = [_e(x) for x in c["found"][:4]]
        body.append("<p><b>Found by:</b> " + fb[0] + "." if len(fb) == 1 else
                    "<p><b class=ln>Found by:</b>" + ln_html(f"{x}." for x in fb))
        body[-1] += "</p>"
    ps = [f"Optimizearr's {_e(x)}." for x in c["parts"]]
    if ps:
        # one a line when there are several, as Found by
        body.append("<p><b>Overlaps here:</b> " + ps[0] + "</p>" if len(ps) == 1 else
                    "<p><b class=ln>Overlaps here:</b>" + ln_html(ps) + "</p>")
    body.append("<p><b>Warnings it can cause:</b></p><ul class=alist>" + "".join(
        f"<li><a href='{_e(href)}'>{_e(label)}</a>" + (f"<div class=warn>{_e(seen)}</div>" if seen else "") + "</li>"
        for _w, label, href, seen in c["warns"]) + "</ul>")
    if c.get("keep"):
        body.append("<p><b class=ln>Language guards only libraries:</b>" + ln_html(_e(x) for x in c["keep"]) + "</p>")
    ch = c["change"] if isinstance(c["change"], list) else [c["change"]]
    if not c.get("keep_only"):              # nothing here is Managed: never told to turn it off
        # 1.0.10 (36): one change a line (span.ln), never one paragraph
        body.append("<p><b class=ln>Turning it off would change:</b>" + ln_html(_e(x) for x in ch) + "</p>")
        who = "How:" if k in REC_UNKNOWN else f"How, in {c['name']}:"
        guide = (" " + ext_link(REC_GUIDE + "#" + c["guide"], "Switching guide")) if c["guide"] else ""
        body.append(f"<p><b>{_e(who)}</b> {_e(c['how'])}{guide}</p>")
        inst = list(dict.fromkeys(tuple(x) for x in c["instead"]))
        if inst:
            body.append("<p>" + ln_html(f"<a href='{_e(h)}'>{_e(w)} →</a>" for w, h in inst) + "</p>")
        off = [str(x) for x in c.get("off") or []]
        if off:
            # a part that is off already has nothing to turn off on this side: said so, one a line
            body.append("<p class=mut>" + "<br>".join(_e(REC_OFF_WORDS.get(x, "")) for x in off
                                                      if REC_OFF_WORDS.get(x)) + "</p>")
    if c["note"]:
        body.append(f"<p class=warn>{_e(c['note'])}</p>")
    body.append("<div class=pline>" + post_form(REC_POST, {"key": k, "hide": "1"}, "This is mine, stop telling me",
                                                "small", aria=f"Stop recommending {c['name']}")
                + " <span class=mut>Only hides this card here. Nothing changes in any app.</span></div>")
    return (f"<details class=icard id='rec-{_e(k)}'{' open' if c['seen'] else ''}><summary>"
            f"<span class=iname>{_e(c['name'])}</span>{pill}<span class=iwhat>{_e(c['what'])}</span></summary>"
            + "".join(body) + "</details>")


def render_app_recs(recs):
    """Apps → Recommendations: the cards (rec_card_html), the hidden ones with Show again, and the tools found that
    overlap nothing that is on. "" when there is nothing to say"""
    recs = recs if isinstance(recs, dict) else {}
    shown, hid, quiet = recs.get("shown") or [], recs.get("hidden") or [], recs.get("quiet") or []
    if not (shown or hid):
        return ""
    body = ["<p class=help>Other tools that do some of Optimizearr's jobs.<br>Found from what this page already "
            "reads: each app's connections, the apps found by the Look for apps button on <a href='/settings?tab=integrations'>"
            "Settings → Integrations</a>, and the warnings on Queue and To fix.<br>Suggestions "
            "only: Optimizearr never changes another app's settings or logins.</p>"]
    body += [rec_card_html(c) for c in shown]
    if not shown:
        body.append("<p class=mut>Nothing to recommend now.</p>")
    if quiet:
        body.append("<p class=mut>Also found, overlapping nothing that is on here: " + _e(", ".join(quiet[:10]))
                    + ".</p>")
    if hid:
        body.append(f"<details class=hmore><summary>Hidden: {plural(len(hid), 'recommendation')} you marked as "
                    "yours</summary><ul class=alist>" + "".join(
                        f"<li>{_e(c['name'])} " + post_form(REC_POST, {"key": c["key"], "hide": "0"}, "Show again",
                                                           "small", aria=f"Show {c['name']} again") + "</li>"
                        for c in hid) + "</ul></details>")
    return fold_section("recommendations", "Recommendations", "".join(body), count=len(shown),
                        open_=any(c["seen"] for c in shown))


def rec_summary_html(recs):
    """Apps' summary: one line pointing down to Recommendations while it shows a card (not a thing to look at: it
    never changes the counts or the sidebar badge)"""
    shown = (recs or {}).get("shown") or [] if isinstance(recs, dict) else []
    if not shown:
        return ""
    n_seen = sum(1 for c in shown if c.get("seen"))
    # recsum: its own line, spaced from the chips above it (review 3, B5)
    return (f"<p class='mut recsum'><a href='#recommendations'>{plural(len(shown), 'recommendation')} about other apps ↓</a>"
            + (f" · <span class=warn>{n_seen} linked to a warning seen "
               f"{'now' if all(c.get('now') for c in shown if c.get('seen')) else 'lately'}</span>" if n_seen else "")
            + "</p>")


# 1.0.7: Settings → Integrations → Cloudflare cache: shown when Look for apps found a solver (Byparr or FlareSolverr)
# or the cache is on. Turning it on is a config save (cloudflare.proxy and solver_url, every other key kept) behind the
# confirm page; the cache reads the block once, at start, so it needs a container restart
CF_FORM_KEYS = frozenset({"section", "confirmed", "cfg_stamp", "cf_action", "cf_solver_url"})
_CF_URL_RX = re.compile(r"^https?://(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]{2,45}\])"
                        r"(?::\d{1,5})?/?\Z")
CF_PROWLARR_WORDS = ("Then point Prowlarr at it: Prowlarr → Settings → Indexers → the FlareSolverr proxy → Host "
                     "http://optimizearr:8191 (the container's name on the same Docker network). Otherwise use the "
                     "server's address, with port 8191 mapped. Keep port 8191 on your LAN: it has no login.")


def solver_found(detected):
    """Look for apps' solver -> (its name, the address to use) or None: an address that answered, else the folder's
    name as a container name (http://byparr:8191)"""
    for h in (detected or {}).get("helpers") or [] if isinstance(detected, dict) else []:
        if not isinstance(h, dict) or h.get("key") != "solver":
            continue
        addrs = [x.get("address") for x in h.get("found") or [] if isinstance(x, dict)
                 and _CF_URL_RX.match(str(x.get("address") or ""))]
        if addrs:
            return str(h.get("name") or "the solver"), addrs[0]
        fs = [f for f in h.get("folders") or [] if re.match(r"^[a-z0-9][a-z0-9_-]{0,60}\Z", str(f))]
        if fs:
            return str(h.get("name") or "the solver"), f"http://{fs[0]}:8191"
    return None


def cloudflare_mutation(f, cfg):
    """Settings → Integrations → Cloudflare cache -> (mutate, what): on sets cloudflare.proxy true and its solver_url;
    off sets proxy false. Every other key of the block stays; no other field is taken"""
    extra = sorted(str(k) for k in f if k not in CF_FORM_KEYS)
    if extra:
        raise ValueError("the Cloudflare cache form sets only its own fields: " + ", ".join(extra[:5])
                         + " refused; nothing was changed")
    cur = (cfg or {}).get("cloudflare")
    if cur is not None and not isinstance(cur, dict):
        raise ValueError("the config's cloudflare block isn't the usual shape: edit it in the file")
    cur = cur or {}
    act = f.get("cf_action")
    if act == "on":
        url = str(f.get("cf_solver_url") or "").strip().rstrip("/")
        if not _CF_URL_RX.match(url):
            raise ValueError("The solver's address: http://name:port, e.g. http://byparr:8191 (as this container "
                             "reaches it)")
        if cur.get("proxy") is True and cur.get("solver_url") == url:
            raise NothingToSave()
        want = {"proxy": True, "solver_url": url}
        what = (f"the Cloudflare cache on, in front of {url} (it starts when the container restarts, then point "
                "Prowlarr's FlareSolverr proxy at port 8191)")
    elif act == "off":
        if not cur.get("proxy"):
            raise NothingToSave()
        want = {"proxy": False}
        what = ("the Cloudflare cache off (it stops when the container restarts. Point Prowlarr's FlareSolverr proxy "
                "back at the solver first.)")
    else:
        raise ValueError("the Cloudflare cache form: on or off; nothing was changed")

    def mutate(c):
        b = c.get("cloudflare")
        if b is not None and not isinstance(b, dict):
            raise ValueError("the config's cloudflare block isn't the usual shape: edit it in the file")
        b = b if isinstance(b, dict) else collections.OrderedDict()
        b.update(want)
        c["cloudflare"] = b
    return mutate, what


def render_cloudflare_card(v):
    """Settings → Integrations → Cloudflare cache: on, its /stats as the last Apps check read them, the restart note
    and where Prowlarr points; off with a solver found, Turn on the Cloudflare cache with it…; else nothing"""
    cf = v.get("cloudflare") if isinstance(v.get("cloudflare"), dict) else {}
    sol = solver_found(v.get("detected"))
    if not cf.get("proxy") and not sol:
        return ""
    head = ("<section id=cloudflare><h3>Cloudflare cache</h3><p class=help>A cookie cache in front of Byparr or "
            "FlareSolverr, on port 8191 of this container: each Cloudflare site is solved once and its cookies "
            "reused, not a new browser for every Prowlarr search. "
            f"<a href='{_e(REPO_URL)}/blob/main/docs/cloudflare.md' target=_blank rel=noopener>Guide ↗</a></p>")
    stamp = (f"<input type=hidden name=cfg_stamp value='{_e(v['cfg_stamp'])}'>" if v.get("cfg_stamp") else "")
    if cf.get("proxy"):
        st = v.get("cf_stats") if isinstance(v.get("cf_stats"), dict) else None
        running = v.get("cf_running")
        lines = [f"<p><b>On</b>, in front of <code>{_e(cf.get('solver_url') or '?')}</code>.</p>"]
        if running is False:
            lines.append("<p class=warn>Not running yet: it starts when the container restarts (Docker → "
                         "optimizearr → Restart).</p>")
        if st and st.get("error"):
            lines.append(f"<p class=warn>Its /stats couldn't be read at the last Apps check: {_e(st['error'])}</p>")
        elif st:
            hr = st.get("hit_rate")
            lines.append("<p class=help>At the last Apps check: "
                         + (f"cookies reused for {_e(format(hr * 100 if hr <= 1 else hr, '.0f'))}% of requests"
                            if isinstance(hr, (int, float)) else "no request yet")
                         + (f". Backing off: {_e(', '.join(st.get('backoff') or []))}" if st.get("backoff") else "")
                         + ". <a href='/indexers'>Indexers</a> shows which indexers use it.</p>")
        lines.append(f"<p class=help>{_e(CF_PROWLARR_WORDS)}</p>")
        return (head + "".join(lines) + "<form method=post action='/settings/config'>" + stamp
                + "<input type=hidden name=section value=cloudflare><input type=hidden name=cf_action value=off>"
                # C13 (1.0.8): turning a working feature off is not the card's Save: a plain button row, not the
                # filled save row
                + _pw_field() + "<div class=btnrow><button class='small sec'>Turn the Cloudflare cache off…</button></div>"
                "</form></section>")
    name, url = sol
    return (head + f"<p>{_e(name)} found. <a href='/indexers'>Indexers</a> shows which indexers need it.</p>"
            "<form method=post action='/settings/config'>" + stamp
            + "<input type=hidden name=section value=cloudflare><input type=hidden name=cf_action value=on>"
            f"<label>The solver's address, as this container reaches it <input name=cf_solver_url value='{_e(url)}' "
            "size=40 maxlength=300><span class=fhelp>Filled in from Look for apps. On Unraid's custom network, its "
            "container name (http://byparr:8191).</span></label>"
            f"<p class=help>Saving turns it on in the config. It starts when the container restarts. {_e(CF_PROWLARR_WORDS)}</p>"
            + _pw_field() + f"<div class=saverow><button>Turn on the Cloudflare cache with {_e(name)}…</button></div>"
            "</form></section>")


_ORIGIN_HOST_RX = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]{2,45}\])"
                             r"(?::\d{1,5})?\Z")


def page_origin(host, proto=None):
    """the address this page was opened at, from the request's Host header (already checked against the allowed
    names) -> "http://host:port", or None for anything that isn't a plain host[:port]"""
    h = str(host or "").strip()
    if not _ORIGIN_HOST_RX.match(h):
        return None
    scheme = "https" if str(proto or "").strip().lower() == "https" else "http"
    return f"{scheme}://{h}"


HTTPS_GUIDE_URL = REPO_URL + "/blob/main/docs/https.md"


def secure_context_host(host):
    """the Host header names an address browsers treat as secure even over plain HTTP: localhost, a name under
    .localhost, 127.0.0.0/8 or ::1. -> bool"""
    try:
        h = urllib.parse.urlsplit("//" + str(host or "").strip()).hostname or ""
    except ValueError:
        return False
    h = h.lower().rstrip(".")
    if h == "localhost" or h.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def plain_http_hint(host, https):
    """1.1.0 (decision 10): Settings → General says once, quietly, that the page is open over plain HTTP on a LAN
    address, where browsers turn off Fetch Metadata and the in-page confirm. Not over HTTPS (secure_cookies or a
    trusted proxy that says https) and not on localhost, which browsers already treat as secure"""
    return not https and not secure_context_host(host)


def https_hint_html():
    """the one quiet line under General (no warning color): what is off and where the guide is"""
    return ("<p class=mut id=https-hint>This page is open over plain HTTP, so a few browser safeguards are off. "
            f"<a href='{_e(HTTPS_GUIDE_URL)}' target=_blank rel='noopener noreferrer'>How to add HTTPS ↗</a></p>")


def confirm_dialog_note_html():
    """General's quiet note while service.confirm_dialog is on: what it needs, one fact a line (the config check
    refuses the dialog without fetch_metadata_gate enforce)"""
    return ("<p class=mut id=dialog-note>The confirm box on the page is on (service.confirm_dialog).<br>"
            "It needs service.fetch_metadata_gate set to enforce.<br>"
            "A confirm no person pressed is then refused.<br>Safari can't use it.</p>")


def render_detect_bar(v):
    """Look for apps on this server: a GET that only reads, its result's time, and Look again"""
    d = v.get("detected")
    if v.get("static"):
        # no server to look around on; Radarr's and Sonarr's own download clients still name addresses
        n = len([a for a in (d or {}).get("apps") or [] if isinstance(a, dict) and a.get("found")]) \
            if isinstance(d, dict) else None
        return ("<p class=help>" + conn_static_line("type each app's address in its card below") + "</p>"
                + "<div class=findpanel id=find-apps><h3>Suggest from Radarr and Sonarr</h3><p class=help>Reads the download "
                "clients and connections your Radarr and Sonarr already have (the address only: never a user name or "
                "password) and asks each one who it is. A suggestion shows on its card below.</p>"
                + (f"<p class=help><b>{_e(plural(n, 'suggestion'))}</b> <span class=mut>· {when_text(d.get('at'))}"
                   "</span></p>" if n is not None else "")
                + (f"<p class=warn>Reading them failed: {_e(friendly_error(v['detect_error']))}</p>"
                   if v.get("detect_error") else "")
                # a look that only reads: a secondary button, never the filled green (§9.2)
                + f"<a class=btn href='/settings?tab=integrations&amp;detect="
                f"{'1' if n is None else 'fresh'}'>{'Suggest addresses' if n is None else 'Suggest again'}</a></div>")
    if v.get("detect_error"):
        return (f"<div class=findpanel id=find-apps><h3>Look for apps on this server</h3><p class=warn>Looking for apps failed: "
                f"{_e(friendly_error(v['detect_error']))}"
                "</p><a class=btn href='/settings?tab=integrations&amp;detect=1'>Look again</a></div>")
    if not isinstance(d, dict):
        return ("<div class=findpanel id=find-apps><h3>Look for apps on this server</h3><p class=help>Finds qBittorrent, "
                "Transmission, Deluge, rTorrent, SABnzbd, NZBGet, Plex, Jellyfin, Emby, Tautulli, Seerr and Bazarr "
                "by their folder in the appdata share and their usual port (or the address an app's download client "
                "names), and other apps that share their work (Byparr or FlareSolverr, Recyclarr, Configarr, "
                "Profilarr, Notifiarr, Cleanuparr, Huntarr, Decluttarr, Unpackerr, cross-seed). It only reads: no "
                "key or login is sent, and no file in their folders is opened."
                "</p><a class=btn href='/settings?tab=integrations&amp;detect=1'>Look for apps</a></div>")
    if d.get("error"):
        return (f"<div class=findpanel id=find-apps><h3>Look for apps on this server</h3><p class=warn>Looking for apps failed: "
                f"{_e(d['error'])}</p><a class=btn "
                "href='/settings?tab=integrations&amp;detect=fresh'>Look again</a></div>")
    apps = [a for a in d.get("apps") or [] if isinstance(a, dict)]
    # "not set up yet" against the config now (the lookup's own flag is as old as the lookup)
    blocks = v.get("blocks") if isinstance(v.get("blocks"), dict) else {}
    new = [a for a in apps if not a.get("configured") and not blocks.get(a.get("block"))
           and not (a.get("block") == "prowlarr" and v.get("method") == "local")]
    hint = v.get("detect_host")
    nohost = ""
    if d.get("available") is False and not hint and v.get("method") == "local":
        # the ports were never asked: "Nothing new found" would be wrong
        nohost = ("<p class=warn>The server address isn't set, so only the appdata folders were looked at (no port "
                  "was asked). <a href='/settings?tab=general#connection'>Set the server address on Settings → "
                  "General → Connection</a>, then Look again.</p>")
    elif hint:
        nohost = (f"<p class=help>Looked at {_e(hint)}, where Radarr and Sonarr answer from here. It isn't saved yet: "
                  "<a href='/settings?tab=general#connection'>set it on Settings → General → Connection</a>.</p>")
    # 1.F24: only an app that answered counts as found; a folder that didn't answer (a leftover test container, an
    # app that is stopped) is listed apart, each linked to its card, and the panel keeps its heading
    answered = [a for a in new if _found_addresses(a)]
    silent = [a for a in new if not _found_addresses(a) and a.get("block") in INTEGRATION_EDITORS]
    silent_html = ""
    if silent:
        silent_html = ("<p class=help>" + _e(plural(len(silent), "folder") + " found that didn't answer on "
                                              + ("its" if len(silent) == 1 else "their") + " usual port") + ": "
                       + ", ".join(f"<a href='/settings?tab=integrations&amp;open={_e(a.get('block'))}#int-"
                                   f"{_e(a.get('block'))}'>{_e(', '.join(str(x) for x in a.get('folders') or []) or a.get('block'))}"
                                   f"</a> <span class=mut>({_e((INTEGRATION_EDITORS.get(a.get('block')) or (a.get('block'),))[0])})</span>"
                                   for a in silent[:12])
                       + ". <span class=mut>Stopped, or left over from a test? Enter an address on its card only if "
                       "it is in use.</span></p>")
    # the apps counted in the heading are named under it, each linked to its card (Use this address is there)
    answered_html = ""
    if answered:
        def one(a):
            b = str(a.get("block") or "")
            name = _e((INTEGRATION_EDITORS.get(b) or (a.get("title") or b,))[0])
            return ((f"<a href='/settings?tab=integrations&amp;open={_e(b)}#int-{_e(b)}'>{name}</a>"
                     if b in INTEGRATION_EDITORS else name)
                    + f" <span class=mut>({_e(_found_addresses(a)[0]['address'])})</span>")
        answered_html = ("<p class=help>" + ", ".join(one(a) for a in answered[:12])
            + (f", and {len(answered) - 12} more" if len(answered) > 12 else "")
            + ". <span class=mut>" + ("Its card" if len(answered) == 1 else "Each card")
            + " below has Use this address.</span></p>")
    return ("<div class=findpanel id=find-apps><h3>Look for apps on this server</h3>" + nohost + "<p class=help><b>" +
            _e(plural(len(answered), "app") + " found, not set up yet" if answered else
               "No app folder found" if nohost and not hint and not silent else "No new app answered" if silent
               else "Nothing new found") +
            f"</b> <span class=mut>· looked {when_text(d.get('at'))}</span></p>" + answered_html + silent_html
            + helpers_html(d, {"cloudflare": v.get("cloudflare")}) + "<a class=btn "
            "href='/settings?tab=integrations&amp;detect=fresh'>Look again</a></div>")


def ls_libraries_html(v):
    """Settings → Rules → Leaving Soon → Libraries: per Radarr/Sonarr library, its media server (the only one set up is
    the default), its library there (the names the last check read are suggested) and the two rules that put a title
    in. Saved through the config confirm page (section ls_libraries); turning Leaving Soon on stays with its own
    button"""
    rows = v.get("ls_libs") or []
    blocks = v.get("blocks") if isinstance(v.get("blocks"), dict) else {}
    have = ls_media_servers(blocks)
    known = v.get("ms_sections") if isinstance(v.get("ms_sections"), dict) else {}
    head = "<h3 id=ls-libraries>Libraries</h3>"
    if not have:
        return (head + help_line(Html("Add Plex, Jellyfin or Emby on <a href='/settings?tab=integrations'>Settings → "
                                      "Integrations</a> first: the collection is in a media server. Then pick each "
                                      "library's server and library here.")))
    if not rows:
        return head + help_line("No Radarr or Sonarr library that isn't Read only: Leaving Soon never acts on a "
                                "Read only library.")
    lists, trs = [], []
    for r in rows:
        n = r["instance"]
        want = "movie" if r["app"] == "radarr" else "show"
        opts = [(t, k) for k in have for t, typ in known.get(k) or [] if typ == want]
        dl = f"lsdl-{n}"
        if opts:
            lists.append(f"<datalist id='{_e(dl)}'>" + "".join(
                f"<option value='{_e(t)}' label='{_e(arrtool.LS_LABEL[k])}'>" for t, k in opts) + "</datalist>")
        sel = "".join(f"<option value='{k}'{' selected' if k == r['server'] else ''}>{_e(arrtool.LS_LABEL[k])}"
                      + ("" if r["own_server"] or k != r["server"] else " (default)") + "</option>" for k in have)
        if r["server"] not in have:
            sel = (f"<option value='{_e(r['server'])}' selected>{_e(arrtool.LS_LABEL.get(r['server'], r['server']))}"
                   " (not set up)</option>") + sel

        def num(key, val, n=n):
            # a value the config file set outside the page's whole 1-3650 days (30.5, 4000) is shown and sent back as
            # it is, so the browser doesn't refuse the form for it (the save keeps an unchanged value)
            lim = number_limits(*LS_PAGE_DAYS, val)
            return (f"<input type=number name='{key}~{_e(n)}'{lim} "
                    f"value='{_e('' if val is None else val)}' aria-label='{_e(n)}: {LS_PAGE_DAY_WORDS[key]}'>")
        # K9: one line in the Library column; the rules' names and config keys only inside the fold
        more = (f"<details class=hmore><summary>{_e(plural(len(r['more']), 'more rule'))} in the config file"
                "</summary><ul class=help>"
                + "".join((f"<li>{_e(LS_RULE_WORDS[k])} <code>{_e(k)}</code></li>" if k in LS_RULE_WORDS
                           else f"<li><code>{_e(k)}</code></li>") for k in r["more"][:12])
                + (f"<li>and {len(r['more']) - 12} more</li>" if len(r["more"]) > 12 else "")
                + "</ul></details>") if r["more"] else ""
        # 6.2: a blank library is said in words under the field, never a gray "Movies" that reads as set
        trs.append(f"<tr><td><b>{_e(n)}</b>{more}</td><td><select name='srv~{_e(n)}' aria-label='{_e(n)}: media "
                   f"server'>{sel}</select></td><td><input name='sec~{_e(n)}' value='{_e(r['section'])}' maxlength=100"
                   + (f" list='{_e(dl)}'" if opts else "") + f" aria-label='{_e(n)}: its library there'>"
                   # K28b: short enough for its column (the list itself shows as you type)
                   + ("" if r["section"] else "<span class=fhelp>Not in Leaving Soon yet.</span>") + "</td>"
                   f"<td>{num('wm', r['watched'])}</td><td>{num('np', r['never'])}</td></tr>")
    # 1.1.3 (U2-01): entries for libraries that aren't in the config: Leaving Soon can't be turned on with one there
    stray = [str(n) for n in v.get("ls_stray") or []]
    stray_html = ("<div class='banner warn' id=ls-stray><p><b>Leaving Soon also has rules for "
                  f"{plural(len(stray), 'library', 'libraries')} you don't have.</b> It can't be turned on until they "
                  "are taken out. Tick each one, then Save libraries.</p>"
                  + "".join(f"<p><label><input type=checkbox name='stray~{_e(n)}' value=1> Take out <b>{_e(n)}</b>"
                            "</label></p>" for n in stray) + "</div>") if stray else ""
    return (head + help_line("Where each library's collection goes, and the rules that put a title in. A blank "
                             "library leaves it out of Leaving Soon. If a library you pick here isn't one the "
                             "server's date fix may change yet, saving adds it to that list too (the confirm page "
                             "says so).")
            + "<form method=post action='/settings/config'><input type=hidden name=section value=ls_libraries>"
            + "".join(lists) + "<table class=lslibs><tr><th>Library</th><th>Media server"
            "</th><th>Its library there</th><th>Watched, then not played for (days)</th><th>Never played and in the library for (days)"
            "</th></tr>" + "".join(trs) + "</table>" + stray_html
            + help_line(Html("A title enters when either rule matches: watched, then not played again for that long, "
                             "or never played and in the library that long. Exclusions, per-user rules, sizes and the "
                             "rest are set in the config file: <a href='/help#leaving-soon'>Help → Leaving Soon</a>, "
                             f"and every rule in the <a href='{REPO_URL}/blob/main/docs/leaving-soon.md#more-rules' "
                             "target=_blank rel=noopener>Leaving Soon guide ↗</a>.")) + _pw_field()
            + "<div class=saverow><button>Save libraries…</button></div></form>")


LS_PAGE_DAY_WORDS = {"wm": "watched, then not played for (days)", "np": "never played and in the library for (days)"}


# an Integrations card nothing is set up on: its pill (Not set up, or a folder found that didn't answer)
INTEGRATION_IDLE_PILL_RX = re.compile(r"<span class='pill p-mut'>(?:Not set up|Folder found, no answer)</span>")


def render_integration_forms(v, rules=False):
    """Settings → Integrations (the apps this tool connects to), or with rules=True Settings → Rules (queue cleaning
    and Leaving Soon): one card per config block"""
    blocks = v.get("blocks") or {}
    found = _integration_found(v)
    prefill = v.get("prefill") or {}
    groups = [(g, n) for g, n in INTEGRATION_GROUPS if (g in RULES_GROUPS) == rules]
    if rules:
        return ("<section><h2>Rules</h2>" + help_list(
            ["Queue cleaning: which downloads the queue cleaner may take off the queue, and which it never touches.",
             Html("Leaving Soon: the collection's name, its grace period and what happens after it, and for each "
                  "library its media server (Plex, Jellyfin or Emby), its library there and the rules that put a "
                  "title in. Exclusions and the other rules are set in the config file: "
                  "<a href='/leaving-soon'>Leaving Soon</a> lists them per library once a library has rules."),
             "Files and checks: quarantine's switch and limits, and the limits of the integrity scan, the deleted "
             "file check, the Apps check, the watch audit and the subtitle check."],
            ["Queue removals and Leaving Soon's deleting each have their own button and danger confirm.",
             # the steps (and their #ls-steps anchor) are on Leaving Soon only while it is off
             # B31 (1.0.8): its own switch, at the foot of its card
             Html("Leaving Soon is on. Turn off… is at the foot of its card.")
             if (v.get("rules_on") or {}).get("leaving_soon") in ("on", "delete") else
             Html("Leaving Soon itself is turned on with <b>Turn Leaving Soon on…</b> at the foot of its card (a red "
                  "confirm). <a href='/leaving-soon#ls-steps'>Leaving Soon</a> lists the steps."),
             # 1.F25: both jobs named and linked, so "once their job is on" has somewhere to go
             Html(f"Their jobs: <a href='{schedule_href('queue-clean')}'>Queue cleaning</a> and <a "
                  f"href='{schedule_href('leaving-soon')}'>Leaving Soon</a>, on Settings → Schedule.")],
            lead="Each form changes one part of the settings and keeps the rest as it is.")
            + "".join(
                (f"<h3 class=igrp>{_e(gname)}</h3><p class='mut igwhat'>{_igwhat(gname)}</p>"
                 if gi and gname in INTEGRATION_GROUP_WHAT else f"<h3 class=igrp>{_e(gname)}</h3>" if gi else "")
                # L10d (1.0.6): Rules' cards stack full width (an open one beside a closed one left it half width)
                + "<div class='igrid rgrid'>" + "".join(
                    _integration_card(name, blocks.get(name), found.get(name), prefill.get(name),
                                      v.get("indexer_names") if name == "queue_clean" else None,
                                      keys=[r for r in v.get("key_rows") or [] if r.get("kind") == name],
                                      public=v.get("public_indexers") if name == "queue_clean" else None,
                                      switches=v.get("switches"), rule_on=(v.get("rules_on") or {}).get(name),
                                      typed=(v.get("typed") or {}).get(name),
                                      # 1.3.0 (F17-8): both halves of queue cleaning, and quarantine's own switch
                                      split=split_state_line((v.get("rules_on") or {}).get(name) is True, "queue-clean",
                                                             v.get("jobs"), "Removals") if name == "queue_clean" else "",
                                      switch=render_quarantine_switch(v, True) if name == "quarantine" else "",
                                      after=ls_libraries_html(v) if name == "leaving_soon" else "")
                    for name in names) + "</div>"
                for gi, (gname, names) in enumerate(groups))
            # live review (system-21): no heading over the one card of the same name (its own line says what it is)
            + "<div class='igrid rgrid kfgrid'>" + render_keep_fixed(v) + "</div></section>")
    out = ["<section><h2>Integrations</h2>" + help_list(
        [Html("A key, token or password is asked for when you press <b>Save…</b>: paste it on the next page (a "
              "login only if the app asks for one: leave it blank if not). It is "
              "kept in Optimizearr's saved keys (<a href='/settings?tab=keys'>Settings → Keys</a>), never in the "
              "settings, and never shown again."),
         "An empty field takes the setting out, so the default applies."],
        ["Turning a writer on (queue removals, Leaving Soon's deleting, each torrent client's buttons, removing "
         "torrents from the client, the mover pause, quarantine) stays with its own button and danger confirm: each torrent "
         "client's buttons and removing from the client have theirs on their cards.",
         "A saved key is tied to the address it was saved for: save it again after changing an address."],
        lead="Each form changes one part of the settings and keeps the rest as it is.")
        + render_detect_bar(v)]
    for gname, names in groups:
        out.append(f"<h3 class=igrp>{_e(gname)}</h3>" + (f"<p class='mut igwhat'>{_igwhat(gname)}</p>"
                                                         if gname in INTEGRATION_GROUP_WHAT else "") + "<div class=igrid>")
        idle = []
        for name in names:
            card = (_integration_card(name, blocks.get(name), found.get(name), prefill.get(name),
                                         v.get("indexer_names") if name == "queue_clean" else None,
                                         keys=[r for r in v.get("key_rows") or [] if r.get("kind") == name],
                                         public=v.get("public_indexers") if name == "queue_clean" else None,
                                         switches=v.get("switches"), typed=(v.get("typed") or {}).get(name),
                                         local=v.get("method") == "local", known=v.get("ms_sections"),
                                         check=(v.get("client_checks") or {}).get(name),
                                         arr_libs=v.get("arr_libs"), checks=v.get("client_checks"),
                                         libs=v.get("ms_libraries"), datefix=v.get("ms_datefix"),
                                         ls_used=ms_ls_used(blocks, name, leave_out=v.get("ls_stray") or ()) if name in MS_SECTION_CARDS else None,
                                         folders=v.get("folder_sug"), arr_roots=v.get("arr_roots")))
            # live review (system-19): the apps you run first, as full cards; the ones not set up (nothing saved,
            # nothing found on this server) fold into one short "Add another" row under them
            (idle if INTEGRATION_IDLE_PILL_RX.search(card[:card.find("</summary>") + 1 or 400]) else out).append(card)
        out.append("</div>")
        if idle:
            titles = [INTEGRATION_EDITORS[n][0] for n in names
                      if any(f"id='int-{n}'" in c for c in idle)]
            asked = any(f"id='int-{v_open_card()}'" in c for c in idle) if v_open_card() else False
            out.append(f"<details class='hmore flat iadd'{' open' if asked else ''}><summary>Add another: "
                       + " · ".join(_e(t) for t in titles) + "</summary><div class='igrid iaddg'>" + "".join(idle)
                       + "</div></details>")
    out.append("</section>")
    return "".join(out)


# a test's line as the page keeps it: room for conn_words' sentence and its exact error, nothing longer
KEY_TEST_LINE = 600
KEY_TEST_TIMEOUT = ("The test ran past its 60 s limit, so it was stopped. The app may be busy, or the address may be "
                    "wrong: check it and test again. (no answer within 60 s)")


def key_test_exit_words(rc):
    """a test that ended without a result line, in conn_words' shape: what happened, where to look, the exit code"""
    return (f"The test stopped without a result: {exit_words(rc)}. The Service log (System → Logs) has its output. "
            f"(test exit code {rc})")


def key_test_words(lines):
    """arrtool test-key's lines as sentences for the page: "radarr API key works: Radarr 5.2 answered." / "… failed
    the test: Radarr refused the key. … (HTTP 401)" (arrtool's conn_words: plain words, what to do, the exact error
    in brackets); its closing TEST KEY tag is left out"""
    out = []
    for x in lines or []:
        m = re.match(r"^(OK|FAILED|SAVED)\s+(" + KEY_LABEL_RX + r"):\s*(.*)\Z", str(x).strip(), re.S) or \
            re.match(r"^(OK|FAILED|SAVED)\s+(.*?):\s*(.*)\Z", str(x).strip())
        if not m:
            continue
        what, label, msg = m.groups()
        msg = msg.rstrip(" ")
        msg = msg if msg.endswith((".", ")", "?")) else msg + "."
        out.append(f"{label} works: {msg}" if what == "OK" else f"{label} failed the test: {msg}"
                   if what == "FAILED" else f"{label}: {msg}")
    if not out:
        out = [re.sub(r"^\s*STOP:\s*", "", str(x)).replace("TEST KEY: ", "Test: ") for x in lines or []
               if str(x).strip()]
    return " ".join(out)


# the classes whose fix is the address (its library row or its card), not the key the sentence already names
_CONN_ADDR_KINDS = ("down", "timeout", "dns", "tls", "webpage", "redirect", "notfound", "notjson", "starting")


def conn_test_html(text, app=None, lib=None):
    """a connection test's words (key_test_words) as html: arrtool's plain sentence first, a link to the address when
    that is what to check, then the exact error (the closing brackets) small and gray, folded when long. app: an
    ERROR_APP_CARD key or "prowlarr"; lib: a library name. Links come from those names, never from the text."""
    # the row or field already names the key: "radarr API key failed the test: " is left out
    t = _KEY_FAILED_LEAD_RX.sub("", str(text or "").strip())
    plain, detail = conn_said(t)
    ew = error_words(t, app, lib)
    where, _ = _error_links(app if isinstance(app, str) and (app in ERROR_APP_CARD or app == "prowlarr") else None,
                            lib)
    fix = f"<a href='{_e(where)}'>Check its address</a>." if ew.kind in _CONN_ADDR_KINDS and (app or lib) else ""
    return error_html(ErrorWords(ew.kind, plain, "", fix, detail))


def wiz_key_words(name, lines, typed, kept, based=False):
    """the setup wizard's step 2: a library's key test that failed, in words that end at its own row (WIZ_ROW_FIX).
    Settings → Keys would test the address the config still has, so the right key would fail there too. typed: a key
    was typed (a refused one isn't kept), kept: the one saved before it stays, based: the app named its URL Base"""
    words = _KEY_FAILED_LEAD_RX.sub("", key_test_words(lines), count=1) or "Its test failed."
    fix = WIZ_ROW_FIX["base"] if based else WIZ_ROW_FIX.get(error_words(words).kind, "")
    said, detail = conn_said(words)
    if KEYS_PAGE_WORDS in said:
        said = " ".join(x for x in re.split(r"(?<=[.?]) ", said) if KEYS_PAGE_WORDS not in x)
        fix = fix or WIZ_ROW_FIX["key"]
    lead = "" if not typed else "the typed key wasn't kept" + (". The one saved before is unchanged. " if kept else
                                                               ", and no key is saved for it yet. ")
    return said_with(f"{name}: {lead}{said} {fix}", detail)


def key_row_scope(r):
    """(app, library) of a Settings → Keys row, for conn_test_html's links: a library's key row names the library"""
    if r.get("kind") == "arr":
        return None, arrtool.slot_library((r.get("labels") or [""])[0])
    k = r.get("kind")
    return (k if k in ERROR_APP_CARD or k == "prowlarr" else None), None


def inline_key_forms(rows, wizard_step=None, card=None):
    """a field per key a block uses, posting to the Keys gate itself (/settings/key: env and value, nothing else),
    with the key's state and last test (2.7), Test for a saved one, and where to find it. The answer comes back to
    the card (card: its block; 3.F8), or from the wizard to its step. A key set in the container has no field, only
    Test and where to change it (4.10). The value is never shown back."""
    out = []
    back = (f"<input type=hidden name=next value=wizard><input type=hidden name=step value='{_int(wizard_step)}'>"
            if wizard_step else "")
    cardf = f"<input type=hidden name=card value='{_e(card)}'>" if card else ""
    for r in rows:
        cls, what = key_pill(r)
        svc = key_service_name(r)
        lbl = _e(' / '.join(r.get('labels') or [r['env']]))
        env = str(r.get("env") or "")
        test = post_form("/settings/test", dict({"env": env}, **({"card": card} if card else {})), "Test",
                         aria=f"Test the {svc}") if r.get("state") in ("saved", "env") else ""
        where = key_where_words(r)
        if card and not wizard_step:
            # K18: on a card the key is one more row of the card's label / field grid: its name and state in the
            # label column, the field as wide as the others with Save and test and Test after it (wrapping under
            # it), the help under them in the card's one help size
            if r.get("state") == "env":
                ctl = help_line(key_container_words(r)) + f"<div class=kbtns>{test}</div>"
            else:
                ctl = (f"<form class='inline keyform' method=post action='/settings/key'>{back}{cardf}<input "
                       f"type=hidden name=env value='{_e(env)}'><input type=password name=value autocomplete=off "
                       f"required maxlength=512 aria-label='New value for the {_e(svc)}' "
                       f"placeholder='{_e(key_placeholder(r))}'> <button>Save and test</button></form>{test}")
            # K18: the key's state is the first help line under the field, in the field column, not wrapped in the
            # narrow label column
            out.append(f"<div class='keyrow kgrid' id='card-key-{_e(env)}'><span class=klab><b>{lbl}</b></span>"
                       f"<div class=kctl>{ctl}<span class='fhelp kstate'><span class={cls}>{what}</span></span>"
                       + (f"<span class='fhelp kwhere'>{_e(where)}</span>" if where else "") + "</div></div>")
            continue
        if r.get("state") == "env":
            row = (f"<p class=kline><b>{lbl}</b> <span class={cls}>{what}</span></p>"
                   + help_line(key_container_words(r)) + f"<div class=kbtns>{test}</div>")
        else:
            row = (f"<form class='inline keyform' method=post action='/settings/key'>{back}{cardf}<input type=hidden "
                   f"name=env value='{_e(env)}'><label>{lbl} <span class={cls}>{what}</span> <input type=password "
                   f"name=value autocomplete=off required maxlength=512 aria-label='New value for the {_e(svc)}' "
                   f"placeholder='{_e(key_placeholder(r))}'></label> <button>Save and test</button></form>{test}")
        out.append(f"<div class=keyrow id='card-key-{_e(env)}'>{row}"
                   + (f"<span class='fhelp kwhere'>{_e(where)}</span>" if where else "") + "</div>")
    # K27: one line here; what Save and test does is said on Settings → Keys
    return ("<div class=keyforms>" + "".join(out) + help_line(Html(
        "Saved in <span title='secrets.json, next to the config file'>Optimizearr's saved keys</span> and never shown "
        "again (how Save and test works: <a "
        "href='/settings?tab=keys'>Settings → Keys</a>).")) + "</div>") if out else ""


def _client_test_form(name, cur):
    """Transmission, Deluge and rTorrent once saved: Test, one read-only call through arrtool (test-client) with the
    login the block names, for a client with no login too (an scgi:// rTorrent has none, so no key to Save and test)"""
    if name not in CLIENT_TEST_KINDS or not isinstance(cur, dict) or not cur.get("url"):
        return ""
    return ("<div class=keyforms>" + post_form("/settings/test", {"client": name}, "Test the connection",
                                               aria=f"Test the {INTEGRATION_EDITORS[name][0]} connection")
            + help_line("Reads its version with the saved login, if it has one. Nothing is sent that changes it.")
            + "</div>")


# Settings → Rules → Leaving Soon's pill, from both switches (ls_rule_state): Leaving Soon itself, then its deleting
LS_RULE_PILL = {"off": ("p-mut", "Off"), "on": ("p-ok", "On, deleting off"), "delete": ("p-ok", "On, deleting on")}


def ls_rule_state(cfg):
    """"off" (leaving_soon.enabled not true), "on" (on, deleting off) or "delete" (on, and its deleting on)"""
    ls = cfg.get("leaving_soon") if isinstance(cfg, dict) else None
    if not isinstance(ls, dict) or ls.get("enabled") is not True:
        return "off"
    dl = ls.get("delete")
    return "delete" if isinstance(dl, dict) and dl.get("enabled") is True else "on"


MS_SECTION_CARDS = ("plex", "jellyfin", "emby")     # the cards whose Libraries the date fix may change decide what is written


def default_placeholder(dv):
    """a number field's default as its gray placeholder, " placeholder='3 (default)'" (1.0.5: the owner's call,
    replacing 6.2's "never a placeholder"); in the muted ink (--mut), which meets 4.5:1. "" when there is no default"""
    if isinstance(dv, bool) or not isinstance(dv, (int, str)) or dv == "":
        return ""
    return f" placeholder='{_e(f'{dv:,}' if isinstance(dv, int) and dv >= 1000 else dv)} (default)'"


def integration_field_help(name, key, kind, dv=None, local=False):
    """the line under an Integrations or Rules field (6.2, 6.F5): what it changes, then an example or what a blank
    means ("Blank: 24 (the default)."). A number field's default is its gray placeholder instead (1.0.5,
    default_placeholder), so its line says only what it changes. Html when it links somewhere, else plain text"""
    base = INTEGRATION_FIELD_HELP.get((name, key), "")
    if kind == "env":
        # the section's lead says once that this is a name, not the secret; each field: its example or its default
        # R3: it sits in the card's Advanced fold; blank is the usual answer
        dflt = (DEFAULT_KEY_ENV.get(name) if key == "api_key_env" else None) or IMPLICIT_KEY_ENV.get((name, key))
        return (f"Blank: {dflt}, made for you." if dflt else
                f"Blank: {env_placeholder(name, key)}, made for you when you paste one on Save…'s next page." if
                key in PASTE_OPTIONAL.get(name, ()) else
                f"e.g. {env_placeholder(name, key)}. Blank: not used.")
    if kind == "url" and name in URL_EXAMPLE_PORT:
        tail = f"e.g. http://192.168.1.10:{URL_EXAMPLE_PORT[name]}"
        return tail + (". Blank: read from Prowlarr's appdata folder." if name == "prowlarr" and local else "")
    if kind == "rpc_url":
        return "e.g. http://192.168.1.10:80/RPC2 or scgi://192.168.1.10:5000"
    if kind == "int" and isinstance(dv, int) and not isinstance(dv, bool):
        return base                           # the default is the field's placeholder (default_placeholder)
    if kind == "text" and isinstance(dv, str) and dv:
        return (base + " " if base else "") + f"Blank: {dv} (the default)."
    if kind == "text" and key in INTEGRATION_BLANK:
        return (base + " " if base else "") + f"Blank: {INTEGRATION_BLANK[key]}."
    return base


def _many_lib_ticks(arr_libs, have, legend):
    """Bazarr's libraries as tick boxes (lib~0, lib~1, ...): the config's Radarr and Sonarr libraries"""
    libs = [str(x) for x in arr_libs or ()][:200]
    if not libs:
        return ""
    return (f"<fieldset class=picks><legend>{_e(legend)}</legend>"
            + "".join(f"<label class=tick><input type=checkbox name='lib~{i}' value='{_e(n)}'"
                      f"{' checked' if n in (have or ()) else ''}> {_e(n)}</label>" for i, n in enumerate(libs))
            + "</fieldset>")


def _many_add_form(name, confs, arr_libs):
    """Add another X… (folded): the new server's address, its variables (blank: the next default name) and, for
    Bazarr, the libraries it serves. Posts to the config save (section integration_add), behind its confirm page"""
    title = INTEGRATION_EDITORS[name][0]
    if len(confs) >= INTEGRATION_MANY_MAX:
        return help_line(f"{title}: {INTEGRATION_MANY_MAX} servers, the most this page adds.")
    names = {x["name"] for x in confs}
    k = next(k for k in range(2, 100) if f"{name}{k}" not in names)
    dflt = many_server_envs(name, k)
    labels = {key: label for key, kind, label, _lim in INTEGRATION_EDITORS[name][1] if kind == "env"}
    # R3: the new server's names are made for the owner (its secrets are asked for on the confirm page); a name of
    # their own goes in the closed Advanced fold
    envs = ("<details class='hmore flat lgadv'><summary>Advanced: a name of your own for its secrets</summary>"
            "<p class=help>Only if you set the secret on the container yourself under another name.</p>" + "".join(
                f"<label>{_e('Name for its ' + labels[key][len('Variable with its '):])} <input name='{_e(key)}' "
                f"value='' size=20 pattern='[A-Z][A-Z0-9_]{{1,63}}' autocomplete=off spellcheck=false>"
                + help_line(f"Blank: {dflt[key]}, made for you.") + "</label>" for key, _s in MANY_ENV_FIELDS[name])
            + "</details>")
    return (f"<details class='hmore flat imany' id='int-{_e(name)}-add'><summary>Add another {_e(title)}</summary>"
            "<form method=post action='/settings/config'><input type=hidden name=section value=integration_add>"
            f"<input type=hidden name=block value='{_e(name)}'>"
            + help_line(f"Another {title} with its own address and " + ("login (the next page asks for it). "
                        "Its buttons start off: it is read for the reports and guards only until you turn them on in "
                        "its row. Each torrent is only ever changed in the server it is in. The " if name == "qbit"
                        else "key (the next page asks for it). The ") + ("one" if len(confs) == 1 else "ones")
                        + " already here keep" + ("s its" if len(confs) == 1 else " their") + " settings and saved "
                        + ("key." if len(confs) == 1 else "keys."))
            + "<label>Address <input name=url value='' size=40>"
            + help_line(integration_field_help(name, "url", "url")) + "</label>"
            + (_many_lib_ticks(arr_libs, (), "The libraries it serves") if name == "bazarr" else "") + envs
            + _pw_field() + f" <button>Add another {_e(title)}…</button></form></details>")


def _integration_list_card(name, cur, keys, arr_libs, checks, switches=None, folders=None):
    """a block that is several servers (Bazarr, SABnzbd, NZBGet, qBittorrent): each server's own row (its fields, key
    fields, Test for NZBGet and qBittorrent, a qBittorrent's buttons switch, Remove this server…), then Add another…
    and Remove X… for the whole list. switches: the page's switch states (qbit_writes.enabled, the first server's)"""
    title = INTEGRATION_EDITORS[name][0]
    what = INTEGRATION_WHAT.get(name, "")
    confs = arrtool.block_confs({name: cur}, name)
    checks = checks if isinstance(checks, dict) else {}
    rows = []
    for sv in confs:
        sn = str(sv["name"])
        # a row's variables: the ones Add another… names, and a qBittorrent's API key variable (kept from the one
        # block it was before, or written by hand)
        row_envs = MANY_ENV_FIELDS[name] + ((("api_key_env", "_API_KEY"),) if name == "qbit" else ())
        envs = {sv.get(k) for k, _s in row_envs if isinstance(sv.get(k), str)}
        mine = [r for r in keys or [] if r.get("env") in envs]
        fields = []
        for key, kind, label, lim in SERVER_FIELDS[name]:
            val = _edit_get(sv, key)
            dv = _edit_get(INTEGRATION_DEFAULTS.get(name) or {}, key)
            if kind == "path_map":
                sug = (folders or {}).get(sn if name != "qbit" or sn == "qbit" else f"qbit~{sn}")
                if not val and sug and sug.get("map"):
                    fields.append(folder_hint_html(name, sug, True, [], title))
                    val = dict(sug["map"])       # pre-filled, saved only by this row's Save…
                elif isinstance(val, dict):
                    fields.append(folder_hint_html(name, None, False, folder_problems(name, val), title))
                fields.append(f"<label>{_e(label)}<br><textarea name='{_e(key)}' rows=2 cols=50 spellcheck=false>"
                              f"{_e(path_map_text(val))}</textarea>"
                              + help_line(f"One folder a line, e.g. /downloads = /mnt/user/downloads. Blank: {title} "
                                          "sees the same paths as this machine.") + "</label>")
            else:
                extra = (" type=number" + number_limits(*lim, val) + default_placeholder(dv)) if kind == "int" else ""
                fields.append(f"<label>{_e(label)} <input name='{_e(key)}' value='{_e('' if val is None else val)}' "
                              f"size={40 if kind == 'url' else 8}{extra}>"
                              + help_line(integration_field_help(name, key, kind, dv)) + "</label>")
        if name == "bazarr":
            fields.append("<input type=hidden name=libshown value=1>"
                          + (_many_lib_ticks(arr_libs, sv.get("instances") or (), "The libraries it serves")
                             or help_line("No Radarr or Sonarr library in the config yet.")))
        env_line = ", ".join(f"<code>{_e(sv[k])}</code>" for k, _s in row_envs
                             if isinstance(sv.get(k), str))
        test = (post_form("/settings/test", {"client": name, "server": sn}, "Test the connection", "small",
                          aria=f"Test the {title} {sn} connection")
                if name in CLIENT_ROW_TEST_KINDS and sv.get("url") else "")
        # a qBittorrent's buttons: the one named qbit by qbit_writes.enabled, every other by its own writes (each
        # turned on by its own danger confirm; never by an agent)
        sw_row = ""
        if name == "qbit" and switches is not None:
            sw_row = (render_writer_switch("qbit_writes.enabled", bool(switches.get("qbit_writes.enabled")))
                      if sn == "qbit" else render_qbit_server_switch(sn, sv.get("writes") is True))
        rows.append(
            f"<fieldset class=isrv id='int-{_e(name)}-{_e(sn)}'><legend><b>{_e(sn)}</b> "
            + client_check_pill(checks.get(f"{name}~{sn}")) + "</legend>"
            "<form method=post action='/settings/config'><input type=hidden name=section value=integration_server>"
            f"<input type=hidden name=block value='{_e(name)}'><input type=hidden name=server value='{_e(sn)}'>"
            + "".join(fields) + _pw_field() + "<div class=saverow><button>Save…</button></div></form>"
            + (help_line(Html(f"Its secrets are read from {env_line}.")) if env_line else "") + sw_row
            + inline_key_forms(mine, card=name)
            + "<div class=keyforms>" + test
            + post_form(CONFIG_POST, {"section": "integration_server_remove", "block": name, "server": sn},
                        "Remove this server…", "small del", aria=f"Remove the {title} server {sn} from the config")
            + "</div></fieldset>")
    open_ = " open" if name == v_open_card() else ""
    ferr = (getattr(PAGE_FLASH, "v", None) or ("", ""))[1] if name == v_open_card() else ""
    ferr = f"<p class=bad>{_e(ferr)}</p>" if ferr else ""
    fok = (getattr(PAGE_FLASH, "v", None) or ("", ""))[0] if name == v_open_card() and not ferr else ""
    ferr += f"<p class=ok role=status>{_e(fok)}</p>" if fok else ""
    return (f"<details class=icard id='int-{_e(name)}'{open_}><summary><span class=iname>{_e(title)}</span>"
            f"<span class='pill p-ok'>{len(confs)} servers</span><span class='btn small iact'>Edit</span>{ICARD_CLOSE}"
            f"<span class=iwhat>{_e(what)}</span></summary>{ferr}"
            + help_line(f"Several {title} servers: each row is one, with its own address and key. Every check reads "
                        "each of them" + (" and the upgrade search waits while any one is paused." if name in
                                          ("sab", "nzbget") else
                                          ". Each one serves the libraries ticked in its row." if name == "bazarr" else
                                          ". A torrent stays in its client unless it is in the qBittorrent Radarr/Sonarr's "
                                          "download client points at (the same host and port as its Address here), "
                                          "and each server has its own buttons switch."))
            + "".join(rows) + _many_add_form(name, confs, arr_libs)
            + "<div class='keyforms irm'>"
            + post_form(CONFIG_POST, {"section": "integration_remove", "block": name}, f"Remove {title}…",
                        "small del", aria=f"Remove every {title} server from the config") + "</div></details>")


