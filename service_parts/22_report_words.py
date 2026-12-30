# ---- round 16, report pages and Settings: plain answers -------------------------------------------------------------
SETTINGS_TAB_INTRO = "Settings tab"     # no PAGE_INTRO entry: a Settings tab has its own lead line instead


SETTINGS_TAB_LEAD = {
    "keys": "The keys Optimizearr uses to read your apps. Save and test stores the key here and tries it once. If "
            "a new key fails, the one that worked before stays. Nothing in your apps changes.",
    "login": "Who can open this page. Changes only this page's own login.",
    # 5.14: what saves at once and what waits for Apply is said once, under the table (LIBRARIES_SAVE_WORDS)
    "libraries": "Which Radarr/Sonarr libraries Optimizearr reads, and which it may manage. Saving here changes "
                 "nothing in Radarr or Sonarr.",
    # round 4 (D4): one fact a line ("\n" starts a new line)
    # live review (system-22): one line; what asks first is said once, in the card under it
    "schedule": "When each job runs. Jobs that only read are safe to leave on.",
    "notifications": "Where alerts go (Discord, ntfy, email and others). Saving changes nothing in your apps.",
    "integrations": "The download clients, media servers and other apps Optimizearr reads. Saving a card changes "
                    "only what is read. Buttons that change an app (a torrent client's, for one) stay off until you "
                    "turn them on, each on its own card.",
    # live review (system-21): every section the tab holds
    "rules": "Rules for queue cleaning, Leaving Soon, the file checks, Keep it fixed, the torrent jobs and ignored "
             "downloads.\nSaving here changes nothing in Radarr, Sonarr or any other "
             "app.\nQueue rules sort the Queue page right away.\nRemovals and Leaving Soon act once their job is on.",
    "general": "Choose the theme and how Optimizearr finds your apps.\nFolders and config backups are set here too.",
    "import": "Bring settings over from Recyclarr, Decluttarr and others. Nothing changes until you stage and Apply.",
}


def settings_tab_lead(tab):
    """a Settings tab's plain answer, its first line"""
    t = SETTINGS_TAB_LEAD.get(tab)
    return "<p class=pans>" + "".join(f"<span class=ln>{_e(x)}</span>" for x in t.split("\n")) + "</p>" if t else ""


_IMPORT_UNIT_RX = re.compile(r"^[A-Za-z%]{1,8}(/[A-Za-z]{1,6})?\Z")
IMPORT_TO_WORDS = {"(the default)": "left at its default", "(always)": "always on", "(left alone)": "left alone",
                   "(not imported)": "not imported", "(the schedule)": "set on the Schedule tab"}


def import_value_words(v, cap=6):
    """7.F13 / 6.3: a mapped value in words: a number, text, "on" / "off", a list or a small table with "and N more"
    after its first few items. Never a JSON null or a Python value; None is ""."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, (int, float)):
        return f"{v:g}" if isinstance(v, float) else str(v)
    if isinstance(v, str):
        return arrtool.redact(v)[:80]
    if isinstance(v, (list, tuple)):
        items = [import_value_words(x, 3) for x in v]
        items = [x for x in items if x != ""]
        return ", ".join(items[:cap]) + (f" and {len(items) - cap} more" if len(items) > cap else "")
    if isinstance(v, dict):
        items = [f"{str(k).replace('_', ' ')} {import_value_words(x, 3)}".strip() for k, x in v.items()
                 if x is not None]
        return ", ".join(items[:cap]) + (f" and {len(items) - cap} more" if len(items) > cap else "")
    return ""


def import_line_words(x):
    """6.3: one mapped setting as (setting name, the value and its note together). A note that is only a unit
    ("KB/s", "days") goes after the value as its suffix; any other note follows it in brackets, or stands alone when
    the value is empty. Never drops the value because a note is there."""
    val = import_value_words(x.get("value"))
    note = str(x.get("note") or "").strip()
    if val and re.match(r"^[\w ]{1,40}: ?" + re.escape(val) + r"\Z", note):
        note = ""                                  # "Strikes: 3" beside the value 3 says nothing more
    if note and _IMPORT_UNIT_RX.match(note):
        val, note = (f"{val} {note}" if val else note), ""
    return val + (f" ({note})" if note and val else note if note else "")


def import_part_words(name, mapped, cap=20, effects=None):
    """Import settings: one plain line per setting a staged part sets: the setting's name, its value (with its note or
    unit), and the other tool's own key small and gray after it. A line that repeats says so once, not again; a list
    cut at cap says "and N more" (6.3, 6.F6). The JSON is folded elsewhere. effects (import_effects): what the
    import does to a value the config has now, said on that setting's line; such lines come first, so the cut never
    hides one. The effect can lie a level below the setting (one of sweep.lanes) or above it (a map in place of a number)."""
    lines, count, eff = [], collections.OrderedDict(), effects or {}

    def does_to(to):
        return tuple(w if p == to or to.startswith(p + ".") else f"{key_label(p[len(to) + 1:])}: {w}" for p, w in eff.items()
                     if p == to or to.startswith(p + ".") or ("." in to and p.startswith(to + ".")))
    mapped = sorted(mapped, key=lambda x: not does_to(str(x.get("to") or "")))
    for x in mapped:
        to = str(x.get("to") or "")
        if to == name or to.startswith(name + "."):
            label = config_key_name(to)
            if to == name or label.lower().replace(" ", "") == to.lower().replace(" ", ""):
                label = str(x.get("from") or to)
            else:
                # K26: the group's name is the row's heading already: "Ignore clients", not "Queue cleaning: Ignore
                # clients" on every line
                head, sep, rest = label.partition(": ")
                group = config_key_name(name)
                if sep and rest and (head == group or group.startswith(head + " ") or head.startswith(group)):
                    label = rest[:1].upper() + rest[1:]
            what = import_line_words(x)
            key = (label, what, str(x.get("from") or ""), does_to(to))
            count[key] = count.get(key, 0) + 1
    for (label, what, frm, does), n in count.items():
        lines.append(f"<li>{_e(label)}{': <b>' + _e(what) + '</b>' if what else ''}"
                     + (f" <span class=mut>(× {n})</span>" if n > 1 else "")
                     + (f" <small class=mut>from {wb_text(frm)}</small>" if frm else "")
                     + "".join(f"<br><b>{_e(w[:1].upper() + w[1:])}</b>" for w in does) + "</li>")
    if not lines:
        return ""
    return ("<ul class=help>" + "".join(lines[:cap]) + "</ul>"
            + (f"<p class=mut>and {len(lines) - cap} more settings (see the full list below)</p>"
               if len(lines) > cap else ""))


CONNECTION_WORDS = {"static": "Static (a fixed address for each app. On Unraid, Local adds the cache, mover and "
                               "parity checks)",
                    "local": "Local (Unraid: reads each app's address and key from its appdata folder)"}


def arr_word(lib):
    """the app a library is, for "Radarr says: …" (radarr-4k → Radarr); "Radarr/Sonarr" when the name says none"""
    n = str(lib or "").lower()
    return next((a for a in ("Radarr", "Sonarr", "Lidarr") if n.startswith(a.lower())), "Radarr/Sonarr")


_QR_SIZE = re.compile(r"\(the file is ([\d.]+ ?[GMT]B)\)", re.I)


# Lidarr's reasons for not importing an album: each says that it isn't sure which album, or which tracks, these are
_QR_ALBUM = re.compile(r"(unmatched|missing) tracks|(album|track) match is not close enough|(similar|matching) album", re.I)


def queue_reason_words(raw, lib=None, size=None, can_import=True, app=None):
    """a download the arr won't import, its reason in plain words (the arr's own text is shown in small print under
    it), or '' when the reason is already plain or unknown. size: the download's bytes (the queue report's), so a
    "sample" too big to be one says so; can_import: the row has Import… (else no button is named).
    app: the app's name when the caller knows it (queue_app)"""
    t = str(raw or "")
    app_ = app or arr_word(lib)
    what = {"Radarr": "movie", "Sonarr": "episode", "Lidarr": "album"}.get(app_, "title")
    if app_ == "Lidarr" and _QR_ALBUM.search(t):
        return "Lidarr isn't sure which album this is, or not every track fits it, so it wants you to choose."
    asks = ": Import… shows the file and asks first." if can_import else "."
    if re.match(r"\s*(import rejected: )?sample\b", t, re.I):
        m = _QR_SIZE.search(t)
        big = (size_text(size) if isinstance(size, (int, float)) and not isinstance(size, bool) and
               size >= arrtool.FORCE_IMPORT_SAMPLE_MIN_MB * 1e6 else None)
        if m or big:
            return f"{app_} thinks this is a sample clip, but at {m.group(1) if m else big} it is probably the whole {what}{asks}"
        return f"{app_} thinks this is a sample clip, not the {what}: check the file before you import it."
    if re.search(r"failed to import|file(s)? in it not imported", t, re.I):
        return f"{app_} did not import all of it, and the reason it gives is no verdict on the release: look at it there."
    if re.search(r"unable to determine if file is a sample", t, re.I):
        return f"{app_} can't tell if this is a sample clip{asks}"
    if re.search(r"matched to (movie|series) by id|via grab history", t, re.I):
        return (f"{app_} matched this download by its ID, not by its name, so it wants you to confirm the match "
                "before it imports.")
    if re.search(r"not an? (custom format |quality revision |quality )?upgrade", t, re.I):
        return f"{app_} already has a file at least this good, so it won't import this one."
    if re.search(r"no files found are eligible|no video files", t, re.I):
        return f"No {'music' if app_ == 'Lidarr' else 'video'} file {app_} can import was found in this download."
    if re.search(r"unknown (movie|series)|unable to identify", t, re.I):
        return f"{app_} can't tell which {'show' if app_ == 'Sonarr' else what} this is: pick it by hand."
    return ""


