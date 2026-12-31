# ------------------------------------------------------------ Apps: exact Open links, plain words, fix buttons
# check (a fleet finding's check, or an app's own health source) -> the page of that app where it is fixed. "arr" is
# Radarr v5/v6 and Sonarr v4 (Lidarr, Readarr and Whisparr use the same routes for these); "prowlarr" is Prowlarr v1,
# whose Indexers page is its root. One table, so a wrong path is fixed in one place.
OPEN_PATHS = {
    "arr": {
        "AllowedHostsCheck": "/settings/general", "ProxyCheck": "/settings/general",
        "IndexerStatusCheck": "/settings/indexers", "IndexerLongTermStatusCheck": "/settings/indexers",
        "IndexerRssCheck": "/settings/indexers", "IndexerSearchCheck": "/settings/indexers",
        "IndexerJackettAllCheck": "/settings/indexers", "IndexerNoDefinitionCheck": "/settings/indexers",
        "DownloadClientCheck": "/settings/downloadclients", "DownloadClientStatusCheck": "/settings/downloadclients",
        "DownloadClientRootFolderCheck": "/settings/downloadclients",
        "DownloadClientSortingCheck": "/settings/downloadclients",
        "DownloadClientRemovesCompletedDownloadsCheck": "/settings/downloadclients",
        "ImportMechanismCheck": "/settings/downloadclients", "RemotePathMappingCheck": "/settings/downloadclients",
        "RootFolderCheck": "/settings/mediamanagement", "MountCheck": "/settings/mediamanagement",
        "RecyclingBinCheck": "/settings/mediamanagement",
        "ImportListStatusCheck": "/settings/importlists", "ImportListRootFolderCheck": "/settings/importlists",
        "NotificationStatusCheck": "/settings/connect",
        "UpdateCheck": "/system/updates", "SystemTimeCheck": "/system/status", "AppDataLocationCheck": "/system/status",
        "recycle-bin": "/settings/mediamanagement", "recycle-shared": "/settings/mediamanagement",
        "propers": "/settings/mediamanagement", "hardlinks": "/settings/mediamanagement",
        "naming-space": "/settings/mediamanagement", "episode-title": "/settings/mediamanagement",
        "root-folder": "/settings/mediamanagement", "root-free": "/settings/mediamanagement",
        "unmapped-folders": "/add/import",
        "cf-duplicate": "/settings/customformats", "cf-size-zero": "/settings/customformats",
        "completed-handling": "/settings/downloadclients", "redownload": "/settings/downloadclients",
        "import-list-sync": "/settings/importlists", "indexer-blocklist": "/settings/indexers",
        "cutoff-score": "/settings/profiles", "delay-profile": "/settings/profiles",
        "release-profile": "/settings/profiles", "unused-tag": "/settings/tags", "stuck-task": "/system/tasks",
        "backup-age": "/system/backup", "file-loss": "/activity/history", "health": "/system/status",
    },
    "prowlarr": {
        "IndexerStatusCheck": "/", "IndexerLongTermStatusCheck": "/", "IndexerNoDefinitionCheck": "/",
        "IndexerVIPCheck": "/", "IndexerVIPExpiredCheck": "/", "IndexerProxyStatusCheck": "/settings/indexers",
        "ApplicationStatusCheck": "/settings/applications", "ApplicationLongTermStatusCheck": "/settings/applications",
        "DownloadClientStatusCheck": "/settings/downloadclients", "NotificationStatusCheck": "/settings/connect",
        "UpdateCheck": "/system/updates", "ProxyCheck": "/settings/general", "AllowedHostsCheck": "/settings/general",
        "prowlarr-definition": "/", "prowlarr-failing": "/", "indexer-failing": "/", "indexer-slow": "/",
        "indexer-zero-yield": "/", "indexer-health": "/",
        "prowlarr-sync": "/settings/applications", "prowlarr-tags": "/settings/applications",
        "prowlarr-app": "/settings/applications", "prowlarr-missing": "/settings/applications",
        "prowlarr-extra": "/settings/applications", "prowlarr-proxy": "/settings/indexers",
    },
}
OPEN_WORDS = {"/": "Indexers", "/settings/general": "Settings → General", "/settings/indexers": "Settings → Indexers",
              "/settings/downloadclients": "Settings → Download Clients",
              "/settings/mediamanagement": "Settings → Media Management", "/settings/importlists": "Settings → Import "
              "Lists", "/settings/connect": "Settings → Connect", "/settings/customformats": "Settings → Custom Formats",
              "/settings/profiles": "Settings → Profiles", "/settings/tags": "Settings → Tags",
              "/settings/applications": "Settings → Apps", "/system/updates": "System → Updates",
              "/system/status": "System → Status", "/system/tasks": "System → Tasks", "/system/backup": "System → Backup",
              "/activity/history": "Activity → History", "/add/import": "Library Import"}

# check or health source -> what it means, in plain words (the "what it means" column). Unknown ones: left empty.
CHECK_MEANS = {
    "IndexerNoDefinitionCheck": "Prowlarr no longer has the file that tells it how to talk to this site, so the "
                                "indexer can't work. Delete it, or replace it with a site Prowlarr still supports.",
    "IndexerStatusCheck": "An indexer has been failing, so the app has paused it for a while. Searches miss that "
                          "site until it works again.",
    "IndexerLongTermStatusCheck": "An indexer has failed for more than 6 hours. Searches skip it, so releases only it "
                                  "has are missed.",
    "IndexerRssCheck": "No indexer has RSS on, so new releases are only found by searching, never as they appear.",
    "IndexerSearchCheck": "No indexer can be searched, so nothing new is found.",
    "IndexerJackettAllCheck": "An indexer uses Jackett's \"all\" feed, which mixes sites and breaks the app's "
                              "per-site rules.",
    "IndexerVIPCheck": "A site's VIP status runs out soon. Downloads from it may stop.",
    "IndexerVIPExpiredCheck": "A site's VIP status has run out. Downloads from it may stop.",
    "IndexerProxyStatusCheck": "An indexer proxy (such as the Cloudflare solver) can't be reached. The sites behind it "
                               "fail.",
    "DownloadClientCheck": "The app can't reach a download client, so grabs can't be sent and nothing imports.",
    "DownloadClientStatusCheck": "A download client keeps failing. Grabs sent to it may be lost.",
    "DownloadClientRootFolderCheck": "A download client saves into the library folder itself. Downloads and media get "
                                     "mixed up.",
    "DownloadClientSortingCheck": "The download client sorts finished files into its own folders, so the app can't "
                                  "find them to import.",
    "DownloadClientRemovesCompletedDownloadsCheck": "The download client removes finished downloads itself, before the "
                                                    "app can import them.",
    "ImportMechanismCheck": "Completed Download Handling is off: finished downloads are never imported.",
    "RemotePathMappingCheck": "The download client reports a folder this app can't see, so finished downloads can't "
                              "be imported. A remote path mapping or a volume mount is wrong.",
    "RootFolderCheck": "A library folder is missing (a disk or mount is gone). Titles in it look missing.",
    "MountCheck": "A folder the app saves to is mounted read-only. Imports and renames fail.",
    "RecyclingBinCheck": "Nothing can be saved to the Recycle Bin folder, so deleted files can't be kept there.",
    "ImportListStatusCheck": "An import list keeps failing. Titles on it aren't added.",
    "ImportListRootFolderCheck": "An import list points at a library folder that is missing.",
    "NotificationStatusCheck": "A notification (Connect) keeps failing. You may miss alerts.",
    "UpdateCheck": "The app can't install its own update (often normal in Docker: update the container instead).",
    "SystemTimeCheck": "The server's clock is off. Logins to sites and schedules can fail.",
    "AppDataLocationCheck": "The app's data folder is somewhere an update would wipe.",
    "ProxyCheck": "The app's proxy can't be reached, so everything that goes through it fails.",
    "AllowedHostsCheck": "Optional: this app answers to any host name. Setting Allowed Hosts limits that. Put the "
                         "host in this app's address on Settings → Libraries on the list too, or Optimizearr is refused.",
    "ApplicationStatusCheck": "Prowlarr can't reach an app it syncs indexers to. Changes don't arrive there.",
    "ApplicationLongTermStatusCheck": "Prowlarr has failed to reach an app for more than 6 hours. Its indexers are not "
                                      "kept in sync.",
    "recycle-bin": "Where deleted and replaced files go. In the wrong place they are cleaned up too soon, or "
                   "nowhere at all, so an upgrade or delete can't be undone.",
    "recycle-shared": "Two apps share one Recycle Bin. One app's cleanup deletes the other's files.",
    "propers": "The app may swap a better file for a worse one just because it's labeled PROPER or REPACK: its own "
               "Propers setting and a Repack/Proper format both push it.",
    "hardlinks": "Imports copy files instead of hardlinking them: every download takes its space twice.",
    "naming-space": "A naming format has a space at the start or end. Folders that end in a space break on "
                    "Windows/SMB shares.",
    "episode-title": "A new episode with a TBA title waits for the next refresh (up to 12 h) before it is imported.",
    "root-folder": "A library folder can't be reached (a disk or mount is gone). Nothing imports into it.",
    "root-free": "A library folder is almost full. Below the minimum the app refuses imports and downloads pile up.",
    "unmapped-folders": "Folders in the library that no title owns: usually leftovers, or titles never imported.",
    "cf-duplicate": "Two custom formats have one name. A sync tool updates one and the other keeps scoring.",
    "cf-size-zero": "A custom format has a size rule that can never match, so it never scores.",
    "completed-handling": "Completed Download Handling is off: finished downloads are never imported.",
    "redownload": "A failed or removed download is not replaced by another release.",
    "import-list-sync": "A title that drops off an import list is deleted from the library with its files.",
    "indexer-blocklist": "A release you removed or blocklisted can come straight back under another torrent name.",
    "cutoff-score": "The profile asks for a score its formats can never reach, so it keeps upgrading forever.",
    "delay-profile": "The delay profile prefers a kind of download (Usenet or torrent) no enabled client handles.",
    "release-profile": "A release profile rejects names the tiers want, so good releases are skipped.",
    "availability": "Movies set to Announced can grab cam and telesync copies before the real release.",
    "unused-tag": "A tag nothing uses: harmless clutter.",
    "stuck-task": "A scheduled task hasn't run for a long time. The app's scheduler may be stuck.",
    "backup-age": "The app's own backups are old or missing. A bad upgrade or database fault has no way back.",
    "file-loss": "The app deleted files it could no longer find on disk. Many at once means a disk or mount went "
                 "missing.",
    "health": "The app's health could not be read.",
    "not-checked": "The app didn't answer a part of the check. That says nothing about those settings, good or bad.",
    "unreachable": "This app could not be read at all.",
    "not-found": "The last check found this app and this one didn't. That doesn't say it was removed.",
    "prowlarr-definition": "Prowlarr no longer has this indexer's definition, so it can't work and can't be fixed or "
                           "re-added as it is.",
    "prowlarr-proxy": "Cloudflare-protected indexers go to the solver without this container's cookie cache, so each "
                      "search may start a new browser.",
    "prowlarr-failing": "This indexer has failed for hours and Prowlarr is backing off it, so searches miss it.",
    "indexer-failing": "Many of this indexer's searches fail (often its login or the Cloudflare solver).",
    "indexer-slow": "This indexer answers slowly. Every search waits for it, whatever its priority: that only decides "
                    "which of two releases that score the same is taken.",
    "indexer-zero-yield": "This indexer is searched a lot but nothing it finds gets grabbed: it costs queries for "
                          "nothing.",
    "prowlarr-sync": "Prowlarr doesn't push indexer changes to this app automatically.",
    "prowlarr-tags": "An indexer meant for some apps also reaches every app without tags.",
    "prowlarr-app": "Prowlarr's app list and this app don't line up, so its indexers can't be compared.",
    "prowlarr-missing": "An app lacks indexers Prowlarr should have given it. Searches there miss those sites.",
    "prowlarr-extra": "An app still has indexers Prowlarr no longer syncs to it.",
    "prowlarr-local": "An app has indexers added by hand; Prowlarr can't manage them.",
    "qbit-category": "Each app finds its own downloads by their category. Without one of its own it misses them, or "
                     "sees another app's.",
    "qbit-share-limit": "A torrent that reaches this limit is deleted with its files, also one Radarr or Sonarr "
                        "hasn't imported yet.",
    "qbit-excluded-files": "A fake release can carry a program. With this on, qBittorrent skips such files.",
    "qbit-tmm": "Downloads then land in the default folder, not in their category's.",
    "qbit-connection": "Other peers can't reach it, so downloads are slow or stall.",
}


def open_path(kind, check):
    """the path of the page that fixes this check in that kind of app ("arr" or "prowlarr"), or None"""
    return OPEN_PATHS.get(kind, {}).get(str(check or ""))


def open_url(ui, kind, check):
    """the full http(s) address of that page, or "" when the app's address or the page is unknown"""
    path = open_path(kind, check)
    ui = str(ui or "")
    if not path or not ui.startswith(("http://", "https://")):
        return ""
    return ui.rstrip("/") + path


def ext_link(url, text, cls=""):
    """a link to another site (an app's own page, the repo, a project's page): a new tab, no opener, and ↗ after its
    words, the one way every outside link on the pages looks. text: words (escaped here) or Html already built
    safely. A url that isn't http(s) gives the words alone"""
    words = text if isinstance(text, Html) else _e(text)
    url = str(url or "")
    if not url.startswith(("http://", "https://")):
        return words
    klass = f" class='{_e(cls)}'" if cls else ""
    return f"<a{klass} href='{_e(url)}' target=_blank rel='noopener noreferrer'>{words} ↗</a>"


def _open_a(url, app):
    return (f"<a class=opn href='{_e(url)}' target=_blank rel='noopener noreferrer'>Open in "
            f"{_e(APP_NAMES.get(app, app or 'the app') if isinstance(app, str) else 'the app')} ↗</a>") \
        if url.startswith(("http://", "https://")) else ""


LIST_MSG_MIN = 4       # a finding "words: a, b, c, d" with this many names shows them as a list


def split_top_commas(text):
    """'a (x, y), b' -> ['a (x, y)', 'b']: split on ", " outside brackets"""
    out, depth, cur = [], 0, ""
    for i, ch in enumerate(text):
        depth += ch in "([{"
        depth -= ch in ")]}" and depth > 0
        if ch == "," and depth == 0 and text[i + 1:i + 2] == " ":
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()]


# a trailing "(reason)" clause after a list of names: words, not a year or a short tag ("Velvet Signal (2019)")
_TRAIL_CLAUSE_RX = re.compile(r"(.*\S)( \((?=(?:[^()]*\s){3})(?:[^()]|\([^()]*\))*\)\.?)\Z", re.S)


def _names_list_html(head, items, tail=""):
    return (f"{_e(head)}:<ul class=alist>" + "".join(f"<li>{_e(i)}</li>" for i in items[:30]) + "</ul>"
            + (f"<span class=mut>and {len(items) - 30} more</span>" if len(items) > 30 else "")
            + (f"<div class=mut>{_e(sentence(tail.strip(' .()…')))}.</div>" if tail.strip(" .()…") else
               f"<div class=mut>Showing the first {len(items)}. The rest are in the app.</div>" if tail.strip() == "…" else ""))


def finding_msg_html(msg, names=None):
    """a finding's message, escaped; one that names a run of things ("Indexers unavailable ...: A (Prowlarr),
    B (Prowlarr), C, D") shows its words and then the names as a list, not one long line. names: the finding's own
    list (arrtool sends it): the list is exactly those names, a comma inside one never splits it, and the words after
    them (a "(reason)" clause) stay a sentence of their own. Without it (a report from an older version) the names are
    the part after ": ", split at the commas, with a trailing "(...)" clause kept apart"""
    names = [str(x) for x in names if isinstance(x, (str, int))][:200] if isinstance(names, list) else []
    if names and "\n" not in msg:
        joined = ", ".join(names)
        i = msg.find(joined)
        head = msg[:i].rstrip() if i > 0 else ""
        # the finding's own names (arrtool sent them): two or more are a list (1.0.10, 36)
        if i > 0 and head.endswith(":") and len(names) >= 2:
            return _names_list_html(head[:-1], names, msg[i + len(joined):])
        if i >= 0:
            return _e(msg)
    head, sep, tail = msg.partition(": ")
    if sep and 3 <= len(head) <= 160 and "\n" not in msg:
        m = _TRAIL_CLAUSE_RX.match(tail)
        body, clause = (m.group(1), m.group(2)) if m else (tail, "")
        items = split_top_commas(body.rstrip("."))
        if len(items) >= LIST_MSG_MIN and all(0 < len(i) <= 80 for i in items):
            return _names_list_html(head, items, clause)
    return fact_lines_html(msg) if len(msg) > FACT_LINES_MIN and "\n" not in msg else _e(msg)


FACT_LINES_MIN = 90     # a finding or fix longer than this shows its parts a line each (fact_lines_html)


def fact_lines_html(t):
    """a long finding or fix said in parts, a line each (span.ln), never one block in a narrow column (1.0.10, 36):
    each sentence; inside one, "what: the rest" as two lines, and a trailing "(reason)" clause as a gray line of its
    own. Text that has no such parts stays as it is"""
    t = str(t or "")
    lines = []
    for s_ in re.split(r"(?<=[.!?]) (?=[A-Z])", t):
        m = _TRAIL_CLAUSE_RX.match(s_)
        body, clause = (m.group(1), m.group(2).strip()) if m else (s_, "")
        head, sep, tail = body.partition(": ")
        lines += [_e(head) + ":", _e(tail)] if sep and 8 <= len(head) <= 120 and len(tail) >= 20 else [_e(body)]
        if clause:
            lines.append(f"<span class=mut>{_e(clause)}</span>")
    return ln_html(lines) if len(lines) > 1 else _e(t)


def sev_pill_html(sev, checking=False):
    """a finding's severity as a pill: problem red, warning amber, note gray (gray too while its fix is checked)"""
    sev = str(sev or "")
    cls = "mut" if checking else SEV_CLS.get(sev, "mut")
    return f"<span class='pill p-{cls}'>{_e(SEV_WORD.get(sev, sev) or 'note')}</span>"


def _findings_table(fs, back=None):
    """one table of findings with fixed column widths (div.ftab), so a section's rows, and every section's tables,
    line up whatever is missing: severity | check (what it means folded under it) | finding | fix. A row's fix is its text, or a link
    when it has href (an arr's own page); then its buttons ("acts", the confirmed fix commands) and "open" (an
    exact Open link) and "note" (escaped here)."""
    # live review 2026-12-21 (system-8): what it means folds under the check's name, not a column of its own (a
    # column that held only a fold label on every row left the finding a narrow, very tall cell)
    out = ["<div class=ftab><table><colgroup><col class=c-sev><col class=c-chk><col>"
           "<col class=c-fix></colgroup><tr><th><span class=sr>severity</span></th><th>check</th>"
           "<th>finding</th><th>fix</th></tr>"]
    sec_back = back
    for f in fs:
        sev = str(f.get("sev") or "")
        # a report from an older version: still a capital first; a long fix a part a line (1.0.10, 36)
        fix = sentence_case(f.get("fix"))
        fix = fact_lines_html(fix) if len(fix) > FACT_LINES_MIN else _e(fix)
        rid = row_id("f", sec_back or "", f.get("check"), f.get("msg"))
        back = row_back(sec_back, rid) if sec_back and f.get("acts") else sec_back
        if str(f.get("href") or "").startswith(("http://", "https://")):
            fix = (f"<a href='{_e(f['href'])}' target=_blank rel='noopener noreferrer'>"
                   f"{_e(f.get('fix') or 'Open')} ↗</a>")
        means = f.get("means")
        if means is None:
            means = CHECK_MEANS.get(str(f.get("key") or f.get("check") or ""), "")
        fixed = f.get("fixed") if isinstance(f.get("fixed"), dict) else None
        checking = bool(fixed and fixed.get("state") == "checking")
        # a row fixed just now shows that, not its buttons again, until its check has run (1.0.7)
        # C14 (1.0.8): a delete is filled red only on a problem row; on a warning or a note it is the outline
        # (red words and border), and red fill is kept for its confirm page
        btns = "" if checking else "".join(
            act_form(a, back, "danger" if a.get("do") in arrtool.FIX_DANGER_ACTIONS and sev in ("danger", "error")
                     else "small")
            for a in f.get("acts") or [] if isinstance(a, dict) and a.get("label"))
        extra = btns + _open_a(str(f.get("open") or ""), f.get("open_app"))
        note = f"<div class=mut>{fact_lines_html(f['note'])}</div>" if f.get("note") else ""
        link = (f"<a href='{_e(f['link'][0])}'>{_e(f['link'][1])}</a>" if isinstance(f.get("link"), tuple) and
                str(f["link"][0]).startswith("/") else "")
        # F18 (1.0.8): the severity as the state pill the tables above use (amber warning, gray note, red problem)
        # 1.1.2 (F5-5): what it means folds (it is the longest cell, and the same text on every library)
        mean_html = (f"<details class=fmean><summary>What it means</summary>{_e(means)}</details>"
                     if len(str(means)) > 60 else f"<div class=mut>{_e(means)}</div>" if means else "")
        out.append(f"<tr id='{rid}'><td>{sev_pill_html(sev, checking)}</td>"
                   f"<td>{check_words_html(f.get('check'))}{mean_html}</td>"
                   f"<td>{finding_msg_html(SECRET_RX.sub('[redacted]', str(f.get('msg') or '')), [SECRET_RX.sub('[redacted]', str(x)) for x in f['names'] if isinstance(x, (str, int))] if isinstance(f.get('names'), list) else None)}"
                   + (f"<ol class=steps>{''.join(f'<li>{_e(x)}</li>' for x in f['steps'])}</ol>"
                      if isinstance(f.get("steps"), list) else "")
                   + (f"<details class=hmore><summary>{_e(f['fold'][0])}</summary><ul class=alist>"
                      + "".join(f"<li>{_e(x)}</li>" for x in f["fold"][1][:100]) + "</ul></details>"
                      if isinstance(f.get("fold"), tuple) else "") + recheck_fix_line(fixed) + "</td>"
                   # F18: the fix in body color, its buttons first and the path to it under them
                   + "<td>" + (f"<div class=acts>{extra}{link}</div>" if extra or link else "")
                   + (f"<div class=ffix>{fix}</div>" if fix else "") + f"{note}</td></tr>")
    out.append("</table></div>")
    return "".join(out)


UPDATE_WAITS_WORDS = "an update is available"
UPDATE_WAITS_MEANS = "A newer version of the app is out. Nothing is wrong (in Docker, update the container)."


def _health_rows(hs, ui, app):
    """an arr's health messages as findings rows: the fix is a link to the page of the app that fixes that check
    (OPEN_PATHS), else its System > Status page"""
    app = app if isinstance(app, str) else None      # a report's app name from another version: no name
    name = APP_NAMES.get(app, app or "the app")
    kind = "prowlarr" if app == "prowlarr" else "arr"
    out = []
    for h in hs:
        src = str(h.get("source") or "")
        path = open_path(kind, src) or "/system/status"
        href = str(ui).rstrip("/") + path if str(ui or "").startswith(("http://", "https://")) else ""
        out.append({"sev": h.get("type"), "check": health_words(src), "key": src, "msg": h.get("message"),
                    "fix": f"{name}: {OPEN_WORDS.get(path, path)}", "href": href})
        if update_waits(h):
            out[-1].update(check=UPDATE_WAITS_WORDS, means=UPDATE_WAITS_MEANS)
    return out


def fleet_acts(kind, n, row, libs=None, read_only=False):
    """the confirmed fix buttons for one Apps row. kind: "arr" (n is the library) or
    "prowlarr". Radarr/Sonarr only where the library is in the config (protect mode too); never Lidarr, Readarr or
    Whisparr. Ids come from the fleet report's ref, never from a page request."""
    key = str(row.get("key") or row.get("check") or "")
    ref = row.get("ref") if isinstance(row.get("ref"), dict) else {}
    pid = lambda k: ref.get(k) if isinstance(ref.get(k), int) and not isinstance(ref.get(k), bool) \
        and 0 < ref[k] < 2 ** 31 else None                                                   # noqa: E731
    if kind == "prowlarr":
        ix = pid("indexer")
        out = []
        if key in ("IndexerStatusCheck", "IndexerLongTermStatusCheck"):
            out.append({"do": "prowlarr-retest", "target": "all", "label": "Retest all"})
        if key == "prowlarr-missing" and not ref.get("stays"):    # stays: more syncs haven't added it (APPS-3)
            out.append({"do": "prowlarr-sync", "label": "Sync now…"})
        if key == "prowlarr-proxy" and pid("proxy"):
            # the fleet report lists it only while this container's Cloudflare cache is on and answered
            out.append({"do": "proxy-host", "target": str(pid("proxy")), "label": "Point Prowlarr's proxy here…"})
        if ix is None:
            return out
        if key in ("prowlarr-failing", "indexer-failing"):
            out.append({"do": "prowlarr-retest", "target": str(ix), "label": "Retest"})
        if key in ("prowlarr-failing", "indexer-failing", "indexer-slow", "indexer-zero-yield"):
            if ref.get("enable") is not False:
                out.append({"do": "indexer-disable", "target": str(ix), "label": "Disable…"})
        if key == "indexer-slow" and ref.get("priority") != arrtool.INDEXER_LOW_PRIORITY:     # second: it only decides ties
            out.append({"do": "indexer-priority", "target": str(ix), "label": "Set priority to 50 (lowest)…"})
        if key == "prowlarr-definition":
            # no Disable: Prowlarr answers 404 to reading or saving an indexer whose definition is gone
            out.append({"do": "indexer-delete", "target": str(ix), "label": "Delete…"})
        return out
    lib = (libs or {}).get(n)
    if read_only or not isinstance(lib, dict) or lib.get("app") not in ("radarr", "sonarr"):
        return []
    base = {"instance": n}
    if key in ("IndexerStatusCheck", "IndexerLongTermStatusCheck"):
        return [dict(base, do="arr-retest", label="Retest indexers")]
    if key == "indexer-blocklist":
        # 1.1.10: where Prowlarr's own switch for this library is known, its indexers get only the button that lasts
        # (none when it is on there already), and the library's own indexers keep theirs
        app = pid("app")
        ids = [x for x in _lst(ref.get("own" if app or ref.get("app_on") is True else "indexers"))
               if isinstance(x, int) and not isinstance(x, bool) and x > 0]
        out = [dict(base, do="prowlarr-app-reject", target=str(app), label="Turn it on in Prowlarr…")] if app else []
        if ids:            # without that, Prowlarr's too: it holds until the next sync, and the row and confirm say so
            out.append(dict(base, do="indexer-reject-blocklisted", target=",".join(
                str(x) for x in ids[:arrtool.FIX_TARGETS_MAX]),
                label="Turn it on for the library's own…" if app or ref.get("app_on") is True else "Turn it on…"))
        return out
    if key == "delay-profile" and pid("delay") and ref.get("to") in ("usenet", "torrent"):
        return [dict(base, do="delay-protocol", target=str(pid("delay")), value=ref["to"],
                     label=f"Prefer {ref['to']}…")]
    if key == "propers":
        return [dict(base, do="mm-propers", label="Set Do not Prefer…")]
    if key == "episode-title" and lib.get("app") == "sonarr":
        return [dict(base, do="mm-episode-title", label="Set Only for Bulk Season Releases…")]
    if key == "cutoff-score" and pid("profile") and ref.get("titles") != 0 and cutoff_button_ok(lib):
        return [dict(base, do="cutoff-score", target=str(pid("profile")), label="Set it to what the formats reach…")]
    return []


def cutoff_button_ok(lib):
    """a library whose cutoff scores the plan doesn't set: Read only (the Apps fix rule: one setting, from here), or
    Language guards only without a cutoff threshold of its own (arrtool.cutoff_plan_owned checks the pack too)"""
    lib = lib if isinstance(lib, dict) else {}
    if lib.get("mode") == "protect":
        return True
    return lib.get("mode") == "addon" and not lib.get("pack") and \
        "cutoffFormatScore" not in (lib.get("thresholds") if isinstance(lib.get("thresholds"), dict) else {})


# 1.1.3 (A6): the Apps fixes whose finding names the value the setting has now, so a newer Apps check tells whether a
# change made here was put back: do -> (that value from the finding's ref)
FIX_NOW_VALUE = {"indexer-reject-blocklisted": lambda ref: False, "prowlarr-app-reject": lambda ref: False,
                 "delay-protocol": lambda ref: ref.get("protocol"),
                 "mm-propers": lambda ref: ref.get("value"), "mm-episode-title": lambda ref: ref.get("value")}
SET_BACK_PROWLARR = "Prowlarr's sync"
SET_BACK_OTHER = "something"


def fixes_found_again(rep, libs):
    """what the last Apps check found that a fix button here changes: {(library, do, target): (the value now, who can
    have set it: SET_BACK_*)}. Prowlarr is named only where every indexer of that row comes from it"""
    out = {}
    insts = rep.get("instances") if isinstance(rep, dict) and isinstance(rep.get("instances"), dict) else {}
    for n, r in insts.items():
        for f in (r.get("findings") or []) if isinstance(r, dict) and isinstance(r.get("findings"), list) else ():
            if not isinstance(f, dict):
                continue
            ref = f.get("ref") if isinstance(f.get("ref"), dict) else {}
            for a in fleet_acts("arr", n, f, libs, False):
                now_ = FIX_NOW_VALUE.get(a.get("do"))
                if now_ is None:
                    continue
                who = (SET_BACK_PROWLARR if a["do"] == "indexer-reject-blocklisted" and ref.get("prowlarr") == "all"
                       else SET_BACK_OTHER)
                for t in str(a.get("target") or "").split(","):
                    out[(n, a["do"], t)] = (now_(ref), who)
    return out


def mark_set_back(rows, rep, libs):
    """fix_recent's rows, each fix a newer Apps check found at its old value again marked with "back" (who can have
    set it) and its Undo taken away: there is nothing left to put back. An Undo's own row is never marked"""
    ran = local_dt(rep.get("at")) if isinstance(rep, dict) else None
    found = fixes_found_again(rep, libs) if ran and rows else {}
    for r in rows if found else ():
        u, at = r.get("undo"), local_dt(r.get("at"))
        if not isinstance(u, dict) or not at or at >= ran:
            continue
        hit = found.get((str(u.get("instance") or ""), u.get("do"), str(u.get("target") or "")))
        if hit and fix_undo_value(hit[0]) == u.get("value"):
            r.update(undo=None, back=hit[1], back_key=(u["instance"], u["do"], str(u.get("target") or "")),
                     why=f"nothing to undo: {hit[1]} set it back")
    return rows


def set_back_words(at, who, now=None):
    """the Apps row's and Recommended setup's line for a fix that didn't hold"""
    d = local_dt(at)
    ago = rel_time(d, now or datetime.datetime.now()) if d else ""
    return f"Changed from this page{' ' + ago if ago else ''}. {who[:1].upper() + who[1:]} set it back."


def fleet_rows(kind, n, rows, ui, app, libs=None, read_only=False, recent=()):
    """findings rows plus their buttons, exact Open link and, for cutoff-score, why it isn't a button. recent:
    fix_recent's rows, for a fix made here that was set back since (mark_set_back)"""
    back = {}
    for r in recent or ():
        if isinstance(r, dict) and r.get("back_key"):
            back.setdefault(tuple(r["back_key"]), r)          # newest first
    out = []
    for f in rows:
        f = dict(f)
        key = str(f.get("key") or f.get("check") or "")
        if "href" not in f:                         # health rows already link to their page
            url = open_url(ui, kind, key)
            if url:
                f["open"], f["open_app"] = url, app
        f["acts"] = fleet_acts(kind, n, f, libs, read_only)
        for a_ in f["acts"] or []:
            # a fix button pressed on this row: "Fixed just now: checking…" until the Apps check ran again (1.0.7)
            st_ = recheck_state("fleet", n, a_.get("do"), a_.get("target")) if isinstance(a_, dict) else None
            if st_:
                f["fixed"] = st_
                break
        hit = next((back[k] for a_ in f["acts"] or [] for k in
                    ((n, a_.get("do"), t) for t in str(a_.get("target") or "").split(",")) if k in back), None)
        if hit and (f.get("fixed") or {}).get("state") != "checking":
            f.pop("fixed", None)
            f["note"] = set_back_words(hit.get("at"), hit["back"])
        kf = KEEP_FIXED_LINK_FOR.get(key) if kind == "arr" else None
        if ((libs or {}).get(n) or {}).get("mode") == "protect":
            kf = None                    # Keep it fixed never changes a Read only library
        if key == "indexer-blocklist" and (f.get("ref") or {}).get("prowlarr"):
            kf = None                    # Prowlarr's next sync undoes it: the fix is in Prowlarr, as the row says
        if kf and f["acts"] and "link" not in f:
            f["link"] = keep_fixed_href(kf), "Keep it fixed"
        if kind == "arr" and key == "cutoff-score" and not read_only:
            lib = (libs or {}).get(n) or {}
            if (f.get("ref") or {}).get("titles") == 0:
                f["note"] = "Nothing to do now. Lower it before you give titles this profile."
                f["means"] = "A title given this profile would keep upgrading forever: no release reaches that score."
            elif lib.get("mode") in ("tiered", "ladder"):
                f["note"] = ("Not a button: Changes can't stage one profile's upgrade until score. In this library it comes "
                             "from the rank thresholds, which the next plan sets.")
                f["link"] = ("/changes", "Plan it on Changes")
            elif f["acts"]:
                f["note"] = ("The button sets it to the most this profile's formats reach together. Nothing else in the "
                             "profile changes.")
            elif lib.get("mode") == "protect":
                f["note"] = ("No button for this row (the Apps check that found it ran on an older version: press "
                             "Check apps again). Or change it in Radarr/Sonarr: Settings → Profiles → the profile → Upgrade "
                             "Until Custom Format Score.")
            else:
                f["note"] = (f"Not a button: this library's type ({mode_words(lib.get('mode'), lib.get('ladder'), lib.get('pack'))}) "
                             "doesn't manage the upgrade until score here. Change it in Radarr/Sonarr.")
        out.append(f)
    return out


def _fix_words(v):
    if v is True:
        return "on"
    if v is False:
        return "off"
    return "(not set)" if v is None else arrtool.arr_value_words(v)


# the fix confirms' Undo line: the Apps section that always lists the page's changes (render_fix_recent)
FIX_CHANGED_LINK = "<a href='/apps#changed'>Changed from this page</a>"
FIX_HEADINGS = {   # do -> (heading, button) for a change; {name} the record, {lib} the library, {after} the new value
    "indexer-disable": ("Turn off the indexer {name} in Prowlarr?", "Disable it"),
    "indexer-priority": ("Set {name}'s priority in Prowlarr to 50, the lowest?", "Set priority to 50"),
    "indexer-reject-blocklisted": ("Have {lib} refuse torrents you already blocklisted?", "Turn it on"),
    "prowlarr-app-reject": ("Have Prowlarr turn on Reject Blocklisted Torrent Hashes in {lib}?", "Turn it on in Prowlarr"),
    "delay-protocol": ("Have {lib} prefer {after} when both are found?", "Prefer {after}"),
    "mm-propers": ("Stop {lib} upgrading to Propers and Repacks on its own?", "Set Do not Prefer"),
    "mm-episode-title": ("Let {lib} import season packs before episode titles are known?",
                         "Set Only for Bulk Season Releases"),
}
# what Prowlarr's own sync does right after it saves an app (it runs with every save there, not only this one)
PROWLARR_APP_SYNC_WORDS = ("That sync is Prowlarr's usual one: it may send each indexer a test search. It puts back Prowlarr's "
                           "own priorities, seed limits and categories. It also adds back indexers deleted in the library, and "
                           "removes ones whose categories no longer match.")
FIX_WHAT = {   # do -> (what happens, what stays) in words
    "indexer-disable": ("Prowlarr stops searching this indexer and stops sending it to Radarr and Sonarr.",
                        "The indexer is not deleted. Its settings stay."),
    "indexer-priority": ("When two indexers have the same release, Radarr and Sonarr take it from the other one first.",
                         "The indexer stays on, with all its other settings. Every search still waits for its answer."),
    "indexer-reject-blocklisted": ("Radarr/Sonarr checks a torrent against its blocklist before it sends it to the "
                                   "download client.", "Everything else in the library's indexer settings."),
    "prowlarr-app-reject": ("Prowlarr tests its connection to the library, saves this one setting, and passes it on to the "
                            "library's torrent indexers right away. The library then checks a torrent against its "
                            "blocklist before it sends it to the download client. " + PROWLARR_APP_SYNC_WORDS,
                            "Everything else in Prowlarr: its indexers, their keys, and this app's address, tags, "
                            "categories and sync level."),
    "delay-protocol": ("When both a torrent and a Usenet release are found, the library takes the preferred one "
                       "first.", "Its other delay settings, the minutes too."),
    "mm-propers": ("Optimizearr's scores decide upgrades instead (a Repack still scores higher).",
                   "Every other media management setting."),
    "mm-episode-title": ("Season packs can be imported before each episode's title is known.",
                         "Every other media management setting."),
    "cutoff-score": ("Radarr/Sonarr stops upgrading a title once its file scores this much, a score the profile's formats "
                     "can reach. Until now it kept looking for a score no release can have.",
                     "The profile's formats, scores, qualities and every other setting."),
    "proxy-host": ("Prowlarr sends the searches of the indexers this proxy serves (by its tags) through this "
                   "container's Cloudflare cache, which keeps the solved cookies and asks the solver less often.",
                   "The proxy's tags, timeout and every other setting, and the indexers themselves."),
}

# 1.1.3 (U2-02): the same for the Undo of one ({after}: the value put back): what the undo does, never the fix again.
# delay-protocol isn't here: its button names the protocol each time, so its words fit the change and its undo
FIX_UNDO_WHAT = {
    "indexer-disable": ("Prowlarr searches this indexer again and sends it to Radarr and Sonarr again.",
                        "Its other settings, and every other indexer."),
    "indexer-priority": ("Radarr and Sonarr choose between this indexer and the others by its old priority again. A "
                         "lower number wins a tie.", "The indexer stays as it is, with all its other settings."),
    "indexer-reject-blocklisted": ("Radarr/Sonarr stops checking a torrent against its blocklist before it sends it "
                                   "to the download client. A release you blocked can come back under another name.",
                                   "Everything else in the library's indexer settings, and the blocklist itself."),
    "prowlarr-app-reject": ("Prowlarr turns this setting off again in the library's torrent indexers. A release you blocked "
                            "can come back under another name. " + PROWLARR_APP_SYNC_WORDS,
                            "Everything else in Prowlarr, and the library's blocklist itself."),
    "mm-propers": ("Radarr/Sonarr handles Propers and Repacks by its old setting again ({after}), not by "
                   "Optimizearr's scores alone.", "Every other media management setting."),
    "mm-episode-title": ("Sonarr goes back to its old rule for episodes whose title isn't known yet ({after}). A "
                         "season pack may wait for its titles before it is imported.",
                         "Every other media management setting."),
    "cutoff-score": ("Radarr/Sonarr keeps upgrading a title until its file scores {after} again. If no release can "
                     "score that much, it never stops looking.",
                     "The profile's formats, scores, qualities and every other setting."),
    "proxy-host": ("Prowlarr sends the searches of the indexers this proxy serves (by its tags) to the old Host "
                   "again, not through this container's Cloudflare cache.",
                   "The proxy's tags, timeout and every other setting, and the indexers themselves."),
}
FIX_UNDO_AGAIN = "press the fix's own button again if you change your mind. The setting is read again from the app " \
                 "before it is changed and after."


def fix_is_undo(f, p):
    """whether a fix confirm is an Undo of one: the form carries the old value to put back, or the new value isn't
    the one the fix sets (fix_parts' heading and fix_confirm_text's three lines use this one test)"""
    do = f.get("do")
    if do not in FIX_UNDO_WHAT:
        return False
    if str(f.get("value") or ""):
        return True
    rows = [r for r in p.get("rows") or [] if isinstance(r, dict)]
    spec = arrtool.FIX_FIELD_ACTIONS.get(do)
    return bool(spec and rows and rows[0].get("after") != spec[2])


def fix_what_words(f, p):
    """(what happens, what stays) of a fix confirm: the fix's words, or its undo's (fix_is_undo)"""
    do = f.get("do")
    if not fix_is_undo(f, p):
        return FIX_WHAT[do]
    rows = [r for r in p.get("rows") or [] if isinstance(r, dict)]
    after = _fix_words(rows[0].get("after")) if rows else "the old value"
    does, keeps = FIX_UNDO_WHAT[do]
    return does.format(after=after), keeps


def fix_parts(f, p):
    """an Apps fix button's heading and button words, built from the action and the preview's rows (arrtool's own
    title is the small detail line). -> (heading html, button label)"""
    do = f.get("do")
    rows = [r for r in p.get("rows") or [] if isinstance(r, dict)]
    spec = arrtool.FIX_FIELD_ACTIONS.get(do)
    if do in ("prowlarr-retest", "arr-retest") and rows:
        where = "Prowlarr" if do == "prowlarr-retest" else _e(f.get("instance") or "the library")
        what = _e(rows[0].get("name")) if len(rows) == 1 else plural(len(rows), "indexer")
        return f"Test {what} in {where} again?", FIX_CONFIRM_LABEL.get(do, "Confirm")
    if do in arrtool.FIX_COMPUTED_ACTIONS and rows:
        name, lib = _e(rows[0].get("name")), _e(f.get("instance") or "the library")
        undo = fix_is_undo(f, p)
        if do == "proxy-host":
            if undo:
                return f"Put {name}'s old Host back in Prowlarr?", "Put the old host back"
            return f"Point Prowlarr's proxy {name} at this container's Cloudflare cache?", "Point it here"
        if undo:
            return f"Put {lib}'s {name} upgrade until score back to {_e(rows[0].get('after'))}?", "Put it back"
        return (f"Set {lib}'s {name} upgrade until score to the {_e(rows[0].get('after'))} its formats can reach?",
                "Set upgrade until score")
    if not spec or not rows:
        return _e(p.get("title") or do), FIX_CONFIRM_LABEL.get(do, "Confirm")
    after = rows[0].get("after")
    undo = fix_is_undo(f, p)
    name, lib = _e(rows[0].get("name")), _e(f.get("instance") or "the library")
    if undo:
        was = _e(_fix_words(after))
        if do == "indexer-disable":
            return f"Turn the indexer {name} back on in Prowlarr?", "Turn it back on"
        if do == "indexer-priority":
            return f"Put {name}'s priority back to {was} in Prowlarr?", "Put it back"
        if do == "prowlarr-app-reject":
            return f"Have Prowlarr turn Reject Blocklisted Torrent Hashes back {was} in {lib}?", "Put it back"
        return f"Put {lib}'s {_e(rows[0].get('setting'))} back to {was}?", "Put it back"
    pro = _e(after) + "s" if after == "torrent" else _e(after)
    head, button = FIX_HEADINGS[do]
    return head.format(name=name, lib=lib, after=pro), button.format(after=pro)


def scorecard_shown_priority(rep, target):
    """the priority the Indexers table shows for one Prowlarr indexer id (by its name in the same scorecard), and the
    scorecard's time -> {"priority", "at", "name"}, or None (the confirm uses it only when the name matches)"""
    if not isinstance(rep, dict) or not re.fullmatch(r"\d{1,9}", str(target or "")):
        return None
    ih = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    names = [str(x.get("name")) for x in ih.get("rows") or [] if isinstance(x, dict) and
             str(x.get("id")) == str(target)] if isinstance(ih.get("rows"), list) else []
    for r in rep.get("indexers") or [] if names and isinstance(rep.get("indexers"), list) else []:
        if isinstance(r, dict) and str(r.get("indexer")) == names[0] and isinstance(r.get("priority"), int) and \
                not isinstance(r.get("priority"), bool):
            return {"priority": r["priority"], "at": rep.get("at"), "name": names[0]}
    return None


def fix_confirm_text(f, p):
    """an Apps fix button's confirm page: what the button does in words, then the exact before -> after from
    act --preview (arrtool's own title and the setting's name are the detail line)"""
    do = f.get("do")
    rows = [r for r in p.get("rows") or [] if isinstance(r, dict)]
    head, _ = fix_parts(f, p)
    out = [f"<h2>{head}</h2>"]
    danger = do in arrtool.FIX_DANGER_ACTIONS
    if danger:
        out.append("<div class='banner bad' role=alert><b>This can't be undone.</b> The indexer and its settings are "
                   "deleted from Prowlarr. It can't be added back because Prowlarr no longer has its definition.</div>")
    where = "Prowlarr" if do in arrtool.FIX_PROWLARR_ACTIONS + ("prowlarr-app-reject",) else f"<b>{_e(f.get('instance'))}</b>"
    if do == "prowlarr-sync":
        # Sync tests nothing: it runs Prowlarr's own task, so no indexer list (round 26)
        out.append(f"<p>In {where}: Sync App Indexers.</p>")
    elif do in arrtool.FIX_RUN_ACTIONS:
        out.append(f"<p>In {where}" + (", it tests:" if rows else ".") + "</p>")
        if rows:
            out.append("<ul>" + "".join(f"<li>{_e(r.get('name'))}</li>" for r in rows) + "</ul>")
        if do in ("prowlarr-retest", "arr-retest") and len(rows) > 1:
            # Test All: every enabled indexer, not only the one the finding names
            out.append("<p>Every enabled indexer is tested, as the app's own Test All button does, not only the one "
                       "that failed.</p>")
    elif rows:
        out.append(f"<p>In {where}:</p><table><tr><th>where in the app</th><th>setting</th><th>now</th><th>after</th></tr>" +
                   "".join(f"<tr><td>{_e(r.get('name'))}</td><td>{_e(r.get('setting'))}</td>"
                           f"<td class=mut>{_e(_fix_words(r.get('before')))}</td>"
                           f"<td><b>{_e(_fix_words(r.get('after')))}</b></td></tr>" for r in rows) + "</table>")
    shown = p.get("shown") if isinstance(p.get("shown"), dict) else {}
    if do == "indexer-priority" and rows and isinstance(shown.get("priority"), int) and \
            shown.get("name") == rows[0].get("name") and str(shown["priority"]) != str(rows[0].get("before")):
        out.append(f"<p>Prowlarr has {_e(rows[0].get('before'))} now (the Indexers page showed "
                   f"{_e(shown['priority'])}, from the scorecard {_when(shown.get('at'))}).</p>")
    if p.get("note"):
        out.append(f"<p>{_e(p['note'])}</p>")
    if do == "indexer-reject-blocklisted" and not fix_is_undo(f, p) and \
            any(arrtool.prowlarr_synced(r.get("name")) for r in rows):
        out.append(f"<p class=warn>{_e(PROWLARR_REJECT_WARN)}</p>")
    detail = f"The app's own wording: {_e(p.get('title') or do)}"
    if do in arrtool.FIX_COMPUTED_ACTIONS:
        _app, field_, words_ = arrtool.FIX_COMPUTED_ACTIONS[do]
        detail += f". Setting: {_e(words_)} (<code>{_e(field_)}</code>)"
        does, keeps = fix_what_words(f, p)
        undo_ = _e(FIX_UNDO_AGAIN) if fix_is_undo(f, p) else (f"Apps → {FIX_CHANGED_LINK} puts the old value back"
                 + (" (Put the old host back…)" if do == "proxy-host" else "")
                 + ". It is read again from the app before it is changed and after.")
        if do == "proxy-host" and not fix_is_undo(f, p):
            detail += (". Prowlarr's own Test of the new Host ran before this page (it saves nothing) and runs again "
                       "right before the change. The Undo puts the old Host back without a test")
        return confirm_text("".join(out), does=_e(does), keeps=_e(keeps), undo=undo_,
                            detail=detail + ". Recorded in the Activity log first: the setting, its old and new "
                                            "value, never the record.")
    if do in arrtool.FIX_FIELD_ACTIONS:
        detail += f". Setting: {_e(arrtool.FIX_FIELD_ACTIONS[do][4])} (<code>{_e(arrtool.FIX_FIELD_ACTIONS[do][1])}</code>)"
        does, keeps = fix_what_words(f, p)
        return confirm_text("".join(out), does=_e(does), keeps=_e(keeps),
                            undo=_e(FIX_UNDO_AGAIN) if fix_is_undo(f, p) else
                            f"Apps → {FIX_CHANGED_LINK} puts the old value back. It is read again from the "
                            "app before it is changed and after.",
                            detail=detail + ". Recorded in the Activity log first: the setting, its old and new "
                                            "value, never the record.")
    if do == "indexer-suggested":
        return confirm_text("".join(out), does="Prowlarr gets each indexer's suggested priority (lower wins a tie): "
                                               "Radarr and Sonarr take a release from the indexer whose grabs most often import "
                                               "before the others.",
                            keeps="Every other setting of these indexers, and every indexer not listed. One whose "
                                  "priority was changed in Prowlarr since the scorecard read it is left as it is.",
                            undo=f"Apps → {FIX_CHANGED_LINK} puts each one's old priority back, one at a time. "
                                 "Each is read again from Prowlarr before it is changed and after.",
                            detail=detail + ". Recorded in the Activity log first, one line per indexer: its name, its "
                                            "old and new priority, never the record.")
    if danger:
        return confirm_text("".join(out), does="Prowlarr deletes this indexer and its settings.",
                            keeps="Every other indexer. Only an indexer with no definition that is already disabled "
                                  "can be deleted here.",
                            undo="none.", detail=detail + ". Recorded in the Activity log first: its name, kind and id.")
    if do == "prowlarr-sync":
        return confirm_text("".join(out), does="Prowlarr sends its indexers to Radarr and Sonarr now.",
                            keeps="Every setting in Radarr and Sonarr other than their synced indexers.",
                            undo="none needed. Run it again any time.", detail=detail)
    return confirm_text("".join(out), does="The app tests each indexer listed below now. A passing test clears its "
                                           "failure backoff.",
                        keeps="Every setting: nothing is changed.", undo="none needed.", detail=detail)