# where a report job's findings are when its To fix areas hold no row: its own page, by name
FINDINGS_PAGE_WORDS = {"/indexers": "Indexers", "/apps": "Apps", "/upgrades": "Upgrades", "/mismatches": "Mis-scored files",
                       "/queue": "Queue", "/trash": "TRaSH", "/templates": "Templates", "/plex": "Plex",
                       "/media": "Media servers", "/indexers#rss-load": "Indexers, RSS load",
                       "/queue#q-blrep": "Queue, Blocklist", "/queue#q-regret": "Queue, Removals you might regret"}


# a To fix area in two or three words, where a line names several areas' counts side by side
FIX_AREA_SHORT = {"import": "broken files", "language": "audio language", "misscored": "mis-scored",
                  "mislabeled-remux": "Remux labels", "hdr": "4K HDR", "group": "release groups",
                  "legacy-group": "legacy groups", "legacy-risk": "legacy groups that score lower", "dubbed": "dubbed",
                  "subs": "subtitles", "tags": "tags", "torrents": "torrents", "storage": "storage",
                  "size": "far smaller than usual", "effrefuse": "Efficient would refuse", "subscore": "subtitle scores",
                  "fileonly": "only the file can fix", "unmonitored": "unmonitored", "at-quality": "at your quality",
                  "plex": "out of step", "unmanaged": "in no app", "lists": "import lists", "seasons": "new seasons",
                  "setup": "app setup", "settings": "app settings", "safety": "safety", "watch": "for Efficient",
                  "keep": "for Keep", "worse": "better before", "idle": "not watched", "notify": "notifications"}


FIX_LEFT_OUT = (("notes", "note", "notes"), ("filed", "filed as fine", "filed as fine"), ("staged", "staged", "staged"),
                ("hidden", "hidden", "hidden"), ("resolved", "resolved since", "resolved since"))


def fix_left_out(tally, areas):
    """1.1.3 (SAME-4): {kind: n} of To fix's rows in areas that its number leaves out (fix_area_tally's kinds)"""
    c = {k: sum(_int(((tally or {}).get(a) or {}).get(k)) for a in areas) for k, *_w in FIX_LEFT_OUT}
    return {k: v for k, v in c.items() if v}


def fix_fewer_words(first, total, left):
    """why To fix's number (total) is under a report's own (first): what isn't counted, and rows that hold several"""
    left = left if isinstance(left, dict) else {}
    parts = [f"{_int(left.get(k)):,} {one if _int(left.get(k)) == 1 else many}" for k, one, many in FIX_LEFT_OUT
             if _int(left.get(k))]
    several = "a row can hold several" if total + sum(_int(v) for v in left.values()) < first else ""
    said = (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]) + (
        " isn't counted" if sum(_int(v) for v in left.values()) == 1 else " aren't counted") if parts else ""
    return f"Not {first:,}: " + (", and ".join(x for x in (several, said) if x) or "a row can hold several")


def job_findings_link(n, kind, counts=None, summary="", left=None):
    """Tasks: a job that found something links to where its findings are fixed (its To fix section). counts: To fix's
    {area: n}; with them the link goes to the first of its areas that has rows and says how many rows To fix holds
    (a report counts files, To fix rows), or to its own page (the scorecard's flagged indexers: Indexers) when
    To fix holds none. left: fix_left_out's rows that number leaves out"""
    areas = FIX_SOURCES.get(n)
    if kind not in ("findings", "counted") or update_waiting_words(summary):     # an update's changes: on Changes
        return ""
    own = FINDINGS_LINK.get(n) or REPORT_COUNT_RX.get(n, (None, ""))[1]
    if not areas and n != "fleet" and own in FINDINGS_PAGE_WORDS:     # one page of its own (RSS load); fleet has its line
        return f"<div><a href='{_e(own)}'>See them on {_e(FINDINGS_PAGE_WORDS[own])}&nbsp;→</a></div>"
    if counts is not None and areas:
        have = [a for a in areas if _int(counts.get(a))]
        if have:
            total = sum(_int(counts.get(a)) for a in have)
            # G1 S3: two areas (the import check's broken files and audio language) are named, so the number adds up
            # to the ones To fix shows
            parts = (" <span class=mut>(" + ", ".join(f"{_int(counts.get(a)):,} {_e(FIX_AREA_SHORT.get(a, a))}"
                                                       for a in have) + ")</span>" if len(have) > 1 else "")
            # live review 2026-12-21 (system-11): a report's own count above To fix's rows says why they differ,
            # so the rest don't read as lost
            m = re.match(r"\D{0,40}?(\d[\d,]*)", summary_text(summary) if summary else "")
            first = _int(m.group(1).replace(",", "")) if m else 0
            why = (f"<div class=mut title='To fix counts the rows to do: one row can hold several files. Notes and rows "
                   f"that are filed as fine, staged, hidden or resolved since the check aren&#x27;t counted'>"
                   f"{_e(fix_fewer_words(first, total, left))}</div>"
                   if first > total else "")
            if n == "queue-clean":          # SAME-6: one download a row; the others are flagged on Queue alone
                first = queue_found_n(summary)
                rest = first - total - sum(_int(v) for v in (left or {}).values())
                why = (f"<div class=mut>The other {rest:,} {'is' if rest == 1 else 'are'} on <a href='/queue'>Queue</a> "
                       "alone</div>" if rest > 0 else "")
            return (f"<div><a href='{_e('/fix?area=' + have[0])}'>{plural(total, 'row')} on To fix →</a>{parts}"
                    f"</div>{why}")
        page_ = FINDINGS_LINK.get(n) or REPORT_COUNT_RX.get(n, (None, ""))[1]
        if page_ in FINDINGS_PAGE_WORDS:
            return f"<div><a href='{_e(page_)}'>See them on {_e(FINDINGS_PAGE_WORDS[page_])}&nbsp;→</a></div>"
        return ""             # nothing left on To fix (hidden, or fixed since): no link to an empty section
    if not areas:                 # a report job whose findings have their own To fix area (new release groups)
        link = FINDINGS_LINK.get(n, "")
        return (f"<div><a href='{_e(link)}'>See them on To fix&nbsp;→</a></div>" if link.startswith("/fix?") else "")
    a = areas[0]
    return (f"<div><a href='{_e('/fix?tab=' + FIX_TAB_OF.get(a, 'suggestions') + '#' + a)}'>See them on To fix&nbsp;→</a>"
            "</div>")


def whatif_pos_word(t):
    """where the rank data lists a group, in words: 'x264 list br1' -> 'x264 Tier 1', 'x264 list sonarr_web2' ->
    'x264 Tier 2 (WEB)', a rank key as its format's name; never the list's internal id"""
    return rank_pos_words([t])


def whatif_totals(r):
    tot = {"up": 0, "down": 0, "libs_down": [], "f_up": 0, "f_down": 0, "g_up": 0, "g_down": 0, "f_held": 0, "f_unread": 0,
           "f_kept": 0}
    for n, res in (r.get("instances") or {}).items():
        c = res.get("counts") or {} if isinstance(res, dict) else {}
        up, down = _int(c.get("files_up")) + _int(c.get("grabs_up")), _int(c.get("files_down")) + _int(c.get("grabs_down"))
        tot["up"] += up
        tot["down"] += down
        for k in ("f_up", "f_down", "g_up", "g_down"):
            tot[k] += _int(c.get(("files_" if k[0] == "f" else "grabs_") + k[2:]))
        tot["f_held"] += _int(c.get("files_down_held"))
        tot["f_unread"] += _int(c.get("files_down_unread"))
        tot["f_kept"] += _int(c.get("files_down_kept"))
        if down:
            tot["libs_down"].append(n)
    return tot


def whatif_lead(r, group, tier):
    """What if: the verdict first: does this move make files score higher or lower, and what follows"""
    if not (r.get("files_at") or r.get("grabs_at")):
        return ""
    tot = whatif_totals(r)
    to = tier_word(tier) if tier != "none" else "no rank"
    if not tot["up"] and not tot["down"]:
        return (f"<p class=pans><b>Moving {_e(group)} to {_e(to)} changes no file's score today</b>: only how its "
                "future releases score.</p>")
    def what(d_):
        return " and ".join(x for x in (plural(tot["f_" + d_], "file") if tot["f_" + d_] else "",
                                        plural(tot["g_" + d_], "recent grab") if tot["g_" + d_] else "") if x)
    if tot["down"] and not tot["up"]:
        # 1.1.3 (CHG-3): a file a guard holds is never the search's to replace; RSS has no such guard
        # 1.1.9: nor is one still over its profile's line, or in a profile that never upgrades: nothing replaces those
        kept, held = min(tot["f_kept"], tot["f_down"]), tot["f_held"]
        k = tot["f_down"] - kept
        them = "it" if k == 1 and not kept else f"{k:,} of them" if kept else "them"
        then = (f". No better score replaces {'it' if kept == 1 else 'them'}: {'it is' if kept == 1 else 'they are'} still over "
                "the line where upgrades stop, or in a profile that never upgrades" if kept and not k else "" if not k else
                f". The upgrade search leaves {them} alone (its guards hold {them}), but RSS may still replace {them}"
                if held >= k else f". The upgrade search and RSS may replace {them}" + (
                    f" (the search leaves {held:,} of them alone: its guards hold {'it' if held == 1 else 'them'})"
                    if held else "") + (
                    f". {'It' if k == 1 else 'Some'} may be picked by hand, and the search leaves "
                    f"{'it' if k == 1 else 'those'} alone: the next audit and search preview will tell" if tot["f_unread"] else ""))
        return (f"<p class=pans><b>This move makes {what('down')} score "
                f"lower</b> (in {_e(', '.join(tot['libs_down']))}){then}. "
                "Check the rank before you stage it.</p>")
    if tot["up"] and not tot["down"] and whatif_stacked(r):
        return (f"<p class=pans><b>This move makes {what('up')} score higher, but some only because they would match "
                "two ranks at once</b>: read the warning below before you stage it.</p>")
    if tot["up"] and not tot["down"]:
        return (f"<p class=pans><b>This move makes {what('up')} score "
                "higher</b>: they would be kept over releases they lose to today.</p>")
    return (f"<p class=pans><b>Mixed: {tot['up']:,} score higher, {tot['down']:,} lower.</b> The tables below show "
            "which.</p>")