def fix_undo_value(v):
    """an old value as an Undo button sends it back (--value)"""
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v) if isinstance(v, (int, str)) and str(v) else None


FIX_RECENT_OPEN = 10            # C7 (1.0.8): the newest presses listed; the rest under "Older (n)"


def fix_recent_presses(rows):
    """C7 (1.0.8): Changed from this page by press: rows next to each other with the same fix, library and minute
    are one press (one button can change several indexers) -> [[rows]]"""
    out = []
    for r in rows:
        k = (str(r.get("do") or ""), str(r.get("instance") or ""), str(r.get("at") or "")[:16])
        if out and k[0] and out[-1][0] == k:
            out[-1][1].append(r)
        else:
            out.append((k, [r]))
    return [g for _, g in out]


def _fix_recent_cell(r, back="/apps#changed"):
    u = r.get("undo")
    if isinstance(u, dict) and u.get("form") == "config":
        return post_form(CONFIG_POST, {**{k: v for k, v in u.items() if k not in ("form", "label")},
                                       **({"back": back} if back in UNDO_BACKS else {})},
                         u.get("label") or "Undo…", "small")
    if isinstance(u, dict):
        return act_form(u, back, "small")
    return f"<span class=mut>{_e(r.get('why') or 'no undo')}</span>"


def _fix_recent_what(r):
    # A12: "on → off" whole
    return re.sub(r"(\S+ → \S+)\Z", r"<span class=nw>\1</span>", str(_e(r.get("what"))))


def render_fix_recent(recent):
    """Apps → Changed from this page: the fix buttons' writes of the last days, each with Undo where it has one. One
    press that changed several records (indexers) is one row, its records and their Undo in a fold (C7, 1.0.8)"""
    rows = [r for r in recent or [] if isinstance(r, dict)]
    if not rows:
        # always there: the fix buttons' confirm pages and the page's intro send the owner here for Undo (3.20)
        return ("<section id=changed><h2>Changed from this page</h2><p class='mut emptyl'>Nothing changed from this page yet. "
                "When you use a fix button here, the change is listed with its Undo.</p></section>")
    presses = fix_recent_presses(rows)
    head = "<table><tr><th>when</th><th>what</th><th>undo</th></tr>"
    out = [f"<section id=changed><h2>Changed from this page</h2>{head}"]
    for i, g in enumerate(presses):
        if i == FIX_RECENT_OPEN:
            out.append(f"</table><details class=hmore><summary>Older ({len(presses) - i})</summary>{head}")
        r = g[0]
        # A15: the time as every other time here ("today 12:41 · 2 h ago", exact on hover)
        when = when_rel_html(r.get("at"), datetime.datetime.now()) if r.get("at") else ""
        if len(g) == 1:
            out.append(f"<tr><td class=mut>{when}</td><td>{_fix_recent_what(r)}</td><td>{_fix_recent_cell(r)}</td></tr>")
            continue
        # the setting every row names after its record ("…: Reject Blocklisted … off → on"), said once
        tails = {str(x.get("what") or "").rsplit(": ", 1)[-1] for x in g}
        what = tails.pop() if len(tails) == 1 else str(r.get("do") or "")
        noun = "indexer" if str(r.get("do") or "").startswith("indexer-") else "record"
        lib = str(r.get("instance") or "")
        n_undo = sum(1 for x in g if isinstance(x.get("undo"), dict))
        out.append(f"<tr><td class=mut>{when}</td><td>{_e(lib + ': ' if lib else '')}"
                   f"{_fix_recent_what({'what': what})} · "
                   f"<b>{plural(len(g), noun)}</b><details class=hmore><summary>Each {noun}</summary><ul class=alist>"
                   + "".join(f"<li>{_fix_recent_what(x)} {_fix_recent_cell(x)}</li>" for x in g)
                   + "</ul></details></td><td>"
                   + (f"<span class=mut>Undo is per {noun}, in the fold ({n_undo} of {len(g)})</span>" if n_undo
                      else _fix_recent_cell(r)) + "</td></tr>")
    # Stop checking is said only when one of its rows is listed, with what it is
    stop = any(isinstance(r.get("undo"), dict) and r["undo"].get("form") == "config" for r in rows)
    out.append("</table>" + ("</details>" if len(presses) > FIX_RECENT_OPEN else "")
               + "<p class=mut>Each Undo asks first, shows the setting now and after, and puts the old value back "
               "the same way."
               + (" Stop checking… (it takes an old library copy out of this tool's config) is undone by putting back "
                  "the config backup it made." if stop else "") + "</p></section>")
    return "".join(out)


# ------------------------------------------------------------------------- Apply to all, the decisions ledger, and
# the Recommended setup page (1.0.7). Everything here reads the reports the jobs already saved; every write goes
# through a gate that exists: an Apps fix is the single button's own act (its exact-shape gate in arrtool, its
# preview, its journal), called once per library; the indexer priorities are Set the suggested priorities…'s act; the
# fix searches and the date fix libraries are config saves through save_config (model check, the old file kept). The
# owner presses every button: nothing here runs from a schedule, Run now or a webhook.
APPS_BULK_POST = "/apps/apply-all"
APPS_UNDO_ALL_POST = "/apps/undo-all"
RECOMMEND_PATH = "/setup/recommended"
RECOMMEND_POST = "/setup/recommended"
# the Apps fixes "Same fix in several libraries" may press for several libraries at once (each its single button's
# act); never a Prowlarr button (Prowlarr is one app), but for prowlarr-app-reject, whose record there is one for each
# library, and never indexer-delete
APPS_BULK_DOS = ("indexer-reject-blocklisted", "prowlarr-app-reject", "delay-protocol", "mm-propers", "mm-episode-title", "arr-retest")
APPS_BULK_MAX = 20               # libraries one press may change (one fix kind a press)
APPS_BULK_FORM_MAX = 8192
APPS_BULK_KIND_RX = re.compile(r"^(indexer-reject-blocklisted|prowlarr-app-reject|delay-protocol|mm-propers|mm-episode-title|arr-retest)"
                               r"(?::(usenet|torrent))?\Z")
APPS_PRESS_RX = re.compile(r"^[0-9a-f]{16}\Z")
APPS_PRESSES_FILE = "apps-bulk-presses.json"
APPS_PRESSES_KEEP = 20
# each kind's check in words (the box's row and the Recommended setup row)
APPS_BULK_CHECK = {"indexer-reject-blocklisted": "Reject Blocklisted Torrent Hashes is off",
                   "prowlarr-app-reject": "Reject Blocklisted Torrent Hashes is off in Prowlarr",
                   "delay-protocol": "A delay profile prefers a protocol with no download client",
                   "mm-propers": "Propers and Repacks upgrade on their own",
                   "mm-episode-title": "Episode Title Required is Always",
                   "arr-retest": "Indexers failing in Radarr/Sonarr"}
APPS_BULK_WHY = {"indexer-reject-blocklisted": "A release you removed and blocklisted can come straight back under "
                                               "another name.",
                 "prowlarr-app-reject": "A release you removed and blocklisted can come straight back under another name. "
                                        "Turned on in Prowlarr, it lasts.",
                 "delay-protocol": "It prefers a kind of release the library has no download client for.",
                 "mm-propers": "A Repack can replace a better-ranked release. Optimizearr's scores decide instead.",
                 "mm-episode-title": "A fresh episode with a TBA title waits up to 12 h for its name.",
                 "arr-retest": "A passing test clears the indexer's failure backoff."}
# 1.1.3 (A6): said wherever that fix is offered for indexers Prowlarr keeps in step
PROWLARR_REJECT_WARN = ("On indexers from Prowlarr this lasts until Prowlarr's next sync, unless it is on there too: in "
                        f"Prowlarr, {arrtool.PROWLARR_REJECT_WHERE}.")
# the bulk confirm's heading ({n}: "3 libraries", {label}: the button's words)
APPS_BULK_HEAD = {"indexer-reject-blocklisted": "Turn on Reject Blocklisted Torrent Hashes in {n}?",
                  "prowlarr-app-reject": "Have Prowlarr turn on Reject Blocklisted Torrent Hashes in {n}?",
                  "delay-protocol": "{label} in the delay profiles of {n}?",
                  "mm-propers": "Set Propers and Repacks to Do not Prefer in {n}?",
                  "mm-episode-title": "Set Episode Title Required to Only for Bulk Season Releases in {n}?",
                  "arr-retest": "Test the indexers again in {n}?"}
APPS_BULK_DONE = {"indexer-reject-blocklisted": "Reject Blocklisted Torrent Hashes turned on",
                  "prowlarr-app-reject": "Reject Blocklisted Torrent Hashes turned on in Prowlarr",
                  "delay-protocol": "Preferred protocol changed", "mm-propers": "Propers and Repacks set to Do not Prefer",
                  "mm-episode-title": "Episode Title Required set to Only for Bulk Season Releases",
                  "arr-retest": "Indexers tested"}
# preferences: offered on Recommended setup, never pre-ticked
APPS_BULK_PREFERENCE = ("mm-episode-title",)
# kinds Recommended setup leaves to Apps (a test is no setting to recommend)
# nor prowlarr-app-reject: it makes Prowlarr sync, so it is pressed on Apps, with that said
RECOMMEND_SKIP_DOS = ("arr-retest", "prowlarr-app-reject")
APPS_BULK_UNDO_ALL = "Undo all from this press…"
BULK_SETUP_POSTS = (APPS_BULK_POST, APPS_UNDO_ALL_POST, RECOMMEND_POST)
BULK_SETUP_JOBS = ("apps-bulk-preview", "apps-bulk", "apps-undo-all", "recommend-apply")
ACT_WAIT_WORDS.update({
    "apps-bulk-preview": ("Reading the setting in each library you ticked", "up to a minute"),
    "apps-bulk": ("Changing the setting in each library, one at a time, each read again first", "up to a few minutes"),
    "apps-undo-all": ("Putting each library's old value back, one at a time", "up to a few minutes"),
    "recommend-apply": ("Applying the recommendations you ticked, one at a time", "up to a few minutes")})
ACT_WAIT_NAMES.update({"apps-bulk-preview": "Apply to all", "apps-bulk": "Apply to all", "apps-undo-all": "Undo all",
                       "recommend-apply": "Recommended setup"})

DECISIONS_FILE = "decisions.json"
DECISION_STATES = ("accepted", "declined", "custom", "auto")
LEDGER_WORDS = {"accepted": "accepted", "declined": "declined", "custom": "your own value kept",
                  "auto": "applied automatically", "offered": "offered again"}
DECISIONS_LOG_KEEP = 500
DECISION_ID_RX = re.compile(r"^[a-z]{1,12}:[a-z0-9:._-]{1,100}\Z")
DECISIONS_LOCK = threading.Lock()
DECISIONS_BAD = ("state/decisions.json can't be read (a hand edit?): move it aside to start a new one. Nothing was "
                 "recorded")

RECOMMEND_GROUPS = (("apps", "Radarr/Sonarr settings (Apps)"), ("indexers", "Indexer priorities"), ("lanes", "Fix searches"),
                    ("datefix", "Date fix libraries"), ("folders", "Folder mappings"), ("notify", "Notifications"))
RECOMMEND_MAX = 60               # rows one Apply may take
RECOMMEND_FORM_MAX = 16384
RECOMMEND_UNDERSTOOD = ("I understand the fix searches I ticked start searching on their own, a few titles a day, "
                        "inside the upgrade search")


def decision_fp(obj):
    """a short fingerprint of what a recommendation depends on: a declined one is offered again only when it changes"""
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode("utf-8", "replace")).hexdigest()[:12]


def decisions_read(state_dir):
    """the decisions ledger -> (ledger, ok). A missing file is an empty ledger; one that can't be read is (empty,
    False), and decisions_record refuses to write over it (never taken as empty and written back)"""
    empty = {"version": 1, "items": {}, "log": [], "seen": {}, "checked_at": None}
    path = os.path.join(str(state_dir or ""), DECISIONS_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            led = json.load(fh)
    except FileNotFoundError:
        return empty, True
    except (OSError, ValueError):
        return empty, False
    if not isinstance(led, dict) or not isinstance(led.get("items", {}), dict) or \
            not isinstance(led.get("log", []), list):
        return empty, False
    out = dict(empty, **{k: v for k, v in led.items() if k in empty})
    out["items"] = {str(k): v for k, v in (out.get("items") or {}).items() if isinstance(v, dict)}
    out["log"] = [x for x in out.get("log") or [] if isinstance(x, dict)]
    out["seen"] = {str(k): str(v) for k, v in (out.get("seen") or {}).items()} \
        if isinstance(out.get("seen"), dict) else {}
    return out, True


def _decisions_write(state_dir, led):
    os.makedirs(str(state_dir), exist_ok=True)
    arrtool.write_json_atomic(os.path.join(str(state_dir), DECISIONS_FILE), led, indent=1)


def decisions_record(state_dir, entries, now, via="page"):
    """record recommendations' decisions: entries [{"id", "state", "fp", "what"}], each a line in the ledger's log
    (journaled) and the item's state now. Written in one step (temp file, then rename), under a lock. -> how many"""
    if not entries:
        return 0
    at = iso(now) if isinstance(now, datetime.datetime) else str(now)
    with DECISIONS_LOCK:
        led, ok = decisions_read(state_dir)
        if not ok:
            raise ValueError(DECISIONS_BAD)
        n = 0
        for e in entries:
            rid, st = str(e.get("id") or ""), e.get("state")
            if not DECISION_ID_RX.match(rid) or st not in DECISION_STATES:
                raise ValueError(f"not a decision: {rid[:60]} {st}")
            what = arrtool.redact(str(e.get("what") or ""))[:200]
            fp = str(e.get("fp") or "")[:40]
            led["items"][rid] = {"state": st, "at": at, "fp": fp, "what": what}
            led["log"].append({"at": at, "id": rid, "state": st, "fp": fp, "what": what, "via": via})
            n += 1
        led["log"] = led["log"][-DECISIONS_LOG_KEEP:]
        _decisions_write(state_dir, led)
    return n


def decisions_reoffer(state_dir, rid, now):
    """Recommended setup's Offer it again: takes one declined recommendation out of the ledger's items, so the page
    offers it again while it still applies, with a line in the ledger's log. Only a row that is declined now, only this
    file, never an app. -> its words"""
    at = iso(now) if isinstance(now, datetime.datetime) else str(now)
    with DECISIONS_LOCK:
        led, ok = decisions_read(state_dir)
        if not ok:
            raise ValueError(DECISIONS_BAD)
        it = led["items"].get(rid) if DECISION_ID_RX.match(str(rid)) else None
        if not isinstance(it, dict) or it.get("state") != "declined":
            raise ValueError("that one isn't declined any more: nothing was changed")
        del led["items"][rid]
        led["log"].append({"at": at, "id": rid, "state": "offered", "fp": str(it.get("fp") or ""),
                           "what": str(it.get("what") or ""), "via": "page"})
        led["log"] = led["log"][-DECISIONS_LOG_KEEP:]
        _decisions_write(state_dir, led)
    return str(it.get("what") or "")


def decisions_mark_seen(state_dir, recs, now):
    """Check my setup again: what was offered now ({id: fingerprint}) and when; the page then marks what is new"""
    with DECISIONS_LOCK:
        led, ok = decisions_read(state_dir)
        if not ok:
            raise ValueError(DECISIONS_BAD)
        led["seen"] = {r["id"]: r["fp"] for r in recs}
        led["checked_at"] = iso(now) if isinstance(now, datetime.datetime) else str(now)
        _decisions_write(state_dir, led)


def notify_declined(svc):
    """no notifications, said once for both places that ask: Setup's alerts step (No thanks) or Recommended setup's
    "Set up notifications" row (declined)"""
    if PHONE_ALERTS_ID in (getattr(svc, "ignored", None) or {}):
        return True
    sd = getattr(svc, "state_dir", None)
    if not isinstance(sd, str) or not sd:
        return False
    try:
        led, _ = decisions_read(sd)
    except Exception:                    # noqa: BLE001  an unreadable ledger: the step stays open
        return False
    it = ((led or {}).get("items") or {}).get("notify:targets")
    return isinstance(it, dict) and it.get("state") == "declined"


PRIORITIES_ID = "indexers:suggested"
PRIORITY_DEFAULT = 25           # Prowlarr's own for a new indexer


def decision_open(led, rid, fp):
    """is a recommendation offered? Not when the owner declined it, or set their own value, for the same inputs. The
    indexer priorities stay declined whatever the numbers are now (1.2.10): each scorecard has others"""
    it = ((led or {}).get("items") or {}).get(rid)
    if rid == PRIORITIES_ID and isinstance(it, dict) and it.get("state") == "declined":
        return False
    return not (isinstance(it, dict) and it.get("state") in ("declined", "custom") and it.get("fp") == fp)


DECISION_PENDING_H = 24          # hours an accepted row waits for the checks to catch up before it is offered again


def decision_pending(led, rid, fp, now=None, checked=None):
    """accepted for the same inputs within DECISION_PENDING_H hours: the change was sent and the report that would
    drop the row hasn't run since. Shown as applied, never offered twice. checked: when the report that still finds
    it started; one newer than the Apply has checked it, so the row is offered again. -> when it was accepted, or
    None"""
    it = ((led or {}).get("items") or {}).get(rid)
    if not (isinstance(it, dict) and it.get("state") in ("accepted", "auto") and it.get("fp") == fp):
        return None
    d = local_dt(it.get("at"))
    now = now or datetime.datetime.now()
    ran = local_dt(checked)
    if d and ran and ran > d:
        return None
    return it.get("at") if d and (now - d).total_seconds() < DECISION_PENDING_H * 3600 else None


def decisions_recent(state_dir, n=20):
    """the ledger's newest log lines, newest first (Activity log)"""
    led, _ = decisions_read(state_dir)
    return list(reversed(led["log"][-n:]))


# ----- Apps: the same fix in several libraries
def apps_bulk_kind(a):
    """one fix button's kind: its action, and for a delay profile the protocol it moves to (Prefer torrent and Prefer
    usenet are two kinds)"""
    return a["do"] + (f":{a.get('value')}" if a["do"] == "delay-protocol" else "")


def delay_wait(r, ref):
    """1.1.3 (APPS-2): how many minutes a release the library can download waits first, because its delay profile
    prefers a kind no client handles: 0 is no wait at all, None when the report doesn't say. From the finding, or (a
    report from before 1.1.3) from the delay profiles the same Apps check read"""
    v = ref.get("wait")
    if not _is_int(v):
        live = r.get("profiles") if isinstance(r.get("profiles"), dict) else {}
        d = next((x for x in live.get("delay") or [] if isinstance(x, dict) and x.get("id") == ref.get("delay")), {}) \
            if isinstance(live.get("delay"), list) else {}
        v = d.get(f"{ref.get('to')}_delay")
    return v if _is_int(v) else None


def apps_bulk_why(g):
    """a group's reason in words; for a delay profile with its real wait, never one that isn't there"""
    if g["do"] == "delay-protocol" and g.get("wait"):
        to = str(g["kind"]).partition(":")[2]
        return (f"A {to} release waits up to {plural(g['wait'], 'minute')} in case a "
                f"{'Usenet' if to == 'torrent' else 'torrent'} one turns up, and the library can't download those.")
    return APPS_BULK_WHY.get(g["do"], "")


def apps_bulk_groups(rep, libs):
    """[{"kind", "do", "label", "libs": [{"lib", "ro", "acts"}], "fp"}]: every Apps fix kind a library's rows have a
    button for, with the libraries that have it, from the fleet report and fleet_acts (the ids come from the report,
    never from a request). Radarr and Sonarr only; read-only apps and old copies never"""
    insts = rep.get("instances") if isinstance(rep, dict) and isinstance(rep.get("instances"), dict) else {}
    ro = set(readonly_libraries(libs))
    groups = collections.OrderedDict()
    for n, r in sorted(insts.items()):
        if not isinstance(r, dict) or is_archived(n, libs) or r.get("read_only") or \
                r.get("app") not in ("radarr", "sonarr") or n not in (libs or {}):
            continue
        hs = [h for h in r.get("health") or [] if isinstance(h, dict) and h.get("source") != "UpdateCheck"
              and not health_is_note(h)]
        rows = _health_rows(hs, r.get("ui"), r.get("app")) + [f for f in r.get("findings") or [] if isinstance(f, dict)]
        for f in rows:
            for a in fleet_acts("arr", n, f, libs, False):
                if a.get("do") not in APPS_BULK_DOS:
                    continue
                st_ = recheck_state("fleet", n, a.get("do"), a.get("target"))
                if st_ and st_.get("state") == "checking":
                    continue             # fixed just now: offered again only if the Apps check still finds it
                wait = delay_wait(r, f.get("ref") or {}) if a["do"] == "delay-protocol" else None
                if wait == 0:
                    continue             # nothing waits: no effect today, so nothing to fix (its row stays a note)
                k = apps_bulk_kind(a)
                g = groups.setdefault(k, {"kind": k, "do": a["do"], "label": str(a.get("label") or "").rstrip("…"),
                                          "libs": collections.OrderedDict(), "sev": "info", "prowlarr": False})
                if a["do"] == "indexer-reject-blocklisted" and (f.get("ref") or {}).get("prowlarr") and \
                        not ((f.get("ref") or {}).get("app") or (f.get("ref") or {}).get("app_on")):
                    g["prowlarr"] = True          # Prowlarr's own switch decides there (PROWLARR_REJECT_WHERE)
                if wait:
                    g["wait"] = max(wait, g.get("wait") or 0)
                # the worst severity among its rows (1.1.2, F5-5): the box orders and colors by it
                if SEV_ORDER.get(str(f.get("sev")), 3) < SEV_ORDER.get(g["sev"], 3):
                    g["sev"] = str(f.get("sev"))
                lib = g["libs"].setdefault(n, {"lib": n, "ro": n in ro or bool(r.get("protected")), "acts": [],
                                               "checks": []})
                ck = str(f.get("key") or f.get("check") or "")
                if ck and ck not in lib["checks"]:
                    lib["checks"].append(ck)          # the rows it covers (Apps' table links them to the group)
                act = {x: a[x] for x in ("do", "instance", "target", "value") if a.get(x)}
                if act not in lib["acts"]:
                    lib["acts"].append(act)
    out = []
    for g in groups.values():
        g["libs"] = list(g["libs"].values())
        g["fp"] = decision_fp([(x["lib"], [(a.get("target", ""), a.get("value", "")) for a in x["acts"]])
                               for x in g["libs"]])
        out.append(g)
    return out


# the app names a sentence may start with: never lower case (APPS-8)
KEEP_CAPITAL_RX = re.compile(r"(?:Radarr|Sonarr|Prowlarr|Lidarr|Plex|Jellyfin|Emby|Optimizearr|Unraid|Usenet|Deluge|"
                             r"Transmission|Tautulli|Bazarr|Seerr)\b")


def after_colon(t):
    """a sentence put after a colon: its first letter lower case ("Turn it on: a release …"), unless the first word
    is a name (KEEP_CAPITAL: "Radarr/Sonarr") or short for one (a capital or a digit after it: "SABnzbd", "HDR10")"""
    t = str(t or "")
    w = t.split(" ", 1)[0]
    if len(w) > 1 and (w[1:2].isupper() or w[1:2].isdigit()) or KEEP_CAPITAL_RX.match(w):
        return t
    return t[:1].lower() + t[1:]


def prowlarr_first_html(g, rep, hit, now=None):
    """1.1.3 (APPS-8): Prowlarr's sync already put this back once, so the row leads with the step that lasts: where in
    Prowlarr, and the names its apps have there"""
    pr = rep.get("prowlarr") if isinstance(rep, dict) and isinstance(rep.get("prowlarr"), dict) else {}
    ui = str(pr.get("ui") or "")
    libs = {x["lib"] for x in g["libs"]}
    apps = [str(r["prowlarr_app"]) for r in pr.get("sync") or [] if isinstance(r, dict) and r.get("prowlarr_app")
            and str(r.get("arr")) in libs] if isinstance(pr.get("sync"), list) else []
    where = ext_link(ui.rstrip("/") + "/settings/applications", "Prowlarr → Settings → Apps") if ui else \
        "Prowlarr → Settings → Apps"
    return (f"<p class=warn>{_e(set_back_words(hit.get('at'), hit['back'], now))}</p>"
            f"<p><b>Turn it on in Prowlarr</b>, so it stays: {where} → the app (Show Advanced) → Sync Reject "
            "Blocklisted Torrent Hashes.</p>"
            + (f"<p class=mut>{'The app' if len(apps) == 1 else f'The {len(apps)} apps'} there: "
               f"{_e(', '.join(sorted(apps)))}.</p>" if apps else ""))


def apps_bulk_box(groups, led=None, presses=(), now=None, back=None, rep=None):
    """Apps → Same fix in several libraries: one row per kind flagged in 2 or more libraries (not one the owner
    declined on Recommended setup for the same libraries), each library a tick box (all ticked, Read only ones said),
    and Apply to N libraries…. The last presses with an Undo all. "" when there is nothing to show. back: {do: the
    newest fix of it made here that was set back since} (fixes_set_back); rep: the Apps check's report"""
    rows = []
    # 1.1.2 (F5-5): problems first, then warnings, then notes; each group a count with its libraries folded (the
    # tick boxes inside the fold are still sent: a closed fold keeps its form fields), a severity pill, the button
    for g in sorted(groups or [], key=lambda g: SEV_ORDER.get(str(g.get("sev") or "info"), 3)):
        if len(g["libs"]) < 2 or not decision_open(led, f"apps:{g['kind']}", g["fp"]):
            continue
        ticks = "".join(
            f"<label class=tick><input type=checkbox name=lib value='{_e(x['lib'])}' checked> {_e(x['lib'])}"
            + (" <span class=mut>Read only</span>" if x["ro"] else "") + "</label>"
            for x in g["libs"][:APPS_BULK_MAX])
        n = min(len(g["libs"]), APPS_BULK_MAX)
        btn = (f"<button class='small'>Apply to {n} libraries…</button>" if PAGE_AUTH_FN() else
               f"<button class=small disabled title='{_e(NOPASS_TIP)}'>Apply to {n} libraries…</button>")
        sev = str(g.get("sev") or "info")
        pill = (state_pill("bad", "problem") if SEV_ORDER.get(sev, 3) < 2 else
                state_pill("warn", "warning") if SEV_ORDER.get(sev, 3) == 2 else "<span class='pill p-mut'>note</span>")
        ix = (" <a class=nw href='/indexers#ix-health'>Indexers →</a>" if g["do"] == "arr-retest" else "")
        hit = (back or {}).get(g["do"]) if g.get("prowlarr") else None
        first = prowlarr_first_html(g, rep, hit, now) if hit and hit.get("back") == SET_BACK_PROWLARR else ""
        rows.append(f"<h3 id='bulk-{_e(g['kind'].replace(':', '-'))}'>{pill} {_e(APPS_BULK_CHECK.get(g['do'], g['do']))}"
                    f"</h3><p class=mut>{_e(g['label'])}{' (a preference)' if g['do'] in APPS_BULK_PREFERENCE else ''}: "
                    f"{_e(after_colon(apps_bulk_why(g)))}{ix}</p>"
                    + (first + "<details class=hmore><summary>More: turn it on here until Prowlarr's next sync"
                       "</summary>" if first else
                       f"<p class=warn>{_e(PROWLARR_REJECT_WARN)}</p>" if g.get("prowlarr") else "") +
                    f"<form method=post action='{APPS_BULK_POST}'><input type=hidden name=kind "
                    f"value='{_e(g['kind'])}'><details class=bulklibs><summary>"
                    f"{_e(plural(len(g['libs']), 'library', 'libraries'))}</summary><div role=group "
                    f"aria-label='Libraries'>{ticks}</div></details>"
                    f"<div class=acts>{btn}</div></form>" + ("</details>" if first else ""))
    undo = []
    for p in presses or []:
        if p.get("undo") and p.get("ok") and p.get("back"):       # every library is at its old value again
            undo.append(f"<li>{when_text(p.get('end'), now)}: {_e(p.get('label') or p.get('kind'))} in "
                        f"{_e(', '.join(p['ok'][:8]))}. <span class=mut>Nothing to undo: {_e(p['back'])} set it back."
                        "</span></li>")
        elif p.get("undo") and p.get("ok"):
            undo.append(f"<li>{when_text(p.get('end'), now)}: {_e(p.get('label') or p.get('kind'))} in "
                        f"{_e(', '.join(p['ok'][:8]))} "
                        + post_form(APPS_UNDO_ALL_POST, {"press": p["id"]}, APPS_BULK_UNDO_ALL, "small") + "</li>")
    if not rows and not undo:
        return ""
    return ("<section id=bulk><h2>Same fix in several libraries</h2>"
            + ("<p class=mut>One press for the same fix in each library ticked. It asks first and shows every "
               "library's setting now and after. Each library is changed through its own fix button's check, one at "
               "a time. The buttons in each library below still work on their own.</p>" + "".join(rows) if rows else "")
            + ("<h3>Pressed from here</h3><ul class=alist>" + "".join(undo[:5]) + "</ul>" if undo else "")
            + "</section>")


def apps_bulk_pick(svc, kind, picked):
    """the press's group and the libraries ticked, checked against the last Apps check: one kind, libraries that
    have it, at most APPS_BULK_MAX. -> (group, [library entries])"""
    if not APPS_BULK_KIND_RX.match(str(kind or "")):
        raise ValueError("not one of Apps' fixes")
    picked = list(dict.fromkeys(str(x) for x in picked or []))
    if not picked:
        raise ValueError("tick at least one library: nothing was changed")
    if len(picked) > APPS_BULK_MAX:
        raise ValueError(f"at most {APPS_BULK_MAX} libraries a press: untick some; nothing was changed")
    g = next((x for x in apps_bulk_groups(svc.report("fleet"), svc.libs()) if x["kind"] == kind), None)
    if not g:
        raise ValueError("the last Apps check flags this in no library now: nothing to change")
    have = {x["lib"]: x for x in g["libs"]}
    bad = [x for x in picked if x not in have]
    if bad:
        raise ValueError(f"{', '.join(bad[:5])[:200]}: the last Apps check doesn't flag this there now; look at Apps "
                         "again")
    return g, [have[x] for x in picked]


def _preview_rows(p):
    return [r for r in (p or {}).get("rows") or [] if isinstance(r, dict)]


def _all_set(rows):
    """every record of a field fix's preview already has the value"""
    return bool(rows) and all(r.get("before") == r.get("after") for r in rows)


def apps_bulk_preview(svc, kind, picked):
    """the confirm page's facts: each library's act --preview (read-only), the same read its single button's confirm
    shows -> {"kind", "do", "label", "libs": [{"lib", "ro", "rows", "set", "error"}]}"""
    g, libs = apps_bulk_pick(svc, kind, picked)
    out = []
    for x in libs:
        rows, err = [], ""
        for a in x["acts"]:
            try:
                p, rc = svc.act_preview(dict(a))
            except (ValueError, BlockingIOError, subprocess.TimeoutExpired) as e:
                p, rc = (arrtool.redact(e) if not isinstance(e, subprocess.TimeoutExpired) else "took too long"), 1
            if rc != 0 or not isinstance(p, dict):
                err = str(p)[:200]
                break
            rows += _preview_rows(p)
        field = g["do"] in arrtool.FIX_FIELD_ACTIONS
        out.append({"lib": x["lib"], "ro": x["ro"], "rows": rows[:60], "error": err,
                    "set": bool(field and not err and _all_set(rows))})
    return {"kind": g["kind"], "do": g["do"], "label": g["label"], "libs": out}


def apps_bulk_confirm(p):
    """Apps → Apply to N libraries…'s confirm page: each library's setting now → after (the indexers, for an indexer
    setting), a tick box per library (all ticked) the owner can untick; the same color as the single button's
    confirm. A library already set, or that can't be read now, has no tick box and is said"""
    do = p["do"]
    spec = arrtool.FIX_FIELD_ACTIONS.get(do)
    todo = [x for x in p["libs"] if not x["set"] and not x["error"]]
    words = APPS_BULK_CHECK.get(do, do)
    head = APPS_BULK_HEAD.get(do, "{label} in {n}?").format(label=_e(p["label"]),
                                                           n=plural(len(todo), "library", "libraries"))
    trs = []
    for x in p["libs"]:
        ro = " <span class=mut>Read only</span>" if x["ro"] else ""
        if x["error"]:
            tick, state = f"<b>{_e(x['lib'])}</b>{ro}", f"<span class=bad>can't be read now: {_e(x['error'])}</span>"
        elif x["set"]:
            tick, state = f"<b>{_e(x['lib'])}</b>{ro}", "<span class=mut>already set: skipped</span>"
        else:
            tick = (f"<label class=tick><input type=checkbox form=bulkf name=lib value='{_e(x['lib'])}' checked> "
                    f"<b>{_e(x['lib'])}</b>{ro}</label>")
            state = ""
        items = "".join(
            f"<li>{_e(r.get('name'))}: " + (f"{_e(r.get('after'))}" if do == "arr-retest" else
                                            f"<span class=mut>{_e(_fix_words(r.get('before')))}</span> → "
                                            f"<b>{_e(_fix_words(r.get('after')))}</b>"
                                            + (" <span class=mut>(already)</span>" if r.get("before") ==
                                               r.get("after") else "")) + "</li>"
            for r in x["rows"][:60])
        trs.append(f"<tr><td>{tick}</td><td>{state}" + (f"<ul class=alist>{items}</ul>" if items else "")
                   + "</td></tr>")
    body = (f"<h2>{head}</h2><p class=dlg-lead>{_e(words)} in each library below. Untick any you want to leave as "
            "it is.</p><table><tr><th>library</th><th>" + ("indexers it tests" if do == "arr-retest" else
                                                           f"{_e(spec[4] if spec else 'setting')}: now → after")
            + "</th></tr>" + "".join(trs) + "</table>"
            + (f"<p class=warn>{_e(PROWLARR_REJECT_WARN)}</p>" if do == "indexer-reject-blocklisted" and any(
                arrtool.prowlarr_synced(r.get("name")) for x in todo for r in x["rows"]) else ""))
    if spec:
        does, keeps = FIX_WHAT[do]
        does = ("Each ticked library in turn, through its own fix button's check: " + after_colon(does)
                if do != "prowlarr-app-reject" else "One library's app in Prowlarr at a time: " + after_colon(does))
        undo = (f"Apps → {FIX_CHANGED_LINK} has an Undo for each library, and the result page an "
                f"{_e(APPS_BULK_UNDO_ALL)} that puts every library back.")
    else:
        does = "Each ticked library tests its enabled indexers now, one library at a time."
        keeps, undo = "Every setting: nothing is changed.", "none needed."
    detail = (f"Each library is its own change, the same command its single button sends (<code>act --do={_e(do)}"
              "</code>), read again right before it is sent. A library already set by then is skipped and said. "
              "Recorded in the Activity log first, one library at a time. One library's error doesn't stop the "
              f"others. At most {APPS_BULK_MAX} libraries a press, one fix a press.")
    return confirm_text(body, does=_e(does), keeps=_e(keeps), undo=undo, detail=detail), todo


def apps_bulk_apply(svc, kind, picked, record=True):
    """the confirmed press: for each library ticked, its acts from the last Apps check (never from the request),
    re-checked with a fresh preview right before the send (already set: skipped, said), then the single button's own
    act (arrtool's exact-shape gate, its journal). One library's refusal or error doesn't stop the others.
    -> {"ok", "message", "rows": [{"lib", "outcome", "words"}], "press"}"""
    g, libs = apps_bulk_pick(svc, kind, picked)
    field = g["do"] in arrtool.FIX_FIELD_ACTIONS
    start = iso(svc.clock())
    rows, refs, wrote, some_refused = [], [], [], 0
    for x in libs:
        done, why, skipped, refused, part = 0, "", 0, [], False
        for a in x["acts"]:
            if field:
                try:
                    p, rc = svc.act_preview(dict(a))
                except (ValueError, BlockingIOError, subprocess.TimeoutExpired) as e:
                    p, rc = arrtool.redact(e) if not isinstance(e, subprocess.TimeoutExpired) else "took too long", 1
                if rc != 0 or not isinstance(p, dict):
                    why = str(p)[:200]
                    break
                if _all_set(_preview_rows(p)):
                    skipped += 1
                    continue
            try:
                res = svc.act(dict(a))
            except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
                if isinstance(e, RuntimeError) and arrtool.SAVE_REFUSED in str(e):
                    refused.append(arrtool.redact(e)[:900])         # named; the library's other changes go on
                    continue
                part = isinstance(e, subprocess.TimeoutExpired) or "changed before it" in str(e)
                why = ("it took too long; Radarr/Sonarr may still be working on it" if
                       isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e))[:300]
                break
            if isinstance(res, dict) and res.get("ok") is False:
                why = str(res.get("message") or "refused")[:300]
                break
            done += 1
            if isinstance(res, dict) and res.get("refused"):
                refused.append(arrtool.redact(arrtool.refused_words(res["refused"]))[:900])
            # the Apps row this changed: its "Fixed just now" line until the Apps check ran again
            refs.append({"scope": x["lib"], "do": a.get("do"), "item": a.get("target")})
        if why:
            out = ("error", why + (f" (changed before it in this library: {done})" if done else ""))
        elif done:
            out = ("part" if refused else "ok", ". ".join(["changed" if field else "tested"] + refused))
        elif refused:
            out = ("error", ". ".join(refused))
        else:
            out = ("skipped", "already set: nothing sent")
        rows.append({"lib": x["lib"], "outcome": out[0], "words": out[1]})
        # every library where something was, or may have been, written, also one that failed part way: Undo all covers
        # it (it reads what was written from the journal)
        wrote += [x["lib"]] if done or part else []
        some_refused += 1 if done and refused else 0
    ok = [r["lib"] for r in rows if r["outcome"] in ("ok", "part")]
    press = {"id": secrets.token_hex(8), "kind": g["kind"], "do": g["do"], "label": g["label"], "start": start,
             "end": iso(svc.clock()), "ok": wrote, "undo": bool(field and wrote), "rows": rows}
    try:
        apps_press_save(svc, press)
    except (OSError, ValueError):
        press["undo"] = False                    # no record: Undo all can't find the press; each library's Undo stays
    if ok and record:
        try:
            decisions_record(svc.state_dir, [{"id": f"apps:{g['kind']}", "state": "accepted", "fp": g["fp"],
                                              "what": f"{APPS_BULK_DONE.get(g['do'], g['label'])} in "
                                                      f"{', '.join(ok)}"}], svc.clock(), via="apps")
        except (OSError, ValueError):
            pass
    # the Apps check runs again by itself (RECHECK_ACTS: the button's re-check, queued once from these refs)
    n_ok, n_bad = len(ok), sum(1 for r in rows if r["outcome"] == "error")
    msg = (f"{APPS_BULK_DONE.get(g['do'], g['label'])}: {plural(n_ok, 'library', 'libraries')} done"
           + (f", {sum(1 for r in rows if r['outcome'] == 'skipped')} already set" if
              any(r["outcome"] == "skipped" for r in rows) else "")
           + (f", {n_bad} not done" if n_bad else "")
           + (f", {some_refused} done only in part (see below)" if some_refused else "") + ".")
    return {"ok": n_bad == 0 and not some_refused, "message": msg, "rows": rows, "press": press, "refs": refs}


def apps_presses(svc):
    """the presses kept (newest first): what Undo all reads"""
    got = read_json_or_none(os.path.join(svc.state_dir, APPS_PRESSES_FILE))
    return [p for p in got if isinstance(p, dict) and APPS_PRESS_RX.match(str(p.get("id") or ""))] \
        if isinstance(got, list) else []


def apps_press_save(svc, press):
    with DECISIONS_LOCK:
        keep = [press] + [p for p in apps_presses(svc) if p.get("id") != press["id"]]
        os.makedirs(svc.state_dir, exist_ok=True)
        arrtool.write_json_atomic(os.path.join(svc.state_dir, APPS_PRESSES_FILE), keep[:APPS_PRESSES_KEEP])


def apps_presses_open(svc, since):
    """the presses since then that the box lists: with something left to undo, or with "back" (who set it back) when
    every value is the old one again; one undone or changed since is not listed (its Undo all would be refused)"""
    presses = [p for p in apps_presses(svc) if str(p.get("end") or "") >= since and p.get("undo") and p.get("ok")]
    recent = (svc.fix_recent(days=7, cap=None) or []) if presses else []
    out = []
    for p in presses:
        if apps_undo_plan(svc, p["id"], recent)[1]:
            out.append(p)
            continue
        who = next((r["back"] for r in recent if r.get("back") and r.get("do") == p.get("do") and
                    r.get("instance") in p["ok"] and
                    str(p.get("start") or "") <= str(r.get("at") or "") <= str(p.get("end") or "") + "~"), "")
        if who:
            out.append(dict(p, back=who))
    return out


def apps_undo_plan(svc, pid, recent=None):
    """Undo all from this press: each library's Undo as Apps → Changed from this page has it (fix_recent: the same
    action with the old value, only where this press's change is still the latest), grouped per library (Reject
    Blocklisted Torrent Hashes: its indexers in one act of at most FIX_TARGETS_MAX, then the next). Every row of the
    press is read, never only the 60 the page lists. -> (press, [undo acts], [left out, in words: a library with
    nothing that can be put back first])"""
    if not APPS_PRESS_RX.match(str(pid or "")):
        raise ValueError("press: the id of an Apply to all press")
    press = next((p for p in apps_presses(svc) if p["id"] == pid), None)
    if not press or not press.get("undo"):
        raise ValueError("that press isn't kept any more (or changed nothing): use each library's Undo on Apps → "
                         "Changed from this page")
    libs = set(press.get("ok") or [])
    start, end = str(press.get("start") or ""), str(press.get("end") or "")
    acts, left = collections.OrderedDict(), []
    for r in (svc.fix_recent(days=7, cap=None) if recent is None else recent) or []:
        u = r.get("undo") if isinstance(r, dict) else None
        at = str(r.get("at") or "")
        if not (start <= at <= end + "~"):
            continue
        if not isinstance(u, dict) or u.get("form") == "config":
            if r.get("why") and any(n in str(r.get("what") or "") for n in libs):
                left.append(f"{r.get('what')}: {r.get('why')}")
            continue
        if u.get("do") != press.get("do") or u.get("instance") not in libs:
            continue
        key = (u["instance"], u.get("value"))
        if u["do"] == "indexer-reject-blocklisted":
            if not u.get("target"):
                continue
            n = 0
            while len(acts.setdefault(key + (n,), dict(u, target=[]))["target"]) >= arrtool.FIX_TARGETS_MAX:
                n += 1
            if not any(u["target"] in acts[key + (i,)]["target"] for i in range(n + 1)):
                acts[key + (n,)]["target"].append(u["target"])
        else:
            acts[(u["instance"], u.get("value"), u.get("target"))] = dict(u)
    out = []
    for a in acts.values():
        if isinstance(a.get("target"), list):
            if not a["target"]:
                continue
            a["target"] = ",".join(a["target"])
        a = {k: v for k, v in a.items() if k in ("do", "instance", "target", "value") and v not in (None, "")}
        out.append(a)
    none_ = [n for n in press.get("ok") or [] if n not in {a["instance"] for a in out}]
    return press, out, [f"{n}: nothing of this press can be put back" for n in none_] + left


def apps_undo_all_confirm(press, acts, left):
    trs = "".join(f"<tr><td><b>{_e(a['instance'])}</b></td><td>{_e(arrtool.FIX_FIELD_ACTIONS[a['do']][4])} back to "
                  f"<b>{_e(_fix_words(fix_value_words(a)))}</b>"
                  + (f" <span class=mut>({plural(len(a['target'].split(',')), 'indexer')})</span>"
                     if a["do"] == "indexer-reject-blocklisted" and a.get("target") else "") + "</td></tr>"
                  for a in acts)
    body = (f"<h2>Undo {_e(press.get('label') or press.get('kind'))} in "
            f"{plural(len({a['instance'] for a in acts}), 'library', 'libraries')}?</h2>"
            f"<p class=dlg-lead>Pressed {when_text(press.get('end'))}. Each library gets back the value it had "
            "before that press.</p><table><tr><th>library</th><th>puts back</th></tr>" + trs + "</table>"
            + ("<p class=mut>Left as they are:</p><ul class=alist>" + "".join(f"<li>{_e(x)}</li>" for x in left[:20])
               + (f"<li>and {len(left) - 20} more</li>" if len(left) > 20 else "") + "</ul>" if left else ""))
    return confirm_text(body, does="Each library's Undo, one at a time: the same as its Undo on Apps → Changed from "
                                   "this page.",
                        keeps="Any setting changed again since that press, and every other setting.",
                        undo="press the fix again (Apps).",
                        detail="Each is the single fix's act with the old value (<code>--value</code>), accepted only "
                               "when it is the before of the newest journaled change. It is read again before and after, "
                               "and recorded in the Activity log first.")


def fix_value_words(a):
    """an undo act's old value as the setting's words"""
    v = a.get("value")
    return {"true": True, "false": False}.get(v, v)


def apps_undo_all(svc, pid):
    """the confirmed Undo all: each library's undo act, one at a time; one error doesn't stop the others"""
    press, acts, left = apps_undo_plan(svc, pid)
    if not acts:
        raise ValueError("nothing to put back: each library was changed again since, or put back already")
    rows = []
    for a in acts:
        try:
            res = svc.act(dict(a))
            ok = not (isinstance(res, dict) and res.get("ok") is False)
            refused = arrtool.redact(arrtool.refused_words(res["refused"]))[:900] if ok and isinstance(res, dict) and \
                res.get("refused") else ""
            rows.append({"lib": a["instance"], "outcome": "part" if refused else "ok" if ok else "error",
                         "words": f"put back. {refused}" if refused else "put back" if ok else
                         str(res.get("message") or "refused")[:300]})
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            rows.append({"lib": a["instance"], "outcome": "error", "words": arrtool.redact(e)[:300]})
    libs = {r["lib"] for r in rows}
    bad = {r["lib"] for r in rows if r["outcome"] != "ok"}
    # a library of the press with nothing left to put back is named too
    rows += [{"lib": n, "outcome": "skipped", "words": "nothing of this press can be put back"}
             for n in press.get("ok") or [] if n not in libs]
    return {"ok": not bad, "rows": rows, "press": dict(press, undo=False),
            "message": f"Put back in {plural(len(libs - bad), 'library', 'libraries')}" + (
                f", {len(bad)} not done or not in full." if bad else ".")}


OUTCOME_PILL = {"ok": ("p-ok", "done"), "part": ("p-warn", "done in part"), "skipped": ("p-mut", "skipped"), "error": ("p-bad", "not done"),
                "declined": ("p-mut", "declined"), "noted": ("p-mut", "noted")}


def outcome_rows_html(rows, first="library"):
    return (f"<table><tr><th>{_e(first)}</th><th>result</th></tr>" + "".join(
        f"<tr><td><b>{_e(r.get('lib') or r.get('title'))}</b></td><td><span class='pill "
        f"{OUTCOME_PILL.get(r.get('outcome'), ('p-mut', ''))[0]}'>{_e(OUTCOME_PILL.get(r.get('outcome'), ('', r.get('outcome')))[1])}"
        f"</span> {_e(r.get('words'))}</td></tr>" for r in rows) + "</table>")