def ladder_variant_names(v, profiles):
    """the profile names a variant column stands for: each scored base profile with its " · Keep" (say) ending"""
    return [f"{p}{arrtool.SEP}{v}" for p in profiles or []]


def ladder_spellings(rows):
    """names that differ only in case on different rank rows (Kira on one rank, KIRA on another) -> [[(name, rank)]]:
    one line each on the page, so two spellings don't read as a bug"""
    seen = collections.defaultdict(lambda: collections.OrderedDict())
    for r in rows:
        for g in r.get("groups") or []:
            seen[str(g).lower()].setdefault(str(g), LQ_ROW_WORDS.get(r.get("tier")) or str(r.get("cf") or
                                                                                              r.get("tier") or ""))
    return [list(by.items()) for _k, by in sorted(seen.items()) if len(by) > 1 and len(set(by.values())) > 1]


def tiers_lead(d, lib, vs):
    """the Rank ladder's lead: higher rows win (what the library prefers, in order), which column a title's profile
    uses, and when the arr replaces a file. The rest of "how to read this" is tiers_notes, in the bullets under it"""
    profs = [p for p in d.get("profiles") or [] if isinstance(p, str)]
    std = (f"Titles on {_e(', '.join(profs[:3]))}{' …' if len(profs) > 3 else ''} use the <b>Standard</b> column."
           if profs else "Its titles use the <b>Standard</b> column.")
    return (f"<p class=pans><span class=ln><b>Higher rows win: {_e(lib)} prefers files from the ranks near the top.</b></span>"
            f"<span class=ln>{std}</span><span class=ln>Radarr/Sonarr replaces a file only when a release on a better "
            "rank scores at least the profile's minimum upgrade step more.</span></p>")


def tiers_notes(d, vs):
    """the Rank ladder's "how to read this" bullets (plain text, escaped by help_list): what a "Tier N" in a format's
    name means (only when this ladder has one), the other columns, and why a group can be on more than one rank
    (counted once; spellings of one name said plainly)"""
    rows = [r for r in d.get("rows") or [] if isinstance(r, dict)]
    profs = [p for p in d.get("profiles") or [] if isinstance(p, str)]
    out = []
    # a "Tier N" name from this ladder, one whose N isn't its # where there is one
    named = [(k, str(r.get("cf")), re.search(r"\bTier (\d+)", str(r.get("cf") or ""))) for k, r in enumerate(rows, 1)]
    named = [(k, cf, int(m.group(1))) for k, cf, m in named if m]
    tiered = next((cf for k, cf, n in named if n != k), named[0][1] if named else "")
    if tiered:
        out.append(f"A name such as “{tiered}” is the format's name in Radarr/Sonarr, so its number doesn't always "
                   "follow #.")
    if vs:
        # one column a line
        out.extend(f"The {v} column: {v} for titles on "
                   f"{', '.join(ladder_variant_names(v, profs)[:2]) or 'its ' + v + ' copy'}." for v in vs)
        out.append("Bold marks a score that differs from Standard.")
    where = collections.defaultdict(set)
    shown = {}
    for k, r in enumerate(rows, 1):
        for g in r.get("groups") or []:
            key = str(g).lower()
            where[key].add(k)
            shown.setdefault(key, [])
            if str(g) not in shown[key]:
                shown[key].append(str(g))
    # spellings of one name first (they read as a bug otherwise), then by name
    doubles = sorted((k for k, ks in where.items() if len(ks) > 1), key=lambda k: (len(shown[k]) == 1, k))
    if doubles:
        names = [" / ".join(shown[k]) for k in doubles]
        out.append(f"{plural(len(doubles), 'group')} {'is' if len(doubles) == 1 else 'are'} on more than one rank "
                   f"({', '.join(names[:4])}{' …' if len(names) > 4 else ''}): each of those ranks matches a "
                   "different kind of their releases (for example WEB or disc, x265 or x264).")
    sp = ladder_spellings(rows)
    for one in sp[:2]:
        ns = [n for n, _r in one]
        out.append(f"{', '.join(ns[:-1])} and {ns[-1]} are {len(ns)} spellings of one name: "
                   + ", ".join(f"{n} is on {r_}" for n, r_ in one) + ".")
    if len(sp) > 2:
        out.append(f"… and {plural(len(sp) - 2, 'more name')} spelled more than one way.")
    return out


def profile_diffs(libs):
    """[(library, difference)]: every managed profile setting whose arr value differs from the config, as the Apps
    check last read them (profile_compare). Profiles' lead counts it, and Changes names it when its plan says nothing
    is left (G1 S4): one list for both pages"""
    return [(lb["instance"], x) for lb in libs or [] if isinstance(lb, dict) and lb.get("live")
            for x in profile_compare(lb, count="list") or []]


def profiles_plan_note(n, libs_n, read_at, plan):
    """(G1 S4) Profiles reads the arrs' profiles with the Apps check; Changes' plan reads them when it runs. When
    Profiles lists N differing settings but the last good plan found nothing to change, the page says which read is
    newer and what to press, so the two pages never just contradict each other. plan: {"at", "nothing"} -> html"""
    plan = plan if isinstance(plan, dict) else {}
    if not n or not plan.get("nothing") or not plan.get("at"):
        return ""
    ra, pa = parse_iso(read_at), parse_iso(plan.get("at"))
    what = f"{plural(n, 'profile setting')} in {plural(libs_n, 'library', 'libraries')}"
    if ra and pa and ra > pa:
        return (f"<p class=warn id=profiles-vs-plan>Profiles lists {what} that differ from your config (read "
                f"{when_text(read_at)}), after the last plan ({when_text(plan['at'])}) found nothing to "
                "change: run the plan again on <a href='/changes'>Changes</a> to include them.</p>")
    seen = f" ({when_text(read_at)})" if read_at else ""
    # nothing to do here (the newer read found them matching): what holds first, then why Profiles still lists them,
    # never two sentences that read as a contradiction (1.1.2, S10-13)
    return (f"<div class=note id=profiles-vs-plan><p>Profiles match your config (checked by the plan "
            f"{when_text(plan['at'])}). Profiles' own list{seen} is older: Check again on "
            f"<a href='/profiles'>Profiles</a> to refresh it.</p></div>")


def changes_profiles_note(cs):
    """profiles_plan_note for Changes, from changes_status' "profiles" """
    pp = (cs or {}).get("profiles") if isinstance((cs or {}).get("profiles"), dict) else {}
    return profiles_plan_note(_int(pp.get("n")), _int(pp.get("libs")), pp.get("at"), pp.get("plan"))


def profiles_score_lines(diffs, plan_profiles):
    """review 5 (A5): a library where Changes counts more quality profiles than this page lists (Changes also counts a
    profile whose only change is a format score, and scores aren't settings): one line each, saying why. diffs:
    profile_diffs; plan_profiles: {library: the plan's quality profiles changed} -> [text]"""
    if not isinstance(plan_profiles, dict):
        return []
    here = collections.defaultdict(set)
    for n, x in diffs:
        if x[0] == "Quality profile":
            here[n].add(x[1])
    out = []
    for n in sorted({n for n, _ in diffs}):
        k = _int(plan_profiles.get(n))
        if k > len(here[n]):
            out.append(f"On Changes, {n} shows {plural(k, 'profile')}: that also counts profiles whose format "
                       "scores change, and scores are listed there, not here.")
    return out


def profiles_unread_line(libs):
    """1.1.2 (R20-13): the libraries the last Apps check couldn't read (no live profiles), named first: '' when every
    library was read"""
    bad = [str(lb.get("instance")) for lb in libs if isinstance(lb, dict) and not lb.get("live")
           and not lb.get("protected")]
    if not bad:
        return ""
    who = bad[0] if len(bad) == 1 else ", ".join(bad[:-1]) + " and " + bad[-1]
    return (f"<p class=warn id=profiles-unread><b>{_e(who)} couldn't be read</b> by the last Apps check, so "
            f"{'its' if len(bad) == 1 else 'their'} profiles aren't shown. Fix {'it' if len(bad) == 1 else 'them'} on "
            "<a href='/apps'>Apps</a>, then press Check again.</p>")