def render_apps_bulk_result(res, undo_done=False):
    """the result of Apply to N libraries… (or of Undo all): each library's outcome, and Undo all from this press"""
    rows = res.get("rows") or []
    press = res.get("press") or {}
    bad = any(r.get("outcome") in ("error", "part") for r in rows) or res.get("ok") is False
    btn = (post_form(APPS_UNDO_ALL_POST, {"press": press["id"]}, APPS_BULK_UNDO_ALL, "small")
           if press.get("undo") and not undo_done and APPS_PRESS_RX.match(str(press.get("id") or "")) else "")
    body = (f"<section id=msg class='{'warn' if bad else 'ok'}' role=status><h2>{_e(res.get('message'))}</h2>"
            + outcome_rows_html(rows)
            + ("<p class=mut>What was not done is left as it was. Its row on Apps keeps its own button.</p>"
               if bad else "")
            + f"<div class=acts>{btn}<a class=btn href='/apps#changed'>Apps → Changed from this page</a></div>"
            # V16: the same words as each row's "Fixed just now" line
            + "<p class=mut>The Apps check runs again by itself (it only reads), so Apps catches up within a few "
              "minutes.</p>"
            + "</section>")
    # its own title: no toolbar and no auto-refresh (this address answers only the POST)
    return page("Apply to all", body, current="/apps", h1="Apps")


# ----- Recommended setup
def lane_suggest(n):
    """a fix search's searches a day from what it would search now (To fix's count): small lists slowly, big ones
    faster, never past SWEEP_LANE_MAX"""
    n = _int(n)
    v = 2 if n <= 10 else 5 if n <= 50 else 10 if n <= 200 else 20
    return min(v, arrtool.SWEEP_LANE_MAX)


def detected_folder_mappings(svc):
    """the Folders the jobs worked out (folder_suggestions: the torrent check's folder-detect.json, the media server
    checks) for a card whose Folders are blank: [{"server" (the suggestion's key), "block", "name", "map", "title",
    "reason"}]. Reads only; a Folders line already set is never offered"""
    cfg = getattr(svc, "cfg", None) or {}
    try:
        sug = folder_suggestions(getattr(svc, "state_dir", None), cfg)
    except Exception:                    # noqa: BLE001  a report that doesn't parse: nothing offered
        return []
    out = []
    for key, x in sorted(sug.items()):
        b, _, sn = str(key).partition("~")
        if b not in FOLDER_CARDS or not isinstance(x, dict) or not isinstance(x.get("map"), dict) or not x["map"]:
            continue
        sv = next((v for v in arrtool.block_confs(cfg, b) if str(v.get("name")) == (sn or b)), None) \
            if b == "qbit" else (cfg.get(b) if isinstance(cfg.get(b), dict) else None)
        if not isinstance(sv, dict) or sv.get("path_map"):
            continue
        who = PATH_MAP_CLIENTS.get(b) or _ms_title(b)
        if sn:
            who += f" {sn}"
        out.append({"server": key, "block": b, "name": sn or b, "map": dict(x["map"]),
                    "title": f"Fill in Folders on {who}'s card",
                    "reason": f"Worked out from {x.get('from') or 'what the checks read'}. Blank now."})
    return out


def folder_rec_id(m):
    """a detected Folders row's Recommended setup id (DECISION_ID_RX: a named qBittorrent by a hash of its name)"""
    if m["name"] == m["block"]:
        return f"folders:{m['block']}"
    return f"folders:{m['block']}.{hashlib.sha1(str(m['name']).encode('utf-8', 'replace')).hexdigest()[:10]}"


def folders_mutation(block, name, pm):
    """Recommended setup's Folders save: <block>.path_map (that one server's) set to pm, only while it is blank; the
    card's other fields stay. Refused (ValueError) when the server is gone or its Folders were set since"""
    def mutate(c):
        v = c.get(block)
        items = v if isinstance(v, list) else [v]
        for i, x in enumerate(items):
            nm = (x.get("name") or (f"{block}{i + 1}" if i else block)) if isinstance(x, dict) else None
            if nm == name:
                if x.get("path_map"):
                    raise ValueError("set since the page was drawn: left as it is")
                x["path_map"] = dict(pm)
                return
        raise ValueError(f"no {block} server named {name} in the config now")
    return mutate


def _ms_title(srv):
    return {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby"}.get(srv, str(srv))


def fixes_set_back(svc):
    """{do: the newest Apps fix of it made here that was set back since} (fix_recent's "back")"""
    back = {}
    try:
        for r in svc.fix_recent() or ():
            if r.get("back"):
                back.setdefault(r.get("do"), r)
    except Exception:                    # noqa: BLE001  the rows still show, without that line
        return {}
    return back


def priorities_note(sc, moves):
    """why the indexer priorities row doesn't start ticked, or "" (1.2.10, F15-1): moves is [(name, priority, suggest)].
    A priority that isn't Prowlarr's default may be the owner's own choice, and a private indexer is often first or last
    on purpose. What the scorecard couldn't read counts as either"""
    ih = sc.get("indexer_health") if isinstance(sc.get("indexer_health"), dict) else {}
    kind = {str(x.get("name")): x.get("privacy") for x in ih.get("rows") or [] if isinstance(x, dict)}
    own = [n for n, p, _s in moves if p != PRIORITY_DEFAULT]
    private = [n for n, _p, _s in moves if kind.get(n) != "public"]

    def some(names):
        return ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
    return " ".join(x for x in (
        f"Not ticked for you: these no longer have Prowlarr's own {PRIORITY_DEFAULT}, so you may have chosen their "
        f"priority: {some(own)}." if own else "",
        f"{'Also not' if own else 'Not'} known to be public: {some(private)}." if private else "") if x)


def recommendations(svc):
    """every recommendation the page can make today, from what the jobs already read (no app call here). Each:
    {"id", "group", "title", "reason", "fp", "kind" (apps, indexers, lane, datefix, link), "ticked", "changes"
    (lines for the confirm), "writer" (turns a writer on), "href" (a link row), "custom" (the owner's own value:
    nothing offered)}"""
    out = []
    cfg = svc.cfg or {}
    # (a) Apps fixes, one row per kind (every library that has it)
    fleet = svc.report("fleet")
    try:
        groups = apps_bulk_groups(fleet, svc.libs())
    except Exception:                    # noqa: BLE001  a report that doesn't parse: no row, never a 500
        groups = []
    back = fixes_set_back(svc) if groups else {}
    for g in groups:
        if g["do"] in RECOMMEND_SKIP_DOS:
            continue
        spec = arrtool.FIX_FIELD_ACTIONS[g["do"]]
        names = [x["lib"] for x in g["libs"]]
        ch = []
        for x in g["libs"]:
            for a in x["acts"]:
                n_ix = len(str(a.get("target") or "").split(",")) if g["do"] == "indexer-reject-blocklisted" else 0
                lib_ = f"{x['lib']}{' (Read only)' if x['ro'] else ''}"
                ch.append(f"{lib_}: {spec[4]} on for {plural(n_ix, 'indexer')}" if n_ix else
                          f"{lib_}: delay profile {a.get('target')}: {spec[4]} → {a.get('value')}"
                          if g["do"] == "delay-protocol" else
                          f"{lib_}: {spec[4]} → {_fix_words(spec[2])}")
        out.append({"id": f"apps:{g['kind']}", "group": "apps", "kind": "apps", "apps_kind": g["kind"],
                    "libs": names, "fp": g["fp"], "checked": fleet.get("at"),
                    # one set back since isn't ticked for the owner: pressing it again wouldn't hold either
                    # nor a delay profile whose wait the report doesn't say
                    "ticked": g["do"] not in APPS_BULK_PREFERENCE and g["do"] not in back
                    and (g["do"] != "delay-protocol" or bool(g.get("wait"))),
                    "note": " ".join(x for x in (
                        set_back_words(back[g["do"]].get("at"), back[g["do"]]["back"],
                                       svc.clock() if hasattr(svc, "clock") else None) if g["do"] in back else "",
                        PROWLARR_REJECT_WARN if g.get("prowlarr") else "") if x),
                    "title": APPS_BULK_HEAD[g["do"]].rstrip("?").format(
                        label=g["label"], n=", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4
                                                                    else "")),
                    "reason": apps_bulk_why(g), "changes": ch[:60], "writer": False})
    # (b) indexer priorities: Set the suggested priorities… (the Indexers page's button)
    sc = svc.report("scorecard")
    try:
        names = scorecard_batch_list(sc)
    except Exception:                    # noqa: BLE001
        names = []
    stamp = arrtool.scorecard_stamp((sc or {}).get("at")) if isinstance(sc, dict) else ""
    if names and stamp:
        by = {str(r.get("indexer")): r for r in sc.get("indexers") or [] if isinstance(r, dict)}
        moves = [(n, by.get(n, {}).get("priority"), by.get(n, {}).get("suggest")) for n in names]
        why_not = priorities_note(sc, moves)
        out.append({"id": PRIORITIES_ID, "group": "indexers", "kind": "indexers", "stamp": stamp,
                    "checked": sc.get("at"),
                    "fp": decision_fp([(n, s) for n, _, s in moves]), "ticked": not why_not, "note": why_not,
                    "writer": False,
                    "title": f"Set the suggested priorities for {plural(len(names), 'indexer')} in Prowlarr",
                    "reason": "When two releases score the same, Radarr and Sonarr take the one from the indexer with "
                              "the lower number. This gives the indexers whose grabs most often import the lower ones.",
                    "changes": [f"{n}: Priority {p} → {s}" for n, p, s in moves]})
    # (c) fix searches: a number a day for each kind that has titles waiting and is off (never one the owner set)
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    sweep_on = ((getattr(svc, "svc", None) or {}).get("jobs") or {}).get("sweep", {}).get("enabled") is True
    srep = svc.report("search")
    fx = (srep or {}).get("fix_lanes") if isinstance(srep, dict) and isinstance(srep.get("fix_lanes"), dict) else {}
    for L in SWEEP_FIX_LANES if sweep_on and not fx.get("error") else ():
        v = fx.get(L) if isinstance(fx.get(L), dict) else {}
        n, now_ = _int(v.get("targets")), sweep_lane_now(sw, L)
        if now_ != 0:
            out.append({"id": f"lanes:{L}", "group": "lanes", "kind": "lane", "custom": True,
                        "fp": decision_fp([L, now_]), "title": sweep_lane_words(L), "lane": L,
                        "what": f"{sweep_lane_words(L)}: {'no daily limit' if now_ is None else f'{now_} a day'}"})
            continue
        if n <= 0 or (L == "hdr" and not managed_4k(cfg)):
            continue                     # 4K HDR without a Managed 4K library would never search (as the Schedule)
        val = lane_suggest(n)
        out.append({"id": f"lanes:{L}", "group": "lanes", "kind": "lane", "lane": L, "value": val,
                    "fp": decision_fp([L, val]), "ticked": True, "writer": True,
                    "title": f"{sweep_lane_words(L)}: {val} searches a day",
                    "reason": f"{plural(n, 'title')} wait{'s' if n == 1 else ''} for it. It's off now.",
                    "changes": [f"Upgrade search → {sweep_lane_words(L)}: off → {val} a day"]})
    # (d) the date fix: libraries an arr feeds that aren't ticked on the media server's card
    known = media_known_libraries(getattr(svc, "state_dir", None))
    for srv, k in sorted(known.items()):
        blk = cfg.get(srv)
        if not isinstance(blk, dict) or not k.get("feeds_known"):
            continue
        val = blk.get("sections")
        if val is not None and not isinstance(val, list):
            continue                     # set per library in the config file: the file's to change
        have = {str(x).strip().lower() for x in val or []}
        for lib in k.get("libs") or []:
            if not lib.get("feeds") or lib["title"].strip().lower() in have or (lib["key"] and lib["key"] in have):
                continue
            rid = f"datefix:{srv}:{hashlib.sha1(lib['title'].encode('utf-8', 'replace')).hexdigest()[:10]}"
            out.append({"id": rid, "group": "datefix", "kind": "datefix", "server": srv, "section": lib["title"],
                        "fp": decision_fp([srv, lib["title"], lib["feeds"]]), "ticked": True, "writer": False,
                        "title": f"Add {lib['title']} to {_ms_title(srv)}'s date fix",
                        "reason": f"Fed by {', '.join(lib['feeds'][:4])}, not ticked: its dates aren't put back after "
                                  "an upgrade.",
                        "changes": [f"{_ms_title(srv)} → Libraries the date fix may change: + {lib['title']}"]})
    # (e) folder mappings: the detection hook, else a link where no library meets an arr's folder
    for m in detected_folder_mappings(svc) or []:
        if isinstance(m, dict) and m.get("server"):
            out.append({"id": folder_rec_id(m), "group": "folders", "kind": "folders", "block": m["block"],
                        "name": m["name"], "map": m["map"], "ticked": True, "writer": False,
                        "fp": decision_fp([m.get("server"), sorted(m["map"].items())]),
                        "title": str(m.get("title") or ""), "reason": str(m.get("reason") or ""),
                        "changes": [f"Folders: {a} = {b}" for a, b in list(m["map"].items())[:8]]})
    for srv, k in sorted(known.items()):
        libs_ = k.get("libs") or []
        if k.get("feeds_known") and libs_ and not any(x.get("feeds") for x in libs_) and \
                not any(r["id"] == f"folders:{srv}" for r in out):
            out.append({"id": f"folders:{srv}", "group": "folders", "kind": "link",
                        "fp": decision_fp([srv, sorted(x["title"] for x in libs_)]),
                        "title": f"Check Folders on {_ms_title(srv)}'s card",
                        "reason": f"No {_ms_title(srv)} library holds a Radarr or Sonarr folder as this machine sees "
                                  "them, so nothing is matched to a library.",
                        "href": f"/settings?tab=integrations&open={srv}#int-{srv}"})
    # (f) notifications
    nt = cfg.get("notify") if isinstance(cfg.get("notify"), dict) else {}
    # Setup's "No thanks" on its alerts step is the same answer as declining this row (notify_declined)
    if not nt.get("targets") and PHONE_ALERTS_ID not in (getattr(svc, "ignored", None) or {}):
        out.append({"id": "notify:targets", "group": "notify", "kind": "link", "fp": decision_fp(["none"]),
                    "title": "Set up notifications",
                    "reason": "Nothing tells you when a job fails or a library stops answering.",
                    "href": "/settings?tab=notifications"})
    for r in out:
        r.setdefault("ticked", False)
        r.setdefault("writer", False)
        r.setdefault("changes", [])
    return out


def recommend_open(svc, recs=None, led=None):
    """the recommendations still offered: not declined or kept as the owner's own value for the same inputs, and
    not applied in the last DECISION_PENDING_H hours (the check that drops it hasn't run yet)"""
    if led is None:
        led, _ = decisions_read(svc.state_dir)
    recs = recommendations(svc) if recs is None else recs
    now = svc.clock() if hasattr(svc, "clock") else None
    return [r for r in recs if not r.get("custom") and decision_open(led, r["id"], r["fp"])
            and not decision_pending(led, r["id"], r["fp"], now, r.get("checked"))]


def recommend_count(svc):
    """how many rows Recommended setup offers now (Status' link), 0 when it can't be worked out"""
    try:
        return len(recommend_open(svc))
    except Exception:                    # noqa: BLE001  Status never fails over this line
        return 0


def render_recommended(recs, led, new_only=False, note="", err="", now=None):
    """System → Setup → Recommended setup: every recommendation grouped, each a tick box (pre-ticked, preferences
    not) with its one-line reason; link rows (notifications, folders) with a "don't suggest again" box; one Apply the
    ticked… (its confirm lists every change) and Check my setup again"""
    seen = (led or {}).get("seen") or {}
    open_ = [r for r in recs if not r.get("custom") and decision_open(led, r["id"], r["fp"])]
    pend = {r["id"]: decision_pending(led, r["id"], r["fp"], now, r.get("checked")) for r in open_}
    if new_only:
        open_ = [r for r in open_ if seen.get(r["id"]) != r["fp"] and not pend.get(r["id"])]
    out = [flash_html(note, err)]
    intro = ("<p class=mut>What Optimizearr would change, worked out from what it last read. Tick what you want, "
             "untick what you don't, then Apply: it asks first and lists every change. A ticked row you untick is "
             "remembered as declined and isn't offered again unless what it depends on changes (indexer priorities: "
             "until you press Offer it again). A row that starts "
             "unticked stays offered until you tick its <b>Don't suggest this again</b>. Nothing here runs on its "
             "own.</p>")
    when = (led or {}).get("checked_at")
    out.append(intro + (f"<p class=mut>Last checked {when_text(when, now)}"
                        + (" · showing only what's new since then: <a href='/setup/recommended'>show everything "
                           "open</a>" if new_only else "") + ".</p>" if when else ""))
    recheck = (f"<form method=post action='{RECOMMEND_POST}' class=inline><input type=hidden name=op value=recheck>"
               "<button class=small>Check my setup again</button></form>")
    if not [r for r in open_ if not pend.get(r["id"])]:
        out.append(all_clear("Nothing to recommend" + (" that's new" if new_only else ""),
                             "Every recommendation is done, declined or set your own way. The Apps check, the indexer "
                             "scorecard and the media server checks feed this page: after they run again, check "
                             "again.", extra=recheck))
    else:
        out.append(f"<form id=recf method=post action='{RECOMMEND_POST}'><input type=hidden name=op value=apply>"
                   "</form>")
        for gk, gname in RECOMMEND_GROUPS:
            rows = [r for r in open_ if r["group"] == gk]
            if not rows:
                continue
            trs = []
            for r in rows:
                new = (" <span class='pill p-warn'>new</span>" if when and seen.get(r["id"]) != r["fp"] else "")
                # APPS-2: only a row that starts ticked says no by being unticked; the others have their own box
                shown = f"<input type=hidden form=recf name=shown value='{_e(r['id'])}'>" if r["ticked"] else \
                    (f"<label class='tick mut'><input type=checkbox form=recf name=quiet value='{_e(r['id'])}'> "
                     "Don't suggest this again</label>")
                if pend.get(r["id"]):
                    cell = (f"<b>{_e(r['title'])}</b> <span class='pill p-ok'>applied</span><div class=mut>Applied "
                            f"{when_text(pend[r['id']], now)}: the next check confirms it, then this row goes.</div>")
                elif r["kind"] == "link":
                    cell = (f"<a href='{_e(r['href'])}'><b>{_e(r['title'])}</b> →</a>{new}<div class=mut>"
                            f"{_e(r['reason'])}</div><label class='tick mut'><input type=checkbox form=recf "
                            f"name=quiet value='{_e(r['id'])}'> Don't suggest this again</label>")
                else:
                    pref = "" if r["ticked"] or r.get("note") else \
                        " <span class=mut>(a preference: not ticked for you)</span>"
                    wr = " <span class=warn>starts searching on its own</span>" if r["writer"] else ""
                    cell = (f"<label class=tick><input type=checkbox form=recf name=rec value='{_e(r['id'])}'"
                            f"{' checked' if r['ticked'] else ''}> <b>{_e(r['title'])}</b></label>{new}{pref}{wr}"
                            f"<div class=mut>{_e(r['reason'])}</div>"
                            + (f"<div class=warn>{_e(r['note'])}</div>" if r.get("note") else "") + shown)
                    if len(r["changes"]) > 1:
                        cell += (f"<details class=hmore><summary>{plural(len(r['changes']), 'change')}</summary>"
                                 "<ul class=alist>" + "".join(f"<li>{_e(c)}</li>" for c in r["changes"][:60])
                                 + "</ul></details>")
                trs.append(f"<tr><td>{cell}</td></tr>")
            out.append(f"<section id='rec-{gk}'><h2>{_e(gname)} <span class=mut>({len(rows)})</span></h2>"
                       f"<table class=rect>{''.join(trs)}</table></section>")
        btn = ("<button form=recf class=pri>Apply the ticked…</button>" if PAGE_AUTH_FN() else
               f"<button class=pri disabled title='{_e(NOPASS_TIP)}'>Apply the ticked…</button>")
        out.append(f"<section><div class=acts>{btn} {recheck}</div><p class=mut>Apply asks first. Each change goes "
                   "through the same check as its own button or Settings save, and is recorded in the Activity "
                   "log.</p></section>")
    out.append(render_recommend_declined(recs, led, now))
    return page("Recommended setup", "".join(out), current=RECOMMEND_PATH)


def render_recommend_declined(recs, led, now=None):
    """Recommended setup: what the owner declined, folded, each with Offer it again (APPS-2). One whose inputs changed
    since is offered above already, so it isn't listed"""
    cur = {r["id"]: r["fp"] for r in recs}
    rows = [(k, v) for k, v in ((led or {}).get("items") or {}).items() if v.get("state") == "declined"
            and DECISION_ID_RX.match(k) and not decision_open(led, k, cur.get(k, v.get("fp")))]
    if not rows:
        return ""
    rows.sort(key=lambda kv: str(kv[1].get("at") or ""), reverse=True)
    return fold_section("rec-declined", "Declined", (
        "<p class=mut>You said no to these, so they aren't offered. Offer it again puts one back in the list above, "
        "not applied. It changes nothing in an app.</p><table class=rect>" + "".join(
            f"<tr><td><b>{_e(v.get('what') or k)}</b><div class=mut>Declined {when_text(v.get('at'), now)}."
            + ("" if k in cur else " Nothing to change for it at the moment.") + "</div>"
            f"<form method=post action='{RECOMMEND_POST}'><input type=hidden name=op value=offer>"
            f"<input type=hidden name=id value='{_e(k)}'><button class='small sec'>Offer it again</button></form></td></tr>"
            for k, v in rows) + "</table>"), count=len(rows), open_=False)


def recommend_pick(svc, picks, declined):
    """the ids from the page, checked against what is offered now -> (ticked recs, declined recs, [left out])"""
    picks = [p for p in dict.fromkeys(picks or []) if p]
    declined = [p for p in dict.fromkeys(declined or []) if p and p not in picks]
    if len(picks) + len(declined) > RECOMMEND_MAX:
        raise ValueError(f"at most {RECOMMEND_MAX} rows at once")
    for p in picks + declined:
        if not DECISION_ID_RX.match(p):
            raise ValueError(STALE_FORM)
    recs = {r["id"]: r for r in recommend_open(svc)}
    left = [p for p in picks + declined if p not in recs]
    tick = [recs[p] for p in picks if p in recs and recs[p]["kind"] != "link"]
    dec = [recs[p] for p in declined if p in recs] + [recs[p] for p in picks if p in recs and recs[p]["kind"] == "link"]
    return tick, dec, left


def recommend_count_words(tick):
    """V16: one count on the confirm's title and its button: "3 recommendations (9 changes)" """
    n = sum(max(1, len(r.get("changes") or ())) for r in tick)
    return plural(len(tick), "recommendation") + (f" ({plural(n, 'change')})" if n != len(tick) else "")


def recommend_confirm(tick, dec, left):
    """Apply the ticked…'s confirm: every change, grouped, and what is recorded as declined. Red with a tick box when
    a ticked row turns a writer on (a fix search)"""
    writer = any(r["writer"] for r in tick)
    parts = [f"<h2>Apply {recommend_count_words(tick)}?</h2>" if tick else
             f"<h2>Note {plural(len(dec), 'recommendation')} as declined?</h2>"]
    if writer:
        parts.append("<div class='banner bad' role=alert><b>Fix searches start searching on their own</b>, inside the "
                     "upgrade search, a few titles a day. They only search. They never delete.</div>")
    for gk, gname in RECOMMEND_GROUPS:
        rows = [r for r in tick if r["group"] == gk]
        if rows:
            parts.append(f"<h3>{_e(gname)}</h3><ul class=alist>" + "".join(
                f"<li><b>{_e(r['title'])}</b><ul>" + "".join(f"<li>{_e(c)}</li>" for c in r["changes"][:60])
                + "</ul>" + (f"<div class=warn>{_e(r['note'])}</div>" if r.get("note") else "") + "</li>" for r in rows) + "</ul>")
    if dec:
        parts.append("<h3>Declined: not offered again unless what they depend on changes</h3><ul class=alist>"
                     + "".join(f"<li>{_e(r['title'])}"
                               + (" (until you press Offer it again)" if r["id"] == PRIORITIES_ID else "") + "</li>"
                               for r in dec) + "</ul>")
    if left:
        parts.append(f"<p class=mut>Left out: {plural(len(left), 'row')} changed since the page was drawn (done, or "
                     "no longer flagged).</p>")
    return confirm_text(
        "".join(parts),
        does="Each change in turn, through the same check as its own button. An app setting goes through the Apps fix, which "
             "reads each library again right before it changes it. Indexer priorities go through Set the suggested "
             "priorities. Fix searches and date fix libraries go through a Settings save.",
        keeps="Everything not listed, and anything that changed since the page read it.",
        undo=f"Apps → {FIX_CHANGED_LINK} for Radarr/Sonarr settings and indexer priorities. A Settings save is rolled back on "
             f"{CONFIG_BACKUPS_LINK}.",
        detail="Every change is recorded in the Activity log first. Each Settings save keeps the old config file. "
               "Your choices are recorded in state/decisions.json."), writer


def recommend_apply(svc, tick, dec, understood=False):
    """the confirmed Apply: each ticked recommendation through its own gate (Apps: apps_bulk_apply; indexers: the
    indexer-suggested act; fix searches and date fix libraries: one save_config each, only where the value is still
    the one the page offered), then the ledger: accepted (done), declined. One error doesn't stop the others."""
    if any(r["writer"] for r in tick) and not understood:
        raise ValueError(f"tick \"{RECOMMEND_UNDERSTOOD}\" first: nothing was changed")
    rows, entries, refs = [], [], []

    def done(r, outcome, words):
        rows.append({"title": r["title"], "outcome": outcome, "words": words})
        if outcome == "ok":
            entries.append({"id": r["id"], "state": "accepted", "fp": r["fp"], "what": r["title"]})
    for r in tick:
        try:
            if r["kind"] == "apps":
                res = apps_bulk_apply(svc, r["apps_kind"], r["libs"], record=False)
                refs.extend(res.get("refs") or [])
                bad = [x for x in res["rows"] if x["outcome"] in ("error", "part")]
                some = any(x["outcome"] in ("ok", "part") for x in res["rows"])
                done(r, "ok" if not bad else "part" if some else "error", res["message"] + ("" if not bad else " " + "; ".join(
                    f"{x['lib']}: {x['words']}" for x in bad[:3])))
            elif r["kind"] == "indexers":
                res = svc.act({"do": "indexer-suggested", "target": r["stamp"]})
                done(r, "ok", str((res or {}).get("message") or "set")[:300])
            elif r["kind"] == "lane":
                L, val = r["lane"], r["value"]

                def mutate(c, L=L, val=val):
                    s = c.setdefault("sweep", {})
                    lanes = s.setdefault("lanes", {})
                    if not isinstance(lanes, dict) or sweep_lane_now(s, L) != 0:
                        raise ValueError("set since the page was drawn: left as it is")
                    lanes[L] = val
                svc.save_config(mutate, f"Recommended setup: upgrade search {sweep_lane_words(L)} {val} a day")
                done(r, "ok", f"{val} searches a day")
            elif r["kind"] == "datefix":
                srv, sec = r["server"], r["section"]

                def mutate(c, srv=srv, sec=sec):
                    blk = c.get(srv)
                    if not isinstance(blk, dict):
                        raise ValueError(f"no {srv} block in the config now")
                    cur = blk.get("sections")
                    if cur is None:
                        blk["sections"] = [sec]
                    elif isinstance(cur, list):
                        if sec.strip().lower() in {str(x).strip().lower() for x in cur}:
                            raise ValueError("ticked already")
                        cur.append(sec)
                    else:
                        raise ValueError("set per library in the config file: change it there")
                svc.save_config(mutate, f"Recommended setup: {_ms_title(srv)} date fix + {sec}")
                done(r, "ok", "added")
                try:            # as the server's card save: its check reads the libraries again
                    svc.recheck_after("section", "integration", scope=srv, block=srv)
                except Exception:                          # noqa: BLE001  never the save's result
                    pass
            elif r["kind"] == "folders":
                svc.save_config(folders_mutation(r["block"], r["name"], r["map"]),
                                f"Recommended setup: {r['title']}"[:200])
                done(r, "ok", "filled in")
                try:            # as the card's save: the check that reads that app runs again
                    svc.recheck_after("section", "integration", scope=r["block"], block=r["block"])
                except Exception:                          # noqa: BLE001  never the save's result
                    pass
                try:            # as the server's card save: its check reads the libraries again
                    svc.recheck_after("section", "integration", scope=srv, block=srv)
                except Exception:                          # noqa: BLE001  never the save's result
                    pass
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired, arrtool.Abort, OSError) as e:
            done(r, "error", ("it took too long" if isinstance(e, subprocess.TimeoutExpired) else
                              arrtool.redact(e))[:300])
    for r in dec:
        rows.append({"title": r["title"], "outcome": "declined", "words": "not offered again unless it changes"})
        entries.append({"id": r["id"], "state": "declined", "fp": r["fp"], "what": r["title"]})
    try:
        decisions_record(svc.state_dir, entries, svc.clock(), via="recommended")
    except (OSError, ValueError) as e:
        rows.append({"title": "Your choices", "outcome": "error", "words": f"not recorded: {arrtool.redact(e)}"[:300]})
    n_ok = sum(1 for x in rows if x["outcome"] == "ok")
    n_bad = sum(1 for x in rows if x["outcome"] == "error")
    n_part = sum(1 for x in rows if x["outcome"] == "part")
    return {"ok": n_bad == n_part == 0, "rows": rows, "refs": refs,
            "message": f"{plural(n_ok, 'change')} applied" + (f", {n_part} done in part" if n_part else "")
                       + (f", {n_bad} not done" if n_bad else "")
                       + (f", {plural(len(dec), 'declined')}" if dec else "") + "."}


def render_recommend_result(res):
    rows = res.get("rows") or []
    bad = any(r.get("outcome") in ("error", "part") for r in rows)
    body = (f"<section id=msg class='{'warn' if bad else 'ok'}' role=status><h2>{_e(res.get('message'))}</h2>"
            + outcome_rows_html(rows, "recommendation")
            + f"<div class=acts><a class=btn href='{RECOMMEND_PATH}'>Back to Recommended setup</a></div></section>")
    return page("Recommended setup: done", body, current=RECOMMEND_PATH, h1="Setup")


def render_decisions_log(rows, now=None):
    """Activity log: the decisions ledger's newest lines"""
    rows = [r for r in rows or [] if isinstance(r, dict)]
    if not rows:
        return ""
    return ("<section id=decisions><h2>Recommended setup: your decisions</h2><table><tr><th>when</th><th>what</th>"
            "<th>decision</th></tr>" + "".join(
                f"<tr><td>{when_text(r.get('at'), now)}</td><td>{_e(r.get('what'))}</td><td>"
                f"{_e(LEDGER_WORDS.get(r.get('state'), r.get('state')))}"
                f"{' <span class=mut>(Apps)</span>' if r.get('via') == 'apps' else ''}"
                f"{' <span class=mut>(Keep it fixed)</span>' if r.get('via') == 'keep-fixed' else ''}</td></tr>"
                for r in rows)
            + f"</table><p class=mut>Change your mind on <a href='{RECOMMEND_PATH}'>Recommended setup</a>.</p></section>")


def status_recommend_html(n):
    """Status: one line while Recommended setup has something open"""
    if not n:
        return ""
    return (f"<section class=recline><p>{plural(n, 'recommended setting')} to look at: "
            f"<a href='{RECOMMEND_PATH}'>Recommended setup →</a></p></section>")


WHY_NOT_MAX = 200


def why_not_form(title="", season=None):
    return ("<section id=why-not><h2>Why hasn't this title upgraded?</h2><form class=whyf method=get action='/why-not'>"
            f"<input type=search name=title aria-label='Title' value='{_e(title)}' required maxlength={WHY_NOT_MAX} "
            "size=32 placeholder='movie or series, e.g. Heat (1995)'> <span class=wlab>season</span> <input type=number name=season "
            "aria-label='Season (optional)' min=0 max=999 placeholder='all' "
            f"value='{_e('' if season in (None, '') else season)}' class=w5> <button>Look it up</button></form>"
            # review 6 (F2 12): one fact a line, not one list sentence
            "<p class=mut><span class=ln>Looking a title up only reads, with the same rules as the upgrade search."
            "</span><span class=ln>Search now and Rescan files on the result act at once.</span>"
            "<span class=ln>Unmonitor… asks first.</span><span class=ln>Stage buttons wait on Changes to apply.</span>"
            "</p></section>")


def when_plain(x):
    """a report or arr time as local 'YYYY-MM-DD HH:MM' (arr history is UTC), unescaped; other text stays as is"""
    d = local_dt(x)
    return f"{d:%Y-%m-%d %H:%M}" if d else str(x or "")[:16].replace("T", " ")


# a journal as a run, not a file name: "Leaving Soon sync, Dec 10 16:34" (the file name on hover and in the
# command fold)
JOURNAL_KIND_WORDS = {"leaving-soon": "Leaving Soon sync", "leaving-soon-undo": "Leaving Soon undo",
                      "plex-addedat": "Plex date fix", "plex-addedat-undo": "Plex date fix undo",
                      "jellyfin-addedat": "Jellyfin date fix", "jellyfin-addedat-undo": "Jellyfin date fix undo",
                      "emby-addedat": "Emby date fix", "emby-addedat-undo": "Emby date fix undo",
                      "quality": "Quality repair", "quality-undo": "Quality repair undo", "labels": "Relabel files",
                      "labels-undo": "Relabel files undo",
                      "rename": "Renames", "scenenames": "Scene-name repair", "queue-clean": "Queue cleaning",
                      "queue": "Queue removals", "sweep": "Upgrade search", "sweep-quality": "Upgrade search quality fix",
                      "sweep-repairs": "Upgrade search repairs", "import-as": "Import", "cross-seed": "Cross-seed",
                      "actions": "Page buttons", "res-label": "Quality label set",
                      "res-label-undo": "Quality label set undo", "replace-label": "Low score for a new copy",
                      "replace-label-undo": "Low score for a new copy undo",
                      "replace-real": "Low score for a new copy (release group)",
                      "replace-real-undo": "Low score for a new copy (release group) undo", "keep-fixed": "Keep it fixed",
                      "search-undo": "Upgrade search undo", "legacy-group": "Real group of legacy files",
                      "legacy-group-undo": "Real group of legacy files undo"}


def journal_words(name):
    """a journal file name -> its run in words, or the name itself when it doesn't parse"""
    s = str(name or "")
    m = re.match(r"^([a-z0-9-]+?)-(\d{8})(?:-(\d{6}))?\.jsonl\Z", s)
    if not m:
        return s
    try:
        t = datetime.datetime.strptime(m.group(2) + (m.group(3) or ""), "%Y%m%d%H%M%S" if m.group(3) else "%Y%m%d")
    except ValueError:
        return s
    when = f"{t:%b} {t.day} {t:%H:%M}" if m.group(3) else f"{t:%b} {t.day}"
    return f"{JOURNAL_KIND_WORDS.get(m.group(1), m.group(1))}, {when}"


def journal_html(name):
    return f"<span title='{_e(name)}'>{_e(journal_words(name))}</span>"


# a webhook's last event as people say it (the arr's own name on hover)
# (a noun, for the Webhooks table's "(import)"; the Activity log's sentences use WEBHOOK_EVENT_ACTIONS)
WEBHOOK_EVENT_NOUNS = {"Download": "import", "Grab": "grab", "Rename": "rename", "Health": "health issue",
                       "HealthIssue": "health issue", "HealthRestored": "health restored", "Test": "test",
                       "MovieAdded": "title added", "SeriesAdd": "title added", "MovieDelete": "title deleted",
                       "SeriesDelete": "title deleted", "MovieFileDelete": "file deleted",
                       "EpisodeFileDelete": "file deleted", "ManualInteractionRequired": "needs you",
                       "ApplicationUpdate": "app update"}


def _when(x, future=False):
    """a report or arr time for the page, the one way every page shows a time: '5 h ago', the exact local time on
    hover (when_text); text that isn't a time stays as it is, escaped. future: it may be ahead (a "till" time)"""
    return when_text(x, future=future) if local_dt(x) else _e(when_plain(x))


def why_not_acts(t, libs):
    """a Why not card's buttons: Search now, Interactive Search (a series: per season it has targets for), Refresh,
    and Monitor…/Unmonitor…"""
    n = str(t.get("instance") or "")
    if n not in (libs or {}) or not isinstance(t.get("id"), int) or t["id"] <= 0:
        return []
    name = str(t.get("title") or "")[:200]
    base = {"instance": n, "item": str(t["id"]), "title": name}
    seasons = sorted({x.get("season") for x in t.get("targets") or [] if isinstance(x, dict)
                      and isinstance(x.get("season"), int)})[:4] if isinstance(t.get("targets"), list) else []
    # 1.2.8: a search could replace the lossless sound of a movie that belongs in a Lossless copy, so none is offered here
    held = any(arrtool.lossless_held(x.get("skip")) or arrtool.keep_held(x.get("skip")) for x in t.get("targets") or [] if isinstance(x, dict)) \
        if isinstance(t.get("targets"), list) else False
    out = [] if held else [dict(base, do="search", label="Search now", pri=True)]
    if libs[n].get("app") == "radarr":
        out.append(dict(base, do="releases", label="Interactive Search"))
    else:
        out += [dict(base, do="releases", season=str(x), label=f"Interactive Search season {x}") for x in seasons]
    out.append(dict(base, do="refresh", label="Rescan files"))
    out.append(dict(base, do="monitor" if t.get("monitored") is False else "unmonitor",
                    label="Monitor…" if t.get("monitored") is False else "Unmonitor…"))
    return out


def ordinal(n):
    """1 -> 1st, 2 -> 2nd, 41 -> 41st, 12 -> 12th"""
    n = _int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def why_not_card(t, libs, ov, back, buttons=True, link=True, state=None, lib="", idle=""):
    """one Why not title as a section: its verdict, buttons, file(s), notes and each sweep target with what holds it,
    its search history, near misses and plan position. buttons=False on /title (its toolbar has them). state: the
    title page's own verdict (title_state): the card then ends with the same answer as the page's hero"""
    out = []
    name = title_link(t.get("title"), t.get("instance"), t.get("id"), libs) if link else _e(t.get("title"))
    head = (f"{mon_icon(t.get('monitored'))}{name} ({_e(t.get('year'))}) <span class=mut>"
            f"{_e(t.get('instance'))}"
            + (f" · profile {_e(t.get('profile'))} ({_e(t.get('policy'))})" if t.get("profile") else "")
            + (" · <span class=warn>not monitored</span>" if t.get("monitored") is False else "") + "</span>")
    # searching is optional here: Search now is a normal button, not the page's primary one
    btns = "".join(act_form(a, back, "") for a in why_not_acts(t, libs)) if buttons else ""
    # two rows, each named: what acts on the arr now, and what only stages a change on Changes
    stage = (overlay_buttons(ov, t.get("instance"), t.get("id"), str(t.get("title") or ""), t.get("year"),
                             skip=small_files_skip(t.get("instance"), libs))
             if buttons else "")
    out.append(f"<section{'' if buttons else ' id=whynot'}><h2>{head}</h2>{why_not_sentence(t, bool(btns), state, lib, idle)}"
               + (f"<div class=wnrow><span class=wnk>Act now</span><div class=acts>{btns}</div></div>" if btns else "")
               + (f"<div class=wnrow><span class=wnk>Stage on Changes</span>{stage}</div>" if stage else ""))
    f = t.get("file")
    if isinstance(f, list):
        out.append("<details><summary>files (" + str(len(f)) + ")</summary><ul>" +
                   "".join(f"<li>{_e(x)}</li>" for x in f[:50]) + "</ul></details>")
    elif f:
        pb = t.get("profile_best")
        out.append(f"<p>File: {_e(f)}" + (f" <span class=mut>(the best-ranked group scores "
                                           f"{_e(f'{pb:,}' if isinstance(pb, int) else pb)} in this profile)</span>"
                                           if pb is not None else "") + "</p>")
    # 1.3.0 (F9-8): a title off the list has its reason in the sentence already
    notes = [n for n in why_notes_grouped(_strs(t.get("notes")))
             if t.get("targets") or n != str(t.get("verdict") or "").removeprefix("not a sweep target: ")]
    if notes:
        out.append("<ul>" + "".join(f"<li class=mut>{why_words_html(n)}</li>" for n in notes) + "</ul>")
    tg = [x for x in t.get("targets") or [] if isinstance(x, dict)] if isinstance(t.get("targets"), list) else []
    if tg:
        out.append("<details class=wndet><summary>Details</summary>")
        out.append("<table><tr><th>target</th><th>kind</th><th>held now</th><th>searches</th>"
                   "<th>near misses</th><th>plan</th></tr>")
        for x in tg:
            # a Sonarr title's whole-series target is the series, not a movie
            sonarr = t.get("app") == "sonarr" or arr_word(t.get("instance")) == "Sonarr"
            where = f"S{x['season']}" if x.get("season") not in (None, "") else "series" if sonarr else "movie"
            cap = ("no daily cap" if x.get("lane_per_day") is None else
                   f"{_e(x.get('lane_today'))}/{_e(x.get('lane_per_day'))} today")
            held = (f"<span class=warn>{why_words_html(x['skip'])}</span>" if x.get("skip")
                    else "<span class=ok>no</span>")
            if x.get("queued"):
                held += "<div class=mut>in the queue now</div>"
            if x.get("min_tier"):
                held += f"<div class=mut>it will only grab {_e(tier_word(x['min_tier']))} or better</div>"
            held += snooze_menu(snooze_target(str(t.get("instance") or ""), t.get("app"), t.get("id"),
                                              x.get("season"), t.get("title"), libs, bool(x.get("snoozed"))),
                                back)
            if x.get("allowed"):
                held += (f"<div class=mut>You let the upgrade search replace it (lifted: "
                         f"{_e(sweep_allow_words(_strs(x.get('allowed'))))}) until its files change</div>")
            for a in sweep_allow_target(str(t.get("instance") or ""), t.get("app"), t.get("id"), x.get("season"),
                                        t.get("title"), x.get("holds") if isinstance(x.get("holds"), list) else [],
                                        bool(x.get("allowed")), libs,
                                        held=str(x.get("skip") or "").startswith("held: ")):
                held += f"<div>{act_form(a, back, 'small')}</div>"
            hist = [h for h in x.get("history") or [] if isinstance(h, dict)] \
                if isinstance(x.get("history"), list) else []
            srch = (f"last {_when(x.get('last_search'))}" if x.get("last_search") else "<span class=mut>never by "
                    "the upgrade search</span>") + (f"<div class=mut>{_e(plural(_int(x.get('streak')), 'empty search', 'empty searches'))}</div>"
                                           if x.get("streak") else "")
            if hist:
                srch += "<details><summary>history</summary><ul>" + "".join(
                    f"<li>{_e(when_plain(h.get('at'))[:10])} "
                    f"{search_result_html(h)}</li>" for h in hist[:20]) + \
                    "</ul></details>"
            nm = x.get("near_miss") if isinstance(x.get("near_miss"), dict) else None
            near = ("<span class=mut title='Radarr/Sonarr ran its searches and keeps no list of what it refused. Optimizearr has one only from a "
                    "search whose releases it read itself'>not recorded</span>")
            if nm:
                top = [r for r in nm.get("top") or [] if isinstance(r, dict)] if isinstance(nm.get("top"), list) \
                    else []
                near = (f"<details><summary>{len(top)} rejected ({_e(when_plain(nm.get('at'))[:10])})</summary><ul>" +
                        "".join(f"<li>{_e(r.get('title'))} <span class=mut>score {_e(r.get('score'))}</span>"
                                + "".join(f"<div class=mut>{_e(j)}</div>" for j in _strs(r.get("rejections"))[:5])
                                + "</li>" for r in top[:10]) + "</ul></details>")
            pl = x.get("plan") if isinstance(x.get("plan"), dict) and not why_searched_since(x) else None
            # a place in line, and when the plan was made (not an appointment)
            plan = ((f"{_e(ordinal(pl['position']))} in line" if isinstance(pl.get("position"), int) else "not in line")
                    + (f" of {_e(pl.get('eligible'))}" if pl.get("eligible") is not None else "")
                    + f"<div class=mut>in the last plan, made {_when(pl.get('at'))}</div>"
                    if pl else "<span class=mut>searched since the last plan</span>" if why_searched_since(x) else
                    "<span class=mut>not in the last plan</span>")
            out.append(f"<tr><td>{_e(where)}<div class=mut>{semi_lines(x.get('reason'))}</div></td>"
                       f"<td><span title='{_e(x.get('lane'))}'>{_e(sweep_lane_words(x.get('lane')))}</span>"
                       f"<div class=mut>{cap}</div></td><td>{held}</td><td>{srch}</td>"
                       f"<td>{near}</td><td>{plan}</td></tr>")
        out.append("</table></details>")
    out.append("</section>")
    return "".join(out)


def why_searched_since(x):
    """1.1.3 (LIB-4): was this target searched after the plan its place in line comes from? Then it has no place now"""
    at = local_dt((x.get("plan") if isinstance(x.get("plan"), dict) else {}).get("at"))
    last = local_dt(x.get("last_search"))
    # the plan's time has no seconds
    return bool(at and last and last >= at + datetime.timedelta(minutes=1))


_WHY_SEASON_NOTE_RX = re.compile(r"season (\d{1,4}): (.+)\Z", re.S)


def season_ranges(ns):
    """[1, 2, 3, 5] -> "1–3, 5" """
    out = []
    for n in sorted(set(ns)):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" if b > a + 1 else f"{a}, {b}" for a, b in out)


def why_notes_grouped(notes):
    """1.1.3 (LIB-9): Why not's notes, one line per reason: the seasons that share one are named together ("seasons 1–18:
    not monitored in Sonarr"), and a reason said once per file says how many ("season 24, 7 files: …")"""
    out, by = [], {}
    for n in notes:
        m = _WHY_SEASON_NOTE_RX.match(str(n))
        k = m.group(2) if m else str(n)
        if (bool(m), k) not in by:
            by[(bool(m), k)] = c = collections.Counter()
            out.append((bool(m), k, c))
        by[(bool(m), k)][int(m.group(1)) if m else 0] += 1
    lines = []
    for season, k, c in out:
        if not season:
            lines.append(k)
        elif max(c.values()) == 1:
            lines.append(f"season{'' if len(c) == 1 else 's'} {season_ranges(c)}: {k}")
        else:
            lines.append(", ".join(f"season {s} ({plural(v, 'file')})"
                                   for s, v in sorted(c.items())) + f": {k}")
    return lines


_WHY_KEY_PAREN_RX = re.compile(r"\s*\(([^()]*\b(?:sweep|decisions)\.[\w.]+[^()]*)\)")
_WHY_KEY_RX = re.compile(r"\b(?:sweep|decisions)\.[A-Za-z_][\w.]*(?: / [A-Za-z_]\w*)?")
_WHY_LANE_RX = re.compile(r"\b(?:the|a|an) (x264|cf_score|cutoff|missing|own_score|language|hdr|badfile) lane\b")
_WHY_KEY_WORDS = {"sweep.skip_keep": "the upgrade search's Keep setting",
                  "sweep.include_tags / exclude_tags": "tag rules for the upgrade search",
                  "sweep.protected_libraries": "the Read only libraries the upgrade search may search",
                  "decisions.sweep_min_tier": "the lowest rank it grabs"}


# 1.2.7: a title's own page says these too: whole sentences, the key on a hover
_WHY_SAID = ((re.compile(r"a tag in (sweep\.exclude_tags)\b"), r"a tag that the upgrade search skips (\1)"),
             (re.compile(r"a tag in (sweep\.lane_exclude_tags\.\w+)"), r"a tag that this kind of search skips (\1)"),
             (re.compile(r"none of the tags in (sweep\.include_tags)\b"), r"none of the tags the upgrade search asks for (\1)"),
             (re.compile(r"left out: (sweep\.skip_specials) is on"), r"left out: the upgrade search skips specials (\1)"),
             (re.compile(r"is under (sweep\.cf_score_min_gain) \((-?\d+)\)"),
              r"is under the smallest gain it searches for, \2 (\1)"))