def profiles_stale_line(read_at, before_apply, plan):
    """1.1.2 (F1-01): one line in place of three when the Apps check read the profiles before the last Apply: when
    each happened, what the later plan found, and Check again (the toolbar's own read-only job)"""
    plan = plan if isinstance(plan, dict) else {}
    ra, pa = parse_iso(read_at), parse_iso(plan.get("at"))
    later = " The plan " + when_text(plan["at"]) + " found them matching." \
        if plan.get("nothing") and pa and ra and pa > ra else ""
    ap = f" ({when_text(before_apply)})" if isinstance(before_apply, str) and before_apply else ""
    # 1.1.2 (S10-01): the sentence is one span, so the flex row holds two items (it and Check again), never a gap
    # around each time
    return (f"<p class='mut pfstale' id=profiles-before-apply><span>Read{' ' + when_text(read_at) if read_at else ''}"
            f", before the last Apply{ap}.{later}</span> "
            + post_form("/jobs/run", {"job": "fleet", "back": "/profiles", "via": "toolbar"}, "Check again", "small",
                        aria="Check again: read the profiles from Radarr and Sonarr now")
            + "</p>")


def profiles_lead(libs, plan=None, read_at=None, plan_profiles=None, before_apply=False):
    """Profiles: the plain answer: how many managed settings the next Apply changes, each in words (now → after),
    and where the scored profiles are chosen. plan: {"at", "nothing"} of the last good plan (profiles_plan_note).
    plan_profiles: {library: quality profiles the plan changes} (profiles_score_lines). before_apply: the profiles
    were read before the last Apply that passed (1.1.1; its time, or True): one line says so (profiles_stale_line),
    never "will change on the next Apply". 1.1.2 (R20-13): the libraries that couldn't be read come first, and
    "match" is said only about the ones that were read"""
    diffs = profile_diffs(libs)
    unread = profiles_unread_line(libs)
    where = (" Which profiles get scored is chosen on <a href='/settings?tab=libraries'>Settings → Libraries</a>.")
    stale = profiles_stale_line(read_at, before_apply, plan) if before_apply else ""
    read = [lb for lb in libs if isinstance(lb, dict) and lb.get("live")]
    if not diffs and not stale:
        if not read:
            return unread or ("<p class=pans><b>No library's profiles have been read yet.</b> The Apps check reads "
                              f"them: press Check again.{where}</p>")
        # "managed" is a library's type too (Read only / Managed): the lead says what it checked instead
        # the upgrades / language clause only where Optimizearr sets one of them in some profile
        sets = {k for lb in read for p in (lb["live"].get("quality") or []) if isinstance(p, dict)
                for k, v in profile_tool_sets(lb, p).items() if v and k != "scored"}
        what = " and ".join(w for k, w in (("upgrades", "upgrades"), ("language", "language")) if k in sets)
        of = "" if len(read) == len([lb for lb in libs if isinstance(lb, dict)]) else \
            f" in the {plural(len(read), 'library', 'libraries')} read"
        return unread + ("<p class=pans><b>The next Apply changes no profile setting</b>" + of
                         + ": the settings your config names match"
                         + (f", and the scored profiles already have the {what} Optimizearr sets" if what else "")
                         + f". Their format scores are planned on <a href='/changes'>Changes</a>.{where}</p>")
    libs_n = len({n for n, _ in diffs})
    if not diffs and stale:
        return unread + stale

    def one(n, x):
        what, label, field, now, after = x
        unit = " min" if "delay" in field.lower() and str(now).isdigit() and str(after).isdigit() else ""
        a_, b_ = str(now).split(", "), str(after).split(", ")
        if field.lower() == "qualities" and a_ != b_ and sorted(a_) == sorted(b_):
            # the same qualities in another order: say which one moves up
            return f"{n} {label}: quality order, {b_[0]} first instead of {a_[0]}"
        return f"{n} {label}: {field.lower()} {now}{unit} → {after}{unit}"
    # P2-4 (1.0.6): the answer in one sentence; each change (now → after) one line in a closed fold under it, so a
    # phone reaches the libraries without a wall of bold text first
    cap = 30
    items = "".join(f"<li>{_e(one(n, x))}</li>" for n, x in diffs[:cap]) + (
        f"<li class=mut>and {len(diffs) - cap} more</li>" if len(diffs) > cap else "")
    if stale:
        # 1.1.2 (F1-01): read before the last Apply: one line, what differed then folded under it
        # the counts ride on the line, as on the lead they replace (tools/numbers_table.py reads them there)
        stale = stale.replace("id=profiles-before-apply>",
                              f"id=profiles-before-apply{data_counts(settings=len(diffs), libraries=libs_n)}>", 1)
        return (unread + stale + f"<details class='hfold pchg'><summary>What differed when they were read "
                f"({len(diffs)})</summary><ul class=help>{items}</ul></details>")
    # round 2: one fact a line, not one chained sentence
    head = (f"{plural(len(diffs), 'setting')} in {plural(libs_n, 'library', 'libraries')} "
            f"will change on the next Apply</b> on <a href='/changes'>Changes</a>.</span> "
            "<span class=ln>Everything else already matches.</span> ")
    return (unread + f"<p class=pans{data_counts(settings=len(diffs), libraries=libs_n)}><span class=ln><b>" + head
            + "".join(f"<span class=ln>{_e(x)}</span> " for x in profiles_score_lines(diffs, plan_profiles))
            + f"<span class=ln>{where.strip()}</span></p>" + profiles_plan_note(len(diffs), libs_n, read_at, plan)
            + f"<details class='hfold pchg'><summary>What changes ({len(diffs)})</summary>"
            f"<ul class=help>{items}</ul></details>")


def scorecard_batch_list(rep):
    """the indexers Set the suggested priorities… would set, in the report's order: arrtool's own rule
    (suggested_priority_moves: the report's stamp, exactly one Prowlarr id by that name in the scorecard's health rows,
    a suggestion of 1..50 that differs) less the ones set just now, at most FIX_TARGETS_MAX -> [name]. render_scorecard
    counts its button from it and indexers_lead names it, so the page says what arrtool does"""
    if not isinstance(rep, dict) or not isinstance(rep.get("indexers"), list) or \
            not arrtool.scorecard_stamp(rep.get("at")):
        return []
    ih_ = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    ids = collections.Counter(str(x.get("name")) for x in ih_.get("rows") or [] if isinstance(x, dict)
                              and isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool)
                              and 0 < x["id"] < 2 ** 31) if isinstance(ih_.get("rows"), list) else {}

    # the same leave-outs as arrtool: an indexer off in Prowlarr, or one whose definition is gone
    skip = {str(x.get("name")) for x in ih_.get("rows") or [] if isinstance(x, dict)
            and arrtool.priority_move_skipped(x)} if isinstance(ih_.get("rows"), list) else set()

    def num(v):
        return isinstance(v, int) and not isinstance(v, bool)
    return [str(r.get("indexer")) for r in rep["indexers"] if isinstance(r, dict) and ids.get(str(r.get("indexer"))) == 1
            and str(r.get("indexer")) not in skip and num(r.get("suggest")) and num(r.get("priority")) and 1 <= r["suggest"] <= 50
            and r["suggest"] != r["priority"] and not arrtool.priority_no_guide(r)
            and not r.get("set_now")][:arrtool.FIX_TARGETS_MAX]


def scorecard_left_out(rep):
    """the suggestions the Grab results table shows (a → number) that Set the suggested priorities… leaves out, each
    with why, in the report's order: [(name, why)]. Arrtool's own leave-outs (scorecard_batch_list): an indexer off in
    Prowlarr, one whose definition is gone, one not matched to exactly one Prowlarr indexer, past the cap a press"""
    if not isinstance(rep, dict) or not isinstance(rep.get("indexers"), list):
        return []
    batch = set(scorecard_batch_list(rep))
    if not batch:
        return []
    ih_ = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    hrows = [x for x in ih_.get("rows") or [] if isinstance(x, dict)] if isinstance(ih_.get("rows"), list) else []
    out = []
    for r in rep["indexers"]:
        if not isinstance(r, dict) or r.get("suggest") is None or r.get("suggest") == r.get("priority") or \
                r.get("set_now") or str(r.get("indexer")) in batch:
            continue
        name = str(r.get("indexer"))
        mine = [x for x in hrows if str(x.get("name")) == name]
        if any(x.get("enable") is False for x in mine):
            why = "off in Prowlarr"
        elif any(x.get("no_definition") is True for x in mine):
            why = "its definition is gone from Prowlarr"
        elif len(mine) != 1:
            why = "not matched to one Prowlarr indexer"
        elif arrtool.priority_no_guide(r):
            why = ("too few finished grabs to rank by" if arrtool.priority_no_guide(r) == "few" else
                   "Prowlarr's grab count is too far from Radarr and Sonarr's")
        else:
            why = f"past the {arrtool.FIX_TARGETS_MAX} a press"
        out.append((name, why))
    return out


def scorecard_suggested_numbers(rep):
    """the indexers Set the suggested priorities… would set, with each one's number: {name: suggested priority}
    (scorecard_batch_list's names, the report's own suggestion). {} without a batch"""
    names = set(scorecard_batch_list(rep))
    if not names:
        return {}
    return {str(r.get("indexer")): r["suggest"] for r in rep["indexers"] if isinstance(r, dict)
            and str(r.get("indexer")) in names}


def scorecard_batch_names(rep):
    """scorecard_batch_list as a set of names"""
    return set(scorecard_batch_list(rep))


LOW_IMPORT_SHARE = 40        # an enabled indexer whose grabs import less often than this is named in the lead (red)