def why_words(text):
    """a why-not note or verdict in words: config keys out of the sentence (onto a hover), raw lane names as the
    page's lane words. -> (plain text, [keys])"""
    keys = []

    def paren(m):
        keys.append(m.group(1))
        return ""
    t = str(text or "").replace("season 0 (specials): sweep.skip_specials is on",
                                "specials are skipped (sweep.skip_specials)")
    for rx, said in _WHY_SAID:
        t = rx.sub(said, t)
    t = _WHY_KEY_PAREN_RX.sub(paren, lang_text_words(t))

    def bare(m):
        keys.append(m.group(0))
        return _WHY_KEY_WORDS.get(m.group(0), "a setting in the config file")
    t = _WHY_KEY_RX.sub(bare, t)
    t = _WHY_LANE_RX.sub(lambda m: f"the “{sweep_lane_words(m.group(1))}” search", t)
    t = re.sub(r"\bthe sweep\b", "the upgrade search", t)
    t = re.sub(r"\bsweep target\b", "upgrade search target", t)
    t = re.sub(r"\bis a (Keep|Efficient|Lossless) variant\b", r"is the copy for the \1 style", t)
    return t.strip(), keys


def why_words_html(text):
    """why_words as HTML: the words, with the config keys on hover"""
    t, keys = why_words(text)
    # code review 2: arrtool's "a; b" note ("season 1: no x264 episodes; its lowest episode scores …") one fact a
    # line (semi_lines), as the rendered-page scan now sees on Why not? too
    return (f"<span title='Config file: {_e('; '.join(keys))}'>{semi_lines(t)}</span>" if keys else semi_lines(t))


def why_off_list_words(t, link=True):
    """a title with no upgrade-search target: why, in words, from arrtool's verdict (a protected library, a library
    mode the search skips, or the first note). link: with the way to the score where upgrades stop (1.2.10)"""
    v = str(t.get("verdict") or "")
    if v.startswith("a protected library in sweep.protected_libraries"):
        m = re.search(r"under your number \((-?[\d,]{1,12})\)", v)
        return ("its library is Read only, so the upgrade search looks there only for missing titles, ones below the "
                "cutoff" + (f" and files that score under your number ({m.group(1)})" if m else "")
                + ", with Radarr/Sonarr's own search and scores")
    if v.startswith("a protected library"):
        return ("its library is Read only, so the upgrade search never searches it (a library's kind is set on "
                "<a href='/settings?tab=libraries'>Settings → Libraries</a>)")
    m = re.match(r"the sweep only searches tiered and add-on libraries; this one is in ([\w-]+) mode", v)
    if m:
        return (f"the upgrade search only searches Managed and Language guards only libraries, and this one is "
                f"{_e(MODE_WORDS.get(m.group(1), m.group(1)))}")
    if v == "not a sweep target: nothing to upgrade or fetch under the current rules" and t.get("mode") == "addon":
        return (f"its library is {_e(MODE_WORDS['addon'])}, where the upgrade search looks only for missing titles and "
                "ones under the quality cutoff, and it is neither. Radarr/Sonarr upgrades it on its own")
    if v == "not a sweep target: nothing to upgrade or fetch under the current rules":
        return ("its file already meets your rules and nothing is missing, so there is nothing to search for"
                + (f" ({stop_score_link(t['instance'])})" if t.get("stop_ours") is True and t.get("instance") and link else ""))
    if v.startswith("not a sweep target: "):
        return why_words_html(v[len("not a sweep target: "):])
    notes = _strs(t.get("notes"))
    if notes:
        return why_words_html(notes[0])
    return "there is nothing to upgrade or fetch under the current rules"


# 1.3.0 (F9-5): what to do about each reason a title is off the list (arrtool's own words for it), the first that fits
_WHY_KINDS_HREF = f"<a href='{schedule_href('sweep')}-pace'>Settings → Schedule</a>"
_WHY_OFF_STEPS = tuple((re.compile(rx), step) for rx, step in (
    (r"a protected library|the sweep only searches tiered", "Nothing to do, unless you want another kind of library: "
     "<a href='/settings?tab=libraries'>Settings → Libraries</a>."),
    (r"lane, which is off|lane is off \(", f"To have it searched, give that kind of search a daily number on {_WHY_KINDS_HREF}."),
    (r"has upgrades turned off", "To let better copies in, turn Upgrades Allowed on for that profile on <a href='/profiles'>Profiles</a>."),
    (r"is a Keep variant", "Nothing to do if you want to keep this copy. Otherwise give it another profile in Radarr or Sonarr."),
    (r"in the library's delete_profiles", ""),                       # these words end with their own step
    (r"tags couldn't be read|gave no scores? for|could not read", "Check again later. If it stays, see <a href='/apps'>Apps</a>."),
    (r"none of the tags", "To have it searched, give it one of those tags in Radarr or Sonarr."),
    (r"a tag in sweep\.", "To have it searched, take that tag off in Radarr or Sonarr."),
    (r"scores no x265 tier", "To have better copies looked for, tick its profile under "
     "<a href='/settings?tab=libraries'>Settings → Libraries</a>."),
    (r"still score as unknown", "Rename them first: <a href='/naming'>Naming fix</a>."),
    (r"specials?\b.*sweep\.skip_specials", "Nothing to do, unless you want specials searched too (a setting in the config file)."),
    (r"season \d+: not monitored|season \d+: the series isn't monitored|its season is no longer", "To have it searched, monitor it in Sonarr."),
    (r"left to RSS", "Nothing to do: Radarr and Sonarr take new releases by themselves, and the search follows after those days."),
    (r"not released yet|not aired yet", "Nothing to do until it is out."),
    (r"at or above the best tier|is under sweep\.cf_score_min_gain|nothing to upgrade or fetch", "Nothing to do."),
))


def why_off_list_step(t):
    """what to do about the reason why_off_list_words gives, as HTML; "" when that ends with its own step"""
    said = str(t.get("verdict") or "") or " ".join(_strs(t.get("notes"))[:1])
    return next((step for rx, step in _WHY_OFF_STEPS if rx.search(said)), "Its title page says what you can change.")


_WHY_EPS_RX = re.compile(r"\((\d{1,5}) episode\(s\)\)")


def why_not_missing_count(x):
    """a Missing-line target's episode count: its episode ids, else the "(N episode(s))" its reason ends with; 0
    for any other line"""
    if not isinstance(x, dict) or x.get("lane") != "missing":
        return 0
    eps = x.get("episodes")
    if isinstance(eps, list) and eps:
        return len(eps)
    m = _WHY_EPS_RX.search(str(x.get("reason") or ""))
    return int(m.group(1)) if m else 0