def indexers_turned_off(fleet):
    """1.1.8: the names of the indexers turned off in Prowlarr, from the Apps check (an empty set without one). A name
    that is also on (two rows of one name) isn't off"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) and isinstance(fleet.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    rows = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    return {str(r.get("name")) for r in rows if not r.get("enable")} - {str(r.get("name")) for r in rows if r.get("enable")}


def indexers_lead_counts(rep, fleet):
    """what the Indexers lead counts, from what was checked: {"enabled", "fine", "look", "off", "nodef", "low",
    "pending"}. enabled/fine/look/off/nodef: Prowlarr's rows in the Apps check (look: enabled and flagged or backed
    off; nodef: turned-off ones whose definition is gone). low: enabled indexers (by the Apps check; all, without one)
    whose scorecard share of grabs that import is under LOW_IMPORT_SHARE, as [(name, %)]. pending: the suggested
    priorities Set the suggested priorities… would set (scorecard_batch_list)"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) and isinstance(fleet.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    hrows = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    on = [r for r in hrows if r.get("enable")]
    off = [r for r in hrows if not r.get("enable")]
    look = [r for r in hrows if _indexer_needs_look(r)]
    off_names = {str(r.get("name")) for r in off}
    on_names = {str(r.get("name")) for r in on}
    low = []
    for r in (rep or {}).get("indexers") or [] if isinstance(rep, dict) and isinstance(rep.get("indexers"), list) else []:
        ok = r.get("success") if isinstance(r, dict) else None
        res = r.get("resolved") if isinstance(r, dict) else None
        # too few finished grabs to judge: not named
        few = isinstance(res, (int, float)) and not isinstance(res, bool) and res < arrtool.SCORE_MIN_GRABS
        if isinstance(ok, (int, float)) and not isinstance(ok, bool) and ok < LOW_IMPORT_SHARE and not few and \
                str(r.get("indexer")) not in off_names:
            # "enabled" only when the Apps check says so: a name Prowlarr no longer lists, an arr's own indexer,
            # or no Apps check at all is named without it
            low.append((str(r.get("indexer")), ok, str(r.get("indexer")) in on_names))
    # an enabled indexer that answers well but whose grabs seldom import doesn't "work normally" either
    look_names = {str(r.get("name")) for r in look}
    low_on = {n for n, _, _ in low if n not in look_names}
    return {"rows": len(hrows), "enabled": len(on), "look": look, "off": len(off),
            "fine": sum(1 for r in on if str(r.get("name")) not in look_names | low_on),
            "nodef": sum(1 for r in off if r.get("no_definition") is True), "low": low,
            "pending": len(scorecard_batch_list(rep))}


# the arrs' own health checks that are about indexers (1.1.2, F5-3): Indexers says them, not only Apps
INDEXER_HEALTH_SOURCES = ("IndexerStatusCheck", "IndexerLongTermStatusCheck", "IndexerRssCheck", "IndexerSearchCheck",
                          "IndexerProxyStatusCheck", "IndexerNoDefinitionCheck", "IndexerVIPCheck",
                          "IndexerVIPExpiredCheck")


def indexer_health_lines(fleet):
    """the indexer health messages of the last Apps check, each as (who: Prowlarr or the library, the check's source,
    error or warning, the app's message): Prowlarr's errors (any source) and indexer warnings, and each Radarr's and
    Sonarr's indexer warnings ("indexers unavailable"). Notes never count; the order is errors first"""
    if not isinstance(fleet, dict):
        return []
    out = []
    pr = fleet.get("prowlarr") if isinstance(fleet.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    for h in pr.get("health") or [] if isinstance(pr.get("health"), list) else []:
        if isinstance(h, dict) and h.get("source") == "IndexerNoDefinitionCheck" and ih.get("rows"):
            continue                 # the lead counts those itself ("2 can't work: their definition is gone")
        if isinstance(h, dict) and h.get("type") in ("error", "warning") and not health_is_note(h) and (
                h.get("type") == "error" or str(h.get("source") or "") in INDEXER_HEALTH_SOURCES):
            out.append(("Prowlarr", str(h.get("source") or ""), h["type"], str(h.get("message") or "")))
    insts = fleet.get("instances") if isinstance(fleet.get("instances"), dict) else {}
    for n, v in sorted(insts.items()):
        for h in (v.get("health") or []) if isinstance(v, dict) and isinstance(v.get("health"), list) else []:
            if isinstance(h, dict) and h.get("type") in ("error", "warning") and not health_is_note(h) \
                    and str(h.get("source") or "") in INDEXER_HEALTH_SOURCES:
                out.append((str(n), str(h.get("source") or ""), h["type"], str(h.get("message") or "")))
    out.sort(key=lambda x: (x[2] != "error", x[0] != "Prowlarr"))
    return out


def indexer_health_lead(lines):
    """the Indexers lead's first lines: each indexer health message with the app or library that raised it, the
    errors red. "" when there is none"""
    if not lines:
        return ""
    out = []
    for who, src, typ, msg in lines[:6]:
        said = health_words(src) if src and health_words(src) != src else ""
        text = msg.rstrip(".") or said or src
        out.append(f"<span class=ln><b class={'bad' if typ == 'error' else 'warn'}>{_e(who)}</b>: {_e(text)}."
                   + (f" <span class=mut>({_e(said)})</span>" if said and msg else "") + "</span>")
    if len(lines) > 6:
        out.append(f"<span class=ln>And {len(lines) - 6} more: <a href='/apps'>Apps</a> lists them.</span>")
    return ("<p class='pans ixhealth' id=ix-health><span class=ln><b>"
            f"{plural(len(lines), 'indexer health message')} from the apps</b> (their own checks, as of the last Apps "
            "check):</span>" + "".join(out) + "</p>")


def indexers_lead_tail(c, named=(), off_said=False):
    """the lead's counts after its first sentence: the turned-off indexers (and how many can't work), the enabled
    indexers whose grabs seldom import that the first sentence didn't name, and the suggested priorities waiting.
    off_said: the first sentence already said none is enabled, so only the can't-work note is added. The turned-off
    ones are notes on Apps, which opens on its warnings: the link opens the notes (1.1.3, STATUS-10)"""
    out = []
    if c["off"] and off_said:
        if c["nodef"]:
            out.append(f"{plural(c['nodef'], 'indexer')} can't work: {'its' if c['nodef'] == 1 else 'their'} "
                       "definition is gone, see <a href='/apps?psev=info#prowlarr'>Apps</a>.")
    elif c["off"]:
        out.append(f"{plural(c['off'], 'indexer')} {'is' if c['off'] == 1 else 'are'} turned off in Prowlarr"
                   + (f" ({c['nodef']} can't work: {'its' if c['nodef'] == 1 else 'their'} definition is gone, see "
                      "<a href='/apps?psev=info#prowlarr'>Apps</a>)" if c["nodef"] else "") + ".")
    low = [x for x in c["low"] if x[0] not in named]
    if low:
        out.append(" ".join(f"<b class=bad>{_e(n)}</b> is enabled, but only {_e(round(ok))}% of its grabs import."
                            if en else f"Only {_e(round(ok))}% of <b class=bad>{_e(n)}</b>'s grabs import."
                            for n, ok, en in low[:3]) + (f" And {len(low) - 3} more." if len(low) > 3 else ""))
    # review 5 (C6): one fact a line
    return "".join(f"<span class=ln>{x}</span>" for x in out)


def indexers_lead(rep, fleet):
    """Indexers: the plain answer, counting what was checked: which indexer needs a look and why, in words, and the
    suggested step; how many enabled ones work normally and how many are turned off (and can't work); enabled ones
    whose grabs seldom import; suggested priorities waiting. "Nothing to do here" only when none of these is left"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) and isinstance(fleet.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    hrows = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    score = {str(r.get("indexer")): r for r in (rep or {}).get("indexers") or [] if isinstance(r, dict)} \
        if isinstance(rep, dict) and isinstance(rep.get("indexers"), list) else {}
    hl = indexer_health_lines(fleet)
    if not hrows and not score:
        return indexer_health_lead(hl)
    c = indexers_lead_counts(rep, fleet)
    bad = c["look"]
    batch_names = scorecard_batch_names(rep)
    pend = (f"<span class=ln><a href='#suggested'>{plural(c['pending'], 'suggested priority', 'suggested priorities')}"
            f"</a> {'is' if c['pending'] == 1 else 'are'} waiting: Set the suggested priorities… lists each change and "
            "asks first.</span>") if c["pending"] else ""
    if not bad:
        n = c["fine"] if hrows else len(score) - len(c["low"])
        total = c["enabled"] if hrows else len(score)
        none_on = bool(hrows) and not c["enabled"]
        tail = indexers_lead_tail(c, off_said=none_on)
        en = "enabled indexer" if hrows and c["off"] else "indexer"
        if none_on:
            works = ("<b>The 1 indexer is turned off in Prowlarr</b>" if c["off"] == 1 else
                     f"<b>None of the {plural(c['off'], 'indexer')} is enabled in Prowlarr</b>")
        elif n and n == total and not (hrows and c["off"]):
            works = f"<b>All {plural(n, 'indexer')} work normally</b>" if n != 1 else \
                "<b>The 1 indexer works normally</b>"
        elif n:
            works = f"<b>{plural(n, en)} {'works' if n == 1 else 'work'} normally</b>"
        else:
            works = f"<b>No {en} works normally</b>"
        # never "nothing to do here" beside a health message about an indexer (F5-3)
        done = ": nothing to do here." if not c["low"] and not c["pending"] and n and not hl else "."
        return indexer_health_lead(hl) + f"<p class=pans><span class=ln>{works}{done}</span>" + tail + pend + "</p>"
    words = {"SLOW": "is slow to answer", "FAILING": "fails many of its searches", "ZERO-YIELD":
             "is searched but nothing is grabbed from it", "DISABLED": "is being backed off by Prowlarr"}
    one, said_batch = [], False
    for r in bad[:3]:
        nm = str(r.get("name") or "?")
        fl = r.get("flags") if isinstance(r.get("flags"), list) else []
        why = [words[f] for f in fl if isinstance(f, str) and f in words] or (
            ["is backed off by Prowlarr"] if r.get("disabled_till") else [])
        sc = score.get(nm) if isinstance(score.get(nm), dict) else {}
        ok = sc.get("success")
        if isinstance(ok, (int, float)) and not isinstance(ok, bool) and ok < 70:
            why.append(f"only {round(ok)}% of its grabs import")
        step = ""
        if isinstance(sc.get("suggest"), int) and isinstance(sc.get("priority"), int) and \
                sc["suggest"] > sc["priority"] and not sc.get("set_now"):
            # the buttons are explained once, under the tables that hold them; the lead only names the step
            step = f". Suggested: priority {_e(sc['priority'])} → {_e(sc['suggest'])}."
            if nm in batch_names:
                # I7: the button sets every one in the batch, so the lead names them all, not only this one's
                said_batch = True
                bl = scorecard_batch_list(rep)
                # round 4 (D4): the numbers are in the table below, not in the opening line
                step = (f". {plural(len(bl), 'suggested priority change')}"
                        # M24 (1.0.6): a link that jumps to the button, not one that reads as the button
                        + ": <a href='#suggested'>see them below ↓</a>.")
        one.append(f"<b>{_e(nm)}</b> {_e(' and '.join(why) or 'needs a look')}{step or '.'}")
    fine = (f"<span class=ln>{plural(c['fine'], 'other enabled indexer')} {'works' if c['fine'] == 1 else 'work'} "
            "normally.</span>" if c["fine"] else "")
    tail = indexers_lead_tail(c, {str(r.get("name")) for r in bad[:3]})
    # normal-size text: a list of what needs a look, not a headline (the answer line of the other pages)
    # one fact a line (review 5, C6): the count and the first indexer, each other one, the rest, the others, the tail
    head = f"<b>{plural(len(bad), 'indexer')} need{'s' if len(bad) == 1 else ''} a look</b>: "
    lines = [head + one[0]] + one[1:] + ([f"And {_e(len(bad) - 3)} more."] if len(bad) > 3 else [])
    return (indexer_health_lead(hl) + "<p class=ixlead>" + "".join(f"<span class=ln>{x}</span>" for x in lines) + fine + tail
            + ("" if said_batch else pend) + "</p>")


def why_case(t):
    """sentence_case for a reason that may start with a codec or a release name: "far too small" -> "Far too small",
    "x265 file" stays"""
    t = str(t or "")
    return sentence_case(t) if re.match(r"[a-z][a-z]", t) else t


def sentence_case(t):
    """the first letter upper case, the rest as it is ("x265" and "HEVC" keep their case)"""
    t = str(t or "")
    return t[:1].upper() + t[1:]


def mismatch_counts(mm, libs=None):
    """the one count of mis-scored files every page uses (Status, To fix, Mis-scored files, Tasks, Trends): files
    (each library's counts per cause, at least the rows listed: the report keeps 500 rows a library), groups (the
    library and cause pairs with files: To fix's rows), files per library and per cause, and the Radarr/Sonarr
    libraries the report didn't check with why ("read_only", or "not_audited": added since, or not answering)"""
    inst = (mm or {}).get("instances") if isinstance((mm or {}).get("instances"), dict) else {}
    per_lib, per_cause, groups = {}, collections.Counter(), 0
    for n, r in inst.items():
        if not isinstance(r, dict):
            continue
        rows = [x for x in r.get("rows") or [] if isinstance(x, dict) and isinstance(x.get("cause"), str)] \
            if isinstance(r.get("rows"), list) else []
        c = r.get("counts") if isinstance(r.get("counts"), dict) else {}
        by = collections.Counter(x["cause"] for x in rows)
        k_all = {str(k): max(_int(v), by.get(k, 0)) for k, v in c.items()}
        for k, v in by.items():
            k_all.setdefault(k, v)
        per_lib[str(n)] = sum(k_all.values())
        for k, v in k_all.items():
            per_cause[k] += v
            groups += 1 if v else 0
    unchecked = {}
    for n, lb in sorted((libs or {}).items()):
        if not isinstance(lb, dict) or lb.get("app") not in ("radarr", "sonarr") or n in inst:
            continue
        unchecked[n] = "read_only" if lb.get("mode") == "protect" else "not_audited"
    return {"files": sum(per_lib.values()), "groups": groups, "libs": per_lib, "causes": dict(per_cause),
            "unchecked": unchecked}


def mismatch_count_words(c):
    """"349 files in 4 groups" (a group: one library and one cause, a row on To fix)"""
    c = c or {}
    return f"{plural(_int(c.get('files')), 'file')} in {plural(_int(c.get('groups')), 'group')}"


UNCHECKED_WORDS = {"read_only": "Read only", "not_audited": "not in the last audit"}


def mismatch_causes_words(causes, before=False, no_rank=None, no_name=None, waiting=0):
    """the lead's second sentence: what the causes present mean, biggest first, each with its own fix. no_rank: (names
    that carry the codec and the group, rows) of x265 file matches no rank (no_rank_split), when the rows are known;
    no_name: the same for No stored release name. before: the audit is from before the last Apply (the banner above
    says Check again, so no line here repeats it). waiting: how many of x265 file matches no rank wait for their
    library's first full Apply (causes and no_rank are without them)"""
    out = []
    nm = sum(_int(causes.get(k)) for k in MISMATCH_NAMING_CAUSES)
    if nm:
        out.append(f"{plural(nm, 'file')} {'lacks' if nm == 1 else 'lack'} the codec or the release group in the "
                   "name: Rename… fixes a title, and the <a href='/naming'>Naming fix</a> renames the rest in the "
                   "libraries it covers")
    k = _int(causes.get("no_release_name"))
    if k:
        rg, rn = no_name if no_name else (k, k)
        out.append(f"{plural(k, 'file')} {'has' if k == 1 else 'have'} no stored release name, so "
                   f"{'it scores' if k == 1 else 'they score'} from the file name only: " + (
                       "replace a file from its title page, or leave it (it still plays fine)" if rg >= rn else
                       "Rename… on the row fixes those whose name lacks the codec or group" if not rg else
                       "Rename… on the row fixes those whose name lacks the codec or group. Replace the rest from "
                       "their title page, or leave them (they still play fine)"))
    k = _int(causes.get("no_tier_match"))
    gc, nr = no_rank if no_rank else (0, 0)
    if k and nr and gc < nr:
        # some of these names lack the codec (the cause only says the group is there): renaming fixes those
        # (an audit from before the last Apply: the banner above the lead says Check again, once on the page)
        out.append(f"{plural(k, 'file')} matched no rank: " + (f"{gc:,} of them already carry the codec and the "
                   "group. The rest lack the codec in the name (Rename… adds it)" if gc else
                   "their names lack the codec (Rename… adds it)"))
    elif k:
        out.append(f"{plural(k, 'file')} already {'carries' if k == 1 else 'carry'} the codec and the group but "
                   "matched no rank")
    if waiting:
        out.append(f"{plural(waiting, 'file')} {'waits' if waiting == 1 else 'wait'} for your first Apply: it adds the "
                   "ranks these names match")
    return ("<ul class=alist>" + "".join(f"<li>{sentence_case(x)}.</li>" for x in out) + "</ul>") if out else ""


def mismatches_source_line(at, unchecked=None):
    """the lead's one gray line under it: the audit's age, then the libraries it doesn't check, each with why: "From
    the audit 10 h ago · not checked: radarr-4k (read only), sonarr-4k (not in the last audit)." (mismatches-head:
    one line, never three loose ones)"""
    nc = ", ".join(f"{_e(n)} ({_e(UNCHECKED_WORDS.get(w, w))})" for n, w in sorted((unchecked or {}).items()))
    head = f"From the audit {when_text(at)}" if at else ""
    if not head and not nc:
        return ""
    return ("<p class='mut msrc'>" + head + (" · not checked: " if head and nc else "Not checked: " if nc else "")
            + nc + ".</p>")


def mismatches_lead(mm, libs=None, filt=None, full=None, before=False, at=None, first=None):
    """Mis-scored files: the plain answer: how many files score wrong ("N files in M groups", the count every page
    uses), what the causes present mean, and the libraries the audit doesn't check. filt: the page's filters when one
    is on (mm is then the filtered report: nothing left says nothing matches, never "no mis-scored files"). full: the
    report before the filters: the totals and "Not checked" come from it, so a filtered page never calls the other
    libraries unchecked. before: the audit is from before the last Apply. at: the audit's time (the source line).
    first: the libraries before their first full Apply (Service.first_day)"""
    full = full if isinstance(full, dict) else mm
    src = mismatches_source_line(at)
    allc = mismatch_counts(full, libs)
    here = mismatch_counts(mm)
    filt = filt or {}
    lib = filt.get("lib") if filt.get("lib") and (filt.get("lib") in (libs or {}) or
                                                   filt.get("lib") in allc["libs"]) else None
    # live review (library-13): the shared library notice (lib_filter_note), as Upgrades, Queue and Storage say it
    showing = lib_filter_note("/mismatches", lib, last=bool(filt.get("_rem"))) if lib else ""
    if lib and lib in allc["unchecked"]:
        why = allc["unchecked"][lib]
        return showing + (
            f"<p class=pans><b>{_e(lib)} is not checked</b> (Read only): the audit doesn't score a Read only "
            "library's files, so this page can't say whether they score right.</p>" if why == "read_only" else
            f"<p class=pans><b>{_e(lib)} is not checked</b>: the last audit didn't look at it (it was added since, "
            "or didn't answer). Check again runs the audit now.</p>") + src
    total = here["files"]
    if not total and (filt.get("q") or filt.get("kind")):
        return showing + nothing_matches(filt.get("q"), clear_url("/mismatches"), f" in {lib}" if lib else "") + src
    tail = mismatches_source_line(at, allc["unchecked"])
    if not total and lib:
        # an empty filtered list never reads as the whole answer: what the other libraries hold is said too
        others = (f" The other libraries have {plural(allc['files'], 'mis-scored file')}: "
                  f"<a href='/mismatches?lib='>show every library</a>." if allc["files"] else "")
        return showing + (
            f"<p class=pans><b>No mis-scored files in {_e(lib)}</b> at the last audit, which ran before the last "
            f"Apply.{others}</p>" if before else
            f"<p class=pans><b>No mis-scored files in {_e(lib)}</b>: every file there scores as its name says."
            f"{others}</p>") + tail
    if not total and allc["unchecked"] and not allc["libs"]:
        # 1.1.10: with every library Read only, nothing was scored, so there is nothing to call right
        return f"<p class=pans><b>No library was checked</b>, so this page can't say whether files score right.</p>{tail}"
    if not total:
        return (f"<p class=pans{data_counts(files=0, groups=0)}><b>No mis-scored files</b>: every file scores as its "
                f"name says.</p>{tail}")
    if lib or filt.get("q") or filt.get("kind"):
        # one line names the filter: "Showing 1 of the 3 mis-scored files (radarr only) · show all"
        head = f"<b>Showing {total:,} of the {plural(allc['files'], 'mis-scored file')}</b>."
        # live review (library-13): the libraries the audit doesn't check are named here too (a filtered-out
        # library is never among them: allc counts the whole report)
    else:
        head = (f"<b>{_e(mismatch_count_words(allc))} score{'s' if allc['files'] == 1 else ''} wrong</b> "
                "<span class=mut>(a group is one library and one cause)</span>.")
    def rows_of(cause):
        return [x for r in (mm.get("instances") or {}).values() if isinstance(r, dict) and
                isinstance(r.get("rows"), list) for x in r["rows"] if isinstance(x, dict) and x.get("cause") == cause]
    split = {n: first_apply_split(r) for n, r in (mm.get("instances") or {}).items()
             if n in (first or ()) and isinstance(r, dict)}
    waiting = sum(w for w, _ in split.values())
    mm = dict(mm, instances=dict(mm.get("instances") or {}, **{n: r for n, (_, r) in split.items()}))
    causes = dict(here["causes"], no_tier_match=_int(here["causes"].get("no_tier_match")) - waiting)
    nrows, mrows = rows_of("no_tier_match"), rows_of("no_release_name")
    counts = data_counts(files=allc["files"], groups=allc["groups"], shown=total)
    return showing + f"<p class=pans{counts}>{head}</p>" + mismatch_causes_words(
        causes, before, no_rank_split(nrows) if nrows else None,
        no_rank_split(mrows) if mrows else None, waiting) + tail


PLEX_NO_SECTIONS_WORDS = ("No Plex library is picked yet, so the dates snapshot and the date fix have nothing to "
                          "read and save nothing.")
PLEX_SECTIONS_HREF = "/settings?tab=integrations&open=plex#int-plex"


def ms_no_sections_words(sv):
    """the lead's line for a media server with no library picked on its card (Plex's: PLEX_NO_SECTIONS_WORDS)"""
    return (f"No {sv} library is picked yet, so the dates snapshot and the date fix have nothing to read and save "
            "nothing.")


def ms_no_sections_short(href, tag):
    """the snapshot's line under a lead that already said no library is picked: short, with the card's link"""
    return (f"<{tag} class=warn>No library picked yet (see above), so there is nothing to snapshot: "
            f"<a href='{_e(href)}'>tick them on the card</a>.</{tag}>")


def ms_pick_libraries_li(sv, href):
    """H6: the date fix card's line when no library is picked on the server's card: the step that comes first, said
    once (the lead above leaves it to this card), with the card's place spelled out: "the card" inside this card
    would read as this card"""
    return (f"<li class=warn>No {_e(sv)} library is picked yet, so the dates snapshot and the date fix have nothing to "
            f"read. Pick them on <a class=nw href='{_e(href)}'>Settings → Integrations → {_e(sv)}</a>.</li>")


def plex_snapshot_words(j, now=None):
    """the date snapshot's state in one line that agrees with the Jobs table: its last run (when it ran) and whether
    the nightly runs are on"""
    on = "nightly runs are on" if j.get("enabled") else "nightly runs are off"
    if j.get("last"):
        # H6: what is true: it ran (the Jobs table's Done) and there is still no saved snapshot to show
        return (f"The dates snapshot ran {rel_time(j['last'], now) or when_plain(j['last'])} but saved nothing yet. "
                f"Its {on}.")
    return f"No snapshot yet: the Plex dates snapshot saves it ({on})."


def plex_turn_on_words(jobs, snap="plex-snapshot", fix_job="plex-addedat"):
    """H6: the Plex date fix card's one turn-on step: the dates snapshot first (the date fix reads it), then the date
    fix, each linked to its own row on Settings → Schedule; "" once the date fix is on. snap, fix_job: Jellyfin /
    Emby's jobs (media-snapshot, media-addedat) for their card"""
    j = lambda n: (jobs or {}).get(n) or {}  # noqa: E731
    if j(fix_job).get("enabled"):
        return ""
    fix = f"<a href='{schedule_href(fix_job)}'>the date fix</a>"
    if j(snap).get("enabled"):
        return f"<p>Turn on {fix} on Settings → Schedule.</p>"
    return (f"<p>Turn on <a href='{schedule_href(snap)}'>the dates snapshot</a> first, then {fix}, both on "
            "Settings → Schedule.</p>")


def plex_lead(d, jobs, now=None, card=False):
    """Media servers → Plex: its plain answer: do Plex and the arrs agree (and when that was checked), and is the date
    fix on, with the one place to turn it on. card: the Plex date fix card below says how (H6), so the lead only
    points to it"""
    pc = d.get("plex_check")
    bits = []
    pj = jobs.get("plex-check") or {}
    if job_pill("plex-check", pj)[0] == "failed":
        # 1.0.5: a failed last check is the answer (its error and fix are under Plex check), never an older "agree"
        bits.append(f"<b>The last Plex check failed</b> ({_e(rel_time(pj.get('last'), now) or 'recently')}): "
                    "why, and the fix, are under Plex check below.")
    elif isinstance(pc, dict) and ms_none_compared(pc) and not sum(_int(v) for v in (pc.get("counts") or {}).values()):
        bits.append("<b>Nothing compared yet</b>: no Plex library covers your libraries' folders, so the Plex check "
                    "had nothing to compare (Plex check below).")
    elif isinstance(pc, dict):
        found = ms_disagree_n(pc)
        when = f" (checked {rel_time(pc.get('at'), now)})" if pc.get("at") and rel_time(pc.get("at"), now) else ""
        bits.append(f"<b>{ms_agree_words(pc, 'Plex')}</b>{_e(when)}." if not found else
                    f"<b>Plex, Radarr and Sonarr disagree on {plural(found, 'item')}</b>{_e(when)}: "
                    "<a href='/fix?area=plex'>see them on To fix</a>.")
        bits += [x for x in (ms_unmanaged_line(pc, "Plex"),) if x]
    else:
        bits.append("<b>Not checked yet</b>: the " + _e((ms_cadence(jobs, "plex-check", "weekly") + " Plex check").strip())
                    + " compares Plex with Radarr and Sonarr.")
    if d.get("sections_set") is False and not card:
        # connected, and no library picked: the snapshot and the date fix save nothing (1.5). Said once, here, and
        # before the Schedule step: picking the libraries comes first. With the Plex date fix card below, the card
        # says it (H6), with its Schedule step after it
        bits.append(f"<span class=warn>{_e(PLEX_NO_SECTIONS_WORDS)}</span> <a href='{_e(PLEX_SECTIONS_HREF)}'>Tick "
                    "them on Plex&#x27;s card</a>.")
    fix_on = (jobs.get("plex-addedat") or {}).get("enabled")
    snap_on = (jobs.get("plex-snapshot") or {}).get("enabled")
    # the link goes to the row to turn on next: the date fix's own row (a writer, in the Writers fold) once the
    # snapshot is on; with both off, both steps, the snapshot's row first (the date fix reads it)
    how = ("" if fix_on else
           " (<a href='" + schedule_href("plex-addedat") + "'>turn it on under Settings → Schedule</a>)." if snap_on else
           " (<a href='" + schedule_href("plex-snapshot") + "'>turn on its dates snapshot, then the date fix, under "
           "Settings → Schedule</a>).")
    if card and not fix_on:
        how = ". How to turn it on is under Plex date fix, below."
    # review 5 (C6): one fact a line
    bits.append(f"Date fix: <b>{'on' if fix_on else 'off'}</b>.")
    if not fix_on and how.startswith(". "):
        bits.append("It keeps upgraded titles from showing as new in Plex.")
        bits.append(how[2:])
    else:
        bits.append("It keeps upgraded titles from showing as new in Plex" + ("." if fix_on else how))
    # the where-to line on its own line, under the answer: small type mid-paragraph reads as a broken line
    return ("<p class=pans>" + "".join(f"<span class=ln>{b}</span>" for b in bits) + "</p><p class=mut>Plex's address and token are on "
            "<a href='/settings?tab=integrations'>Settings → Integrations</a>.</p>")


def wanted_lead(missing, cutoff, n_libs, lib=None, tab=None, n_tab=0, failed=(), read=(), split=None, unread=None):
    """Wanted: its plain answer, how many titles are missing and how many are below the quality goal, and who works
    through them. tab: the list shown; Calendar and Collection gaps get their own answer (n_tab: how many it holds),
    since their rows have no Search now (1.0.6 M21). failed: libraries that couldn't be read (read: those that were):
    never "Nothing is wanted" then, but which ones the counts leave out. split: (cutoff in Managed libraries, in
    Read only ones), said when both have some (Trends counts the first only). 1.2.6: a list that couldn't be read is None
    in missing, cutoff and n_tab: "not read", never 0; unread: {list's name: the libraries whose list the counts leave out}"""
    where = f"in {lib}" if lib else f"across {plural(n_libs, 'library', 'libraries')}" if n_libs > 1 else ""
    where_ = f" {_e(where)}" if where else ""
    failed = [str(x) for x in failed or ()]
    if failed and not read and not lib:
        names = ", ".join(failed[:6]) + (f" and {len(failed) - 6} more" if len(failed) > 6 else "")
        return (f"<p class=pans><b>No library could be read</b>: {_e(names)}. The reasons are below, each with its "
                "Check again.</p>")
    gap = ""
    if failed:
        names = ", ".join(failed[:6]) + (f" and {len(failed) - 6} more" if len(failed) > 6 else "")
        only = ", ".join(str(x) for x in list(read)[:6]) + (f" and {len(read) - 6} more" if len(read) > 6 else "")
        gap = (f"<span class=ln>{_e(names)} couldn't be read, so this covers only "
               f"{_e(only) if only else 'the others'}.</span>")
    for what, ns in (unread or {}).items():
        gap += (f"<span class=ln>The {_e(what)} of {_e(', '.join(ns[:6]))}{f' and {len(ns) - 6} more' if len(ns) > 6 else ''} couldn't be read, "
                "so it isn't counted.</span>")
    if n_tab is None and tab in ("calendar", "gaps"):
        return (f"<p class=pans><b>{'The calendar' if tab == 'calendar' else 'The collection gaps'} couldn't be read</b>{where_}. The "
                f"reason is below.{' ' + gap if gap else ''}</p>")
    if tab == "calendar":
        if not n_tab:
            return (f"<p class=pans><b>Nothing monitored comes out</b> in the next {arrtool.CALENDAR_DAYS} days{where_}."
                    + (f" {gap}" if gap else "") + "</p>")
        return (f"<p class=pans><b>{plural(n_tab, 'release')}</b> in the next {arrtool.CALENDAR_DAYS} days"
                f"{where_}. Radarr/Sonarr grab each one on their own once it is out. Until then there is nothing to "
                "search." + (f" {gap}" if gap else "") + "</p>")
    if tab == "gaps":
        return (f"<p class=pans><b>{plural(n_tab, 'collection')} with movies you don't have</b>{where_}. This page "
                "never adds titles: add one in Radarr if you want it.</p>" if n_tab else
                f"<p class=pans><b>No collection gaps</b>{where_}.</p>")
    if missing is None or cutoff is None:
        say = lambda n, w: f"<b>{w} not read</b>" if n is None else f"<b>{n:,} {w}</b>"                     # noqa: E731
        return (f"<p class=pans{data_counts(**{k: v for k, v in (('missing', missing), ('cutoff', cutoff)) if v is not None})}>"
                f"<span class=ln>{say(missing, 'missing')} and {say(cutoff, 'below cutoff')}{where_}, as Radarr and Sonarr "
                f"say.</span> <span class=ln>A list that couldn't be read is not counted.</span>{' ' + gap if gap else ''}</p>")
    if not missing and not cutoff:
        if gap:
            return (f"<p class=pans><span class=ln><b>Nothing is wanted in the libraries that were read</b>: every "
                    f"monitored title there has a file at its goal.</span> {gap}</p>")
        return f"<p class=pans><b>Nothing is wanted{where_}</b>: every monitored title has a file at its goal.</p>"
    sc, ro = split if isinstance(split, (tuple, list)) and len(split) == 2 else (0, 0)
    # live review (library-11, library-8): one name ("below cutoff", Radarr/Sonarr's Cutoff unmet), one
    # parenthesis-free line, and where the number comes from: Radarr/Sonarr, where Trends has its last night
    parts = (f"<span class=ln>Below cutoff: {_int(sc):,} in scored libraries (Trends counts these, as of its last "
             f"nightly point, so its number can differ by what changed since), {_int(ro):,} in Read only "
             "ones.</span> " if _int(sc) and _int(ro) else "")
    # 1.3.0 (F5-8): the count and who works through it stay, the rest is folded. Never "now": the line below says when
    return (f"<p class=pans{data_counts(missing=missing, cutoff=cutoff)}><span class=ln><b>{missing:,} missing</b> and "
            f"<b>{cutoff:,} below cutoff</b>{where_}, as Radarr and Sonarr say.</span> "
            + (f"{gap} " if gap else "") +
            "<span class=ln>Radarr, Sonarr and the upgrade search work through these on their own.</span></p>"
            f"<details class=hmore><summary>What is counted here</summary><p>{parts}"
            "<span class=ln>Search now here asks for one title right away.</span></p></details>")


# To fix's areas that Status says under Broken now (open alerts, arr health errors): its headline's split names the rest
FIX_BROKEN_AREAS = ("problem", "health")


# review 7 (7): the To fix headline's names for the areas whose own name holds a comma: a comma list of names reads
# one item per comma
FIX_AREA_LEAD_WORDS = {"loops": "replaced with worse or back and forth",
                       "search": "searched again and again with nothing better coming in",
                       "setup": "library setup", "plex": "media server out of step with Radarr and Sonarr",
                       "storage": "duplicates and files in no app", "usenet": "Usenet"}


def fix_tab_lead(tab, counts, areas, split=None, old=(), total=None):
    """To fix: the tab's plain answer, its first line: how many things, of what, and the one next action. split: Status'
    (broken now, more problems) (problem_split): the Problems headline says the same two numbers as Status and the
    sidebar badge (1.0.5); None: the tab's own count. old: the areas from before the update (A9: Suggestions names
    its three biggest lists of now, never a stale one ahead of them). total: the Problems tab's own number (R2 S05-01),
    so the lead, the tab and the chips say one number; None: the areas' counts added up"""
    # R2 S05-12: on Suggestions the lists from before the update are said apart (in the head), never in "and N more"
    keyed = [(a, counts[a], FIX_AREA_LEAD_WORDS.get(a, FIX_AREAS[a])) for a in areas if counts.get(a)
             and not (tab == "suggestions" and a in set(old or ()))]
    if tab == "suggestions":
        # A9: the biggest first (Problems keeps its order: most urgent first). Review 6 (F1-10): after the lists that
        # wait on a decision, as the chips and sections below are ordered (one order: fix_area_rank)
        keyed.sort(key=lambda x: fix_area_rank("suggestions", x[0], counts, old or ()))
    parts = [(n, lbl) for _a, n, lbl in keyed]
    total = sum(n for n, _ in parts) if total is None or tab != "problems" else _int(total)
    if tab == "suggestions":
        total += sum(_int(counts.get(a)) for a in areas if a in set(old or ()))   # the head says them apart
    if tab == "problems":
        # 1.1.2 (F5-10): one short line; the chips under it name every area with its count, so the areas aren't
        # listed again here. split: Status' (broken now, more problems), whose Broken now is this page's (R04-1)
        if split is not None:
            b, m = (_int(x) for x in split)
            if not b and not m:
                return ""
            if b:
                return (f"<p class=pans><b><span class=nw>{b} broken now</span>"
                        + (f" · <span class=nw>{_e(plural(m, 'more problem'))}</span>" if m else "") + "</b>. "
                        "Broken now comes first, as on <a href='/'>Status</a>.</p>")
            return (f"<p class=pans><b>{_e(plural(m, 'problem'))} need{'s' if m == 1 else ''} you</b>. Start at "
                    "the top.</p>")
        if not total:
            return ""
        return f"<p class=pans><b>{plural(total, 'thing')} need{'s' if total == 1 else ''} you</b>. Start at the top.</p>"
    if tab == "suggestions":
        # G1 S5: the number the tab and Status show (the lists from before the update said apart)
        old_n = sum(_int(counts.get(a)) for a in areas if a in set(old or ()))
        # R2 S05-02: span.fxln holds the numbers, which a Hide in place writes anew (fix_lead_text)
        head = (f"<span class=fxln><b>{plural(total - old_n, 'suggestion')}</b>"
                + (f" (and {old_n:,} from before the update)" if old_n else "")
                # live review core-7: the chips under it name every list with its count, so the lists aren't named
                # again here (as on Problems, F5-10)
                + ", none of them urgent.</span> " if total else "")
        return (f"<p class=pans>{head}Stage only queues a change: nothing reaches Radarr and Sonarr until you apply it "
                "on <a href='/changes'>Changes</a>.</p>")
    return ""