def why_not_sentence(t, buttons=False, state=None, lib="", idle=""):
    """a Why not card's answer as plain sentences: when it was last searched and what came of it, what holds it, its
    place in line and about when the next try is, then what to do: "Nothing to do" only for a normal wait; a title
    skipped by you or resting, or not monitored, names the button that changes it; one off the list says why. The
    table stays under Details. state: the title page's verdict (title_state): its words and next step close the card
    instead, so the page gives one answer. idle: search_idle_words, "" while the upgrade search runs: with it, no
    place in line and no next try is named"""
    tg = [x for x in t.get("targets") or [] if isinstance(x, dict)] if isinstance(t.get("targets"), list) else []
    close = (" ".join(diag_link(_e(w)) for w in state["words"]) + " " + title_state_tail(state, lib)) if state else ""
    unmon = ("It isn't monitored, so Radarr/Sonarr won't grab a better copy for it: press <b>Monitor…</b> to change that."
             if t.get("monitored") is False else "")
    if not tg:
        why = why_off_list_words(t, link=not (state or {}).get("stop_lib"))      # the title page's own words end with it
        return (f"<p class=pans><span class=ln>It isn't on the upgrade search's list: {why}.</span>"
                + "".join(f" <span class=ln>{x}</span>" for x in (unmon, close or ("" if unmon else why_off_list_step(t))) if x) + "</p>")
    x = next((y for y in tg if y.get("queued")), None) or next((y for y in tg if not y.get("skip")), None) or tg[0]
    bits = []
    where = f"Season {x['season']}" if x.get("season") not in (None, "") else "It"
    held = ""
    if x.get("queued"):
        bits.append(f"{where} is downloading now (it's in the queue).")
    else:
        if x.get("last_search"):
            bits.append(f"{where} was last searched {_when(x.get('last_search'))}.")
            k = _int(x.get("streak"))           # settle_snoozes: a search whose result isn't known adds nothing
            lk = x.get("looked") if isinstance(x.get("looked"), dict) else {}
            if lk.get("n") or lk.get("lost"):   # 1.3.0 (opt-BEST): the count Filed as fine and Trends go by
                bits.append(_e(looked_words(lk, t.get("app"), where != "It")))
            elif k:
                bits.append(f"Nothing better came in from the last {'search' if k == 1 else f'{k:,} searches'} with a "
                            "known result.")
        else:
            bits.append(f"The upgrade search hasn't searched {'it' if where == 'It' else where} yet.")
        miss = why_not_missing_count(x)
        if miss and x.get("season") not in (None, ""):
            # 1.0.6 L5: how many episodes the season lacks, not only its place in the Missing line
            bits.append(f"{where} has {plural(miss, 'missing episode')}.")
        pl = x.get("plan") if isinstance(x.get("plan"), dict) else {}
        pos = pl.get("position")
        per = min((c for c in (x.get("lane_per_day"), x.get("all_per_day")) if isinstance(c, int) and c > 0), default=0)
        if idle and not x.get("skip"):
            if not state or idle not in " ".join(state["words"]):
                bits.append(f"{_e(idle)} See <a href='/search'>Upgrade search</a>.")
        elif isinstance(pos, int) and pos > 0 and not x.get("skip"):
            of = f" of {_int(pl.get('eligible')):,}" if pl.get("eligible") is not None else ""
            nxt = ""
            if per:                              # the other kinds use the overall limit too: it can only take longer
                d = -(-pos // per)
                nxt = f", so the next try is {'today or tomorrow' if d <= 1 else f'in about {d:,} days'} at the earliest"
            bits.append(f"It's {_e(ordinal(pos))}{of} in the “{_e(sweep_lane_words(x.get('lane')))}” line{nxt}.")
        elif x.get("skip"):
            sk = str(x["skip"])
            rest = re.match(r"rested until ([A-Z][a-z]{2} \d{1,2}): it looped \(([^()]*)\)", sk)
            again = re.match(r"searched in the last (\d+) days\Z", sk)
            if rest:                       # 1.1.3 (LIB-3)
                bits.append(f"The upgrade search rests {'it' if where == 'It' else where} until {_e(rest.group(1))}: it "
                            f"went back and forth ({_e(rest.group(2))}).")
                held = "" if state else "Pick a release yourself, or press <b>Stop skipping</b> under Details."
            elif again and x.get("last_search") and state and any(REST_NEXT in w for w in state["words"]):
                pass                       # the rest below says until when; no second date
            elif again and idle:
                if not state or idle not in " ".join(state["words"]):
                    bits.append(f"{_e(idle)} See <a href='/search'>Upgrade search</a>.")
            elif again and x.get("last_search"):
                bits.append(f"Its next turn comes {_e(again.group(1))} days after that search.")
            else:
                bits.append(f"It waits for now: {why_words_html(sk)}.")
            if sk.startswith("whole series skipped by you"):
                held = "You skipped the whole series: its title page's <b>Search now</b> wakes it."
            elif "skipped by you" in sk:
                held = "To search it again, press <b>Stop skipping</b> under Details."
            elif sk.startswith("resting until"):
                held = ("It rests after empty searches and comes back by itself. <b>Stop skipping</b> under Details "
                        "wakes it now.")
            elif "(sweep.skip_file_only)" in sk:
                # the sweep's group opened, scrolled to its pace row (job-sweep-pace)
                held = (f"<b>Skip titles a search can't fix</b> is on (<a href='{schedule_href('sweep')}-pace'>"
                        "Settings → Schedule</a>). Lowering or removing that format's score in Radarr/Sonarr ends it.")
            elif "which you hold for this library" in sk or "you hold that for this library" in sk:
                held = f"You chose this for the library: <a href='{schedule_href('sweep').split('#')[0]}#hold-files'>Settings → Schedule</a>."
            elif arrtool.keep_held(sk):
                first = {"gone": "Take that copy off <code>delete_profiles</code> in the config file, or take the title off Keep",
                         "open": "Tick its profile under <a href='/settings?tab=libraries'>Settings → Libraries</a>, or turn Upgrades Allowed "
                                 "off in that copy in Radarr or Sonarr"}[arrtool.keep_held(sk)]
                held = f"{first}. Then run plan on <a href='/changes#plan'>Changes</a>, and press Apply."
            elif arrtool.lossless_held(sk):
                # 1.2.8: a copy that no plan moves it into: first what is in the way, then the same
                first = {"gone": "Take that copy off <code>delete_profiles</code> in the config file, or turn Lossless off on "
                                 "<a href='/settings?tab=libraries'>Settings → Libraries</a>. Then run",
                         "bare": "Tick its profile under <a href='/settings?tab=libraries'>Settings → Libraries</a>, or rename the "
                                 "copy in Radarr. Then run"}.get(arrtool.lossless_held(sk), "Run")
                held = f"{first} plan on <a href='/changes#plan'>Changes</a>, then press Apply."
            elif sk.startswith("naming fix not applied"):
                held = ("Its library's file names don't carry the codec yet: finish the <a href='/naming'>Naming "
                        "fix</a> first.")
    if unmon:
        bits.append(unmon)
    elif held and state and any("Stop skipping" in w for w in state["words"]):
        pass                               # the title page's own words name the button
    elif held:
        bits.append(held)
    if close:
        bits.append(close)
    elif not unmon and not held:
        bits.append("Nothing to do" + (". Or press <b>Search now</b> to try today." if buttons else "."))
    # 1.0.10 (36): each fact a line of its own (span.ln), never one paragraph
    return f"<p class=pans>{' '.join(f'<span class=ln>{b}</span>' for b in bits)}</p>"


def render_why_not(res, title="", season=None, err="", ov=None, libs=None, note="", idle=""):
    """/why-not: one card per matching title: file(s), notes, each sweep target with what holds it, its search
    history, near misses and plan position, and the verdict"""
    out = [why_not_form(title, season)]
    if note:
        out.append(f"<section class=ok><p>{_e(note)}</p></section>")
    if err:
        out.append(f"<section class=bad id=msg role=alert tabindex=-1>{error_fix_html(err)}</section>")
    back = "/why-not?title=" + urllib.parse.quote(str(title or ""), safe="")
    if not res:
        return page("Why not", "".join(out), current="/search")
    for e in _strs(res.get("errors")):
        out.append(f"<p class=warn>{_e(e)}</p>")
    if res.get("unreachable"):
        out.append(f"<p class=warn>Not reachable, so not looked in: {unreachable_links(_strs(res['unreachable']))}"
                   " · <a href='/apps#unreachable'>Apps</a></p>")
    titles = [t for t in res.get("titles") or [] if isinstance(t, dict)] if isinstance(res.get("titles"), list) else []
    if not titles:
        out.append(f"<section class=mut>No movie or series matches “{_e(res.get('query') or title)}”"
                   f"{' (with that year)' if '(' in str(res.get('query') or title) else ''}. "
                   f"<a href='{_e(page_url('/find', q=str(title or res.get('query') or '')[:WHY_NOT_MAX]))}'>Find it →</a></section>")
    for t in titles:
        out.append(why_not_card(t, libs, ov, back, idle=idle) + why_not_file_only_html(t))
    if res.get("sweep_waiting"):
        word, plain, _d = sweep_reason_words("waiting", res["sweep_waiting"])
        out.append(f"<section class={'mut' if word in SWEEP_NORMAL_WAITS else 'warn'}>The upgrade search's last "
                   f"entry ({_when(res.get('sweep_waiting_at'))}): {_e(plain)}</section>")
    # the looked-up answer keeps a way back, the same lookup again and the search's log
    again = page_url("/why-not", title=str(title or "")[:WHY_NOT_MAX] or None,
                     season=None if season in (None, "") else str(season))
    out.append(f"<p class=mut><a href='/search'>← Upgrade search</a> · <a href='{_e(again)}'>Check again</a> · "
               "<a href='/system/logs?job=sweep'>Upgrade search log</a></p>")
    return page("Why not", "".join(out), current="/search")


def why_not_file_only_html(t):
    """Why not: the title's files scored down by a format only a stored file can carry (arrtool file_only_for_item),
    one point per line. Words only"""
    rows = [r for r in t.get("file_only") if isinstance(r, dict)] if isinstance(t.get("file_only"), list) else []
    if not rows:
        return ""
    app = t.get("app") if t.get("app") in ("radarr", "sonarr") else "Radarr/Sonarr"
    out = []
    for r in rows[:5]:
        f = f": {_e(str(r.get('file'))[:200])}" if r.get("file") else ""
        out.append(f"<p><b>{_e(arrtool.FILE_ONLY_SECTION)}</b>{f}</p><ul>"
                   + "".join(f"<li>{_e(w)}</li>" for w in arrtool.file_only_words(app, r)) + "</ul>")
    if len(rows) > 5:
        out.append(f"<p class=mut>{_e(plural(len(rows) - 5, 'more file'))} like this.</p>")
    return "<section class=warn>" + "".join(out) + "</section>"


def render_search_caps(caps, day=None, extra=None):
    """Upgrade search → Caps: the hourly and daily caps with what they counted, and the build-5 settings (season
    searches for the cutoff lane, the retry window after release, tag excludes per lane). Read-only. day:
    sweep_day_counts, so "last 24 h" here is Now's number and not the report's older one (1.1.3, C-03)"""
    if not isinstance(caps, dict):
        return ""
    if isinstance(day, dict) and isinstance(day.get("lanes"), dict):
        caps = dict(caps, last_24h=_int(day.get("searches")), last_hour=_int(day.get("hour")))
    # 1.3.1: their list can't be read: not known, never the report's older numbers
    lost = isinstance(day, dict) and day.get("searches", 0) is None

    def cap_row(label, key, used, cap, where, none):
        c = _int(cap)
        return (f"<tr><td><span title='Config file: sweep.{_e(key)}'>{_e(label)}</span></td>"
                f"<td class=num>{'not known' if lost and not key.startswith('extra') else _int(used)}</td>"
                f"<td>{none if not c else _e(f'{c:,}')}</td>"
                f"<td class=mut>{where}</td></tr>")
    rows = [cap_row("Searches in the last hour", "max_searches_per_hour", caps.get("last_hour"), caps.get("per_hour"),
                    "config file", "no hourly cap"),
            cap_row("Searches in the last 24 h", "max_searches_per_day", caps.get("last_24h"), caps.get("per_day"),
                    f"<a class=nw href='{schedule_href('sweep')}'>Settings → Schedule</a>",
                    "no overall cap: each kind has its own daily limit")]
    x = extra if isinstance(extra, dict) else caps.get("extra") if isinstance(caps.get("extra"), dict) else None
    if x:                                               # 1.3.0 (M6-4)
        rows.append(cap_row("Extra searches in the last 24 h", "extra_searches_per_day", x.get("used"), x.get("per_day"),
                            f"<a class=nw href='{schedule_href('sweep')}'>Settings → Schedule</a>", "off"))
    rr = caps.get("recent_release_retry") if isinstance(caps.get("recent_release_retry"), dict) else None
    facts = [("Cutoff unmet, Sonarr", "one season search per season" if caps.get("cutoff_season_search") is True
              else "episode search for 1 or 2 episodes, season search for more", "cutoff_season_search"),
             ("Retry after release", (f"missing titles released in the last {_int(rr.get('hours'))} h are searched "
                                      f"again every {_int(rr.get('every_hours'))} h, at most "
                                      f"{_int(rr.get('max_per_day'))} a day ({_int(caps.get('retries_today'))} today); they use the missing "
                                      "files' own daily limit")
              if rr else "off", "recent_release_retry")]
    lx = caps.get("lane_exclude_tags") if isinstance(caps.get("lane_exclude_tags"), dict) else {}
    facts.append(("Tags left out per kind", "; ".join(f"{sweep_lane_words(k)}: {', '.join(str(t) for t in v[:10])}"
                                                      for k, v in lx.items() if isinstance(v, list) and v) or "none",
                  "lane_exclude_tags"))
    ss = [k for k in caps.get("series_skipped") or [] if isinstance(k, str)]
    if ss:
        facts.append(("Whole series skipped", plural(len(ss), "series", "series") + " (their title pages wake them)",
                      None))
    return ("<section id=caps><h2>Caps</h2><table><tr><th>cap</th><th class=num>used</th><th>limit</th>"
            "<th>set on</th></tr>" + "".join(rows) + "</table>"
            "<p class=mut>Where each limit is set: the total a day on <a href='"
            f"{schedule_href('sweep')}'>Settings → Schedule</a> (the upgrade search's row). The hourly cap and each "
            "kind's daily limit are in the config file. Hover a name for its setting.</p>"
            "<table><tr><th>setting</th><th>now</th></tr>" + "".join(
                "<tr><td>" + (f"<span title='Config file: sweep.{_e(k)}'>{_e(a)}</span>" if k else _e(a))
                + f"</td><td>{_e(b)}</td></tr>" for a, b, k in facts) + "</table></section>")


def budget_pct(x):
    """a share (0.83) as "83%", or "-" when there is none"""
    return f"{round(x * 100)}%" if isinstance(x, (int, float)) and not isinstance(x, bool) else "-"


def render_budget(b):
    """Upgrade search → Prowlarr budget: each indexer's queries (all apps, the last 24 h or hour) against its query
    and grab limits, and which ones hold the search (at the stop share of a limit). An indexer with no limit, or one
    the searched libraries don't use, never holds it; failures show "-" when nothing was queried"""
    stop = b.get("stop_share") if isinstance(b.get("stop_share"), (int, float)) else 0.8
    out = ["<section id=budget><h2>Prowlarr budget</h2>"
           f"<p class=mut>Queries in the last 24 h from all apps, not only the upgrade search (an hourly limit counts "
           f"the last hour). The search waits at {round(stop * 100)}% of a query or grab limit. Limits are set on "
           "each indexer in Prowlarr.</p>"]
    if b.get("wait"):
        out.append(f"<p class=bad>The upgrade search waits: {_e(b['wait'])}</p>")
    out.append("<table><tr><th>indexer</th><th class=num>queries</th><th>query limit</th><th class=num>grabs</th>"
               "<th>grab limit</th><th class=num>Failed queries (24 h)</th></tr>")
    for i in b.get("indexers") or []:
        if not isinstance(i, dict):
            continue
        fs = i.get("failed_share")
        unit = "hour" if i.get("unit") == "hour" else "day"
        lim = i.get("limit")
        share = i.get("share")
        if not isinstance(share, (int, float)) and isinstance(lim, int) and lim > 0:
            share = _int(i.get("used")) / lim
        per = "an hour" if unit == "hour" else "a day"
        qlim = (f"{_e(lim)} {per} <span class=mut>({budget_pct(share)} used)</span>" if lim
                else "<span class=mut>no limit</span>")
        glim = (f"{_e(i.get('grab_limit'))} {per} <span class=mut>({budget_pct(i.get('grab_share'))} used)</span>"
                if i.get("grab_limit") else "<span class=mut>no limit</span>")
        queried = i.get("queries") if isinstance(i.get("queries"), int) else _int(i.get("used"))
        failed = budget_pct(fs) if queried else "-"
        note = ""
        if i.get("counts") is False:
            note = "<div class=mut>not used by the libraries searched: never holds the search</div>"
        elif not lim and not i.get("grab_limit"):
            note = "<div class=mut>no limit: never holds the search</div>"
        out.append(f"<tr><td>{_e(i.get('name'))}{note}</td><td class=num>{_e(i.get('used'))}</td><td>{qlim}</td>"
                   f"<td class=num>{_e(i.get('grabs') if i.get('grabs') is not None else '-')}</td><td>{glim}</td>"
                   f"<td class='num{' bad' if queried and isinstance(fs, (int, float)) and fs >= 0.2 else ''}'>"
                   f"{failed}</td></tr>")
    out.append("</table></section>")
    return "".join(out)


FIX_LANE_ROWS_SHOWN = 20


def render_fix_lanes(fx, libs=None):
    """Upgrade search's fix kinds (the search report's fix_lanes): for each, what it would search and why, and the
    files a search can't fix, each with its reason and a link to its title page, where Replace file… is (it asks
    first). Read-only: no button here."""
    if not isinstance(fx, dict) or not fx:
        return ""
    if fx.get("error"):
        return ("<section id=fix-lanes><h2>Fix searches</h2><p class=mut>Not read this time: "
                f"{_e(str(fx['error'])[:200])}</p></section>")
    out = ["<section id=fix-lanes><h2>Fix searches</h2><p class=mut>What each fix kind would search, and the files "
           "a search can't fix. For those, the title page has <b>Replace file…</b> (it deletes that one file and "
           "searches again, and asks first).</p>"]
    for L in SWEEP_FIX_LANES:
        v = fx.get(L)
        if not isinstance(v, dict):
            continue
        rows, cant = v.get("rows") or [], v.get("cant") or []
        n, nc = _int(v.get("targets")), _int(v.get("cant_n"))
        cap = v.get("per_day")
        state = (SWEEP_LANE_OFF if cap == 0 else "no daily limit" if cap is None else f"{_e(cap)} a day")
        out.append(f"<h3>{_e(sweep_lane_words(L))} <span class=mut>({state})</span></h3>"
                   f"<p class=mut>{plural(n, 'title')} it would search. {plural(nc, 'file')} a search can't fix.</p>")
        if rows:
            out.append(f"<details class=hfold><summary>What it would search ({n})</summary><table><tr><th>title</th>"
                       "<th>why</th><th>now</th></tr>")
            for r in rows[:FIX_LANE_ROWS_SHOWN]:
                sn = r.get("season")
                name = title_words(r.get("title"), None if isinstance(sn, int) else r.get("year"),
                                   sn if isinstance(sn, int) else None)
                out.append(f"<tr><td>{title_link(name, r.get('instance'), r.get('id'), libs)}</td>"
                           f"<td class=mut>{semi_lines(str(r.get('reason') or '')[:300])}</td>"
                           f"<td class=mut>{_e(why_words(r.get('skip'))[0] if r.get('skip') else 'next in line')}"
                           "</td></tr>")
            out.append("</table>" + (f"<p class=mut>{n - FIX_LANE_ROWS_SHOWN} more.</p>" if n > FIX_LANE_ROWS_SHOWN
                                     else "") + "</details>")
        if cant:
            out.append(f"<details class=hfold><summary>A search can't fix these ({nc})</summary><table><tr>"
                       "<th>title</th><th>why not</th></tr>")
            for x in cant[:FIX_LANE_ROWS_SHOWN * 5]:
                sn = x.get("season")
                name = title_words(x.get("title"), None if isinstance(sn, int) else x.get("year"),
                                   sn if isinstance(sn, int) else None)
                f = f"<br><span class=mut>{_e(str(x.get('file'))[:200])}</span>" if x.get("file") else ""
                out.append(f"<tr><td>{title_link(name, x.get('instance'), x.get('id'), libs)}{f}</td>"
                           f"<td>{semi_lines(lang_text_words(str(x.get('reason') or ''))[:300])}</td></tr>")
            out.append("</table></details>")
    out.append("</section>")
    return "".join(out)


def own_score_rows(rep):
    """the search report's own_score, each library's counts checked: [(library, its row, [counts])] ([] without any)"""
    libs = rep.get("own_score") if isinstance(rep, dict) else None
    out = []
    for n, v in sorted(libs.items()) if isinstance(libs, dict) else ():
        if isinstance(v, dict):
            cs = [c for c in (v["steps"] if isinstance(v.get("steps"), list) else []) + [v.get("mine")]
                  if isinstance(c, dict) and _is_int(c.get("under"))]
            out.append((str(n), v, cs))
    return out


def own_score_why(c):
    """a count's held files, each reason a line of its own"""
    why = c.get("why") if isinstance(c.get("why"), dict) else {}
    return "".join(f"<li>{_int(x):,}: {_e(arrtool.own_score_class_words(str(k)))}</li>" for k, x in list(why.items())[:12])


def render_own_scores(rep, libs=None):
    """Upgrade search: how many files score under each of a few round numbers, in the libraries that keep their own
    formats (the search report's own_score): how many the rules hold and why, how long one round takes, and a few
    titles of that very count. Read-only: no button here"""
    rows = own_score_rows(rep)
    if not rows:
        return ""
    day = _int(((rep.get("lanes") or {}).get(arrtool.OWN_SCORE) or {}).get("per_day")) \
        if isinstance(rep.get("lanes"), dict) else 0
    out = ["<section id=own-scores><h2>Files by your own scores</h2><p class=mut>For libraries that keep their own "
           "custom formats: how many monitored files score under a number, by the scores Radarr/Sonarr gives them now. "
           "Counting searches nothing. Your number and the searches a day are set on "
           "<a href='/settings?tab=schedule&amp;open=sweep#own-score-fields'>Settings → Schedule</a>.</p>"]
    for n, v, cs in rows:
        out.append(f"<h3>{_e(n)}</h3>")
        if v.get("error"):
            out.append(f"<p class=mut>Not read this time: {_e(str(v['error'])[:200])}</p>")
            continue
        if not cs:
            out.append("<p class=mut>No monitored file has a score.</p>")
            continue
        out.append("<table><tr><th>score under</th><th class=num>files</th><th class=num>held</th><th>one round</th></tr>")
        by = {c["under"]: c for c in cs}                # the owner's own number is the last: it stands for its twin
        for c in sorted(by.values(), key=lambda c: c["under"]):
            mine = c is v.get("mine")
            names = [t for t in c.get("titles") or [] if isinstance(t, dict)] if isinstance(c.get("titles"), list) else []
            eg = "".join("<li>" + title_link(title_words(t.get("title"), None if _is_int(t.get("season")) else t.get("year"),
                                                         t["season"] if _is_int(t.get("season")) else None),
                                             n, t.get("id"), libs) + "</li>" for t in names)
            why = own_score_why(c)
            out.append(f"<tr><td>{c['under']:,}{' <b>(your number)</b>' if mine else ''}</td>"
                       f"<td class=num>{_int(c.get('files')):,}</td><td class=num>{_int(c.get('held')):,}</td>"
                       f"<td>{_e(arrtool.own_score_round_words(_int(c.get('searches')), day))}"
                       + (f"<details class=hfold><summary>Why some are held</summary><ul class=alist>{why}</ul></details>"
                          if why else "")
                       + (f"<details class=hfold><summary>Some of the titles a round would search</summary>"
                          f"<ul class=alist>{eg}</ul></details>" if eg else "") + "</td></tr>")
        out.append("</table>")
    out.append("</section>")
    return "".join(out)


def lanes_count_note(rep, lanes_, st):
    """what the lanes table counts, said under it (review A4): titles in the 24 h before the search report, so its
    sum is not the "N searches in 24 h" Status and Tasks give (every search in the 24 h before now, from the search
    history). The second line only when the two numbers differ"""
    total = sum(_int((v or {}).get("today")) for v in lanes_.values() if isinstance(v, dict))
    out = [f"These count titles searched in the 24 h before the search report ({when_text(rep.get('at'))})."]
    day = (st or {}).get("sweep_day") if isinstance(st, dict) else None
    if isinstance(day, dict) and day.get("searches", 0) is None:                     # 1.3.1
        out.append("The searches of the last 24 h aren't known: their list can't be read.")
    elif isinstance(day, dict) and day.get("searches") is not None and _int(day.get("searches")) != total:
        n = _int(day.get("searches"))
        out.append(f"Status says {_e(plural(n, 'search', 'searches'))}: it counts searches in the 24 h before now, "
                   "so the two can differ.")
    return "<p class='mut lanesum'>" + "<br>".join(out) + "</p>"


def search_fold(h, summary="", opened=False):
    """R2 S01-3, S05-11: one of Upgrade search's statistic sections folded to its heading and a one-line count
    (server-made html in, the same section as a section.fold with its <details>). h unchanged when it isn't one
    section with an <h2> first"""
    m = re.match(r"(<section\b[^>]*>)(<h2>)(.*?)(</h2>)(.*)</section>\Z", h or "", re.S)
    if not m:
        return h or ""
    tag = m.group(1).replace("<section", "<section class=fold", 1) if "class=" not in m.group(1) else m.group(1)
    said = f" <span class=mut>· {_e(summary)}</span>" if summary else ""
    return (f"{tag}<details{' open' if opened else ''}><summary><h2>{m.group(3)}{said}</h2></summary>{m.group(5)}"
            "</details></section>")


def search_index(parts):
    """the jump chips over Upgrade search's sections, as To fix's (section_index): [(id, label, count or None)]"""
    return section_index([(f"#{i}", lbl, n, False, False) for i, lbl, n in parts if i], "Upgrade search: sections")


def sweep_plan_view(d):
    """state/sweep-preview.json as Upgrade search shows it: {"at", "waiting", "lanes": {kind: (waiting, all)}, "first":
    [the next titles]}, or None without a plan"""
    if not isinstance(d, dict) or not isinstance(d.get("eligible"), int) or isinstance(d.get("eligible"), bool):
        return None
    ln = d.get("lanes") if isinstance(d.get("lanes"), dict) else {}
    return {"at": d.get("at"), "waiting": d["eligible"],
            "lanes": {k: (_int(v.get("waiting")), _int(v.get("total"))) for k, v in ln.items() if isinstance(v, dict)},
            "first": [r for r in d.get("first") or [] if isinstance(r, dict)][:10]
            if isinstance(d.get("first"), list) else [],
            "over": [r for r in d.get("over") or [] if isinstance(r, dict)] if isinstance(d.get("over"), list) else []}


def sweep_over_titles(plan, libs):
    """the titles the last run left out because one search of them costs more than a whole limit, each with why"""
    rows = []
    for r in (plan or {}).get("over") or []:
        sn = r.get("season")
        sn = sn if isinstance(sn, int) and not isinstance(sn, bool) else None
        name = title_words(r.get("title"), None if sn is not None else r.get("year"), sn)
        rows.append(f"<li>{title_link(name, r.get('instance'), r.get('id'), libs)}: {_e(str(r.get('skip') or '')[:300])}.</li>")
    return (f"<details class=hfold open id=over><summary>Not searched: over your limit ({len(rows)})</summary><ul>"
            + "".join(rows) + "</ul></details>") if rows else ""


def sweep_next_titles(plan, libs):
    """the next titles of the last plan, in its own order, folded"""
    if not plan or not plan["first"]:
        return ""
    rows = []
    for r in plan["first"]:
        sn = r.get("season")
        sn = sn if isinstance(sn, int) and not isinstance(sn, bool) else None
        name = title_words(r.get("title"), None if sn is not None else r.get("year"), sn)
        rows.append(f"<tr><td>{title_link(name, r.get('instance'), r.get('id'), libs)}</td>"
                    f"<td>{_e(sweep_lane_words(r.get('lane')))}</td>"
                    f"<td class=mut>{semi_lines(str(r.get('reason') or '')[:300])}</td></tr>")
    return (f"<details class=hfold><summary>Next in line ({len(rows)} of {plan['waiting']:,})</summary><table><tr>"
            "<th>title</th><th>kind</th><th>why</th></tr>" + "".join(rows) + "</table></details>")


def search_cut_note(shown, listed, real):
    """a list on Upgrade search longer than its table: how many it shows of how many, as its heading counts them"""
    n = max(listed, _int(real))
    return f"<p class=mut>Showing the first {min(shown, listed):,} of {n:,}.</p>" if n > min(shown, listed) else ""


def render_search(rep, ov=None, libs=None, note="", err="", st=None, activity=None, first="", plan=None, trial=""):
    """/search, the upgrade search's one page: what it is doing now (st: Service.status(): state, progress, the last
    searches, Stop), its safety checks, Why not, then the search-report job's last report (lanes, snoozed titles,
    the give-up list, near misses, Prowlarr's query budget) and the last days per library (activity). Read-only,
    apart from Stop and Snooze / Unsnooze (this tool's own sweep state) and Searched first (first: its section,
    search_first_html; a plain confirm, then a save of sweep.library_priority only)."""
    # 1.1.3 (C-03): searches of the last 24 h come from one place, the search history (sweep_day_counts)
    day = (st or {}).get("sweep_day") if isinstance(st, dict) else None
    day = day if isinstance(day, dict) and isinstance(day.get("lanes"), dict) else None
    top = ""
    # R2 S02-R2-11: #sweep (the sidebar foot's link, Status' and Tasks') lands on the lead sentence when there is one
    summ = search_summary_html(st, activity) if rep else ""
    if summ:
        summ = summ.replace("<p class=pans", "<p class=pans id=sweep", 1)
    if st:
        top = render_sweep_block(st, libs, lead_said=bool(rep), cap=((rep or {}).get("caps") or {}).get("per_day")
                                 if isinstance((rep or {}).get("caps"), dict) else None, anchor=not summ) \
            + render_safety(st.get("guards"), st.get("sweep") or {})
    top += trial                                 # 1.3.0 (M6-2): Try 10 titles
    tail_ = render_sweep_activity(activity)
    act_libs = ((activity or {}).get("libraries") or {}) if isinstance(activity, dict) else {}
    tail_ = search_fold(tail_, search_totals_words(activity) if act_libs else "")
    tail_ = (first or "") + tail_
    if not rep:
        # Schedule's "See the kinds" links to #lanes: the place is there before the first report too
        return page("Search", flash_html(note, err) + top + why_not_form() + empty_state(
            "No search report yet", "What the upgrade search looked for today, titles it gave up on, and near "
            "misses.", "search-report", "/search") + "<section id=lanes><h2>What it searches</h2><p class=mut>"
            "The kinds of search (Upgrade and Fix) and how many of each it runs a day show here after the first "
            "search report.</p></section>" + tail_)
    now_ts = time.time()
    out = [flash_html(note, err), summ, "", top, why_not_form(),
           f"<p class=mut>Search report as of {when_text(rep.get('at'))}</p><section id=lanes><h2>What it searches "
           "today</h2><p class=mut><b>Upgrade</b> kinds look for a better copy of a file that is fine, or a first copy "
           # review 8 (12): Missing is an upgrade kind with no file yet
           "of a missing title.</p><p class=mut><b>Fix</b> "
           "kinds look for a copy without a problem a report found (wrong language, 4K HDR, broken). Both only "
           "search: nothing is deleted.</p>"
           "<table><tr><th>kind</th><th>what it looks for</th>"
           + ("<th title='Titles this kind has still to search, of all it found, in the last plan'>waiting</th>"
              if plan and plan["lanes"] else "")
           + ("<th title='Searches in the 24 h before now'>last 24 h</th>" if day else
              "<th title='Titles each kind searched in the 24 h before this search report'>titles searched</th>")
           + "<th>daily limit</th></tr>"]
    lanes_ = rep.get("lanes") or {}
    extra = ((st or {}).get("sweep") or {}).get("extra") if isinstance(st, dict) else None
    extra = extra if isinstance(extra, dict) else None
    for k in sorted(lanes_, key=lambda x: (x in SWEEP_FIX_LANES, list(SWEEP_LANE_WORDS).index(x)
                                           if x in SWEEP_LANE_WORDS else 99)):
        v = lanes_[k]
        cap = v.get("per_day")
        fix = k in SWEEP_FIX_LANES
        limit = ("no daily limit" if cap is None else (SWEEP_LANE_OFF if k in SWEEP_SET_LANES else "off") if cap == 0 else _e(cap))
        if extra and k in (extra.get("kinds") or []):
            limit += " <span class=mut>and extra searches</span>"
        got = _int((extra.get("turns") or {}).get(k)) if extra else 0
        got = f" <span class=mut>({got} extra)</span>" if got and day else ""
        out.append(f"<tr><td><span title='Config file: sweep.lanes.{_e(k)}'>{_e(sweep_lane_words(k))}</span>"
                   f"<br><span class=mut>{'Fix' if fix else 'Upgrade'}</span></td>"
                   f"<td class=mut>{_e(SWEEP_LANE_WHAT.get(k, ''))}</td>"
                   + (f"<td class=nw>{plan['lanes'].get(k, (0, 0))[0]:,} of {plan['lanes'].get(k, (0, 0))[1]:,}</td>"
                      if plan and plan["lanes"] else "")
                   + f"<td>{_int(day['lanes'].get(k)) if day else _e(v.get('today'))}{got}</td>"
                   f"<td>{limit}</td></tr>")
    out.append("</table>" + ("" if day else lanes_count_note(rep, lanes_, st))
               + (f"<p class=mut>{sweep_extra_words(extra)}</p>" if extra else "")
               + (f"<p class=mut>Waiting is as of the last plan ({when_text(plan['at'])}).</p>" if plan else "")
               + sweep_over_titles(plan, libs) + sweep_next_titles(plan, libs) + "<p class=mut>The fix kinds' daily limits are set on <a href='/settings?tab=schedule&amp;"
               "open=sweep#job-sweep'>Settings → Schedule</a>, on the upgrade search's row. Each starts off. Give "
               "one a few searches a day to turn it on. Your own scores is set there too: a number and a daily limit.</p><p class=mut>The upgrade kinds' limits are set in "
               # V7: the key on hover, not in the sentence
               "<span title='Config file: sweep.lanes'>the config file</span> (0 turns that kind off).</p>"
               "</section>")
    # R2 S01-3, S05-11: Now and Safety checks stay open; the statistic sections fold to a one-line count each
    lanes_at = next(k for k in range(len(out)) if "<section id=lanes>" in str(out[k]))
    today_n = sum(_int((v or {}).get("today")) for v in lanes_.values() if isinstance(v, dict))
    # a kind that is off (0 a day) has titles, but they aren't waiting for anything
    wait_n = sum(w for k, (w, _) in plan["lanes"].items() if (lanes_.get(k) or {}).get("per_day") != 0) \
        if plan and plan["lanes"] else plan["waiting"] if plan else 0
    out[lanes_at:] = [out[lanes_at].split("<section id=lanes>")[0]
                      + search_fold("<section id=lanes>" + out[lanes_at].split("<section id=lanes>", 1)[1]
                                    + "".join(out[lanes_at + 1:]),
                                    # 1.1.3 (C-03): what waits, from the last plan; past searches are never
                                    # called queued, and say from when when they are the report's
                                    f"{plural(wait_n, 'title')} waiting" if plan else
                                    f"{plural(_int(day.get('searches')), 'search', 'searches')} in the last 24 h"
                                    if day else f"{plural(today_n, 'title')} searched in the 24 h before the search "
                                    "report")]
    fxl = rep.get("fix_lanes")
    out.append(search_fold(render_fix_lanes(fxl, libs), "per fix kind" if isinstance(fxl, dict) and fxl else ""))
    own_ = render_own_scores(rep, libs)
    out.append(search_fold(own_, plural(len(own_score_rows(rep)), "library", "libraries")))
    cp_ = rep.get("caps") if isinstance(rep.get("caps"), dict) else {}
    out.append(search_fold(render_search_caps(rep.get("caps"), day or (st or {}).get("sweep_day"), extra),
                           # the cap, not the report's own count: Now above says the searches of the last 24 h
                           (f"up to {_int(cp_.get('per_day')):,} searches a day" if _int(cp_.get("per_day"))
                            else "no daily cap") if cp_ else ""))
    give = rep.get("give_up") or []
    out.append(f"<section id=gave-up class=fold><details><summary><h2>Titles the search gave up on <span class=mut>"
               f"({max(len(give), _int(rep.get('give_up_count'))):,})</span></h2></summary>")
    # its lead always shows, so an empty list still says what would be here
    out.append("<p class=mut>Titles searched again and again, and nothing better came in. For each: <b>keep the copy "
               "you have</b> (recommended, where its library has a Keep profile), or skip it for 90 days."
               + ("" if give else " None right now.") + "</p>")
    if give:
        # one direction per row: keep the copy you have (recommended), or skip it for 90 days
        out.append("<table><tr><th>title</th><th>kind</th>"
                   "<th>empty searches</th><th>top rejection</th><th class=act>Actions</th></tr>")
        for r in give[:200]:
            if not isinstance(r, dict):
                continue
            nr = r.get("near") or []
            top = nr[0][0] if nr and isinstance(nr[0], list) and nr[0] else ""
            inst, item = key_item(r.get("key"))
            rid = row_id("s", r.get("key"))
            nx_ = _int(r.get("next"))
            sn = give_up_skip(key_snooze(r.get("key"), libs, nx_ > now_ts), row_back("/search", rid),
                              until=_date(nx_) if now_ts < nx_ < arrtool.SNOOZE_FOREVER else
                              "you press Stop skipping" if nx_ >= arrtool.SNOOZE_FOREVER else "")
            keep = overlay_buttons({inst: ["Keep"]} if "Keep" in ((ov or {}).get(inst) or ()) else None, inst, item)
            out.append(f"<tr id='{rid}'><td>{title_link(search_key_label(r.get('key')), inst, item, libs)}"
                       f"{search_key_note(r.get('key'))}</td><td>{_e(sweep_lane_words(r.get('lane')))}</td><td>{_e(r.get('streak'))}</td>"
                       f"<td class=mut>{_e(str(top)[:120])}</td><td>{keep}{sn}</td></tr>")
        out.append("</table>" + search_cut_note(200, len(give), rep.get("give_up_count")))
    sz = [r for r in rep.get("snoozed") or [] if isinstance(r, dict)]
    out.append(f"</details></section><section id=skipped class=fold><details><summary><h2>Skipped in upgrade search "
               f"<span class=mut>({max(len(sz), _int(rep.get('snoozed_count'))):,})</span></h2></summary>"
               "<ul class=mut><li>Empty searches (nothing grabbed, or it never came in): a better copy that comes in or a rank-data change ends the rest.</li>"
               "<li>Went back and forth: it rests until the date.</li>"
               "<li>Nothing it found scored higher (Your own scores): it rests 90 days. The second time only Stop "
               "skipping ends it.</li>"
               "<li>Skipped by you: only Stop skipping ends it.</li>"
               "<li>A title is searched again 30 days after its last search at the earliest (or your sweep.recheck_days), also "
               "after Stop skipping: the date is the later of the two.</li></ul>"
               "<p class=mut>As of the last search report.</p>")
    if sz:
        out.append("<table><tr><th>title</th><th>kind</th><th>until</th><th>by</th><th class=act><span class=sr>Actions</span></th></tr>")
        for r in sz[:300]:
            nx = _int(r.get("next"))
            until = "you press Stop skipping" if nx >= arrtool.SNOOZE_FOREVER else _date(max(nx, _int(r.get("turn"))))
            rid = row_id("s", r.get("key"))
            out.append(f"<tr id='{rid}'><td>{title_link(search_key_label(r.get('key')), *key_item(r.get('key')), libs)}"
                       f"{search_key_note(r.get('key'))}</td><td>{_e(sweep_lane_words(r.get('lane')))}</td><td>{_e(until)}</td>"
                       f"<td>{'you' if r.get('manual') else 'it went back and forth' if r.get('loop_rest') else 'nothing it found scored higher' if r.get('own_rounds') else 'the search' if not _int(r.get('streak')) else (_e(str(r.get('streak')) + ' empty searches') if isinstance(r.get('streak'), int) else 'the search')}</td>"
                       f"<td class=act>{snooze_menu(key_snooze(r.get('key'), libs, True), row_back('/search', rid))}"
                       "</td></tr>")
        out.append("</table>" + search_cut_note(300, len(sz), rep.get("snoozed_count")))
    out.append("</details></section>")
    nr = [x for x in rep.get("near_miss_reasons") or [] if isinstance(x, list) and len(x) == 2]
    if nr:
        out.append(search_fold("<section id=rejected><h2>Why releases were rejected</h2><table><tr><th>reason</th>"
                               "<th>count</th></tr>" + "".join(f"<tr><td>{_e(str(r)[:160])}</td><td>{_e(c)}</td></tr>"
                                                               for r, c in nr) + "</table></section>",
                               f"{sum(_int(c) for _r, c in nr):,} in {plural(len(nr), 'reason')}"))
    b = rep.get("budget")
    if b:
        out.append(search_fold(render_budget(b), "Prowlarr's queries against each indexer's limit"))
    out.append(tail_)
    # the jump chips, as To fix's: the open cards first, then each folded section with its count
    out[2] = search_index([("sweep" if not summ else "sweep-now", "Now", None), ("safety", "Safety checks", None),
                           ("lanes", "What it searches", None),
                           ("fix-lanes" if fxl else "", "Fix searches", None),
                           ("own-scores" if own_ else "", "Your own scores", None),
                           ("caps" if cp_ else "", "Caps", None), ("gave-up", "Gave up", len(give)),
                           ("skipped", "Skipped", len(sz)), ("rejected" if nr else "", "Rejected", None),
                           ("budget" if b else "", "Prowlarr budget", None),
                           ("searches-30d" if tail_ else "", "Last days", None)])
    return page("Search", "".join(out))


