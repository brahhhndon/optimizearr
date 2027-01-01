# Status → Broken now (To fix → Broken now): each alert key in words, and the one place it is fixed (fixed addresses)
ALERT_FIX = {
    "verify failed": ("Config check failed", "/system/logs?job=verify&level=error", "Its log"),
    "config unreadable": ("The config can't be read", "/settings?tab=general#config-backups", "Config backups"),
    "config refused": ("Every job refuses the config", "/settings?tab=general#config-backups", "Config backups"),
    "disk running out": ("Disk running out", "/storage", "Storage"),
    DISK_LOW_ALERT: ("Disk nearly full", "/storage", "Storage"),
    DISK_STEADY_ALERT: ("Disk kept steady by your clean-ups", "/trends", "Trends"),
    REPORT_ONLY_ALERT: ("All changes are still paused", "/settings?tab=general#report-only", "Settings → General"),
    "queue clean safety stop": ("Queue cleaning stopped itself", "/queue", "Queue"),
    "mover pause: torrents still stopped": ("Torrents still stopped after the mover", "/queue", "Queue"),
    "space pause: torrents still stopped": ("Torrents still stopped after space ran low", "/queue", "Queue"),
    "state not writable": ("Optimizearr can't save its own state", "/system/about", "About"),
    "state file damaged": ("Optimizearr's saved state was damaged", "/system/logs?job=service", "Service log"),
    "sweep stopped on an error": ("The upgrade search stopped", "/system/logs?job=sweep", "Its log"),
    "apply from the page failed": ("Apply failed", "/changes#plan", "Run plan again"),
    "page restore or rename failed": ("A restore or rename failed", "/activity", "Activity log"),
    PAGE_WRITE_CUT: ("A restore or rename was cut off", "/backups", "Undo an apply"),
    "grab loops": ("Grab loops", "/queue", "Queue"),
    "fake removed": ("Fake episode removed", "/activity", "Activity log"),
    "fakes held": ("Several fake episodes at once", "/fix?area=queue", "To fix"),
    "upgrade loops": (LOOPS_NAME, "/upgrades", "Upgrades"),
    UPDATE_ALERT: ("This version has changes to apply", "/changes", "Changes"),
    "drift found": ("Edits in Radarr or Sonarr", "/fix?area=drift", "To fix"),
    EDITS_ALERT: ("Edits in Radarr or Sonarr", "/fix?area=drift", "To fix"),
    "drift not checked": ("Radarr or Sonarr not checked for edits", "/apps", "Apps"),
    "fleet problems": ("App problems", "/apps", "Apps"),
    APP_DOWN_ALERT: ("Radarr or Sonarr isn't answering", "/apps", "Apps"),
    "service error": ("Optimizearr hit an error of its own", "/system/logs?job=service", "Service log"),
    "arr settings changed": ("Settings changed in Radarr/Sonarr", "/fix?area=settings", "To fix"),
    "keep fixed": ("Kept fixed by itself", "/settings?tab=rules&open=keep_fixed#int-keep_fixed", "Keep it fixed"),
    "keep fixed stood down": ("A Keep it fixed switch stopped for a library",
                              "/settings?tab=rules&open=keep_fixed#int-keep_fixed", "Keep it fixed"),
    "new release groups": ("New release groups to rank", "/changes", "Changes"),
    "TRaSH lists changed": ("TRaSH's group lists changed", "/fix?area=trash", "To fix"),
    "Dictionarry lists changed": ("Dictionarry's group lists changed", "/fix?area=dict", "To fix"),
    "leaving soon: new": ("Leaving Soon: new in the collection", "/leaving-soon", "Leaving Soon"),
    "leaving soon: due": ("Leaving Soon: leaving within days", "/leaving-soon", "Leaving Soon"),
    "leaving soon: shrink": ("Leaving Soon: could shrink instead", "/leaving-soon", "Leaving Soon"),
}
# the open alerts Broken now shows amber, not red (a stop that worked: look at it, nothing is broken)
AMBER_ALERTS = frozenset({"queue clean safety stop", UPDATE_ALERT})
_ALERT_JOB_RX = re.compile(r"^job failed: ([a-z0-9-]{1,40})\Z")
_NEW_TO_FIX_RX = re.compile(r"^new to fix: ([a-z0-9-]{1,40})\Z")

# a kind's name as a noun, for "fixed: Config check" (default: its words above without a trailing " failed")
ALERT_NOUN = {"config unreadable": "Config file", "config refused": "Jobs refusing the config",
              "state not writable": "Saving its own state", "sweep stopped on an error": "Upgrade search",
              "state file damaged": "Damaged saved state", "service error": "Scheduler error", "fleet problems": "App problems",
              APP_DOWN_ALERT: "Radarr or Sonarr not answering"}
# what the owner does about each kind: the last sentence of its push and of its digest line
ALERT_DO = {
    "verify failed": "Its log says which check failed.",
    "drift found": "Open To fix → Edits in Radarr or Sonarr to put them back, or keep them.",
    "drift not checked": "It didn't answer. The next check looks again.",
    "fleet problems": "Open Apps.",
    "upgrade loops": "Open Upgrades to see which titles keep coming back.",
    "grab loops": "Open Queue to see which downloads keep coming back.",
    "fake removed": "Nothing to do. If it was no fake, move the file back from Sonarr's Recycle Bin.",
    "fakes held": "Open To fix to look at them.",
    "arr settings changed": "Nothing to do if you made these changes. If not, see To fix.",
    "keep fixed": "Each change has its Undo on the Activity log (Apps → Changed from this page for app settings).",
    "keep fixed stood down": "Something keeps changing its fixes back: check which app does, then turn the switch off "
                             "and on again on Settings → Rules → Keep it fixed.",
    "new release groups": "Place them on Changes.",
    "TRaSH lists changed": "Look at the differences on To fix. Nothing changes on its own.",
    "Dictionarry lists changed": "Look at the differences on To fix. Nothing changes on its own.",
    "disk running out": "Free some space, or let the upgrade search shrink files (Storage).",
    DISK_LOW_ALERT: "Free some space, or let the upgrade search shrink files (Storage).",
    DISK_STEADY_ALERT: "Nothing to do while you keep cleaning up.",
    REPORT_ONLY_ALERT: "While the pause is on, nothing is changed, sent or deleted in your apps by Optimizearr. Turn writers back "
                       "on there when you are ready, or pick another day.",
    "service error": "If this repeats, it is a bug: the container log has the details.",
    "apply from the page failed": "Run plan again on Changes, then Apply.",
    "page restore or rename failed": "The Activity log has the details.",
    PAGE_WRITE_CUT: "Start it again from the page it was on, or put the library back with Restore… on Undo an apply.",
}
# a resolved problem's effect, after "X passes again"
ALERT_AFTER = {"verify failed": "The upgrade search may run.",
               "sweep stopped on an error": "It searches again on its own.",
               "config unreadable": "Queue removals and the upgrade search work again.",
               "config refused": "The jobs run again."}


def alert_fix(key):
    """(words, href, label) for an open problem's key; a key it doesn't know keeps its own words and no link"""
    k = str(key or "")
    if k in ALERT_FIX:
        return ALERT_FIX[k]
    m = _ALERT_JOB_RX.match(k)
    if m and m.group(1) in JOB_ORDER:
        return (f"{job_label(m.group(1))[0]} failed", f"/system/logs?job={m.group(1)}", "Its log")
    if k.startswith("sweep waiting"):
        if k.partition(": ")[2] in SWEEP_NORMAL_WAITS:          # no safety check: it may hang (ROOM_WAIT_ALERT)
            return ("The upgrade search is waiting", "/system/logs?job=sweep", "Its log")
        return ("The upgrade search is waiting", "/search#safety", "Safety checks")
    m = _NEW_TO_FIX_RX.match(k)
    if m and (m.group(1) in JOB_ORDER or m.group(1) == "scan"):
        src = "" if m.group(1) == "scan" else f" (from the {job_label(m.group(1))[0]})"
        return (f"New on To fix{src}", f"/fix?tab={FIX_NEW_TAB}", "To fix")
    return (k, "", "")


def alert_noun(key):
    """a kind as a noun: "Config check" for "verify failed", "Plex check" for "job failed: plex-check" (for the
    "fixed: …" push and the digest's Fixed lines); the key itself when the page has no words for it"""
    k = str(key or "")
    if k in ALERT_NOUN:
        return ALERT_NOUN[k]
    if k.startswith("sweep waiting"):
        return "Upgrade search waiting"
    words, href, _ = alert_fix(k)
    return re.sub(r" failed\Z", "", words) if href else k


# Leaving Soon's pushes to a household target (no product name needed there) and to one requester
LS_HOUSEHOLD_TITLE = {"leaving soon: new": "Leaving soon: new this week",
                      "leaving soon: due": "Leaving soon: last days",
                      "leaving soon: shrink": "Leaving soon: could shrink instead"}
LS_REQUESTER_TITLE = "Leaving soon: titles you requested"


def resolved_text(key, lasted, why=""):
    """a resolved push's body: what passed, how long the problem was open, and what that allows again ("The config
    check passed; it had been open for 2 h. The upgrade search may run.")"""
    w = str(why or "").strip().rstrip(".")
    took = "under a minute" if lasted == "0 min" else lasted
    # the libraries that answer again keep their own spelling: "radarr answers again", as in "radarr and sonarr answer again"
    head = w if w and key == APP_DOWN_ALERT else sentence(w) if w else f"{alert_noun(key)} is fixed"
    after = ALERT_AFTER.get(str(key or ""), "")
    return f"{head}; it had been open for {took}." + (f" {after}" if after else "")


def fleet_open_count(summ):
    """1.1.3 (U7-01): how many serious findings, app health errors and unread libraries the Apps check's FLEET line
    still counts, new or not (0: nothing is left); None for a line in another shape"""
    m = _FLEET_SUM_RX.match(str(summ or "").strip())
    return int(m.group(1)) + int(m.group(3)) + int(m.group(8) or 0) if m else None


def fleet_down_words(lines, now):
    """1.1.3 (U7-02): "Radarr (radarr-4k) is not answering since 10:37: connection refused." for each library the Apps
    check couldn't read on two looks in a row, from its NOT ANSWERING lines; "" when there is none"""
    out = []
    for m in filter(None, (_FLEET_DOWN_RX.match(str(x).strip()) for x in lines or [])):
        n, app, t, why = m.groups()
        d = local_dt(t)
        since = "" if d is None else f" since {d:%H:%M}" if d.date() == now.date() else f" since {d:%b} {d.day} {d:%H:%M}"
        who = f"{app} ({n})" if app and app.lower() != n.lower() else app or n
        verb = "is not answering" if why in ("connection refused", "timed out", "name not found") else "can't be read"
        out.append(f"{who} {verb}{since}: {why.rstrip('.')}.")
    return " ".join(out[:5]) + (f" {len(out) - 5} more too." if len(out) > 5 else "")


def fleet_alert_words(summ):
    """the Apps check's FLEET line as a push reads it: "Apps check: 1 serious finding, 2 warnings, 1 app health error
    across 3 libraries. New: radarr, an indexer is failing." (the arr's check name through health_words); a line
    in another shape as it is"""
    t = str(summ or "").strip()
    m = _FLEET_SUM_RX.match(t)
    if not m:
        return t
    d, w, h, n, new = (int(x or 0) for x in m.groups()[:5])
    down = int(m.group(8) or 0)
    # only what it found: "1 warning across 2 libraries", never "0 serious findings, 0 app health errors"
    parts = [plural(x, word) for x, word in ((d, "serious finding"), (w, "warning"), (h, "app health error")) if x]
    out = "Apps check: " + (f"{', '.join(parts)} across {plural(n, 'library', 'libraries')}." if parts else
                            f"nothing wrong on the {plural(n, 'library', 'libraries')} it read.")
    if down:
        out += (f" {plural(down, 'library', 'libraries')} couldn't be read: "
                f"{'its row' if down == 1 else 'their rows'} on Apps {'says' if down == 1 else 'say'} why.")
    if new and m.group(6):
        what = m.group(7)
        what = "an app health error" if what == "health" else "not answering" if what == "unreachable" else health_words(what) if what.endswith("Check") else what
        out += f" New: {m.group(6)}, {what}" + (f" (and {new - 1} more)" if new > 1 else "") + "."
    elif new:
        out += f" {plural(new, 'new one')}."
    return out


_QSTOP_RX = re.compile(r"^SAFETY STOP(?: \(nothing removed there\))?:\s*(.*)\Z")
_QSTOP_ONE_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): (\d+) downloads would go"
                           r"(, \d+ of them held as not an upgrade)? \(limit (\d+)\)\Z")


def queue_stop_words(line):
    """queue cleaning's SAFETY STOP line as the owner reads it: what it wanted, that nothing was removed, where to
    look, and the limit's key last ("… (queue_clean.max_removals 10)")"""
    t = str(line or "").strip()
    m = _QSTOP_RX.match(t)
    if not m:
        return t
    said, raw = [], []
    for part in [x.strip() for x in m.group(1).split(";") if x.strip()]:
        o = _QSTOP_ONE_RX.match(part)
        if o:
            said.append(f"{o.group(2)} of {o.group(1)}'s downloads at once{o.group(3) or ''} (the limit is {o.group(4)})")
        else:
            raw.append(part)
    what = "; ".join(said) if said else "more downloads than the limit allows"
    return (f"Queue cleaning stopped itself: it wanted to remove {what}. Nothing was removed there. Look at Queue. "
            "Raise the limit on Settings → Rules only if that many are really stuck."
            + (f" ({'; '.join(raw)})" if raw else "") + " (queue_clean.max_removals)")


def queue_stop_page_words(text):
    """queue_stop_words' sentence on a page row, which is already headed "Queue cleaning stopped itself": that head
    and the config key at the end left out (the sentence names Settings → Rules). A push keeps both"""
    t = re.sub(r"^Queue cleaning stopped itself: ", "", str(text or "").strip())
    t = re.sub(r" \(queue_clean\.max_removals\)\Z", "", t)
    return t[:1].upper() + t[1:]


_QSTOP_NEXT = " Look at Queue. Raise the limit on Settings → Rules only if that many are really stuck."


def queue_stop_ew(text, detail=""):
    """queue cleaning's safety stop as ErrorWords: what it wanted and that nothing was removed, then the two places
    as links (Queue, the queue rules on Settings), the stop line itself as the exact error"""
    t = queue_stop_page_words(text)
    head, sep, rest = t.partition(_QSTOP_NEXT)
    if not sep:
        return error_words(t)._replace(detail=detail) if detail else error_words(t)
    fix = ("<a href='/queue'>Look at Queue</a>. Raise the limit on <a href='/settings?tab=rules&amp;open=queue_clean"
           "#int-queue_clean'>Settings → Rules → Queue cleaning rules</a> only if that many are really stuck."
           + (f" {_e(rest.strip())}" if rest.strip() else ""))
    return ErrorWords("said", head, "", fix, detail)


_PAUSE_HELD_RX = re.compile(r"^(MOVER|SPACE) PAUSE RESUME (HELD|FAILED):\s*(.*)\Z", re.S)


def pause_held_words(line, which):
    """mover-pause's or space-pause's RESUME HELD / FAILED line: plain first ("Torrents paused for the mover could not
    be started again"), then the job's own sentence, then where to start them"""
    t = str(line or "").strip()
    m = _PAUSE_HELD_RX.match(t)
    if not m:
        return t
    why = "for the mover" if which == "mover" else "while space ran low"
    rest = m.group(3).strip().rstrip(".")
    where = "" if "start them" in rest.lower() else \
        (" Start them on To fix → Start the torrents paused for the mover…, or in the torrent client." if which == "mover"
         else " Start them on To fix → Start the torrents paused for low space…, or in the torrent client.")
    return f"Torrents paused {why} could not be started again: {rest}.{where} ({m.group(1)} PAUSE RESUME {m.group(2)})"


def alert_do(key):
    """the one "what to do" sentence a kind's push ends with ("" when it has none)"""
    k = str(key or "")
    if k in ALERT_DO:
        return ALERT_DO[k]
    if _ALERT_JOB_RX.match(k):
        return "Its log says what stopped it. The next good run clears this."
    if _NEW_TO_FIX_RX.match(k):
        return "Open To fix."
    if k.startswith("leaving soon: "):
        return "Open Leaving Soon to keep any of them."
    return ""


def nav_words(label):
    """a link button's words with the → that says it goes to another page (H10, R1: "→" navigates, "…" asks first),
    unless they already end in an arrow or name the place as "Settings → …" """
    t = str(label or "")
    return t if not t or t.rstrip().endswith(("→", "↗", "↓", "↑", "›", "…")) or "→" in t else t + " →"


def alert_fix_html(key, msg=None):
    """the small button after an open problem: where it is fixed. A job that stopped on a missing key gets the Keys
    button first: its log only says the same again."""
    _, href, label = alert_fix(key)
    keys = " <a class='btn small' href='/settings?tab=keys'>Save the key on Settings → Keys</a>" \
        if _ERR_UNSET_RX.search(str(msg or "")) else ""
    return keys + (f" <a class='btn small' href='{_e(href)}'>{_e(nav_words(label))}</a>" if href else "")


# Status' Check again on an app that is down: a Run now of the Apps check, and of the config check and Check for edits
# when they failed too (all read-only, each once per RUN_NOW_EVERY); a fixed name, never a job from the request
RECHECK_APPS = "recheck-apps"
# an open problem's own check: its row's Run again runs this job (never the Apps check for every problem)
PROBLEM_JOB = {"verify failed": "verify", "fleet problems": "fleet", APP_DOWN_ALERT: "fleet", "drift found": "drift", EDITS_ALERT: "drift"}
# a problem that is its job's failure said in more words: Status shows one row for both
PROBLEM_OF_JOB = {"queue clean safety stop": "queue-clean", "fleet problems": "fleet"}
RUN_AGAIN_WORDS = {"verify": "Check config again", "fleet": "Check apps again", "drift": "Check for edits again",
                   "plex-check": "Check Plex again"}
# a job whose errors are about one app: its error gets that app's "Check its address · its key" line
JOB_ERROR_APP = {"plex-check": "plex", "plex-snapshot": "plex", "leaving-soon": "plex", "plex-addedat": "plex",
                 "queue-clean": "qbit", "torrent-audit": "qbit", "mover-pause": "qbit", "requests-audit": "seerr",
                 "sub-audit": "bazarr"}


# the download clients a job's error may be about, by the name its line uses ("STOP: Transmission not read: …")
JOB_ERROR_CLIENTS = {"torrent-audit": ("qbit", "transmission", "deluge", "rtorrent"), "usenet-audit": ("sab", "nzbget")}


def job_error_app(job, msg=""):
    """the app whose card a job's error links to: JOB_ERROR_APP's, except Leaving Soon's when its error names Jellyfin
    or Emby (its library uses that server, not Plex), and the torrent and Usenet audits' the client their error names
    first (Transmission's, not qBittorrent's)"""
    if job == "leaving-soon":
        for k in arrtool.MS_KINDS:
            if re.search(rf"\b{arrtool.MS_LABEL[k]}\b", str(msg or "")):
                return k
    if job in JOB_ERROR_CLIENTS:
        t = str(msg or "")
        named = [(m.start(), k) for k in JOB_ERROR_CLIENTS[job]
                 for m in [re.search(rf"\b{re.escape(_app_word(k) or k)}\b", t, re.I)] if m]
        if named:
            return min(named)[1]
    return JOB_ERROR_APP.get(job)


_URLOPEN_RX = re.compile(r"<urlopen error (?:\[Errno -?\d{1,5}\] )?([^<>]{1,200})>")
_HTTP_ERR_RX = re.compile(r"HTTP Error (\d{3}): ([A-Za-z ]{1,40})")
# "audit exited with code 2: " and "The upgrade search exited with code 2: ": the lead of a stored job error
_EXITED_RX = re.compile(r"^(?:[a-z0-9-]{1,40}|The [A-Za-z ]{1,40}) exited with code -?\d{1,4}: ")
_LEAD_RX = re.compile(r"^(?:ABORT|ERROR|error|Error):\s*")
# a Python exception by name, dotted or not ("KeyError: ", "json.decoder.JSONDecodeError: "), on any line
_PY_BUG_RX = re.compile(r"Traceback \(most recent call last\)|^(?:[a-z_][\w]{0,40}\.){0,4}(?:[A-Z][A-Za-z]{2,40}"
                        r"(?:Error|Exception)|KeyError|IndexError|TypeError|AttributeError|NameError|ValueError): ",
                        re.M)
# not a bug: an OS error, an HTTP status, or an exception that means an app, a disk or a client (arrtool's own
# QbitError / TorrentClientError say a torrent client refused or didn't answer)
_NOT_BUG_RX = re.compile(r"\[Errno -?\d{1,5}\]|\bHTTP (?:Error )?\d{3}\b|\b(?:OSError|PermissionError|"
                         r"FileNotFoundError|IsADirectoryError|NotADirectoryError|TimeoutError|ConnectionError|"
                         r"ConnectionRefusedError|ConnectionResetError|ConnectionAbortedError|BrokenPipeError|"
                         r"JSONDecodeError|QbitError|TorrentClientError|URLError|HTTPError|IncompleteRead|"
                         r"RemoteDisconnected|SSLError|SSLCertVerificationError|BlockingIOError)\b")
# arrtool's last line for an uncaught exception (its traceback is above it)
_CRASHED_RX = re.compile(r"^\s*CRASHED\b", re.M)


_VERIFY_FAIL_RX = re.compile(r"^\s*FAIL\s+([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): ")


# arrtool verify's "radarr: live differs from desired (48 change(s)); run plan + apply first": the plan isn't applied
_NOT_APPLIED_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): live differs from desired \((\d+) change\(s\)\)")
def not_applied_fix():
    """what to do about a library that doesn't match the plan. 1.1.6 (S3-1): "press Apply…" only while there is a plan
    Apply would take"""
    return (("Review the plan on <a href='/changes#summary'>Changes</a> and press Apply…" if PLAN_READY_FN() else
             "Run plan on <a href='/changes#plan'>Changes</a>, then press Apply…")
            + ": the config check passes once Radarr and Sonarr match it.")


# verify_reason's short form for three or more libraries out of step: "the plan isn't applied yet in a (1), b (3)"
NOT_APPLIED_MANY = "the plan isn't applied yet in "


def not_applied_words(m, more=False):
    """a library whose arr doesn't match the plan yet, in words; more: the check found more than this ("…, and more"
    inside the one bracket)"""
    return (f"{m.group(1)} doesn't match the plan yet ({plural(int(m.group(2)), 'change')} not applied"
            + (", and more)" if more else ")"))


# arrtool verify's "??" line of a library it had no title to test with: nothing scored wrong there
_NO_TITLE_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): no plain library title to test with "
                          r"\(\d+ (movie|series) in the library\)")
NO_TITLE_WORDS = "has a plain title to test with"
NO_TITLE_FIX = ("The check builds release names from one title of yours, made of plain English letters and spaces. Add one "
                "to that library (unmonitored is fine), then <a href='/system/tasks#job-verify'>check config again</a>.")


def verify_reason(lines, summ):
    """a failed config check in words: "sonarr: 1 test release didn't score as expected" from its FAIL lines, for
    the bare "VERIFY FAILED - the sweep is locked." (jargon, and it names nothing)"""
    t = str(summ or "").strip().rstrip(".")
    if t and not t.startswith("VERIFY FAILED"):
        return t
    libs, other, nap_libs = collections.Counter(), [], {}
    for x in lines or []:
        m = _NO_TITLE_RX.match(re.sub(r"^\s*\?\?\s+", "", str(x)))
        if m:
            other.append(f"{m.group(1)}: no {m.group(2)} {NO_TITLE_WORDS}")
            continue
        m = re.match(r"^\s*FAIL\s+(\S.*)$", str(x))
        if not m:
            continue
        body, lib = m.group(1).strip(), _VERIFY_FAIL_RX.match(str(x))
        nap = _NOT_APPLIED_RX.match(body)
        if nap:                                      # the plan was never applied: not a format edited in the arr
            nap_libs.setdefault(nap.group(1), int(nap.group(2)))
        elif lib and not body.endswith(": configured but not reachable"):
            libs[lib.group(1)] += 1                  # a test release (or the size guard's) that scored wrong
        elif body not in other:
            other.append(body.replace(": configured but not reachable", ": not reachable"))   # said as it is
    if len(nap_libs) > 2:
        # short, so many libraries fit the alert's 400 characters; the page puts one library per line
        other = [NOT_APPLIED_MANY + ", ".join(f"{n} ({c})" for n, c in sorted(nap_libs.items()))] + other
    else:
        other = [not_applied_words(_NOT_APPLIED_RX.match(f"{n}: live differs from desired ({c} change(s))"))
                 for n, c in sorted(nap_libs.items())] + other
    if len(libs) > 2:
        # short, so many libraries fit the alert's 400 characters; the page puts one library per line
        said = other[:4] + ["test releases didn't score as expected in " + ", ".join(
            f"{n} ({c})" for n, c in sorted(libs.items()))]
    else:
        said = other[:4] + [f"{n}: {plural(c, 'test release')} didn't score as expected" for n, c in sorted(libs.items())]
    why = re.search(r"\bWhy: (.+)$", t)
    if not said and why:
        # only the summary line: arrtool puts its first reason there
        w = why.group(1).strip()
        nap = _NOT_APPLIED_RX.match(w)
        if nap:
            # review 6 (F2 12): one bracket, never "(1 change not applied) (and more)" (verify_groups reads both)
            return not_applied_words(nap, more=bool(re.search(r"\(and \d+ more\)$", w)))
        nt = _NO_TITLE_RX.match(w)
        if nt:
            return f"{nt.group(1)}: no {nt.group(2)} {NO_TITLE_WORDS}" + (" (and more)" if "more)" in w else "")
        lib = re.match(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): (?!configured but not reachable)", w)
        return (f"{lib.group(1)}: a test release didn't score as expected" + (" (and more)" if "more)" in w else "")
                if lib else w.replace(": configured but not reachable", ": not reachable"))
    if not said:
        # never a made-up cause: a bare VERIFY FAILED with nothing to go on points at its log
        return "it gave no reason (the Config check log on Tasks says more)" if t else "it didn't finish"
    return "; ".join(said)


_STRIKE_RX = re.compile(r"strike (\d{1,3}) of (\d{1,3})")


def _strikes_out(r):
    """a queued download at its last strike ("strike 3 of 3")"""
    m = _STRIKE_RX.search(str(r.get("waiting") or r.get("detail") or ""))
    return bool(m) and int(m.group(1)) >= int(m.group(2)) > 0


def plain_error(text):
    """an error as the owner reads it: no "audit exited with code 2:" or "ABORT:" prefix, and urllib's
    "<urlopen error [Errno 111] Connection refused>" as "connection refused" (an OS error in words, friendly_error)"""
    return friendly_error(_clean_error(text))


def looks_like_bug(text):
    """a Python exception, not an app that is down, a refused key, a full disk or a permission: nothing the owner can
    fix in a setting. arrtool's CRASHED line is one"""
    raw = str(text or "")
    if _NOT_BUG_RX.search(raw):
        return False
    if _CRASHED_RX.search(raw):
        return True
    t = plain_error(raw)
    return bool(_PY_BUG_RX.search(raw) or _PY_BUG_RX.search(t)) and not (
        _ERR_DOWN_RX.search(t) or _ERR_KEY_RX.search(t) or _NOT_BUG_RX.search(t))


def problem_job(key):
    """the read-only job (RUN_NOW) whose next good run clears this problem, or None"""
    k = str(key or "")
    m = _ALERT_JOB_RX.match(k)
    job = m.group(1) if m else PROBLEM_JOB.get(k)
    return job if job in RUN_NOW else None


def applied_alert_title(key, msg):
    """1.1.3 (H-03): the row title of a config check that failed right after an Apply that worked, or (1.1.6) of an
    update's changes, naming the version; else "" """
    if key == UPDATE_ALERT:
        m = UPDATE_WAITING_RX.search(str(msg or ""))
        return f"Optimizearr {m.group(1)} has changes to apply" if m else ""
    t = str(msg or "") if key == "verify failed" else ""
    return ("Config check not finished" if t.startswith(APPLIED_DOWN_LEAD) else
            "Applied, but the config check failed" if t.startswith(APPLIED_CHECK_LEAD) else "")


def problem_words(key, msg):
    """an open problem's message as ErrorWords (error_words), the same on Status and To fix
    (Broken now): a failed config check as verify_reason's words; a job's error with its app's links; a bug says so"""
    k = str(key or "")
    m = _ALERT_JOB_RX.match(k)
    app = job_error_app(m.group(1), msg) if m else None
    text = str(msg or "")
    if k == "fleet problems" or (m and m.group(1) == "fleet"):
        text = re.sub(r"^fleet exited with code \d+:\s*", "", text)
        if _FLEET_SUM_RX.match(text.strip()):
            # the row is headed "Apps check failed": its count in words, the FLEET line itself as the exact error
            said = re.sub(r"^Apps check: ", "", fleet_alert_words(text))
            return ErrorWords("said", said[:1].upper() + said[1:], "", "", text.strip())
    if k == UPDATE_ALERT:
        # the row's title names the version; both locks and the first step are said here
        m_ = UPDATE_WAITING_RX.search(text)
        said = (f"{m_.group(2)} in {m_.group(3)}. " if m_ else "") + \
            "They came with the update: nobody edited Radarr or Sonarr. " + UPDATE_LOCKED[:-1]
        return ErrorWords("said", said, ".", _e(update_first_step()).replace(
            "on Changes", "on <a href='/changes#plan'>Changes</a>", 1), "")
    if k == APP_DOWN_ALERT:
        # "can't be read": it runs, and the text says what is wrong (a refused key, a login page)
        return ErrorWords("said", text.rstrip("."), ".", "" if "can't be read" in text else "Check that it is running.", "")
    if k == EDITS_ALERT:
        return ErrorWords("said", text.rstrip("."), ".", _e(ALERT_DO["drift found"]), "")
    if k == "verify failed" and text.startswith(APPLIED_DOWN_LEAD):
        # the changes are in: only the check is left, so its button is Check config again, never Run plan again
        said, _, wait = text.partition(" (not responding). ")
        return ErrorWords("said", said, ". " + wait, "Check that it is running and answering, then check config "
                                                    "again.", "")
    if k == "verify failed" and text.startswith(APPLIED_CHECK_LEAD):
        text = text[len(APPLIED_CHECK_LEAD):].lstrip(": ")      # the row's title says it was applied
    if k == "verify failed":
        text = plain_error(text)
        text = re.sub(r"^(?:Nightly verify|Verify after Apply from the page|Config check(?: after Apply)?) failed: ",
                      "", text)
        text = re.sub(r"\.?\s*The upgrade search (?:stays stopped|waits until it passes)\.?$", "", text)
        text = verify_reason([], text.rstrip(" .")) + ". The upgrade search waits until it passes."
    if k == "apply from the page failed":
        text = re.sub(r"^(?:apply failed|APPLY FAILED):\s*", "", text.strip(), flags=re.I)
    qstop = k == "queue clean safety stop"
    if qstop:
        text = queue_stop_page_words(text)
    ew = queue_stop_ew(text) if qstop else error_words(text, app)
    if k == "apply from the page failed":
        # its button is Run plan again, so the words end there too, not on "check again" (as on Status)
        ew = ew._replace(tail=ew.tail.replace("then check again.", "then run plan again."))
    if ew.kind == "bug" and not m:
        # only a job's own run is "a bug in Optimizearr"; another alert's words are said as they are
        ew = ew._replace(kind="unknown", head="Something went wrong", tail=". The exact error is below.",
                         fix=f"If it repeats, <a href='{SUPPORT_HREF}'>download the support bundle</a> (System → "
                             "About) and open an issue.")
    if k == "state not writable":
        # the exact error is the failed write itself ("can't write /config/state/x (Errno 30: …)"), not the advice
        # the alert adds after it: short, so one line as on every other Broken now row, not a fold (M11)
        ew = ew._replace(detail=re.sub(r"\. Free space on the disk that holds /config.*\Z", ".", str(ew.detail or ""),
                                       flags=re.S))
        if ew.kind == "disk":
            # review 7 (3): which disk, since the sidebar's free space is the media disk's
            ew = ew._replace(fix="This is the disk your /config folder is on, not your media disk. Free some space "
                                 "on it (or fix its permissions), then try again.")
    if k == "verify failed" and ("doesn't match the plan yet" in text or NOT_APPLIED_MANY in text) \
            and ew.kind == "said":
        ew = ew._replace(fix=not_applied_fix())
    elif k == "verify failed" and "didn't score as expected" in text and ew.kind == "said":
        ew = ew._replace(fix="Usually a format or score was edited in Radarr/Sonarr: <a href='/system/tasks#job-drift'>"
                             "Check for edits</a>, then <a href='/changes#plan'>Run plan and Apply</a> puts it back.")
    if k == "verify failed" and NO_TITLE_WORDS in text and ew.kind == "said":
        ew = ew._replace(fix=" ".join(x for x in (ew.fix, NO_TITLE_FIX) if x))
    return ew


def alert_place(key, ew, href, label):
    """the place an alert is fixed, the same on Status and To fix (round 26, R2). Review 7 (3): a full disk under
    "state not writable" goes to About, which names the State folder, not to Storage: Storage is about the media
    folders and shows their free space, so it read as "plenty of space" for a disk it doesn't show"""
    if key == "state not writable":
        return "/system/about", "About"
    return href, label


# the words not_applied_words writes; " (and more)" after the bracket is how a saved alert from before review 6 says it
_NAP_ONE_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}) doesn't match the plan yet \((\d+ changes?) not applied"
                         r"(, and more\)|\) \(and more\)|\))\Z")
_SCORE_ONE_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): (\d+ test releases?) didn't score as expected\Z")
_LIB_COUNTS_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}) \((\d+)\)")
VERIFY_WAITS = "The upgrade search waits until it passes."


def lib_lines_html(rows):
    """[(library, what)] as one line each, the library as a chip (the summary card's names), never one sentence"""
    return "".join(f"<span class=vrow><span class=chip>{_e(n)}</span> <span>{_e(w)}</span></span>" for n, w in rows)


def verify_groups(said):
    """verify_reason's words (with or without "The upgrade search waits …") -> (out of step [(library, "N changes
    not applied")], scored wrong [(library, "N test releases")], anything else [sentence])"""
    said = str(said or "").strip()
    if said.endswith(" " + VERIFY_WAITS):
        said = said[:-len(VERIFY_WAITS) - 1]
    nap, score, other = [], [], []
    for r in [x.strip() for x in said.rstrip(".").split("; ") if x.strip()]:
        one, sc = _NAP_ONE_RX.match(r), _SCORE_ONE_RX.match(r)
        if one:
            nap.append((one.group(1), one.group(2) + " not applied" + (", and more" if one.group(3) != ")" else "")))
        elif r.startswith(NOT_APPLIED_MANY):
            nap += [(n, plural(int(c), "change") + " not applied")
                    for n, c in _LIB_COUNTS_RX.findall(r[len(NOT_APPLIED_MANY):])]
        elif sc:
            score.append((sc.group(1), sc.group(2)))
        elif r.startswith("test releases didn't score as expected in "):
            score += [(n, plural(int(c), "test release")) for n, c in _LIB_COUNTS_RX.findall(r)]
        else:
            other.append(r)
    return nap, score, other


def verify_lines(said):
    """a failed config check for a To fix row: one line a library ([] when it names no library: its one sentence
    then)"""
    nap, score, other = verify_groups(said)
    if not nap and len(score) < 2:
        return []
    return ([f"{n} doesn't match the plan yet: {w}." for n, w in nap]
            + [f"{n}: {w} scored wrong." for n, w in score] + [sc_line(r) for r in other] + [VERIFY_WAITS])


def verify_list_html(ew):
    """a failed config check that names libraries (verify_reason), one library a line under what is wrong with them:
    the libraries out of step with the plan, then those whose test releases scored wrong, then anything else, each
    on its own line; "The upgrade search waits" and the fix after them, each on its own line. "" when it names no
    library (one plain sentence then)"""
    nap, score, other = verify_groups(ew.said)
    if not nap and len(score) < 2:
        return ""
    out = ""
    if nap:
        out += (f"<span class=vhead>{'These libraries don' if len(nap) > 1 else 'This library doesn'}'t match the "
                f"plan yet:</span><span class=vlist>{lib_lines_html(nap)}</span>")
    if score:
        out += ("<span class=vhead>Test releases that didn't score as expected:</span>"
                f"<span class=vlist>{lib_lines_html([(n, c + ' scored wrong') for n, c in score])}</span>")
    out += "".join(f"<span class=vlast>{_e(sc_line(r))}</span>" for r in other)
    return (out + f"<span class=vlast>{VERIFY_WAITS}</span>"
            + (f"<span class=fixline>{ew.fix}</span>" if ew.fix else "") + error_detail_html(ew.detail))


_QSTOP_SAID_RX = re.compile(r"(\d+) of ([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})'s downloads at once \(the limit is (\d+)\)\Z")
_DISK_LEFT_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): (about \d+ days? left)\Z")
DISK_PACE = "at the last 30 days' rate"
_DISK_PACE_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): (about \d+ days? left (?:at the last 30 days' rate|"
                           r"at this rate|at the pace (?:before|since) free space jumped)"
                           r"(?: \(early estimate, from \d+ nights?\))?|[\d.,]+\s[KMGT]?B free, nearly full)\Z")
DISK_NAMES_RX = re.compile(r"(?:^|; )([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}): (?:about \d+ days? left|[\d.,]+\s[KMGT]?B free)")
_DISK_JUMP_RX = re.compile(r"\. ([^.;]+(?:\.[^.; ]+)*: free space jumped (?:up )?lately, [^.]*\.)")


def problem_lines(key, ew, msg):
    """an open problem whose words are a list (one library or one thing each) as (lead, [lines]), each line
    (name, words) with name None for a line with no library; ("", []) for a problem said in one sentence. Status →
    Broken now and To fix → Broken now show the lines one a line, never joined into one sentence"""
    k = str(key or "")
    if k == "apply from the page failed":
        found = apply_check_items(re.sub(r"^(?:apply failed|APPLY FAILED):\s*", "", str(msg or "").strip(), flags=re.I))
        if found:
            return (f"Applied, but a check after it found {plural(len(found), 'thing')}:",
                    [(None, x if x[-1:] in ".!?:" else x + ".") for x in found])
    if k == "queue clean safety stop":
        m = re.match(r"It wanted to remove (.+?)\. Nothing was removed there\.", queue_stop_page_words(msg))
        parts = [_QSTOP_SAID_RX.match(x.strip()) for x in m.group(1).split("; ")] if m else []
        if len(parts) > 1 and all(parts):
            return ("It wanted to remove more downloads at once than the limit allows. Nothing was removed there:",
                    [(x.group(2), f"{plural(int(x.group(1)), 'download')} (the limit is {x.group(3)})")
                     for x in parts])
    if k == "disk running out":
        # 1.1.3 (SAME-2): each library with its own pace, then what the text says of a jump in free space
        note = _DISK_JUMP_RX.search(str(msg or ""))
        note = [(None, note.group(1))] if note else []
        parts = [_DISK_PACE_RX.match(x.strip()) for x in 
                 re.split(r" \(a straight line;|\. Free some space", str(msg or ""))[0].split("; ")]
        if len(parts) > 1 and all(parts):
            return "Running out of space:", [(m.group(1), m.group(2)) for m in parts] + note
        # an alert opened before 1.1.3's new text: one pace for all
        head, sep, rest = str(msg or "").partition(" at the last 30 days' rate")
        parts = [_DISK_LEFT_RX.match(x.strip()) for x in head.split("; ")]
        if sep and len(parts) > 1 and all(parts):
            return ("Running out of space:" if note else "Running out at the last 30 days' rate:",
                    [(m.group(1), m.group(2)) for m in parts] + note)
    return "", []


def problem_lines_html(lead, lines):
    """problem_lines as html: the lead, then each line on its own (a library as a chip)"""
    return (f"<span class=vhead>{_e(lead)}</span>" if lead else "") + "<span class=vlist>" + "".join(
        f"<span class=vrow><span class=chip>{_e(n)}</span> <span>{_e(w)}</span></span>" if n else
        f"<span class=vrow><span>{_e(w)}</span></span>" for n, w in lines) + "</span>"


def problem_html(key, msg, back="/"):
    """an open problem's message and buttons, the same on Status → Broken now and To fix → Broken now
    (problem_words): the error in plain words with its "check its address / key" line, a hint when it is a bug, the
    exact error after them, Run again (its own job: Check config again for the config check, Re-check apps for the
    Apps check) and the page where it is fixed"""
    k = str(key or "")
    job = problem_job(k)
    ew = problem_words(k, msg)
    body = error_html(ew)
    if k == "verify failed" and ew.kind == "said":
        body = verify_list_html(ew) or body
    lead, lines = problem_lines(k, ew, msg)
    if lines:
        fix = ew.fix if ew.kind == "said" and ew.fix else _e(ALERT_DO.get(k, ""))
        body = (problem_lines_html(lead, lines) + (f"<span class=fixline>{fix}</span>" if fix else "")
                + error_detail_html(ew.detail if k != "apply from the page failed" else ""))
    _, href, label = alert_fix(k)
    href, label = alert_place(k, ew, href, label)
    j = JOB_INFO_FN(job) if job else None
    btn = run_now_cell(job, j, back, RUN_AGAIN_WORDS.get(job, "Run again"), "small") if j else ""
    if j and (j.get("running") or j.get("queued")):
        btn = f"<span class='pill p-run'>{'running now' if j.get('running') else 'queued'}</span>"
    elif not btn:
        rk = problem_recheck_kind(k, msg, ew)
        if rk:
            # 1.1.2 (72): a writer job (no Run again) that couldn't reach its client: a read-only connection test
            body += problem_recheck_html(k, rk)
            btn = post_form(PROBLEM_RECHECK_POST, {"key": k, "back": recheck_back(back)}, "Check again", "small q",
                            aria=f"Check again whether {_app_word(rk) or rk} answers")
    if k == UPDATE_ALERT and not PLAN_READY_FN():
        btn = post_form("/changes/plan", {}, "Run plan", "small")
    link = f"<a class='btn small' href='{_e(href)}'>{_e(nav_words(label))}</a>" if href else ""
    return body, btn + link


# 1.1.2 (72): Broken now's Check again on a failed job whose client wasn't reached and that has no Run again (a held
# writer: qbit-signals, mover-pause …). It runs arrtool test-client KIND (one read-only call, the Settings card's
# Test), never the job and never a write; the row then says the client answers again, and clears at the job's next run
PROBLEM_RECHECK_POST = "/problem/check-again"
RECHECK_EVERY = 15                     # seconds between two Check again presses of one row
RECHECK_ERROR_KINDS = ("down", "timeout", "starting", "dns")
PROBLEM_RECHECK_FN = lambda key: None  # noqa: E731  the running Service's problem_recheck_result(key)


def recheck_back(b):
    """where Check again comes back to: Status ("/") or a To fix page hide_back accepts"""
    return "/" if str(b or "") == "/" else hide_back(b)


def problem_recheck_kind(key, msg, ew=None):
    """the download client a failed job's Broken now row can test again: the job has no Run again (not in RUN_NOW),
    it needs a client the Test button can read, its error says that client couldn't be reached, and the error names
    it (or the job needs only that one) -> its kind, else None"""
    m = _ALERT_JOB_RX.match(str(key or ""))
    if not m or m.group(1) in RUN_NOW:
        return None
    kinds = [k for k in JOB_NEEDS.get(m.group(1), ()) if k in CLIENT_ROW_TEST_KINDS]
    if not kinds:
        return None
    ew = ew or problem_words(key, msg)
    if ew.kind not in RECHECK_ERROR_KINDS:
        return None
    t = str(msg or "")
    named = [(mm.start(), k) for k in kinds
             for mm in [re.search(rf"\b{re.escape(_app_word(k) or k)}\b", t, re.I)] if mm]
    return min(named)[1] if named else kinds[0] if len(kinds) == 1 else None


def problem_recheck_html(key, kind):
    """the last Check again's answer on a Broken now row, while it is newer than the job's last run: "" when none"""
    try:
        r = PROBLEM_RECHECK_FN(key)
    except Exception:                    # noqa: BLE001  the row still shows without it
        r = None
    if not isinstance(r, dict):
        return ""
    name = _app_word(kind) or kind
    when = when_text(r.get("at"))                        # html: escaped by when_text
    if r.get("ok"):
        nxt = r.get("next")
        return (f"<span class='fixline ok'>{_e(name)} answers again (checked {when}). This row clears at the "
                f"job's next run{' (' + when_text(nxt, future=True) + ')' if nxt else ''}.</span>")
    return (f"<span class='fixline'>Still not answering (checked {when})"
            + (f": {_e(str(r.get('words') or '')[:300])}" if r.get("words") else ".") + "</span>")


# a report's lists of libraries it couldn't read: a library taken out of the config since then is no longer said
REPORT_LIB_LISTS = ("unreachable", "unreachable_ro", "not_read")
REPORT_LIB_MAPS = ("connect_errors", "unread")


def current_libs_only(rep, cfg, kind=None):
    """a stored report as the current config reads it: the libraries it couldn't reach or read, only those the
    config still has (a library the config doesn't list but discovery found keeps its Apps row: that isn't a list
    of failures). A removed library counts as resolved, so a Setup
    step, Status, To fix or Apps never names it after Remove…. The report file itself is left as it is"""
    insts = (cfg or {}).get("instances") if isinstance(cfg, dict) else None
    if not isinstance(rep, dict) or not isinstance(insts, dict):
        return rep
    have = set(insts)
    out = dict(rep)
    for k in REPORT_LIB_LISTS:
        if isinstance(out.get(k), list):
            out[k] = [x for x in out[k] if not isinstance(x, str) or x in have]
    for k in REPORT_LIB_MAPS:
        if isinstance(out.get(k), dict):
            out[k] = {n: v for n, v in out[k].items() if n in have}
    if kind == "fleet":
        out = fleet_archived_apart(out, insts)
    return out


def fleet_archived_apart(rep, insts):
    """the app check with the config's old copies (is_archived) taken out of what it reports, into rep["archived"]:
    {name: {"down": the check could not read it, "why": its error}}. An old copy kept for reference is never a
    problem to look at (Apps, Status, the sidebar, To fix); Apps lists them in one fold, with Stop checking…"""
    old = {n for n, c in insts.items() if isinstance(c, dict) and is_archived(n, {n: c})}
    # a Lidarr, Readarr or Whisparr discovery found in an archived folder (the name test arrtool uses): an old copy
    # too, never a live app (a report from before arrtool left them out)
    insts_r0 = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
    old |= {n for n, v in insts_r0.items() if n not in insts and isinstance(v, dict)
            and v.get("app") not in ("radarr", "sonarr") and arrtool._archived_folder(n)}
    if not old:
        return rep
    out = dict(rep)
    down = set(str(x) for x in out.get("unreachable") or [] if str(x) in old)
    errs = out.get("connect_errors") if isinstance(out.get("connect_errors"), dict) else {}
    arch = {}
    insts_r = out.get("instances") if isinstance(out.get("instances"), dict) else {}
    for n in sorted(old):
        r = insts_r.get(n) if isinstance(insts_r.get(n), dict) else {}
        f_down = [f for f in r.get("findings") or [] if isinstance(f, dict) and f.get("check") == "unreachable"]
        if n not in down and not f_down and n not in insts_r:
            continue
        why = errs.get(n) or (f_down[0].get("msg") if f_down else "")
        arch[n] = {"down": n in down or bool(f_down), "why": str(why or "")}
    out["archived"] = arch
    out["unreachable"] = [x for x in out.get("unreachable") or [] if str(x) not in old]
    if insts_r:
        out["instances"] = {n: v for n, v in insts_r.items() if n not in old}
    return out


def unreachable_links(names, errors=None):
    """"Not reachable: radarr-4k (address · key)": each library's row on Settings → Libraries and its key's row on
    Keys, so the owner can check both; names checked as library names (never a link from anything else). errors (the
    fleet report's connect_errors): why each wasn't reached, so a refused key says "check the key", not the address"""
    out = []
    errors = errors if isinstance(errors, dict) else {}
    for n in list(names or [])[:20]:
        n = str(n)
        if not _LIB_ANCHOR_RX.match(n):
            out.append(_e(n))
            continue
        if errors.get(n):
            # the error in words, the exact error under it (a block: never inside brackets, which would leave a
            # stray ")" on a line of its own); a class that doesn't name the library gets its name first
            ew = error_words(errors[n], lib=n)
            out.append(error_html(ew, strong=True) if ew.kind in ERROR_WORDS else
                       f"<b>{_e(n)}</b>: {error_html(ew)}")
            continue
        try:
            env = KEY_ENV_FN("arr", n)
        except Exception:
            env = None
        env = env if isinstance(env, str) and _ENV_ANCHOR_RX.match(env) else None
        out.append(f"{_e(n)} <span class=mut>(<a href='/settings?tab=libraries#lib-{_e(n)}'>check its address</a> · "
                   f"<a href='/settings?tab=keys{'#key-' + _e(env) if env else ''}'>key</a>)</span>")
    return ", ".join(out)


# an integration page that has nothing to show because its block is missing: the block to paste, from the shipped
# examples (read at render time, so they never drift), and where its key goes
SETUP_SNIPPETS = {"plex": ("instances.example.json", "_plex_example"),
                  "jellyfin": ("examples/media-servers.json", "jellyfin"),
                  "emby": ("examples/media-servers.json", "emby"),
                  "qbit": ("instances.example.json", "_qbit_example"),
                  "transmission": ("instances.example.json", "_transmission_example"),
                  "deluge": ("instances.example.json", "_deluge_example"),
                  "rtorrent": ("instances.example.json", "_rtorrent_example"),
                  "nzbget": ("instances.example.json", "_nzbget_example"),
                  "sab": ("instances.example.json", "_sab_example"),
                  "seerr": ("instances.example.json", "_seerr_example"),
                  "bazarr": ("instances.example.json", "_bazarr_example"),
                  "storage": ("instances.example.json", "_storage_example"),
                  # the example's own leaving_soon block (off, delete off): the one place its keys are kept
                  "leaving_soon": ("instances.example.json", "leaving_soon")}


SETUP_NAMES = {"plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby", "qbit": "qBittorrent", "sab": "SABnzbd",
               "transmission": "Transmission", "deluge": "Deluge", "rtorrent": "rTorrent", "nzbget": "NZBGet",
               "seerr": "Seerr", "bazarr": "Bazarr", "storage": "storage", "leaving_soon": "Leaving Soon"}


def setup_link_html(kind):
    """the one line that says where an integration is set up with a form (its Settings card, as a link), or '' for
    one with no form. It needs no file: setup_snippet adds the config block under it when the example is there, and
    a page whose snippet is '' (the example missing) shows this line on its own"""
    name = SETUP_NAMES.get(kind, kind)
    if kind == "storage":
        # its one needed field is a form on Settings → General; the rest of the block stays in the file
        return (f"<p>Set the folders on <a href='{FOLDERS_HREF}'>Settings → General → Folders</a>: a form, no file "
                "to edit.</p>")
    if kind in INTEGRATION_RULES:
        # a Rules card has no key: its libraries (and Leaving Soon's media server per library) are on the card
        return (f"<p>Set up {_e(name)} on <a href='/settings?tab=rules&amp;open={_e(kind)}#int-{_e(kind)}'>Settings "
                f"→ Rules → {_e(name)}</a>: a form, no file to edit.</p>")
    if kind in INTEGRATION_ORDER:
        return (f"<p>Set up {_e(name)} on <a href='/settings?tab=integrations&amp;open={_e(kind)}#int-{_e(kind)}'>"
                f"Settings → Integrations → {_e(name)}</a>: a form, no file to edit. Its key or password is saved on "
                "<a href='/settings?tab=keys'>Settings → Keys</a>.</p>")
    return ""


def setup_snippet(kind):
    """<details> with the minimal config block for one integration ("_" notes left out), or "" """
    src = SETUP_SNIPPETS.get(kind)
    if not src:
        return ""
    try:
        with open(os.path.join(HERE, "config", src[0]), encoding="utf-8") as fh:
            blk = json.load(fh, object_pairs_hook=collections.OrderedDict).get(src[1])
    except (OSError, ValueError, AttributeError):
        return ""
    if not isinstance(blk, dict):
        return ""
    # the example's note starts 'Rename to "qbit" …' (an instruction for the file, where the block sits under a
    # disabled name): here the block is shown under its real name already, so that part goes
    about = re.sub(r'^Rename to "[a-z_]+"\s*', "", str(blk.get("_about") or ""))
    if about.lower().startswith("so "):
        # 'Rename to "storage" so storage-audit also …' was one sentence: shown here it starts with what to do
        about = "Add this " + about
    about = about[:1].upper() + about[1:]
    body = collections.OrderedDict((k, v) for k, v in blk.items() if not str(k).startswith("_"))
    text = json.dumps({kind: body}, indent=1)[1:-1].strip()
    name = SETUP_NAMES.get(kind, kind)
    form = setup_link_html(kind)
    return (form + f"<details class=setup><summary>{'Config file details' if form else f'Set up {_e(name)}'}"
            "</summary>" + (f"<p class=mut>{_e(about)}</p>" if about else "") +
            f"<p>To edit the file by hand instead, add this to <code>instances.json</code> (top level, beside "
            f"<code>instances</code>), with your addresses and paths:</p><pre>{_e(text)}</pre>" +
            "<p class=mut>Keys and tokens never go in the file: the block names a variable, and you save its value "
            "under <a href='/settings?tab=keys'>Settings → Keys</a> (its row appears once the block is in), or set it "
            f"on the container. More in <code>config/{_e(src[0])}</code>.</p></details>")


_ALLCLEAR_TICK = ("<svg class=ac viewBox='0 0 24 24' aria-hidden=true><circle cx=12 cy=12 r=10.5 /><path "
                  "d='M7.2 12.4l3.2 3.2 6.4-6.6' pathLength=100 /></svg>")


def all_clear(title, line="", extra="", attrs=""):
    """S3, the all-clear card: a tick that draws itself once, the good news and one line of what you got. line and
    extra are HTML the caller built (escaped there); title is text"""
    return (f"<section class='ok allclear' role=status{attrs}>{_ALLCLEAR_TICK}<div><b class=ach>{_e(title)}</b>"
            + (f"<p>{line}</p>" if line else "") + f"{extra}</div></section>")


def empty_line(text_html, ok=False):
    """1.0.8 (F25): the one empty-state line for a list or a fold with nothing in it: a quiet card with the sentence
    and its next step (a link the caller put in text_html, already escaped); ok: an all-clear (a green dot before
    it). The same class marks the older one-line empties (<p class='mut emptyl'>)"""
    return f"<p class='mut emptyl{' ok' if ok else ''}'>{text_html}</p>"


def empty_icon(back):
    """the sidebar icon of the page an empty state sits on (its back link), for the dashed "not yet" ring"""
    u = str(back or "/").split("?", 1)[0].split("#", 1)[0]
    name = nav_icon(nav_link_of(u) or u)
    return name if name in UI_ICONS else "clock"


REFRESH_MARK = "<span hidden class=refresh15></span>"    # page() reloads a page that carries it every 15 s


def job_busy_line(job, info):
    """'<job> is running now: this page fills in when it finishes' (or queued), with the mark that makes page()
    reload, so the promise comes true without the owner pressing anything"""
    if info.get("running"):
        return (f"<p><span class='pill p-run'>running</span> {_e(job_label(job)[0])} is running now: this page "
                f"fills in when it finishes.{REFRESH_MARK}</p>")
    return (f"<p><span class='pill p-run'>queued</span> {_e(job_label(job)[0])} runs as soon as the job before it "
            f"ends: this page fills in when it finishes.{REFRESH_MARK}</p>")


def empty_state(title, what, job=None, back="/", extra=""):
    """a page with no report yet: what it will show, the job that fills it, when that runs next and a Run now"""
    info = None
    if job:
        try:
            info = JOB_INFO_FN(job)
        except Exception:
            info = None
    out = [f"<section class=empty><span class=eic style='--ic:url(/ui/{_e(empty_icon(back))}.svg)' aria-hidden=true>"
           f"</span><h2>{_e(title)}</h2><p>{_e(what)}</p>"]
    if info:
        if not info.get("enabled"):
            off = f"The {_e(mid_sentence(job_label(job)[0]))} job that fills this page is off."
            on = turn_on_form(job, back)
            out.append(f"<p class=mut>{off} Turn it on under <a href='{schedule_href(job)}'>"
                       "Settings → Schedule</a>.</p>")
            if on and on.startswith("<form"):
                out.append(f"<div class=pline>{on} <span class=mut>saves it as on (a confirm page first, the old config "
                           "kept) and runs it once now. It only reads.</span></div>")
            elif on:                    # staged edits: the button grayed, and why
                out.append(on)
        elif info.get("running") or info.get("queued"):
            out.append(job_busy_line(job, info))
        else:
            nx = info.get("next")
            if info.get("rc") not in (None, 0) and not info.get("key_fixed"):
                # it ran and failed: say why and where it is fixed, not "next run in 6 h" as if nothing happened
                ew = last_run_words(job, info)
                out.append("<div class='bad errbox'>The last run failed: " + error_html(ew._replace(
                    head=said_mid(ew.head))) +
                           ("" if info.get("summary") else
                            f" <a href='/system/logs?job={_e(job)}'>Its log</a>") + "</div>")
            out.append(f"<p class=mut>The {_e(job_label(job)[0])} fills this page" +
                       (f". Its next run is {when_text(nx, local_dt(info.get('now')), future=True)}" if nx else "") + ".</p>")
            if info.get("run_now"):
                wait = _int(info.get("run_now_wait"))
                out.append(f"<p>{run_now_wait_html(wait)}</p>" if wait > 0
                           else post_form("/jobs/run", {"job": job, "back": back}, "Run now"))
    out.append(extra + "</section>")
    return "".join(out)


def post_form(action, fields, label, cls="", aria=None):
    """a one-button POST form; cls (small, pri, del) goes on the button; aria: its name for a screen reader when the
    words alone don't say what it acts on"""
    hidden = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(v)}'>" for k, v in fields.items())
    bc = f" class='{_e(cls)}'" if cls else ""
    ar = f" aria-label='{_e(aria)}'" if aria else ""
    return (f"<form class=inline method=post action='{_e(action)}'>{hidden}<button{bc}{ar}>{_e(label)}</button>"
            "</form>")


# one line on what each per-title choice does (the title page, under its buttons)
VARIANT_DOES = {"Keep": "Keep this copy: after you Apply it on Changes, this copy is no longer replaced.",
                "Efficient": "Efficient: this title prefers smaller files."}


def small_files_skip(n, libs):
    """1.2.7: the per-title choices library n is not offered: Efficient in a "Smallest files" library, where its upgrades
    stop earlier than the library's own, so it can keep a bigger file"""
    inst = (libs or {}).get(n)
    return ("Efficient",) if isinstance(inst, dict) and inst.get("small_files") is True else ()


def overlay_buttons(ov, instance, item=None, title="", year=None, back=None, only=None, current=(), staged=(),
                    short=False, skip=()):
    """"Stage: Keep this copy" / "Stage: Efficient (prefer smaller)" for a title, where that library takes them (ov: overlay_choices).
    The page resolves the TVDB/TMDB id itself when the form comes back; these fields only name the title.
    only: the one variant a row is about (a watch row's Keep or Efficient), never the other's button. On a title
    page (back): current, the variants already in effect for it (its profile, or its library's overlay list), get no
    button; staged, the ones waiting on Changes, a "waiting on Changes →" pill instead; and one line says what each
    does. short: a list's rows, where one line above says what Efficient does: the button names it only
    ("Stage: Efficient"), so 25 rows don't each repeat "(prefer smaller)" (review 3, B8). skip: choices this library
    isn't offered (small_files_skip); one already in effect or staged still shows its way back"""
    if not ov or instance not in ov:
        return ""
    if only:
        if only not in ov[instance]:
            return ""
        ov = {instance: [only]}
    elif not (back and TITLE_BACK_RX.match(str(back))):
        # a list's rows offer Keep and Efficient only (1.1.1): a style and Standard need to know where the title sits,
        # which its title page does (and To fix's bars offer the styles for ticked rows)
        ov = {instance: [v for v in ov[instance] if v in OVERLAY_VARIANTS and v not in skip]}
        if not ov[instance]:
            return ""
    fields = {"instance": instance, "item": "" if item is None else item, "title": title or "",
              "year": "" if year is None else year}
    if REVIEW_BACK_RX.match(str(back or "")):
        fields["back"] = back                    # a review card: on to the next one
    if back and TITLE_BACK_RX.match(str(back)):
        # from a title page: the button comes back to it with a flash naming what waits on Changes
        fields["back"] = back
        cur, stg = set(current or ()), set(staged or ())
        bits, does = [], []
        # 1.1.1: Standard, the way back to the library's own ladder, for a title in Keep, Efficient or a style
        held_in = cur & set(ov[instance])
        for v in list(ov[instance]) + (["Standard"] if held_in and "Standard" not in cur else []):
            if v in cur or (v in skip and v not in stg):
                continue
            does.append(variant_does(v))
            if v in stg:
                bits.append(f"<a class='pill p-find' href='/changes'>{_e(variant_words(v))}: waiting on "
                            "Changes →</a>")
            else:
                bits.append(post_form("/changes/overlay", dict(fields, variant=v),
                                      f"Stage: {VARIANT_BUTTON.get(v, variant_words(v))}", "small"))
        if not bits:
            return ""
        return ("<div class=ovb>" + " ".join(bits) + "</div>" +
                f"<p class=mut>{_e(' '.join(x for x in does if x))}</p>")
        # what waits on Changes is said once, in the flash the press comes back with
    words = VARIANT_WORDS if short else VARIANT_BUTTON
    return "<div class=ovb>" + " ".join(post_form("/changes/overlay", dict(fields, variant=v),
                                                   f"Stage: {words.get(v, variant_words(v))}", "small",
                                                   aria=f"Stage: {words.get(v, variant_words(v))}: {title}"
                                                   if title else None) for v in ov[instance]) + "</div>"


# a per-title exception as people read it (its value stays the overlay's variant name)
VARIANT_WORDS = {"Keep": "Keep this copy", "Efficient": "Efficient", "Standard": "Standard",
                 "Lossless": "Lossless"}
# the per-title buttons say what Efficient does once; the bulk buttons name it only
VARIANT_BUTTON = {"Keep": "Keep this copy", "Efficient": "Efficient (prefer smaller)",
                  "Standard": "Standard (the library's own ladder)"}


def variant_words(v):
    """a per-title list's name in words: Keep this copy, Efficient, Standard, or (1.1.1) a style of the owner's own,
    named "style Cartoons" """
    v = str(v or "")
    return VARIANT_WORDS.get(v) or f"style {v}"


def variant_does(v):
    """one line on what a per-title choice does (the title page, under its buttons)"""
    if v in VARIANT_DOES:
        return VARIANT_DOES[v]
    if v == "Standard":
        return "Standard: back to the library's own ladder (out of Keep, Efficient or a style)."
    return f"Style {v}: this title is scored by your {v} style (Styles lists what it changes)."


def stage_variants(ov, libraries, only=None):
    """the lists a bulk bar offers for rows of these libraries: Keep and Efficient first, then the libraries' own
    styles in the order the config names them (1.1.1). only: just these"""
    out = []
    for n in libraries or ():
        for v in (ov or {}).get(n) or ():
            if v not in out and (not only or v in only):
                out.append(v)
    return [v for v in OVERLAY_VARIANTS if v in out] + [v for v in out if v not in OVERLAY_VARIANTS]
BULK_MAX = 50                    # titles one "Stage selected as …" may stage at once
BULK_FORM_MAX = 16384            # bytes: the bulk form carries up to BULK_MAX "library|id" pairs
BULK_POST = "/changes/overlay-bulk"


def bulk_cb(fid, ov, instance, item, checked=False, title=None):
    """a row's tick box for "Stage selected as Keep / Efficient": it belongs to the form fid elsewhere on the page
    (the HTML form attribute: no script, no nested forms). Only where the library takes a Keep or Efficient entry and
    the arr's id is known; the page resolves the TVDB/TMDB id itself when the form comes back."""
    if not ov or instance not in ov or isinstance(item, bool) or \
            not re.match(r"^[1-9]\d{0,8}\Z", str(item if item is not None else "")):
        return ""
    return (f"<input type=checkbox form={_e(fid)} name=sel value='{_e(instance)}|{int(item)}' class=bsel "
            f"aria-label='{_e(('Select ' + str(title)[:120]) if title else 'Select')} for staging' "
            f"title='Select for Stage selected as …'{' checked' if checked else ''}>")


def select_all_links(url, on):
    """"Select all on this page" / "Clear" as plain links (?select_all=1 renders every tick box ticked): no script"""
    sep = "&" if "?" in url else "?"
    return (f"<a href='{_e(url)}'>Clear the ticks</a>" if on else
            f"<a href='{_e(url + sep + 'select_all=1')}'>Select all on this page</a>")


# ?select_all=: "1", an area ("language"), or an area and one advice band's key ("language:g1a2b3c4d", N9)
FIX_SELECT_RX = re.compile(r"^[a-z0-9_-]{1,40}(?::g[0-9a-f]{8})?\Z")
BULK_HIDE_POST = "/fix/ignore-bulk"
BULK_HIDE_MAX = 200              # rows one "Hide selected" may hide
BULK_HIDE_DAYS = ("30", "forever")  # the bar's Hide selected for 30 days / for good (N9); the POST takes nothing else
BULK_UNDO_RX = re.compile(r"^[0-9a-f]{16}\Z")      # 1.3.0 (F2-5): a bulk Hide's own Undo (Service.undo_fix_bulk)
BULK_HIDE_FORM_MAX = 96 * 1024   # bytes: up to BULK_HIDE_MAX row ids (each at most 400 characters)


def hide_cb(item_id, checked=False, title=None, stage=False, fid="bhide", no=""):
    """a To fix row's one tick box (its section's form fid, at the end of the section), named after its row for a
    screen reader: for Hide selected, and for Stage selected too when stage (the page finds the row's title from its
    id). no: the bar's buttons this row takes nothing from (BarTakes.box)"""
    what = "Hide or Stage selected" if stage else "Hide selected"
    name = f" aria-label='Select {_e(str(title)[:120])} for {what}'" if title else ""
    return (f"<label class='mut pick' title='Select for {what}'><input type=checkbox form={_e(fid)} name=id "
            f"value='{_e(item_id)}' class=bsel{name}{no}{' checked' if checked else ''}><span class=sr>Select</span>"
            "</label> ")


def hide_form(back, sel_url, select_all, ov=None, stageable=(), hide=True, fid="bhide", area=None, extra="",
              caps=(), stage_note=True, n=0, only=None, part=False, takes=None):
    """one To fix section's bar, the form its tick boxes belong to: Hide selected (this service's own state, like
    Hide) and, where a ticked library takes them, Stage selected as Keep / Efficient (the pending overlay.json, as on
    Upgrades). The POST shape is the same as ever (the ticked ids); a press sends only this section's ticks. caps:
    the extra buttons' [(words, cap)] (fix_bulk_caps), for the bar's caps line. stage_note: the bar says that staging
    changes nothing until Apply (off on the Suggestions tab, whose top line says it already: review 4, B10). n: how
    many rows of the section have a tick box here (review 4, B1: "Select all N in this section" counts what it
    ticks, as a group's "Select these N" does). part: the section shows only some of its rows here (a page of them,
    or a tab's first few): "Select all N on this page", never a whole section's word for a part of it (R2 S05-10). takes: the section's
    BarTakes, once every tick box was asked (which rows each button takes)"""
    vs = stage_variants(ov, stageable, only)
    stage = "".join(stage_button(v, BULK_POST) for v in vs)
    sep = "&" if "?" in sel_url.split("#")[0] else "?"
    base, frag = (sel_url.split("#", 1) + [""])[:2]
    frag = f"#{frag}" if frag else ""
    # the section's name in the link's accessible name (several sections share these words)
    def sec(words):
        return f" aria-label='{words}: {_e(FIX_AREAS.get(area, area))}'" if area else ""
    where_ = "on this page" if part else "in this section"
    sall = f"Select all {n} {where_}" if isinstance(n, int) and n > 1 else f"Select all {where_}"
    sel = (f"<a href='{_e(base + frag)}'{sec('Clear the ticks')}>Clear the ticks</a>" if select_all else
           f"<a href='{_e(base + sep + 'select_all=' + (area or '1') + frag)}'{sec(sall)}>{sall}</a>")
    # 1.1.2 (R22-01): the bar's first button stays on its one line on a phone ("Hide 30 days"); the rest go in its
    # More actions fold there (bulk_bar's more)
    hide30 = (f"<button name=days value=30 class=bfirst title='At most {BULK_HIDE_MAX} rows a press'>Hide<span "
              "class=bxl> selected for</span> 30 days</button> ") if hide else ""
    hides = (f"<button name=days value=forever title='{_e(bulk_forever_tip(area))}; at most {BULK_HIDE_MAX} rows a press'>"
             f"{_e(bulk_forever_label(area))}</button> ") if hide else ""
    # what the tick boxes are for, before any button shows (round 26, D10); while none is ticked the faded buttons say
    # why (H4: they work once a row is ticked). Each button's cap: the caps line (and its tip, and its confirm)
    # review 2 (13): Select all in this section is on a line of its own at the bar's bottom left, in every section
    # (never after a sentence or beside another button)
    # the hint alone is the whole part: hidden once a row is ticked, an empty holder kept a gap before the caps line
    note = (("<span class=mut><span class=tkoff>Tick rows first. </span>"
             "Staging changes nothing in Radarr and Sonarr until you Apply on Changes. </span>" if vs and stage_note else
             "<span class='mut tkoff'>Tick rows first. </span>")
            + bulk_caps_line(([("to hide", BULK_HIDE_MAX)] if hide else []) + ([("to stage", BULK_MAX)] if vs else [])
                             + list(caps or ())) + (takes.line(vs) if takes else "")
            + f"<span class=bsall>{sel}</span>")
    if not hide30:
        # no Hide here: the first Stage button is the one on the phone's line
        first, _sp, rest = stage.partition("</button> ")
        hide30, stage = (first + "</button> ", rest) if _sp else ("", stage)
        hide30 = hide30.replace("<button", "<button class=bfirst", 1)
    return bulk_bar(fid, BULK_HIDE_POST, back, [hide30], note, more=[hides, stage, extra],
                    attrs=takes.attrs() if takes else "")


# R05-17: a section whose rows a new import brings back (Replaced with worse, back and forth: _tie_hide) says so on its
# bar's "for good" button too, as its rows' own Hide does
BULK_FOREVER_TIED = ("loops",)
# 1.1.9: every row sums up several things; 1.3.0: an Audio language row is for the files it lists
BULK_FOREVER_SETS = ("drift", "misscored", "group", "tags", "seasons", "language")


def bulk_forever_label(area):
    """the bar's second Hide button's words: "Hide selected for good", or "… until a new import" where it is that"""
    return "Hide selected until a new import" if area in BULK_FOREVER_TIED else \
        "Hide selected until something new" if area in BULK_FOREVER_SETS else "Hide selected for good"


def bulk_forever_tip(area):
    """its tip (the cap is added by the caller)"""
    if area in BULK_FOREVER_TIED:
        return "Hides these downgrades, not the titles: a new import of one brings its row back"
    if area in BULK_FOREVER_SETS:
        return "Hides what the ticked rows list now: something new in one brings it back"
    return ("Takes the ticked rows off To fix for good (Hidden lists them; Show again brings one back)"
            + ("; a folder no app has comes back when another file joins it" if area == "storage" else ""))


def stage_button(v, formaction=None):
    """a bulk bar's Stage selected: Keep this copy / Efficient, its cap in its tip"""
    fa = f" formaction='{formaction}'" if formaction else ""
    return (f"<button{fa} name=variant value='{_e(v)}' title='At most {BULK_MAX} titles a press; nothing changes in Radarr "
            f"or Sonarr until you plan and Apply on Changes' data-kind='{_e('stage:' + str(v).replace(' ', '%20'))}'>Stage selected: {_e(variant_words(v))}</button> ")


def bulk_caps_line(caps):
    """a bulk bar's caps, one line built from its buttons' own caps (the constants their gates check, never a second
    copy): "Per press, at most: 200 to hide · 10 to search or unmonitor · 40 to skip". Buttons that share a cap share
    one entry; a cap counted in files says so ("50 files to replace"). caps: [(words, cap)] in the buttons' order"""
    groups = collections.OrderedDict()           # (cap, "to" or the words) -> the verbs (or the words) it takes
    for words, n in caps or ():
        if isinstance(n, int) and not isinstance(n, bool) and n > 0 and words:
            to = words.startswith("to ")
            g = groups.setdefault((n, "to" if to else words), [])
            if (words[3:] if to else words) not in g:
                g.append(words[3:] if to else words)
    parts = [f"{n:,} " + ("to " if k == "to" else "") + (vs[0] if len(vs) == 1 else ", ".join(vs[:-1]) + " or " + vs[-1])
             for (n, k), vs in groups.items()]
    return f"<span class='mut caps'>Per press, at most: {_e(' · '.join(parts))}</span>" if parts else ""


def bulk_bar(fid, action, back, buttons, note="", lead="Selected in this section:", stick=True, more=None,
             attrs=""):
    """the one bulk bar (1.0.9 item 15): the form a list's tick boxes belong to (their form=fid; no script, no nested
    forms), sticky at the window's foot while its section is on screen and a row is ticked, "N ticked:" counted by
    CSS (a counter over the section's ticked boxes), the list's buttons (each its own formaction and cap), then the
    note (the caps, Select all in this section). A list adds a bulk action by adding one button to its list.
    more (1.1.2, R22-01): the bar's other buttons; on a phone they, the note and the caps line sit behind "More
    actions" (a switch and its label, no script, like the filter's fold), so the ticked bar is one line there. On a
    wide screen they show in place, in the same order as before. attrs: more attributes of the form, already escaped"""
    head = (f"<form id={_e(fid)} class='bulk inline{' stick' if stick else ''}{' bmbar' if more is not None else ''}' "
            f"method=post action='{_e(action)}'{attrs}><input type=hidden name=back value='{_e(back)}'><span class=tkn></span>"
            f"<span class='mut tksel'>{_e(lead)}</span> " + "".join(b for b in buttons if b))
    if more is None:
        return head + note + "</form>"
    tid = f"bmt-{fid}"
    return (head + f"<input type=checkbox class=bmt id='{_e(tid)}' aria-label='More actions for the ticked rows'>"
            f"<label class=bmtl for='{_e(tid)}' aria-hidden=true>More<span class=bmw> actions</span></label>"
            "<span class=bmx>" + "".join(b for b in more if b) + note + "</span></form>")


def section_form_id(prefix, name):
    """a section's own bulk form id: prefix-<name, safe for an id>-<short hash> (two names never share one)"""
    n = str(name or "")
    return (f"{prefix}-{re.sub(r'[^A-Za-z0-9_-]+', '-', n)[:40]}-"
            f"{hashlib.sha1(n.encode('utf-8', 'replace')).hexdigest()[:6]}")


def ls_title_year(x):
    """a Leaving Soon row's title with its year, "Gladiator (2000)"; the title alone when the year is unknown or the
    title already ends in it"""
    t, y = str(x.get("title") or ""), x.get("year")
    if isinstance(y, int) and not isinstance(y, bool) and 1800 < y < 3000 and not t.endswith(f"({y})"):
        return f"{t} ({y})"
    return t


def bulk_form(fid, ov, instances, back, section=False, hint=True):
    """the form the tick boxes belong to: one button per variant some of those libraries take. It writes only the
    pending overlay.json (Changes → plan → Apply makes it real). section: the bar of one section (inside its card,
    sticking to the bottom of the window only while that section is on screen)"""
    vs = stage_variants(ov, instances)
    if not vs:
        return ""
    if section:
        # the shared bar (1.0.9): shown with nothing ticked too, saying so; its buttons faded until a title is ticked
        # (a press with none ticked stages nothing: stage_bulk refuses it), "N ticked:" and the cap line
        return bulk_bar(fid, BULK_POST, back, [stage_button(v) for v in vs],
                        (f"<span class=mut><span class=tkoff>Tick titles first.</span> {_e(bulk_hint_words())}</span>"
                         if hint else "<span class='mut tkoff'>Tick titles first.</span>")
                        + bulk_caps_line([("to stage", BULK_MAX)]))
    return (f"<form id={_e(fid)} class='bulk inline{' stick' if section else ''}' method=post action='{BULK_POST}'>"
            f"<input type=hidden name=back value='{_e(back)}'><span class=mut>"
            f"{'Selected in this section' if section else 'Selected titles'}:</span> " +
            "".join(f"<button name=variant value='{_e(v)}'>Stage selected: {_e(variant_words(v))}"
                    f"</button>" for v in vs) +
            # reads right with or without the buttons (they show only once a title is ticked); hint=False: the page
            # says it beside its first table instead (bulk_hint)
            (f"<span class=mut>{_e(bulk_hint_words())}</span>" if hint else "") + "</form>")


def bulk_hint_words():
    # no cap here: the bar's caps line says it (Per press, at most: 50 to stage)
    return "Tick titles to stage them together. Nothing changes in Radarr and Sonarr until you plan and Apply on Changes."


def rule_stage_forms(items, ov, back):
    """one "Stage these N as Keep / Efficient" form per watch_audit.variant_rules rule, for the rows of that rule the
    page shows (not hidden) in libraries that take that variant: the rows' library|id pairs ride in hidden fields, at
    most BULK_MAX a press, through the same bulk staging as the tick boxes (pending overlay.json only)."""
    groups = collections.OrderedDict()
    for i in items:
        r, o = i.get("rule"), i.get("overlay")
        if i.get("ignored") or not isinstance(r, dict) or not isinstance(o, dict):
            continue
        if r.get("variant") not in OVERLAY_VARIANTS or r["variant"] not in (ov or {}).get(o.get("instance"), []):
            continue
        item = o.get("item")
        if isinstance(item, bool) or not re.match(r"^[1-9]\d{0,8}\Z", str(item if item is not None else "")):
            continue
        groups.setdefault((str(r.get("name") or ""), r["variant"]), []).append(f"{o['instance']}|{int(item)}")
    out = []
    for (name, v), sels in groups.items():
        sels = list(dict.fromkeys(sels))
        take = sels[:BULK_MAX]
        more = f" (the first {BULK_MAX} of {len(sels)}; press again for the rest)" if len(sels) > BULK_MAX else ""
        out.append(f"<form class='bulk inline' method=post action='{BULK_POST}'><input type=hidden name=back "
                   f"value='{_e(back)}'><input type=hidden name=variant value='{_e(v)}'>"
                   "<input type=hidden name=from_rule value=1>" +
                   "".join(f"<input type=hidden name=sel value='{_e(x)}'>" for x in take) +
                   f"<span class=mut>Your rule <b>{_e(name)}</b>:</span> <button>Stage these "
                   f"{len(take)} as {_e(v)}</button> <span class=mut>{_e(more)} only the pending overlay.json changes "
                   "(then plan and Apply on Changes); titles already staged or no longer matching are skipped</span>"
                   "</form>")
    return "".join(out)


def key_item(key):
    """a sweep target key 'instance:id:season' -> (instance, id) or (None, None)"""
    parts = str(key or "").split(":")
    if len(parts) >= 2 and re.fullmatch(r"[0-9]{1,9}", parts[1]):       # isdigit() takes "²", \d takes "٢"
        return parts[0], int(parts[1])
    return None, None


FIX_CHIPS_SHOWN = 4          # live review core-7: a tab's jump row shows this many chips, the rest behind "+N more"
FIX_PREVIEW = 4              # 1.1.2 (F1-11): a tab's section shows this many rows, then "All N →" (was 10)
FIX_BAND_SHOWN = 10          # 1.1.2 (F1-03): an advice band on an area's page shows this many rows, the rest folded
FIX_REVIEW_MIN = 3           # Review one by one is offered for a section of at least this many rows
FIX_REVIEW_ALL_MAX = 100     # live review core-7: Review all … one by one for a tab of at most this many (no one reviews
                             # 2,052 cards; each section keeps its own Review one by one)


FIX_NEW_TAB = "new"           # To fix's New tab: rows first seen in the last two days, from every tab
FIX_NEW_S, FIX_NEW_WEEK_S = 2 * 86400, 7 * 86400     # how long a row is new; and for the weekly report's count
# file findings about one title, and the report that found them: a newer import of that title makes the row stale
FIX_RESOLVED_BY_IMPORT = {"loops": "upgrades", "import": "import-check", "language": "import-check", "hdr": "hdr",
                          "decode": "integrity", "dubbed": "subs", "subscore": "subs", "search": "search"}


def file_part(name, season=None):
    """(season, episode) a report's file is, by its name; (season, None) when the name says no episode"""
    m = _EPISODE_IN_NAME_RX.search(str(name or ""))
    if m:
        return int(m.group(1)), int(m.group(2))
    return (season if isinstance(season, int) and not isinstance(season, bool) else None), None


def import_covers(parts, marks):
    """1.1.6 (G6-1, R3-1): did the imports since a check (marks: {(season, episode or None): when}) replace every file a
    series' To fix row is about (parts: file_part's)? Each episode needs its own import. A file known only by its
    season stays until its check: an import of that season may be of a new episode"""
    return bool(parts) and all(p[1] is not None and p in marks for p in parts)


FIX_IMPORT_CHECK_EVERY = 3600     # seconds between two runs of one check for import_unsure rows


def import_unsure(parts, marks):
    """R3-1: imports came for this series' To fix row, but the row doesn't say every file's episode (a season's files, a
    cut list): only its check can tell whether they ended it (Service.fix_check_imports queues that check)"""
    return bool(marks) and (not parts or any(p[1] is None for p in parts))


FIX_EMPTY = {"problems": "No problems right now. Suggestions and storage ideas are in the other tabs.",
             "suggestions": "No suggestions right now.", FIX_NEW_TAB: "Nothing new in the last two days.",
             "storage": "No storage ideas right now. They come from the weekly storage and watch-history audits."}
def fix_checked_state():
    """review 6 (F1-12): the empty Problems tab's facts: ("Last checked 3 h ago." as HTML (when_text), [the checks behind it that are
    out of date or that are on and haven't run yet, by name]) from the jobs that fill its areas (JOB_INFO_FN). ("",
    []) when no job can be read"""
    jobs, seen = [], set()
    for a in FIX_TABS["problems"][1]:
        n = fix_check_job(a, JOB_INFO_FN)
        if n and n not in seen:
            seen.add(n)
            try:
                j = JOB_INFO_FN(n)
            except Exception:                    # noqa: BLE001  an odd job view only loses the line
                j = None
            if isinstance(j, dict):
                jobs.append((n, j))
    def is_stale(n, j):
        # R04-4: a check whose last run failed is no all-clear either: its rows are from an older run
        return bool(j.get("ood") or (j.get("enabled") and not j.get("last")) or job_pill(n, j)[0] == "failed")
    stale = [job_label(n)[0] + (" (its last run failed)" if job_pill(n, j)[0] == "failed" else "")
             for n, j in jobs if is_stale(n, j)]
    # review 7 (10): with some checks out of date, the time is the others' ("The other checks last ran …"), so it
    # never reads as the time of the ones just named. R04-4: the oldest and the newest, never the newest alone
    lasts = sorted(str(j.get("last")) for n, j in jobs if j.get("last") and not (stale and is_stale(n, j)))
    span = (f"between {when_text(lasts[0])} and {when_text(lasts[-1])}" if lasts and lasts[0][:16] != lasts[-1][:16]
            else when_text(lasts[-1]) if lasts else "")
    when_ = "" if not lasts else (f"The other checks last ran {span}." if stale else
                                  f"Last checked {span}." if not span.startswith("between") else
                                  f"The checks ran {span}.")
    return when_, stale


UPDATE_RUN_N_FN = lambda: None   # noqa: E731  the running Service's update_run_count(): what Status' button counts


def fix_update_run_html(back="/fix"):
    """review 7 (10): the empty To fix's button for its out of date checks: Status' own Run new and out of date checks
    (the same kind, label and set of jobs), nothing when none can run now. Review 8 (2): counted by the service
    (update_run_count, the jobs the button runs), as Status counts them; the job views only without a service"""
    try:
        n = UPDATE_RUN_N_FN()
    except Exception:                            # noqa: BLE001  an odd count falls back to the job views
        n = None
    if isinstance(n, int) and not isinstance(n, bool):
        return run_all_form(RUN_ALL_UPDATE, UPDATE_RUN_LABEL, back, n, "small pri")
    n = 0
    for job in RUN_NOW:
        try:
            j = JOB_INFO_FN(job) or {}
        except Exception:                        # noqa: BLE001  an odd job view only loses the count
            j = {}
        n += bool((j.get("ood") or (j.get("enabled") and not j.get("last"))) and not j.get("queued")
                  and not j.get("running"))
    return run_all_form(RUN_ALL_UPDATE, UPDATE_RUN_LABEL, back, n, "small pri")


FOLDERS_FN = lambda: None        # noqa: E731  the running Service's last storage-audit report


def folders_skipped(rep):
    """1.1.3 (A-02): the last Storage check didn't look inside the folders: (when, why, the time of the full check
    whose lists it kept or None), else None"""
    fs = rep.get("fs") if isinstance(rep, dict) else None
    if not isinstance(fs, dict) or fs.get("ran") is not False:
        return None
    return str(rep.get("at") or ""), str(fs.get("skipped") or "").split(":")[0].split(",")[0][:120], \
        str(fs.get("kept_at") or "") or None


def unread_folders(paths, n, what):
    """1.2.6: the amber line for folders a check couldn't read: never "0" or "empty" for what wasn't looked in. what: this
    file's own words, never a path or a name"""
    paths = [x for x in paths if isinstance(x, str)] if isinstance(paths, list) else []
    n = max(len(paths), _int(n))
    if not n:
        return ""
    return (f"<details class=hfold><summary><span class=warn>{plural(n, 'folder')} couldn't be read, so {what}</span></summary><ul>"
            + "".join(f"<li>{_e(short_path(x))}</li>" for x in paths)
            + (f"<li class=mut>… and {n - len(paths)} more</li>" if n > len(paths) else "")
            + f"</ul><p class=mut>{_e(UNREAD_FIX)}</p></details>")


def folders_note(back, empty=False):
    """1.1.3 (A-02): the line that says the last Storage check left the folders out, and whose lists show instead,
    with Check again. "" when it did look. No media folders set up is said only where there is nothing else to show
    (empty)"""
    try:
        rep = FOLDERS_FN()
    except Exception:                            # noqa: BLE001  an odd report only loses the line
        rep = None
    sk, fs = folders_skipped(rep), rep.get("fs") if isinstance(rep, dict) else None
    shut = unread_folders(fs.get("unread"), fs.get("unread_count"),
                          "leftover files and files stored twice there aren't listed") if isinstance(fs, dict) else ""
    if not sk:
        return shut
    at, why, kept = sk
    if why.startswith("no storage block"):
        return ("<p class=mut>Folders are not checked for leftover files and files stored twice: no media folders are set "
                "up. <a href='/settings?tab=general#folders'>Set them up →</a></p>") if empty else ""
    try:
        btn = run_now_cell("storage-audit", JOB_INFO_FN("storage-audit"), back, "Check again", "small")
    except Exception:                            # noqa: BLE001
        btn = ""
    return (f"<div class=fsnote><p class=warn>Folders not checked {when_text(at)} ({_e(why)}). "
            + (f"Leftover files and files stored twice are from the check {when_text(kept)}." if kept else
               "Leftover files and files stored twice are not checked yet.")
            + "</p>" + (f"<p class=btnrow>{btn}</p>" if btn else "") + "</div>" + shut)


def fix_empty_words(tab, lib=None):
    """an empty To fix tab, in words: with a library picked, says the library (the other libraries may have some)"""
    t = FIX_EMPTY[tab]
    if not lib:
        return t
    return t.replace(" right now", f" in {lib} right now", 1).replace("Nothing new ", f"Nothing new in {lib} ", 1)


FILES_SHOWN = 50


FIX_SORTS = {"what": lambda i: str(i["what"]).lower(),
             "library": lambda i: (str(i["library"] or "~").lower(), str(i["what"]).lower()),
             "new": lambda i: (not i.get("new"), str(i["what"]).lower()),
             # 1.0.8 (A2, A6): the space a row could free, biggest first; a row that names no size goes last
             "saving": lambda i: (fix_row_gb(i) is None, -(fix_row_gb(i) or 0.0), str(i["what"]).lower())}
FIX_PAGE_ACT = {"plex": "plex-refresh"}      # 1.1.3 (FIX-7): an area whose page holds what one press of its button takes


def fix_page_size(area):
    """rows on one page of an area's own list: FIX_PAGE, or its button's cap a press where that is lower, so "Select
    these N" never ticks more than the button takes"""
    k = FIX_PAGE_ACT.get(area)
    return min(FIX_PAGE, FIX_BULK_ACTS[k]["max"]) if k else FIX_PAGE


FIX_PAGE = 25                # 1.1.2 (F1-03): rows on one page of an area's own list (its pager has the rest; was 200)
# 1.0.8 (A9): Suggestions' sections that wait on the owner's decision: listed and opened first; the bulk information
# lists (4K HDR, files far smaller) start folded
FIX_DECISION_AREAS = ("newgroups", "settings", "trash", "dict")
# 1.0.8 (A2): the main To fix tab's order, plain links (?sort=), a fixed list; "suggested" is the grouped-by-advice
# order every tab had before (Storage ideas start at the biggest saving instead)
FIX_TAB_SORTS = collections.OrderedDict([("suggested", "Suggested order"), ("what", "Title A–Z"),
                                         ("new", "Newest first"), ("saving", "Biggest saving"),
                                         ("library", "Library")])


def fix_row_gb(i):
    """the GB a To fix row could free, from its detail ("3 files, 10.9 GB · …"); a duplicate counts its smaller
    copy, as Storage ideas' headline does. None: the row names no size"""
    if "free_gb" in i:                       # 1.1.3 (MEDIA-3): what removing it frees; 0 or None for a maybe-only copy
        return i["free_gb"] or None
    # a thousands separator ("1,234.5 GB") is read as one number, never as 234.5
    nums = [float(x.replace(",", "")) for x in re.findall(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?) GB",
                                                          str(i.get("detail") or ""))]
    if not nums:
        return None
    return min(nums) if str(i.get("id") or "").split(":")[2:3] == ["dup"] else nums[0]


def fix_more_line(shown, total, href, where):
    """A20: a list that shows only part of its rows here, in one wording on every page: "Showing 5 of 21 · Show all
    21 on its own page →" (Html; href a page URL that keeps the filters and order)"""
    return (f"Showing {_int(shown):,} of {_int(total):,} · <a href='{_e(href)}'>Show all {_int(total):,} "
            f"{_e(where)} →</a>")


def fix_count_cls(n):
    """a To fix tab's count's class: "c", or "'c zero'" (gray) for a tab with nothing in it (live review core-15)"""
    return "c" if n else "'c zero'"


def fix_more_todo(shown, rows, href):
    """R04-8: a tab's section footer in the heading's own unit (head_n): "Showing 4 of 17 to do (+1 resolved) · All
    18 →", so the footer and the heading never seem to count two lists"""
    todo = sum(1 for r in rows if fix_row_live(r))
    if not todo and any(fix_row_fact(r) for r in rows):          # 1.1.3: nothing in it is "to do"
        cut = cut_left(rows)
        return (f"Showing {len(shown):,} of {len(rows) + cut:,} · <a href='{_e(href)}'>"
                + (f"The {len(rows):,} listed" if cut else f"All {len(rows):,}") + " →</a>")
    todo_shown = sum(1 for r in shown if fix_row_live(r))
    # live review core-15: the rows not counted are named as the heading names them (head_n): "+1 staged, 2 notes"
    st = sum(1 for r in rows if r.get("staged"))
    inf = sum(1 for r in rows if r.get("info") and not r.get("staged"))
    facts = sum(1 for r in rows if fix_row_fact(r) and fix_row_open(r))
    res = len(rows) - todo - st - inf - facts
    other = ", ".join(x for x in ((f"{st:,} staged" if st else ""), (plural(inf, "note") if inf else ""),
                                  (f"{res:,} resolved" if res > 0 else ""),
                                  (f"{facts:,} not counted" if facts else "")) if x)
    return (f"Showing {todo_shown:,} of {todo:,} to do" + (f" (+{other})" if other else "")
            + f" · <a href='{_e(href)}'>All {len(rows):,} →</a>")


def fix_tab_sort(tab, sort):
    """the main tab's order: the one asked for when it is on the list, else the tab's default (Storage ideas: the
    biggest saving first, A6; the others: the suggested order)"""
    if sort in FIX_TAB_SORTS:
        return sort
    return "saving" if tab == "storage" else "suggested"


def fix_sort_bar(tab, cur, rows):
    """the main To fix tab's Sort pill row (Wanted's style): plain links, the tab's default left out of its URL;
    Biggest saving only when a row names a size, Library only when the rows come from more than one"""
    keys = [k for k in FIX_TAB_SORTS
            if (k != "saving" or any(fix_row_gb(i) is not None for i in rows))
            and (k != "library" or len({str(i.get("library") or "") for i in rows}) > 1)]
    if len(rows) < 2 or len(keys) < 2:
        return ""
    dflt = fix_tab_sort(tab, None)
    return ("<div class='qf sub fxsort' role=navigation aria-label='Order'><span class=mut>Sort:</span>" + "".join(
        f"<a href='{_e(page_url('/fix', tab=tab, sort='' if k == dflt else k))}'"
        f"{' aria-current=page' if k == cur else ''}>{_e(FIX_TAB_SORTS[k])}</a>" for k in keys) + "</div>")


# To fix: where each area is fixed. The in-app page a row's link opens (verb first, so it reads as the next step), the
# page of the arr itself, and the job that checks the area again.
FIX_BACKS = frozenset([f"/fix?tab={t}" for t in FIX_TABS] + [f"/fix?area={a}" for a in FIX_AREAS] +
                      [f"/fix?tab={FIX_NEW_TAB}"])
# Media servers' tabs by their own address, so a button on Jellyfin or Emby comes back to that tab, not to Plex
MEDIA_TAB_BACKS = frozenset({"/media?server=plex", "/media?server=jellyfin", "/media?server=emby"})
# U3-4 (1.3.0): the Undo list, with its Type filter (UNDO_TYPES' keys): a button pressed there comes back to it
UNDO_BACKS = frozenset(["/undo"] + [f"/undo?type={k}" for k in ("button", "apply", "run", "fix", "files", "config")])
ACT_BACKS = FIX_BACKS | MEDIA_TAB_BACKS | UNDO_BACKS | {"/queue", "/upgrades", "/search", "/leaving-soon", "/plex", "/media",
                                          "/mismatches", "/apps", "/indexers", "/fleet", "/scorecard"}
# folder names a download client files torrents under (categories, roots): never matched as a torrent's own folder
STORED_TWICE_GENERIC_RX = re.compile(r"(?i)^(movies?|films?|tv|tv[ -]?shows?|shows?|series|anime|music|books?|4k|uhd|"
                                     r"complete[d]?|incomplete|downloads?|torrents?|data|media|seeding|seed|"
                                     r"radarr|sonarr|season ?\d{1,3}|s\d{1,3}|specials)\Z")
FLEET_BACK_RX = re.compile(r"^/(?:apps|fleet)#(i-[A-Za-z0-9_.-]{1,100}|prowlarr|other-apps|changed)\Z"
                           r"|^/indexers#health\Z"                # a section of Apps, or Indexers' health,
                           r"|^/queue#q-grab-loops\Z")            # or Queue's grab loops (Interactive Search there)


# R2 (S08-03): a button inside a season comes back with that season open (&season=N)
TITLE_BACK_RX = re.compile(r"^/title\?lib=[A-Za-z0-9%._~-]{1,100}&id=[1-9]\d{0,8}(&from=[a-z-]{1,20}"
                           r"(&row=r-[A-Za-z0-9_-]{1,80})?)?(&why=1)?(&season=\d{1,4})?\Z")
# a list's filters kept on a row button's way back (one library on To fix; Mis-scored files' search, library
# and cause)
# a To fix page shown for one library and/or a text filter (the order page_url writes them in; percent-encoded only)
FIX_LIB_BACK_RX = re.compile(r"^/fix\?(?=lib=|q=)(?:lib=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}&)?(?:q=[A-Za-z0-9%._~-]{1,1200}&)?"
                             r"((?:tab|area)=[a-z-]{1,40})\Z")
MISMATCH_FILTER_BACK_RX = re.compile(r"^/mismatches\?(?=[a-z])(q=[A-Za-z0-9%._~-]{1,1200})?(&?lib=[A-Za-z0-9%._~-]{1,100})?"
                              r"(&?kind=[a-z0-9_]{1,40})?\Z")
# Wanted: a library's list with its tab, order, page and search, or every library's
WANTED_BACK_RX = re.compile(r"^/wanted\?(lib=[A-Za-z0-9%._~-]{1,100}(&tab=(cutoff|calendar|gaps))?"
                            r"(&sort=(oldest|title))?(&page=[1-9]\d{0,3})?(&q=[A-Za-z0-9%._~-]{1,900})?|all=1(&tab=(cutoff|calendar))?"
                            r"(&sort=(oldest|title))?)\Z")
# the Storage page's views: a button there comes back to the same view and library
STORAGE_BACK_RX = re.compile(r"^/storage(\?view=(hogs|space|copies|quarantine|integrity)(&lib=[A-Za-z0-9%._~-]{1,100})?"
                             r"(&show4k=1)?)?\Z")
# Mis-scored files with its filter, order and open library, back to that library's section; the order
# page_url writes them in, percent-encoded values only
MISMATCH_BACK_RX = re.compile(r"^/mismatches\?(q=[A-Za-z0-9%._~-]{1,1200}&)?(lib=[A-Za-z0-9%._~-]{1,100}&)?"
                              r"(kind=[a-z0-9_]{1,40}&)?(sort=[a-z]{1,20}&)?(dir=(asc|desc)&)?"
                              r"open=[A-Za-z0-9%._~-]{1,100}#s-mm-[A-Za-z0-9_-]{1,40}-[0-9a-f]{6}\Z")


def fix_list_back(b):
    """1.3.0: a To fix list a bulk press goes back to: an area or a tab (FIX_BACKS), its library and text filter kept
    (percent-encoded only, never an address from outside), else ''"""
    b = str(b or "")
    m = FIX_LIB_BACK_RX.match(b)
    return b if b in FIX_BACKS or (m and f"/fix?{m.group(1)}" in FIX_BACKS) else ""


def act_back(b):
    """where a button's POST may send the browser back to: a To fix page, the Queue, one Why not title, one /title
    page or one review card (percent-encoded only, so nothing can reach the Location header but a plain path)"""
    b = b or ""
    base, hash_, frag = b.partition("#")
    if hash_ and ROW_FRAG_RX.match(frag) and base and act_back(base) == base:
        return b
    if b in ACT_BACKS or re.match(r"^/why-not\?title=[A-Za-z0-9%._~+-]{1,2000}\Z", b) or TITLE_BACK_RX.match(b) or \
            FLEET_BACK_RX.match(b) or WANTED_BACK_RX.match(b) or STORAGE_BACK_RX.match(b) or \
            QUEUE_BACK_RX.match(b) or MISMATCH_BACK_RX.match(b) or \
            MISMATCH_FILTER_BACK_RX.match(b) or UPGRADES_BACK_RX.match(b):
        return b
    m = FIX_LIB_BACK_RX.match(b)                 # a To fix page shown for one library or a filter
    if m and f"/fix?{m.group(1)}" in FIX_BACKS:
        return b
    m = REVIEW_BACK_RX.match(b)
    return b if m and (m.group(1) in FIX_AREAS or m.group(1) in FIX_REVIEW_TABS) else "/fix"


def gate_back(f, back):
    """1.3.0 (X2-4): the review card a gate's button was pressed on (its back field, checked as act_back does), else back,
    the button's own list"""
    b = act_back(f.get("back"))
    return b if REVIEW_BACK_RX.match(b) else back


def gate_keeps(p, back):
    """a gate's confirm page -> (its Cancel, the fields it sends on): the review card it was pressed on (p["back"], from
    gate_back) kept through both, or its own list"""
    b = gate_back(p, back)
    return b, {"back": b} if b != back else {}


def review_answered(back):
    """1.2.8 (X2-1): where a button that did what it says goes on from a review card: the next card (did= names the
    answered row). Any other back as it is; a refusal and Cancel keep the card's own address"""
    m = REVIEW_BACK_RX.match(str(back or ""))
    return f"/fix/review?area={m.group(1)}&i={m.group(2)}&did={m.group(3)}" if m and m.group(3) else back


# where Hide / Show again on To fix comes back to: the area or tab it was pressed on, with its sort and page (the
# order page_url writes them in), so the owner stays where they were
HIDE_BACK_RX = re.compile(r"^/fix\?(?:lib=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}&)?(?:q=[A-Za-z0-9%._~-]{1,1200}&)?"
                          r"(?:area=([a-z-]{1,40})|tab=([a-z]{1,20}))(&ignored=1)?"
                          r"(&sort=(what|library|new|saving|suggested))?"
                          r"(&dir=desc)?(&page=[1-9]\d{0,3})?(&row=r-fix-[A-Za-z0-9_-]{1,76})?\Z")


LANGUAGE_BACK_RX = re.compile(r"^/language(?:\?(?=[a-z])(?:lib=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100})?(?:&?q=[A-Za-z0-9%._~-]{1,1200})?"
                              r"(?:&?hidden=1)?(?:&?page=[1-9]\d{0,3})?)?\Z")
HIDE_BACK_CAP = ("/queue", "/apps#clients")       # 1.1.3 (APPS-1)
ORDER_NOTE_ID = "order-note:"                     # 1.3.0 (S14-7) + library:digest: a note about a ladder's order, on purpose
ORDER_NOTE_BACK_RX = re.compile(r"^/ladder\?lib=[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}&at=order#lorder\Z")


def hide_back(b):
    """b when it is a To fix area or tab page HIDE_BACK_RX accepts (a known area or tab), or one of the two places
    the upload cap's "It's on purpose" is on, or the list Not in your language, or a Ladder's order notes, else /fix"""
    if b in HIDE_BACK_CAP or LANGUAGE_BACK_RX.match(str(b or "")) or ORDER_NOTE_BACK_RX.match(str(b or "")):
        return b
    m = HIDE_BACK_RX.match(str(b or ""))
    if m and ((m.group(1) and m.group(1) in FIX_AREAS) or (m.group(2) and (m.group(2) in FIX_TABS or
                                                                            m.group(2) == FIX_NEW_TAB))):
        return b
    return "/fix"


def back_with(back, key, value):
    """back + ?key=value, put before a #fragment (an Apps section) so the page still gets it"""
    base, hash_, frag = back.partition("#")
    return base + ("&" if "?" in base else "?") + f"{key}={value}" + (hash_ + frag)


# where a title page's back link may lead: ?from=KEY, or the page the browser came from when it is one of these
TITLE_FROM = {"status": ("/", "Status"), "fix": ("/fix", "To fix"), "queue": ("/queue", "Queue"),
              "changes": ("/changes", "Changes to apply"), "wanted": ("/wanted", "Wanted"), "review": ("/fix", "Review"),
              "upgrades": ("/upgrades", "Upgrades"), "search": ("/search", "Upgrade search"), "why-not": ("/search", "Upgrade search"),
              "mismatches": ("/mismatches", "Mis-scored files"), "language": ("/language", "Not in your language"), "naming": ("/naming", "Naming fix"),
              "storage": ("/storage", "Storage"), "find": ("/find", "Find a title"),
              "leaving-soon": ("/leaving-soon", "Leaving Soon"), "plex": ("/media?server=plex", "Plex"),
              "media": ("/media", "Media servers"), "activity": ("/activity", "Activity log"),
              "scorecard": ("/indexers", "Indexers"), "trends": ("/trends", "Trends")}
TITLE_FROM_RX = re.compile(r"^[a-z-]{1,20}\Z")
# a list page's plain query on a title page's way back: a filter of 100 characters in any script (1200 percent-encoded)
# with the library, kind, sort and page beside it
_BACK_QUERY_RX = re.compile(r"^[\w=&%.+-]{1,1400}\Z")


# 1.3.0 (X2-4): a review card as a title link's &row=: its place, the row on it and the review (review_row_param)
REVIEW_ROW_RX = re.compile(r"^r-rv-(\d{1,5})-([0-9a-f]{12})-([a-z-]{1,40})\Z")


def review_row_param(area, i, me):
    """the &row= that brings a title page back to one review card"""
    return f"r-rv-{int(i)}-{me}-{area}"


def title_back(frm=None, referer=None, host=None, row=None):
    """a title page's way back: (href, label) or None. ?from= names one of TITLE_FROM (or fix-<area>, and &row= the
    row it was opened from); without it, the page the browser came from when it is this page's own host and one
    of TITLE_FROM's paths (its query kept when it is plain)"""
    k = title_from_key(frm)
    if k == "review":
        m = REVIEW_ROW_RX.match(str(row or ""))
        b = act_back(f"/fix/review?area={m.group(3)}&i={m.group(1)}&row={m.group(2)}") if m else "/fix"
        return b, "To fix" if b == "/fix" else "Review"
    if k:
        href, label = (f"/fix?area={k[4:]}", "To fix") if k.startswith("fix-") else TITLE_FROM[k]
        return (href + (f"#{row}" if row and ROW_FRAG_RX.match(str(row)) else ""), label)
    if not referer:
        return None
    try:
        r = urllib.parse.urlparse(str(referer))
    except ValueError:
        return None
    if host is not None and r.netloc and r.netloc.lower() != str(host).lower():
        return None
    for u, label in TITLE_FROM.values():
        if r.path == u:
            return (u + (f"?{r.query}" if r.query and _BACK_QUERY_RX.match(r.query) else ""), label)
    return None


def flash_to(back, key, value):
    """back + ?key=value, landing on the flash banner (#msg) instead of back's own #fragment: the result is the first
    thing read after a button. 1.1.2 (R18-05, R16-6): a To fix row's fragment rides along as &row=, so the page offers
    "Back to the row" in the banner and the keys go on from that row (power-keys.mjs)"""
    base, _h, frag = back.partition("#")
    if base.startswith("/fix?") and frag.startswith("r-fix-") and ROW_FRAG_RX.match(frag) and "&row=" not in base:
        base += f"&row={frag}"
    if base.startswith("/title?") and ROW_FRAG_RX.match(frag) and TITLE_BACK_RX.match(base):
        # R2 (S08-03): a title page's row (an episode) is where the owner was: land on it (its season is open)
        return back_with(base, key, value) + "#" + frag
    return back_with(base, key, value) + "#msg"


def fix_row_param(row):
    """a To fix row's id from ?row= (flash_to, a Hide's back), or None: only the shape row_id makes"""
    row = str(row or "")
    return row if row.startswith("r-fix-") and ROW_FRAG_RX.match(row) else None


def title_href(lib, item):
    """the /title page of one movie or series"""
    return page_url("/title", lib=lib, id=_int(item))


def title_link(text, lib, item, libs=None, frm=None, row=None):
    """a title's name as a link to its /title page, where its library is in the config and the arr's id is known;
    the plain (escaped) name otherwise. frm/row: the list it is on and its row there, for the title page's way back"""
    lib = str(lib or "")
    if not str(text if text is not None else "").strip():
        text = "(no title)"                      # an empty title still gets a link with words in it
    if libs and lib in libs and (libs.get(lib) or {}).get("app") in ("radarr", "sonarr") and \
            not isinstance(item, bool) and re.match(r"^[1-9]\d{0,8}\Z", str(item if item is not None else "")):
        return f"<a class=tl href='{_e(title_href(lib, item) + title_from_q(frm, row))}'>{_e(text)}</a>"
    return _e(text)


def title_from_key(frm):
    """a ?from= key title_back knows: one of TITLE_FROM, or fix-<area> (To fix, one area), else None"""
    frm = str(frm or "")
    if not TITLE_FROM_RX.match(frm):
        return None
    if frm in TITLE_FROM or (frm.startswith("fix-") and frm[4:] in FIX_AREAS):
        return frm
    return None


def title_from_referer(href):
    """the ?from= key for a way back title_back took from the Referer (To fix with its area kept), or None"""
    path, _, query = str(href or "").partition("?")
    if path == "/fix":
        a = (urllib.parse.parse_qs(query).get("area") or [""])[0]
        if a in FIX_AREAS:
            return f"fix-{a}"
    return next((k for k, (u, _) in TITLE_FROM.items() if u == path), None)


def title_from_q(frm, row=None, why=False):
    """the part of a title page's address that keeps its way back: &from=KEY&row=ROW&why=1, each when valid"""
    k = title_from_key(frm)
    return ((f"&from={k}" if k else "") + (f"&row={row}" if k and row and ROW_FRAG_RX.match(str(row)) else "")
            + ("&why=1" if why else ""))


def fix_ref(i):
    """(library, arr id) of the one title a To fix row is about, from its buttons or its Stage: Keep this copy fields; None
    when the row is not about one known title"""
    for a in i.get("acts") or []:
        if isinstance(a, dict) and a.get("instance") and a.get("do") not in ("import",) and \
                re.match(r"^[1-9]\d{0,8}\Z", str(a.get("item") or "")):
            return str(a["instance"]), int(a["item"])
    o = i.get("overlay")
    if isinstance(o, dict) and o.get("instance") and not isinstance(o.get("item"), bool) and \
            re.match(r"^[1-9]\d{0,8}\Z", str(o.get("item") if o.get("item") is not None else "")):
        return str(o["instance"]), int(o["item"])
    r = i.get("ref")                     # a row with no button that still names its title (library, arr id)
    if isinstance(r, (list, tuple)) and len(r) == 2 and isinstance(r[0], str) and r[0] and \
            re.match(r"^[1-9]\d{0,8}\Z", str(r[1])) and not isinstance(r[1], bool):
        return r[0], int(r[1])
    return None
FIX_GO = {"/": "See it on Status", "/queue": "See it on Queue", "/changes": "Plan it on Changes", "/apps": "Open Apps",
          "/mismatches": "Open Mis-scored files", "/upgrades": "See the grabs", "/indexers": "Open Indexers",
          "/trash": "Review on TRaSH", "/dict": "Review on Dictionarry", "/search": "Open Upgrade search", "/why-not": "Why not?", "/title": "Open the title",
          "/settings": "Open its settings"}
# a Usenet row's title in words (the report's kinds are ids)
USENET_KIND_WORDS = {"paused": "Paused", "failed": "Failed download", "not_imported": "Not imported",
                     "arr_stuck": "Stuck in Radarr/Sonarr's queue", "setting": "Setting to change"}
# an arr's own page for an area; never its home page "/" (it says nothing about the row: the title link does)
FIX_ARR_PATH = {"queue": "/activity/queue", "health": "/system/status", "loops": "/activity/history",
                "search": "/wanted/missing"}
FIX_CHECK = dict({a: j for j, areas in FIX_SOURCES.items() for a in areas}, health="fleet",
                 drift="drift", group="group-audit", newgroups="groups-report", trash="trash-watch", dict="dict-watch",
                 loops="upgrade-report", config="verify")
# an area more than one check fills (Media server out of step: plex-check for Plex, media-check for Jellyfin and Emby):
# every one of them, so the area's "checked …", Check again and "from before the update" follow the check that runs
FIX_CHECK_ALL = {a: tuple(j for j, areas in FIX_SOURCES.items() if a in areas) for a in FIX_CHECK}
FIX_CHECK_ALL = {a: js for a, js in FIX_CHECK_ALL.items() if len(js) > 1}


def fix_check_job(area, job_of=None):
    """the check behind an area: FIX_CHECK's, or for an area two checks fill (FIX_CHECK_ALL) the one that is on, then
    the one that ran last (job_of(name) -> its job view). The dict alone named the last one listed (media-check for
    the Plex rows too), so an area whose rows plex-check made showed its old result with no Check again (P0, A7)"""
    cands = FIX_CHECK_ALL.get(area)
    if not cands or job_of is None:
        return FIX_CHECK.get(area)
    best, key = FIX_CHECK.get(area), None
    for n in cands:
        try:
            j = job_of(n)
        except Exception:                    # an odd job view only loses the pick
            j = None
        if not isinstance(j, dict):
            continue
        k = (bool(j.get("enabled")), j.get("rc") is not None, str(j.get("last") or ""))
        if key is None or k > key:
            best, key = n, k
    return best


APP_NAMES ={"radarr": "Radarr", "sonarr": "Sonarr", "lidarr": "Lidarr", "readarr": "Readarr", "prowlarr": "Prowlarr"}


ACT_FIELDS = ("do", "instance", "item", "season", "title", "guid", "indexer", "release", "queue", "blocklist", "file",
              "after", "download", "path", "episode", "blk", "files", "rk", "section", "days", "key", "year", "server",
              "target", "value", "understood", "profile", "monitored", "client", "seeds", "keep", "fname")
UNDERSTOOD = "I understand the indexer is deleted from Prowlarr and can't be added back"
# delete-file: arrtool refuses it without this tick when the arr has no Recycle Bin
DELETE_FILE_UNDERSTOOD = "I understand the file will be gone for good"
DELETE_FILE_MAYBE = "I understand the file may be gone for good"        # 1.3.0 (U6-3): its Recycle Bin couldn't be read
# Queue's Remove… of a torrent (8a, 2026-12-21): its red confirm's tick box, checked by the service and arrtool
QUEUE_REMOVE_FILES_UNDERSTOOD = "I understand the torrent's downloaded files are deleted from the download client"
# the danger confirms of the qBittorrent and quarantine buttons
# Remove with files: the tick names the one outcome that applies (the quarantine is on, or the files are deleted)
REMOVE_FILES_DELETED = "I understand these torrents are removed and the files marked “deleted” are deleted for good"
REMOVE_FILES_QUARANTINED = "I understand these torrents are removed and the files marked for it move to the quarantine"
CLIENT_UNDERSTOOD = {"qbit-remove-done-files": REMOVE_FILES_DELETED,
                     "qbit-remove-unreg-files": REMOVE_FILES_DELETED,
                     "quarantine": "I understand these files move out of the library folders into the quarantine",
                     "quarantine-expire": arrtool.QUARANTINE_EXPIRE_UNDERSTOOD,
                     "replace-corrupt": arrtool.REPLACE_CORRUPT_UNDERSTOOD, "remove-fake": arrtool.REMOVE_FAKE_UNDERSTOOD}
# the fallback words; client_button_label adds the count and the object
CLIENT_CONFIRM_LABEL = {"qbit-remove-done": "Remove the torrents", "qbit-remove-done-files": "Delete the torrents and files",
                        "qbit-remove-unreg": "Remove the torrents", "qbit-remove-unreg-files": "Delete the torrents and files",
                        "qbit-skip-files": "Skip the files", "qbit-tag-tracker": "Tag the torrents",
                        "qbit-tag-obsolete": "Tag the torrents",
                        "qbit-recheck": "Recheck the torrent", "qbit-undo": "Undo the change",
                        "qbit-mover-resume": "Start the torrents", "qbit-space-resume": "Start the torrents",
                        "qbit-unlimit-seed": "Seed without limit",
                        "quarantine": "Move the files to quarantine",
                        "quarantine-undo": "Move the files back", "quarantine-expire": "Delete the files for good"}


def delete_file_blocklist_box(preview):
    """Replace file… (delete the file, then search): the "also blocklist the release" tick box, only when the preview found the torrent
    grab the file came from (arrtool checks it all again before it sends anything)"""
    bl = (preview or {}).get("blocklist") if isinstance(preview, dict) else None
    if not (isinstance(bl, dict) and bl.get("ok")):
        return ""
    return "<label class=tick><input type=checkbox name=blocklist value=1> Also blocklist the release</label> "


def add_title_check(p):
    """Add to Radarr/Sonarr…: refused before the confirm page when there is nothing to pick"""
    if not [m for m in p.get("matches") or [] if isinstance(m, dict) and not m.get("in_library")]:
        raise ValueError(f"Radarr/Sonarr's lookup found nothing new for \"{str(p.get('term') or '')[:100]}\": "
                         "add it in Radarr/Sonarr (Add New), where you can search by another name")
    if not p.get("profiles"):
        raise ValueError("Radarr/Sonarr has no quality profile to pick")


def add_title_confirm_text(f, p):
    """what Add to Radarr/Sonarr… does: the folder, the root folder it is under, the arr's matches (picked below)"""
    lib = _e(f.get("instance", ""))
    arr = "Radarr" if p.get("app") == "radarr" else "Sonarr"
    return confirm_text(
        f"<h2>Add this folder to {lib}?</h2><p>{arr} starts tracking this folder as the title you pick below. A title "
        f"{lib} already has is not offered.</p><table><tr><th>folder</th><td><code>{_e(p.get('arr_path'))}</code>"
        f"</td></tr><tr><th>root folder</th><td><code>{_e(p.get('root'))}</code></td></tr><tr><th>files</th><td>"
        f"{_e(plural(_int(p.get('files')), 'untracked file'))}, {_e(p.get('gb'))} GB</td></tr><tr><th>looked up as"
        f"</th><td>{_e(p.get('term'))}</td></tr></table>",
        does=f"{arr} adds the title you pick below, with this folder as its path and the quality profile you pick. "
             f"It <b>searches for nothing</b>: nothing is downloaded. Afterwards, open the title in {arr} and press "
             "Refresh so it finds the files already in the folder.",
        keeps="Every file in the folder: none is moved, renamed or deleted.",
        undo=f"by hand: {_e(p.get('undo') or arrtool.ADD_TITLE_UNDO)}.")


def add_title_inputs(p):
    """the confirm form's own choices: one match (radio), the quality profile, monitored or not"""
    ms = [m for m in p.get("matches") or [] if isinstance(m, dict) and not m.get("in_library") and
          re.match(r"^(tmdb|tvdb):\d{1,10}\Z", str(m.get("key") or ""))]
    out = ["<fieldset class=pick><legend>Which title is it?</legend>"]
    for i, m in enumerate(ms):
        yr = f" ({_e(m['year'])})" if m.get("year") else ""
        ov = f" <span class=mut>{_e(m.get('overview'))}</span>" if m.get("overview") else ""
        out.append(f"<label class=tick><input type=radio name=key value='{_e(m['key'])}'"
                   f"{' required' if i == 0 else ''}> {_e(m.get('title'))}{yr} <span class=mut>{_e(m['key'])}</span>"
                   f"{ov}</label><br>")
    out.append("</fieldset><label>Quality profile <select name=profile required>")
    for pr in p.get("profiles") or []:
        if isinstance(pr, dict) and _int(pr.get("id")) > 0:
            out.append(f"<option value='{_int(pr['id'])}'>{_e(pr.get('name'))}</option>")
    out.append("</select></label> <label class=tick><input type=radio name=monitored value=yes required> Monitored"
               "</label> <label class=tick><input type=radio name=monitored value=no> Not monitored</label> ")
    return "".join(out)


def replace_corrupt_act(cfg, n, base, r):
    """To fix's Replace file… (the replace-corrupt gate) for one file that fails to decode: only with
    integrity_scan.replace_corrupt on, on a library that isn't protected (arrtool checks both again). None: the row
    keeps the delete-file Replace file… (one label for both, their confirm pages say what is deleted)"""
    on = arrtool.integrity_conf(type("M", (), {"c": cfg or {}})()).get("replace_corrupt") is True
    icfg = ((cfg or {}).get("instances") or {}).get(n) or {}
    if not on or icfg.get("mode") == "protect" or icfg.get("app") not in ("radarr", "sonarr"):
        return None
    return dict(base, do="replace-corrupt", file=str(_int(r.get("file"))), label="Replace file…")


def replace_corrupt_confirm_text(f, p):
    """Replace corrupt file…'s danger confirm: the one file, why the integrity scan flagged it, what is deleted (the
    Recycle Bin or gone for good), what is searched for, and the undo"""
    what = _e(f.get("title") or f"#{_int(f.get('item'))}")
    lib = _e(f.get("instance") or "")
    rb = str(p.get("recycle") or "")
    days = _int(p.get("recycle_days"))
    if rb:
        gone = ("<div class='banner bad' role=alert><b>The file is deleted</b> into Radarr/Sonarr's Recycle Bin (<code>"
                f"{_e(rb)}</code>" + (f"; Radarr/Sonarr empties it after {days} days" if days else "") + ").</div>")
        undo = "move it back from the Recycle Bin, then Refresh the title in Radarr/Sonarr. The search can't be taken back."
    else:
        gone = (f"<div class='banner bad' role=alert><b>The file will be gone for good:</b> {lib or 'Radarr/Sonarr'} has no "
                "Recycle Bin set (Settings → Media Management).</div>")
        undo = "none: with no Recycle Bin the file can't be brought back, and the search can't be taken back."
    unmon = replace_unmonitored_html(p)
    kind = str(p.get("kind") or "").replace("_", " ")
    freed = p.get("freed_words")
    return confirm_text(
        f"<h2>Replace the corrupt file of {what}?</h2><p class=dlg-lead>In <b>{lib}</b>: <code>{_e(p.get('file') or '')}</code>"
        f" <span class=mut>({_e(size_text(p.get('size')))})</span></p>"
        "<p>The file check couldn't play this file through, so it is probably damaged.</p>"
        + (f"<p>{unmon}</p>" if unmon else "") + gone
        + "<p>One file at a time. The file, the scan's finding and Radarr/Sonarr's record are checked again right before "
          "the delete, and both steps are recorded in the Activity log.</p>"
        + (f"<p>{_e(freed)}</p>" if isinstance(freed, str) and freed else ""),
        does=f"Radarr/Sonarr deletes this file, then {replace_search_words(p)}.",
        keeps="The title and its other files.",
        undo=undo,
        detail=f"Found: {_e(kind or 'failing to decode')}" + (f": <code>{_e(p.get('error'))}</code>"
                                                              if p.get("error") else ""))


def _days_early(x):
    """1.3.0: "5 days", how long before it airs an early-fakes row was imported"""
    return plural(max(1, _int(x.get("days"))), "day")


def fake_size_words(x):
    """1.3.0: "300 MB (the indexer said 1,000 MB)" of an early-fakes row: in MB, as its proof says it"""
    mb = lambda v: f"{_int(v) / 1e6:,.0f} MB"  # noqa: E731
    return mb(x.get("size")) + (f" (the indexer said {mb(x['said'])})" if _int(x.get("said")) > 0 else "")


def remove_fake_confirm_text(f, p):
    """Remove this fake…'s danger confirm: the file, why it is one (or only may be), where it goes, what is blocklisted, and
    whether Sonarr searches again at once"""
    lib, label = _e(f.get("instance") or ""), _e(f"{p.get('title') or f.get('title') or ''} {p.get('code') or ''}".strip())
    rb, days = str(p.get("recycle") or ""), _int(p.get("recycle_days"))
    sure = p.get("verdict") == "certain"
    if rb:
        gone = ("<div class='banner bad' role=alert><b>The file is deleted from your library</b> into Sonarr's Recycle Bin (<code>"
                f"{_e(rb)}</code>" + (f"; Sonarr empties it after {plural(days, 'day')}" if days else "") + ").</div>")
        undo = "move the file back from Sonarr's Recycle Bin, then Refresh the show in Sonarr."
    else:
        gone = ("<div class='banner bad' role=alert><b>The file is gone for good.</b> Sonarr has no Recycle Bin (Settings → Media "
                "Management).</div>")
        undo = "none: without a Recycle Bin the file can't be brought back."
    again = {True: "Sonarr searches for the episode again at once (its Redownload Failed is on), and may grab another early copy.",
             False: "Sonarr doesn't search now. Optimizearr has it searched for once, 3 hours after it airs."}.get(
        p.get("redownload"), "Sonarr may search for the episode again at once (its Redownload Failed setting couldn't be read).")
    does = "Sonarr deletes this one file" + (f", then blocklists its release. {again}" if p.get("blocks") else
                                             f". Its release isn't blocklisted: {_e(p.get('not_blocked') or 'its grab is not known')}.")
    freed = p.get("freed_words")
    return confirm_text(
        f"<h2>Remove {'this fake' if sure else 'this file'} of {label}?</h2><p class=dlg-lead>In <b>{lib}</b>: "
        f"<code>{_e(p.get('fname') or f.get('fname') or '')}</code> <span class=mut>{_e(fake_size_words(p))}"
        + (f", {_e(p['media'])}" if p.get("media") else "") + "</span></p>"
        + (f"<p>It is a fake: it was imported {_e(_days_early(p))} before the episode airs, and {_e(p.get('why') or '')}.</p>" if sure else
           f"<p><b>It may be a fake, but that isn't certain.</b> It was imported {_e(_days_early(p))} before the episode airs, from a "
           "file whose name doesn't fit. Play it first.</p>")
        + f"<p class=mut>Release: {_e(p.get('release') or 'not known')}</p>" + gone
        + (f"<p>{_e(freed)}</p>" if isinstance(freed, str) and freed else ""),
        does=does, keeps="The show and its other files. The file is checked again right before the delete.", undo=undo)


def import_first_words(gone):
    """Import… and Force import…: what happens before the copy, "" when the library has no file for it yet"""
    n = len({x.get("id") for x in gone if isinstance(x, dict)})
    return "" if not n else "The current file is deleted first. " if n == 1 else "The current files are deleted first. "


def import_replaced_undo(instance, recycle):
    """the Undo of an import that replaces a file (HTML): never "delete the file", which would leave the title with none"""
    if recycle:
        return (f"none from this page. To go back, delete the new file in {_e(instance or 'Radarr/Sonarr')}, move the old one "
                "from the Recycle Bin into the title's folder, then Refresh the title there.")
    return ("none: without a Recycle Bin the old file can't be brought back." if recycle == "" else
            "none from this page, and maybe none at all: look for the old file in the app's Recycle Bin.")


def force_import_replaces_html(files, recycle):
    """Import… and Force import…'s warning: the files the library has now that go first, and whether they can come back; "" for none.
    recycle: the app's Recycle Bin folder, "" for none, None when it couldn't be read"""
    gone = list({x.get("id"): x for r in files for x in r.get("replaces") or [] if isinstance(x, dict)}.values())
    if not gone:
        return ""
    names = "".join(f"<li><code>{_e(str(x.get('file') or ''))}</code>" + "".join(
        f" · {_e(w)}" for w in (str(x.get("quality") or ""), fmt_gb(x.get("size")), str(x.get("episodes") or "")) if w) + "</li>"
        for x in gone)
    one = len(gone) == 1
    where = (f"{'It goes' if one else 'They go'} to Radarr/Sonarr's Recycle Bin (<code>{_e(recycle)}</code>)." if recycle else
             f"{'It' if one else 'They'} will be gone for good: Radarr/Sonarr has no Recycle Bin set (Settings → Media Management)."
             if recycle == "" else "Its Recycle Bin setting couldn't be read, so count on this being for good.")
    return (f"<div class='banner bad' role=alert><b>This replaces {'the file' if one else plural(len(gone), 'file')} your library has "
            f"now.</b> Radarr/Sonarr deletes {'it' if one else 'them'} before it brings the new one in. {where}<ul>{names}</ul></div>")


def force_import_confirm_text(f, p):
    """Force import…'s danger confirm: each file the arr would import and the title it matched, what was left out,
    copy mode, and that there is no undo here. Worded like Import…'s confirm for the same download (heading, undo);
    the Episodes column only when a file has episodes (never for a movie)"""
    lib = _e(f.get("instance") or "")
    files = [x for x in p.get("files") or [] if isinstance(x, dict)]
    eps = any(x.get("episodes") for x in files)
    rows = "".join(
        f"<tr><td><code>{_e(str(x.get('file') or ''))}</code></td><td>{_e(str(x.get('quality') or ''))}</td>"
        f"<td>{_e(fmt_gb(x.get('size')))}</td>" + (f"<td>{_e(str(x.get('episodes') or ''))}</td>" if eps else "")
        + f"<td>{_e(str(x.get('blocked') or ''))}</td></tr>" for x in files)
    left = "".join(f"<li><code>{_e(str(x.get('file') or ''))}</code>: {_e(str(x.get('why') or ''))}</li>"
                   for x in p.get("left_out") or [] if isinstance(x, dict))
    title = str(f.get("title") or p.get("target") or "")
    target = str(p.get("target") or "")
    warn = force_import_replaces_html(files, p.get("recycle"))
    return confirm_text(
        (f"<h2>Force import {_e(title)} into {lib}?</h2>" if title else
         f"<h2>Force import this download into {lib}?</h2>")
        + "<p>This download finished, but Radarr/Sonarr wouldn't bring it into the library, because it thought the file "
        "was a sample or wasn't sure of the title. This tells Radarr/Sonarr to import it anyway"
        + (f", as <b>{_e(target)}</b>" if target else "") + (" and the episodes below" if eps else "") + ":</p>"
        "<table><tr><th>File</th><th>Quality</th><th>Size</th>" + ("<th>Episodes</th>" if eps else "")
        + f"<th>Blocked as</th></tr>{rows}</table>"
        + warn + (f"<p class=mut>Left out:</p><ul>{left}</ul>" if left else ""),
        does=import_first_words([x for r in files for x in r.get("replaces") or []]) + "Each file listed below is copied into the title's folder, or linked so it takes no extra space.",
        keeps="The download itself, in the download client. A torrent keeps seeding.",
        undo=import_replaced_undo(f.get("instance"), p.get("recycle")) if warn else import_undo_words(f.get("instance")),
        detail="Copy mode: the download itself is never moved or deleted. A Usenet download is refused unless its "
               "download client has Remove Completed off in Radarr/Sonarr. The last column is the reason Radarr/Sonarr gave "
               "for blocking it (Sample, MatchedToMovieById).")


def import_undo_words(instance):
    """Import… and Force import…: one Undo sentence for the same undo (HTML)"""
    return f"none from this page. To undo, delete the file in {_e(instance or 'Radarr/Sonarr')}: the title → Files → Delete."


def hours_ago_words(h):
    """an age in hours as rel_time says it: "just now", "12 min ago", "3 h ago", "2 days ago" (never "0 h ago")"""
    now = datetime.datetime(2000, 1, 3)
    if not isinstance(h, (int, float)) or isinstance(h, bool):
        return ""
    # an age is never ahead of now (a clock or zone change): "just now", never "in 3 h"
    return rel_time(now - datetime.timedelta(hours=max(0.0, float(h))), now)


def saved_words(gb):
    """GB saved as Upgrades says it (arrtool's formatter): "7.16 TB", "41.2 GB"; "" when unknown"""
    if not isinstance(gb, (int, float)) or isinstance(gb, bool) or gb != gb:
        return ""
    return arrtool.fmt_bytes_signed(gb * 1e9)


def gb_words(v, unit="GB"):
    """a report's GB number as words: "12.3 GB", or "size unknown" when the report has none (never "None GB")"""
    return f"{v} {unit}" if isinstance(v, (int, float)) and not isinstance(v, bool) else "size unknown"


def fmt_gb(v):
    return f"{v / 1e9:.1f} GB" if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else ""


def hardlink_why_text(rs):
    """a stored-twice row's "why isn't it hardlinked?" words (storage-audit's why for each file; the commonest first),
    or "" for an older report without them"""
    whys = collections.Counter(str(r.get("why"))[:300] for r in rs if isinstance(r, dict) and r.get("why"))
    if not whys:
        return ""
    (top, n), more = whys.most_common(1)[0], len(whys) - 1
    top = top.rstrip(". ")
    return (f" Why it isn't hardlinked: {top}" + (f" ({n} of {len(rs)} files; {more} other reason"
                                                    f"{'' if more == 1 else 's'} in the report)" if more else "") + ".")


def force_import_check(preview):
    """Force import…'s confirm page: the files the preview lists, 1 to FORCE_IMPORT_MAX (arrtool caps it again)"""
    fs = preview.get("files") if isinstance(preview, dict) else None
    n = len([x for x in fs if isinstance(x, dict)]) if isinstance(fs, list) else 0
    if n < 1:
        raise ValueError("Force import: Radarr/Sonarr lists no file to import for this download")
    if n > arrtool.FORCE_IMPORT_MAX:
        raise ValueError(f"Force import: {n} files, more than {arrtool.FORCE_IMPORT_MAX} at once; import it in "
                         "Radarr/Sonarr (Activity → Queue → Manual Import)")


CLIENT_UNDERSTOOD["force-import"] = ("I understand Radarr/Sonarr imports these files as they are, and nothing on this page "
                                     "undoes it")


CLIENT_UNDERSTOOD["lidarr-edition"] = arrtool.LIDARR_EDITION_UNDERSTOOD


def lidarr_edition_confirm_text(f, p):
    """Import this edition…'s danger confirm: both editions, each file with the track it is, and that there is no undo"""
    files = [x for x in p.get("files") or [] if isinstance(x, dict)]
    rows = "".join(f"<tr><td><code>{_e(str(x.get('file') or ''))}</code></td><td>{_e(str(x.get('track') or ''))}</td>"
                   f"<td>{_e(small_size_text(x.get('size')))}</td></tr>" for x in files)
    title, lib = _e(f.get("title") or "this album"), _e(f.get("instance") or "Lidarr")
    return confirm_text(
        f"<h2>Import {title} as another edition?</h2><p>The download has exactly the tracks of <b>{_e(p.get('new'))}</b>. Lidarr "
        f"expects <b>{_e(p.get('old'))}</b>, so it didn't import it.</p>"
        f"<table><tr><th>File</th><th>Track</th><th>Size</th></tr>{rows}</table>",
        does=f"<b>{lib}</b> is told that you have {_e(p.get('new'))} of this album. Then it imports these "
             f"{plural(len(files), 'file')}. From then on it looks for that edition.",
        keeps="The download itself, in the download client. A torrent keeps seeding. No other album is changed.",
        undo="none from this page. You can pick the old edition again in Lidarr (the album → Edit → Release), but then Lidarr no longer "
             "counts these files as this album's. History keeps the name of the old edition.",
        detail="Copy mode: the download is never moved or deleted. Refused when Lidarr has files for this album already, and for a Usenet "
               "download unless its download client has Remove Completed off in Lidarr.")


def lidarr_edition_acts(r, marks=None):
    """Import this edition… for a Lidarr download whose tracks are those of one other edition, or []"""
    ids = (r.get("albumId"), r.get("queue_id"))
    if r.get("app") != "lidarr" or r.get("edition") is not True or r.get("removed") or queue_mark(r, marks) or \
            not all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in ids) or \
            not (arrtool.plain_protocol_word(r.get("protocol")) == "torrent" or r.get("remove_completed_off") is True):
        return []
    return [{"do": "lidarr-edition", "instance": str(r.get("instance") or ""), "title": queue_name(r), "item": str(ids[0]),
             "queue": str(ids[1]), "label": "Import this edition…", "pri": True, "aria": f"Import this edition of {queue_name(r)}…"}]


def danger_check(do, quarantine=None):
    """the words of a danger confirm's required tick box. quarantine: for Remove with files, whether the quarantine is
    on (the files move) or off (they are deleted); None keeps the one sentence the server's refusal quotes"""
    if quarantine and do in ("qbit-remove-done-files", "qbit-remove-unreg-files"):
        return REMOVE_FILES_QUARANTINED
    return CLIENT_UNDERSTOOD.get(do, UNDERSTOOD)


FIX_CONFIRM_LABEL = {"prowlarr-retest": "Test the indexers now", "arr-retest": "Test the indexers now",
                     "prowlarr-sync": "Sync the indexers now",
                     "indexer-disable": "Disable it", "indexer-priority": "Set priority to 50",
                     "indexer-reject-blocklisted": "Turn it on", "prowlarr-app-reject": "Turn it on in Prowlarr",
                     "delay-protocol": "Prefer it",
                     "mm-propers": "Set Do not Prefer", "mm-episode-title": "Set Only for Bulk Season Releases",
                     "indexer-delete": "Delete the indexer",
                     "indexer-suggested": "Set these priorities", "cutoff-score": "Set upgrade until score",
                     "proxy-host": "Point it here"}
ACT_HINT = {"releases": "Asks every indexer, as Radarr/Sonarr's own Interactive Search: can take a minute or two",
            "subs": "Bazarr searches its providers for this title now",
            "sab-resume": "Starts SABnzbd's downloads again", "grab": "Sends this release to your download client",
            "search": "Radarr/Sonarr searches for this title now", "refresh": "Radarr/Sonarr re-reads this title and its files",
            "monitor": "Asks first", "unmonitor": "Asks first", "queue-remove": "Asks first",
            "queue-keep": "Asks first: Radarr/Sonarr forgets the download; the torrent and its files stay in the "
                          "client",
            "delete-file": "Asks first", "import": "Shows what would be imported, then asks",
            "replace-corrupt": "Shows what is deleted and searched for, then asks (a red confirm)",
            "remove-fake": "Shows the file and why it is a fake, then asks (a red confirm)",
            "force-import": "Shows each file and its title, then asks",
            "lidarr-edition": "Shows the edition and each track, then asks",
            "add-title": "Shows Radarr/Sonarr's matches for the folder's name, then asks (nothing is searched)",
            "episode-search": "Radarr/Sonarr searches for this one episode now",
            "episode-releases": "Asks every indexer for this one episode: can take a minute or two",
            "queue-grab": "Skips the delay profile's wait: the download client gets it now",
            "unblock": "Shows the blocklist entry, then asks", "rename": "Shows the new file names, then asks",
            "plex-refresh": "Plex re-reads this item's metadata now",
            "plex-fix-date": "Shows the date Plex would get back, then asks",
            "ms-fix-date": "Shows the date the media server would get back, then asks",
            "ms-refresh": "The media server re-reads this item's metadata now",
            "nzbget-resume": "Starts NZBGet's downloads again",
            "ls-keep": "Holds it out of Leaving Soon now and stages Keep this copy on Changes (no Plex, Radarr or Sonarr change)",
            "snooze": "The upgrade search skips it for a while (this tool's own state only)",
            "unsnooze": "Ends your skip: the upgrade search may pick it again (nothing is searched now)",
            "snooze-series": "The upgrade search skips every season of this series for a while (this tool's own "
                             "state only)",
            "unsnooze-series": "The upgrade search may pick its seasons again (a season you skipped on its own stays "
                               "skipped)",
            "sweep-allow": "Shows the file(s) and the guard it lifts, then asks: the upgrade search may then replace "
                           "it (this tool's own state only)",
            "sweep-hold": "The upgrade search's guards hold it again (this tool's own state only, nothing is searched)",
            "prowlarr-retest": "Prowlarr runs its own test now. No setting changes",
            "arr-retest": "Radarr/Sonarr tests every enabled indexer now. No setting changes",
            "prowlarr-sync": "Asks first", "indexer-disable": "Shows the setting before and after, then asks", "indexer-suggested": "Shows each indexer's priority now and after, then asks",
            "indexer-priority": "Shows the setting before and after, then asks",
            "indexer-reject-blocklisted": "Shows the setting before and after, then asks",
            "prowlarr-app-reject": "Shows Prowlarr's setting before and after, then asks",
            "delay-protocol": "Shows the setting before and after, then asks",
            "mm-propers": "Shows the setting before and after, then asks",
            "mm-episode-title": "Shows the setting before and after, then asks",
            "indexer-delete": "Can't be undone: shows the indexer, then asks",
            "qbit-remove-done": "Shows each torrent, then asks. The files stay",
            "qbit-remove-done-files": "Shows which files would be deleted, then asks (a tick box)",
            "qbit-remove-unreg": "Shows each torrent, then asks. The files stay",
            "qbit-remove-unreg-files": "Shows which files would be deleted, then asks (a tick box)",
            "qbit-skip-files": "Shows the files the torrent client stops downloading, then asks",
            "qbit-tag-tracker": "Shows the tags, then asks", "qbit-tag-obsolete": "Shows the tag, then asks",
            "qbit-recheck": "The torrent client checks this torrent's files again, after you confirm",
            "qbit-undo": "Shows what goes back, then asks",
            "qbit-mover-resume": "Shows the torrents stopped for the Unraid mover, then asks",
            "qbit-space-resume": "Shows the torrents stopped because the disk was nearly full, then asks",
            "qbit-unlimit-seed": "Shows each torrent's limits now, then asks; Undo only where no app could remove it",
            "quarantine": "Shows where each file goes, then asks (a tick box); Undo moves them back",
            "quarantine-undo": "Shows what goes back, then asks",
            "quarantine-expire": "Shows each expired file and its age, then asks (a tick box). Can't be undone"}


# a confirm body's own first heading: the card shows it once, as its own <h2>
_DLG_H2_RX = re.compile(r"^\s*<h2>.*?</h2>", re.S)
# the red or amber alerts a confirm body opens with: they stay above What happens / What stays / Undo
_DLG_ALERTS_RX = re.compile(r"^(?:\s*<div class='banner [a-z]+' role=alert>.*?</div>)+", re.S)
# the item a confirm is about (a release and why it is listed), said before What happens: <p class=dlg-lead>
_DLG_LEAD_RX = re.compile(r"^(?:\s*<p class=dlg-lead>.*?</p>)+", re.S)
# the three fixed lines of a confirm, in this order (the keyword slots of render_confirm)
CONFIRM_SLOTS = (("does", "What happens:"), ("keeps", "What stays as it is:"), ("risk", "What can't be undone:"),
                 ("undo", "Undo:"))
# pages a confirm's Cancel goes back to that aren't in the sidebar under their own name
CONFIRM_BACK_EXTRA = {"/title": "the title", "/fix/review": "To fix", "/why-not": "Upgrade search",
                      "/wizard": "the setup wizard"}


def _html_words(h):
    """the plain text of a bit of the page's own HTML (a heading): tags dropped, entities read, spaces joined"""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", str(h or ""))).split())


def confirm_back_words(back):
    """the name of the page a confirm's Cancel goes back to ("Settings → Schedule", "Leaving Soon"), from the fixed
    page lists only (never from the request's own text); "" when it isn't a page the sidebar knows"""
    url = str(back or "").partition("#")[0]
    path, _, query = url.partition("?")
    if path == "/settings":
        tab = urllib.parse.parse_qs(query).get("tab", [""])[0]
        tab = SETTINGS_TAB_MOVED.get(tab, (tab,))[0]
        name = dict(SETTINGS_TABS).get(tab)
        return f"Settings → {name}" if name else "Settings"
    tabs = {u: n for _, _, ts in HUB_TABS for u, n in ts}
    return (tabs.get(url) or dict(NAV).get(path) or tabs.get(path) or CONFIRM_BACK_EXTRA.get(path)
            or (dict(NAV).get(NAV_HUB.get(path, NAV_SUB.get(path, ""))) or ""))


# the buttons that always delete a file (Replace file… and Delete this copy… are one: delete-file)
FILE_DELETE_ACTS = frozenset({"delete-file", "quarantine-expire"} | set(arrtool.REPLACE_ACTIONS + arrtool.REMOVE_FAKE_ACTIONS))


def act_deletes_files(f, preview):
    """1.3.0 (X11-2): whether this button's press deletes files, from the action and its own dry run: a file delete, a torrent
    removed with its files (not when they go to the quarantine), an import that replaces a file. In doubt: yes"""
    do, p = f.get("do"), preview if isinstance(preview, dict) else {}
    if do in FILE_DELETE_ACTS or queue_remove_needs_tick(f, preview):
        return True
    if do in arrtool.QBIT_DANGER_ACTIONS:
        return not p.get("quarantine")
    return do == "force-import" and any(r.get("replaces") for r in p.get("files") or [] if isinstance(r, dict))


def slot_html(kind, head, words, most=200):
    """one of a confirm's fixed lines. Words (HTML) longer than most go on in further paragraphs, split between two sentences
    and never inside a tag, so that no line of the card is a wall of text"""
    parts, part = [], ""
    for s in re.split(r"(?<=[a-z0-9)]\.) (?=[A-Z])", str(words)):
        if part and len(_html_words(f"{part} {s}")) > most and not _open_tag(part):
            parts.append(part)
            part = s
        else:
            part = f"{part} {s}" if part else s
    return "".join(f"<p class=dlg-{kind}>{'' if i else f'<b>{head}</b> '}{x}</p>" for i, x in enumerate(parts + [part]))


def _open_tag(html_):
    return len(re.findall(r"<[a-z]", html_)) != html_.count("</")


def render_confirm(title, body, action, fields, label, back, danger=False, tone=None, alt=None, check=None, inputs="",
                   current=None, does=None, keeps=None, undo=None, detail=None, risk=None, aside=None, form_id=None,
                   deletes=None):
    """the "are you sure?" page every higher-risk button goes through: a dialog card with what happens, Cancel on the
    left and the button on the right. The header bar is red for a delete or a queue removal (danger), green for
    Apply, blue for the rest (monitor, import, settings); it shows the body's first <h2>.
    does / keeps / undo (HTML the caller escaped, like body) are the three fixed lines, shown in this order under the
    heading and any alert the body opens with, before its tables: "What happens:", "What stays as it is:", "Undo:"
    (say "none: this can't be undone" where that is true). risk: what can't be taken back, on its own line ("What
    can't be undone:") between the two last, never filed under what stays. detail: ids, journal names, config keys and commands, in a
    "Details" fold at the end. body keeps the rest (the lead, tables, banners). label None: nothing to confirm (no
    button; the link reads "Back to …"). aside: (href, label) of a gentler way, a plain link beside Cancel
    (Replace file…'s Interactive Search instead): a page to go to, never a second button that writes.
    deletes: whether this press deletes files (act_deletes_files for a button; None: by the action in fields alone): the bin
    sign, on a red confirm. Never read from the button's words.
    form_id: the confirm form's id, for tick boxes in the body that belong to it (form=…: Apply to all's libraries)"""
    hidden = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(v)}'>" for k, v in fields.items()
                     if k != "confirmed") + "<input type=hidden name=confirmed value=1>"
    tone = tone if tone in ("bad", "pri", "info", "warn") else "bad" if danger else "pri" if action == APPLY_POST \
        else "info"
    m = re.match(r"\s*<h2>(.*?)</h2>", body, re.S)
    head = m.group(1) if m else _e(title)
    head = f"<span>{head}</span>" if "<" in head else head      # the bar is a flex row: a name in its own tag got gaps around it
    rest = _DLG_H2_RX.sub("", body, count=1)
    alerts = _DLG_ALERTS_RX.match(rest)
    alerts, rest = (alerts.group(0), rest[alerts.end():]) if alerts else ("", rest)
    lead = _DLG_LEAD_RX.match(rest)
    lead, rest = (lead.group(0), rest[lead.end():]) if lead else ("", rest)
    vals = {"does": does, "keeps": keeps, "risk": risk, "undo": undo}
    lines = "".join(slot_html(k, w, vals[k]) for k, w in CONFIRM_SLOTS if vals[k])
    fold = f"<details class=fold><summary>Details</summary>{detail}</details>" if detail else ""
    second = ""
    if alt and label:          # (label, fields to change): a second way to confirm, e.g. Unblock and search
        f2 = dict(fields, **alt[1])
        h2 = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(v)}'>" for k, v in f2.items()
                     if k != "confirmed" and v not in (None, "")) + "<input type=hidden name=confirmed value=1>"
        second = (f"<form class=inline method=post action='{_e(action)}'>{h2}<button>{_e(alt[0])}</button></form>")
    # check: a tick box the owner must tick (a delete that can't be undone); the server refuses without it too
    tick = (f"<label class=tick><input type=checkbox name=understood value=1 required> {_e(check)}</label> "
            if check else "")
    # the sidebar keeps the place the owner came from marked (the back page's path)
    if current is None:
        current = str(back or "").partition("#")[0].partition("?")[0] or None
    # a red confirm shows a warning sign; the bin on every one that deletes files (1.3.0, X11-2: a fact from the action)
    dele = " dlg-del" if tone == "bad" and (fields.get("do") in FILE_DELETE_ACTS if deletes is None else deletes) else ""
    side = (f"<a class='btn dlg-alt' href='{_e(aside[0])}'>{_e(aside[1])}</a>"
            if aside and str(aside[0]).startswith("/") else "")
    where = confirm_back_words(back)
    cancel = (("Cancel, back to " if label else "Back to ") + where) if where else ("Cancel" if label else "Back")
    fid = f" id={_e(form_id)}" if form_id and re.fullmatch(r"[a-z]{1,20}", str(form_id)) else ""
    button = (f"{second}<form{fid} class=inline method=post action='{_e(action)}'>{hidden}{inputs}{tick}<button "
              f"class='{CONFIRM_BUTTON.get(tone, 'pri')}'>{_e(label)}</button></form>" if label else "")
    # every confirm has the same plain head ("Confirm", no hub tabs or toolbar), whichever page it came from; the
    # browser tab names what it confirms (the heading's words when the caller's title is the bare "Confirm")
    return page("Confirm", h1="Confirm", doc_title=(_html_words(head) or None) if title == "Confirm" else title,
                current=current,
                body=f"<section class='dlg dlg-{tone}{dele}' aria-labelledby=dlg-h><h2 class=dlg-h id=dlg-h>"
                       f"{head}</h2><div class=dlg-b>{alerts}{lead}{lines}{rest}{fold}</div><div class=dlg-f>"
                       f"<a class=btn href='{_e(back)}'>{_e(cancel)}</a>{side}{button}</div></section>")


def confirm_lines(does=None, keeps=None, undo=None, detail=None, risk=None):
    """render_confirm's fixed lines and its Details fold, for a confirm body that is built whole (HTML the caller
    escaped): "What happens:", "What stays as it is:", "What can't be undone:" (risk, only where there is one),
    "Undo:" in that order, then the fold"""
    vals = {"does": does, "keeps": keeps, "risk": risk, "undo": undo}
    return ("".join(slot_html(k, w, vals[k]) for k, w in CONFIRM_SLOTS if vals[k])
            + (f"<details class=fold><summary>Details</summary>{detail}</details>" if detail else ""))


CLI_LINE_FN = lambda args: shlex.join(["python3", "arrtool.py", *args])   # noqa: E731  the running Service's cli_line()


def cli_code(*args):
    """U9-2: a command to paste, whole: with this install's files and, in a container, its docker exec"""
    return f"<code>{_e(CLI_LINE_FN(list(args)))}</code>"


class ConfirmText(str):
    """a confirm page's body (HTML) that also carries render_confirm's keyword slots in .slots (does, keeps, undo,
    detail): code that only wants the body still gets a plain string, _act_post passes the slots on"""
    slots = {}


def confirm_text(body, **slots):
    """body plus the three fixed lines and the Details fold of render_confirm (empty ones are dropped)"""
    t = ConfirmText(body)
    t.slots = {k: v for k, v in slots.items() if v and k in ("does", "keeps", "risk", "undo", "detail")}
    return t


def confirm_flat(t):
    """a ConfirmText's body and its slots as one string, the way the page shows them top to bottom (for tests and
    anything that wants all of a confirm's words)"""
    sl = getattr(t, "slots", {}) or {}
    return (str(t) + "".join(f"<p><b>{w}</b> {sl[k]}</p>" for k, w in CONFIRM_SLOTS if sl.get(k))
            + (f"<details><summary>Details</summary>{sl['detail']}</details>" if sl.get("detail") else ""))


# the bulk confirm's groups, by what the removal does to each download
QUEUE_BULK_GROUPS = collections.OrderedDict([
    ("files", "Removed with their files from the download client"), ("kept", "Off the queue, the torrent keeps seeding"),
    ("usenet", "Usenet: only off the queue, its files kept in the client"),
    ("queue", "Only off the queue (removing from the client is off)")])


def render_queue_bulk_confirm(p):
    """Queue → Remove the N flagged downloads…: every download a fresh read-only run would remove, what the removal
    does to each, and the undo (none here). The ids go back with the confirm, and arrtool re-checks each."""
    rows = p.get("rows") or []
    groups = collections.OrderedDict((k, []) for k in QUEUE_BULK_GROUPS)
    for x in rows:
        if x.get("protocol") == "usenet":
            g = "usenet"
        elif x.get("kept"):
            g = "kept"
        elif x.get("from_client"):
            g = "files"
        else:
            g = "queue"
        also = []
        if x.get("kept"):
            also.append(f"stays seeding: {x['kept']}")
        if x.get("blocklist"):
            also.append("release blocklisted")
        elif x.get("not_blocklisted"):
            also.append(f"not blocklisted ({x['not_blocklisted']})")
        elif x.get("protocol") == "usenet":
            also.append("not blocklisted")
        if x.get("search"):
            also.append("a new search starts")
        elif x.get("blocklist") and x.get("no_search"):
            also.append(f"no new search: {x['no_search']}")
        groups[g].append(f"<tr><td><b>{_e(x.get('title'))}</b><div class='mut rel' title='{_e(x.get('release'))}'>"
                         f"{_e(x.get('release'))}</div></td><td>{_e(x.get('instance'))}</td>"
                         f"<td>{_e(str(x.get('category') or '').replace('_', ' '))}<div class=mut>{_e(x.get('detail'))}"
                         f"</div></td><td>{_e('; '.join(also))}</td></tr>")
    trs = []
    for g, rs in groups.items():
        if rs:
            trs.append(f"<h3>{_e(QUEUE_BULK_GROUPS[g])} · {len(rs)}</h3><table><tr><th>download</th><th>library</th>"
                       "<th>why</th><th>also</th></tr>" + "".join(rs) + "</table>")
    n = len(rows)
    body = (f"<h2>Remove these {plural(n, 'download')}?</h2>"
            + "".join(f"<section class=warn><p><b>Queue cleaning stopped itself</b> on its last run in {_e(s)}, because "
                      "too many downloads looked bad at once (its safety stop); nothing was removed. Check why "
                      "so many downloads look bad before removing them.</p></section>"
                      for s in p.get("safety_stop") or []) +
            (f"<p class=warn>Not all of it: {_e(p['unread'])}.</p>" if p.get("unread") else "") +
            "<p>A fresh check of the queue just now flags each of them. Right before each removal it is checked "
            "again: a download that finished, moved on or is flagged for another reason by then is skipped, not "
            "removed. Blocklisted means Radarr/Sonarr won't grab that same release again.</p>"
            + "".join(trs)
            + (f"<p class=warn>{p['more']} more are flagged: they are not on this list and stay for now (at most "
               f"{QUEUE_BULK_MAX} per confirm). Press the button again afterwards.</p>" if p.get("more") else ""))
    inputs = "".join(f"<input type=hidden name=id value='{_e(x['id'])}'>" for x in rows if x.get("id") is not None) + \
        f"<input type=hidden name=n value='{n}'>"
    return render_confirm(
        "Remove flagged downloads", body, QUEUE_BULK_POST, {}, f"Remove {plural(n, 'download')}", "/queue",
        danger=True, check=QUEUE_BULK_UNDERSTOOD, inputs=inputs, deletes=bool(groups["files"]),
        does="Each download listed below leaves Radarr/Sonarr's queue now. A torrent also leaves the download client with "
             "its files, unless it is still seeding or another torrent shares them. A Usenet download only leaves "
             "the queue.",
        keeps="Usenet downloads' files in the download client, and torrents on private trackers (they stay "
              "seeding).",
        undo="none from here. A blocklisted release can be taken off Radarr/Sonarr's blocklist (Activity → Blocklist) and "
             "the title searched again. Deleted torrent files are gone.",
        detail="Each removal is recorded in the Activity log (Queue cleaning) first.")


def render_undo_confirm(p):
    """Undo this run…: every item the undo's dry run would put back (title, what, from → to), the undo of the undo,
    and the danger confirm's tick box. The journal's name goes back with the confirm; arrtool reads each item again."""
    rows = p.get("rows") or []
    trs = "".join(f"<tr><td><b>{_e(x.get('title'))}</b></td><td>{_e(x.get('change'))}</td>"
                  f"<td>{_e(x.get('from'))} → {_e(x.get('to'))}</td></tr>" for x in rows)
    n = len(rows) + _int(p.get("more"))
    run = journal_words(p.get("journal"))
    body = (f"<h2>Undo this run: put back {plural(n, 'change')} to {_e(p.get('label'))}?</h2>"
            f"<p>{_e(run)}. Each item below is still as that run left it (checked just now). Right before each "
            "change it is read again: an item that changed since (by you, or the server) is left alone.</p>"
            "<table><tr><th>title</th><th>what</th><th>now → after the undo</th></tr>" + trs + "</table>"
            + (f"<p class=mut>{p['more']} more are not listed here; the undo covers them too.</p>" if p.get("more")
               else "")
            + "".join(f"<p class=mut>{_e(x)}</p>" for x in p.get("summary") or []))
    inputs = f"<input type=hidden name=journal value='{_e(p.get('journal'))}'>" + (
        f"<input type=hidden name=back value='{_e(p['back'])}'>" if p.get("back") in UNDO_EXTRA_BACKS else "")
    return render_confirm(
        "Undo this run", body, UNDO_POST, {}, f"Undo {plural(n, 'change')}", p.get("back") or "/",
        danger=True, check=UNDO_UNDERSTOOD, inputs=inputs,
        does="Each item below goes back to how it was before that run.",
        keeps="Everything that run did not touch, and anything that changed since the run.",
        undo=("none by button. The undo adds its own entry to the Activity log and renames the files back. Give the real group… on "
              "<a href='/fix?area=legacy-group'>To fix → Legacy files with a known group</a> does it again after the next look."
              if LEGACYGROUP_JOURNAL_RX.match(str(p.get("journal") or "")) else
              f"none by button. The undo adds its own entry to the Activity log; Set to 1080p… on "
              f"<a href='/fix?area=hdr'>To fix → 4K HDR</a> sets a label again (at most {RESLABEL_MAX} files a press)."
              if RESLABEL_JOURNAL_RX.match(str(p.get("journal") or "")) else
              "none by button. The undo adds its own entry to the Activity log; Let the upgrade search replace… "
              "on <a href='/fix?area=language'>To fix → Audio language</a> gives the files the low score again."
              if REPLABEL_JOURNAL_RX.match(str(p.get("journal") or "")) else
              "none by button. The undo adds its own entry to the Activity log; Let the upgrade search replace… "
              "on <a href='/fix?area=dubbed'>To fix → Dubbed</a> gives the files the low score again."
              if REALLOW_JOURNAL_RX.match(str(p.get("journal") or "")) else
              "none by button. The undo adds its own entry to the Activity log and renames the files back; Fix the "
              "label… on <a href='/fix?area=mislabeled-remux'>To fix → Encodes Radarr/Sonarr holds as Remux</a> sets them "
              "again after the next audit."
              if QUALITY_JOURNAL_RX.match(str(p.get("journal") or "")) else
              "none by button. The undo adds its own entry to the Activity log and renames the files back. The next upgrade "
              "search can set a file again that was imported since it last looked."
              if SWEEP_QUALITY_JOURNAL_RX.match(str(p.get("journal") or "")) else
              "none by button. The undo adds its own entry to the Activity log and renames nothing. The next upgrade search "
              "can set a group again for a file that was imported since it last looked."
              if str(p.get("journal") or "").startswith("sweep-repairs-") else
              "none by button. The undo adds its own entry to the Activity log and renames nothing. A file whose name ends "
              "in another group is listed on <a href='/fix?area=group'>To fix → Release group stored wrong</a> again."
              if LABELS_JOURNAL_RX.match(str(p.get("journal") or "")) else
              "none by button. The undo adds its own entry to the Activity log, and the items it puts back are kept "
              "as they are (held): the job leaves them alone until the title changes again (an upgrade, or your rules "
              "for Leaving Soon)."),
        detail=f"Journal <code>{_e(p.get('journal'))}</code>")


def render_remuxlabel_confirm(p):
    """Fix the label…: every file the dry run would set (title, file, library, label now → after, why), the files it
    leaves as they are and why, the cap, the undo, and the tick box. Only the To fix row ids go back; arrtool reads
    each file again."""
    back, keep = gate_keeps(p, "/fix?area=mislabeled-remux")
    rows = p.get("rows") or []
    trs = "".join(f"<tr><td><b>{_e(x.get('title'))}</b><div class=mut>{_e(x.get('name'))}</div>"
                  f"<div class=mut>{_e(why_sentence(x.get('why')))}</div></td><td>{_e(x.get('library'))}</td>"
                  f"<td class=q><span class=nw>{_e(x.get('quality'))}</span> → <b class=nw>{_e(x.get('to'))}</b></td></tr>"
                  for x in rows)
    rtr = "".join(f"<li><b>{_e(x.get('title'))}</b> ({_e(x.get('library'))}){left_count(c)}: {_e(x.get('why'))}</li>"
                  for x, c in left_groups(p.get("refused")))
    n = len(rows)
    head = (f"<h2>Fix the Remux label of {plural(n, 'file')}?</h2>" if n else "<h2>Nothing here can be fixed</h2>")
    body = (head + "<p>Radarr/Sonarr holds these files as Remux, but each is an encode. This sets each file's quality to "
            "what it is (BluRay or WEB at its resolution), then has Radarr/Sonarr rename those files. Right before each "
            f"change the file is read again: one that changed since is left alone. At most {REMUX_LABEL_MAX} files "
            "a press.</p>"
            + ("<table><tr><th>title and file</th><th>library</th><th>label now → after</th></tr>" + trs + "</table>"
               if rows else "")
            + (f"<p class=mut>{_int(p['more'])} more are not listed here: press again for them after this.</p>"
               if p.get("more") else "")
            + (f"<p><b>Left as they are:</b></p><ul>{rtr}</ul>" if rtr else "")
            + left_out_html(p.get("left"), p.get("left_why"), "can't be fixed here"))
    inputs = "".join(f"<input type=hidden name=id value='{_e(i)}'>" for i in p.get("ids") or []) + \
        "".join(f"<input type=hidden name=file value='{_e(v)}'>" for v in p.get("files") or [])
    return render_confirm(
        "Fix the label", body, REMUX_POST, keep, f"Fix the label of {plural(n, 'file')}" if n else None,
        back, tone="warn",
        check=one_file_words(REMUX_LABEL_UNDERSTOOD, n) if n else None, inputs=inputs,
        does="Each file's quality in Radarr/Sonarr changes to what the file is, and Radarr/Sonarr renames those files (a name "
             "that carries the label gets the new one).",
        keeps="The files' contents: nothing is moved, deleted or searched.",
        undo=("<b>Undo this run…</b> on <a href='/activity?kind=undo'>Activity log → Undo</a> (Runs you can undo): it "
              "lists each file still as this left it, asks, and puts the old quality back (and renames them again). "
              "Each change is recorded in the Activity log first."),
        detail=f"{cli_code('repair-quality', '--undo', 'JOURNAL', '--apply')} (JOURNAL: the file under the state folder's "
               "journals that the result names)")


def render_legacygroup_confirm(p):
    """Give the real group…: every file the dry run would change (title, name now and after, group, score before and
    after, size), what is left out and why, and the tick boxes. Red for files that score lower afterwards. Only the To
    fix row ids and the listed files go back. arrtool reads each file again"""
    risk, fin = p.get("list") == "lower", p.get("list") == "finish"
    back, keep = gate_keeps(p, "/fix?area=" + ("legacy-risk" if risk else "legacy-group"))
    rows = p.get("rows") or []
    n, titles = len(rows), len({x.get("title") for x in rows})
    ids = "".join(f"<input type=hidden name=id value='{_e(i)}'>" for i in p.get("ids") or [])
    if fin:
        return render_confirm(
            "Finish a run that was cut off", f"<h2>Finish {plural(n, 'title')} that a run left halfway?</h2><ul>" + "".join(
                f"<li><b>{_e(x.get('title'))}</b> ({_e(x.get('library'))}): {plural(_int(x.get('files')), 'file')}</li>" if x.get("library") else
                f"<li><b>{_e(x.get('title'))}</b> can't be read whole: To fix says what to do with it</li>" for x in rows)
            + "</ul>", LEGACYGROUP_POST, keep, "Finish it" if n else None, back, tone="warn", check=LEGACYGROUP_UNDERSTOOD,
            inputs=ids, does="Each file with its new group gets its new name. Where that doesn't work out, the old group goes back.",
            keeps="Every other file.", undo="a title that is finished is undone with the run it belongs to.")
    size = sum(_int(x.get("size")) for x in rows)
    trs = "".join(
        f"<tr><td><b>{_e(x.get('title'))}</b><div class=mut>{_e(x.get('name'))}</div><div>→ {_e(x.get('new'))}</div></td>"
        f"<td>{_e(x.get('from') or '(none)')} → <b>{_e(x.get('to'))}</b></td><td class=num><span class=nw>{_int(x.get('score')):,} → "
        f"{_int(x.get('after')):,}</span></td><td class=num>{_e(saved_words(_int(x.get('size')) / 1e9))}</td></tr>" for x in rows)
    rtr = "".join(f"<li><b>{_e(x.get('title') or x.get('name') or x.get('file'))}</b>{left_count(c)}: {_e(x.get('why'))}</li>"
                  for x, c in left_groups(p.get("refused")))
    first = p.get("first") or {}
    under = [x for x in rows if arrtool.legacy_replaceable(x)]
    lose = "".join((
        f"<p class=err><b>{'This file scores' if n == 1 else 'These files score'} lower afterwards.</b> ",
        f"{'It falls' if n == 1 else 'All of them fall' if len(under) == n else f'{len(under):,} of them ' + ('falls' if len(under) == 1 else 'fall')} "
        "under the score where upgrades stop, so a new copy can replace "
        f"{'it' if len(under) == 1 else 'them'}: {_e(saved_words(sum(_int(x.get('size')) for x in under) / 1e9))} that may be downloaded again.</p>"
        if under else f"{'It stays' if n == 1 else 'All of them stay'} at or over the score where upgrades stop.</p>"))
    body = ((f"<h2>Give {plural(n, 'file')} in {_e(p.get('library'))} {'its' if n == 1 else 'their'} real group?</h2>" if n else
             "<h2>Nothing here can be changed now</h2>")
            + (lose if risk and n else "")
            + ("<p>Each title is changed in one step: first the group, then the name. If anything is off after that, the title gets "
               "its old group and name back and the run stops.</p>" if n else "")
            + (f"<p><b>The first press in this library does one title only.</b> Look at {_e(rows[0].get('title'))} in your media server "
               "afterwards, then press again for the rest.</p>" if n and not first else "")
            + (f"<table><tr><th>title, name now and after</th><th>group</th><th class=num>score</th><th class=num>size</th></tr>{trs}"
               f"</table><p class=mut>{plural(titles, 'title')}, {_e(saved_words(size / 1e9))} in all.</p>" if n else "")
            + (f"<p class=mut>{plural(_int(p['more']) + _int(p.get('over')), 'more file')} not in this press: press again after it.</p>"
               if _int(p.get("more")) + _int(p.get("over")) else "")
            + (f"<p><b>Left as they are:</b></p><ul>{rtr}</ul>" if rtr else "")
            + left_out_html(p.get("left"), p.get("left_why"), "can't be changed here"))
    inputs = ids + "".join(f"<input type=hidden name=file value='{_e(v)}'>" for v in p.get("files") or []) + (
        f"<label class=tick><input type=checkbox name=checked value=1 required> {_e(LEGACYGROUP_CHECKED)} "
        f"({_e(first.get('title'))})</label> " if first and n else "")
    return render_confirm(
        "Give the real group", body, LEGACYGROUP_POST, keep, f"Give {plural(n, 'file')} the real group" if n else None, back,
        danger=risk, tone="bad" if risk else "warn", inputs=inputs, check=one_file_words(LEGACYGROUP_UNDERSTOOD, n) if n else None,
        does="Radarr/Sonarr stores the real release group, then renames these files so the name says it too.",
        keeps="The files' contents. Nothing is searched, moved to another folder or deleted. Subtitles that Radarr/Sonarr knows are "
              "renamed with the file. Others beside it keep their name, and this tool can't see them.",
        undo="<b>Undo this run…</b> on <a href='/activity?kind=undo'>Activity log → Undo</a>: it lists each file that is still as this "
             "left it, asks, and puts the old group and name back, title by title.",
        detail="<code>python3 arrtool.py legacy-relabel --undo JOURNAL --apply --understood</code> (the journal is "
               "<code>journals/legacy-group-….jsonl</code>, named in the result)")


def legacygroup_bulk_button(items):
    """the two legacy lists' Give the ticked their real group… (LEGACYGROUP_POST with the ticked row ids), only when a row
    offers it. Off until a page password is set"""
    if not any(isinstance(i.get("gate"), dict) and i["gate"].get("action") == LEGACYGROUP_POST and i.get("library") for i in items or ()):
        return ""
    if not PAGE_AUTH_FN():
        return f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>Give the ticked their real group…</button> "
    return (f"<button formaction='{LEGACYGROUP_POST}' title='Lists the ticked files of one library and asks first "
            f"(at most {LEGACYGROUP_MAX} files a press)' data-kind=legacygroup>Give the ticked their real group…</button> ")


def render_reslabel_confirm(p):
    """Set to 1080p…: every file the dry run would set (title, file, library, measured frame, label now → after),
    the files it leaves as they are and why, the cap, the undo, and the tick box. Only the To fix row ids go back;
    arrtool reads each file again."""
    back, keep = gate_keeps(p, "/fix?area=hdr")
    rows = p.get("rows") or []
    trs = "".join(f"<tr><td><b>{_e(x.get('title'))}</b><div class=mut>{_e(x.get('name'))}</div></td>"
                  f"<td>{_e(x.get('library'))}</td><td>{_e(x.get('video'))}</td>"
                  f"<td class=q><span class=nw>{_e(x.get('from'))}</span> → <b class=nw>{_e(x.get('to'))}</b></td></tr>"
                  for x in rows)
    refused = p.get("refused") or []
    rtr = "".join(f"<li><b>{_e(x.get('title'))}</b> ({_e(x.get('library'))}){left_count(c)}: {_e(x.get('why'))}</li>"
                  for x, c in left_groups(refused))
    n = len(rows)
    tos = sorted({str(x.get("to") or "") for x in rows})
    head = (f"<h2>Set the quality label of {plural(n, 'file')}"
            # the confirm's heading is a flex row (icon, text): a non-breaking hyphen keeps "Bluray-1080p" whole
            + (f" to {_e(tos[0]).replace('-', chr(0x2011))}" if len(tos) == 1 else "") + "?</h2>" if n else
            "<h2>Nothing here can be set</h2>")
    body = (head + "<p>Radarr/Sonarr holds these files as 2160p, but their video is smaller, so it counts them as 4K: the "
            "profile's cutoff and upgrades treat them wrongly. This sets each label to the same source at the size "
            "the video really is. Right before each change the file is read again: one whose label or video changed "
            f"since is left alone. At most {RESLABEL_MAX} files a press.</p>"
            + ("<table><tr><th>title and file</th><th>library</th><th>video</th><th>label now → after</th></tr>"
               + trs + "</table>" if rows else "")
            + (f"<p class=mut>{_int(p['more'])} more are not listed here: press again for them after this.</p>"
               if p.get("more") else "")
            + (f"<p><b>Left as they are:</b></p><ul>{rtr}</ul>" if rtr else "")
            + left_out_html(p.get("left"), p.get("left_why"), "can't be set here"))
    inputs = "".join(f"<input type=hidden name=id value='{_e(i)}'>" for i in p.get("ids") or []) + \
        "".join(f"<input type=hidden name=file value='{_e(v)}'>" for v in p.get("files") or [])
    return render_confirm(
        "Set the quality label", body, RESLABEL_POST, keep, f"Set the label of {plural(n, 'file')}" if n else None,
        back, tone="warn", check=reslabel_check_words(n) if n else None, inputs=inputs,
        does="Each file's quality label in Radarr/Sonarr changes, and nothing else.",
        keeps=("The files themselves: nothing is renamed, moved, deleted or searched. So a file name that carries the "
               "label (such as “[Bluray-2160p]”) keeps the old one until the file is next renamed: the rename on "
               "<a href='/mismatches'>Mis-scored files</a> does that, and shows the new names first."),
        undo=("<b>Undo this run…</b> on <a href='/activity?kind=undo'>Activity log → Undo</a> (Runs you can undo): it "
              "lists each label still as this left it, asks, and puts those back. Each change is recorded in the "
              "Activity log first."),
        detail=f"{cli_code('fix-resolution-label', '--undo', 'JOURNAL', '--apply')} "
               "(without --apply it lists what it would put back). The journal is "
               "<code>journals/res-label-….jsonl</code>, named in the result.")


def replabel_no_button(why):
    """N16: the sentence a legacy-labeled To fix row gets in place of Let the upgrade search replace… when its
    library is one the page doesn't change (read only, add-on)"""
    return f" No Let the upgrade search replace… button here: {str(why or 'this library is not changed here')}."


def replabel_back(ids):
    """the To fix area a Let the upgrade search replace… press came from (its row ids' area, from the reasons'
    table), for the confirm's Cancel and its next steps"""
    areas = {str(i).split(":", 1)[0] for i in ids or []}
    known = {v["area"] for v in arrtool.REPLABEL_REASON_TABLE.values()}
    return f"/fix?area={next(iter(areas))}" if len(areas) == 1 and areas <= known else "/fix?area=language"


# the "Left as they are" list's one next step per reason code (relabel-replace's REPLABEL_LEFT_CODES; 1.0.8 building
# block 2): Monitor this title… / Monitor season N… (the existing monitor confirm, act do=monitor: no gate of its own),
# Apply the plan first (a link), a sentence where the page has no button, nothing where nothing is to do
REPLABEL_NEXT = {"title-unmonitored": "monitor", "season-unmonitored": "monitor-season",
                 "episode-unmonitored": "episode", "needs-plan": "plan", "remux": "kept", "keep": "kept"}
REPLABEL_AGAIN = "then press Let the upgrade search replace… again on To fix"


def replabel_next_step(x, back):
    """one "Left as they are" row's next step (HTML, "" for none): a Monitor… button that opens the arr's monitor
    confirm (the owner's press; it says what monitoring turns on), the plan link, or why there is no button"""
    code = REPLABEL_NEXT.get(str(x.get("code") or ""))
    lib, item = str(x.get("library") or ""), _int(x.get("item"))
    sn = x.get("season")
    sn = sn if isinstance(sn, int) and not isinstance(sn, bool) and sn >= 0 else None
    title = re.sub(r" S\d{2,4}\Z", "", str(x.get("title") or ""))[:200]
    if code in ("monitor", "monitor-season") and lib and item > 0 and (code == "monitor" or sn is not None):
        a = {"do": "monitor", "instance": lib, "item": str(item), "title": title,
             "label": "Monitor this title…" if code == "monitor" else f"Monitor season {sn}…"}
        if code == "monitor-season":
            a["season"] = str(sn)
        return (f"<div class=rnext>{act_form(a, back, 'small')} <span class=mut>Monitoring turns on Radarr/Sonarr's search "
                f"for it too (the confirm says what changes); {REPLABEL_AGAIN}.</span></div>")
    if code == "episode":
        link = (f" <a href='{_e(title_href(lib, item))}'>Open the title</a>" if lib and item > 0 else "")
        return (f"<div class=rnext><span class=mut>Monitor the episode in Sonarr (this page monitors a whole title or "
                f"season, not one episode), {REPLABEL_AGAIN}.</span>{link}</div>")
    if code == "plan":
        return (f"<div class=rnext><a href='/changes#plan'>Apply the plan first</a> <span class=mut>(Changes → Apply), "
                f"{REPLABEL_AGAIN}.</span></div>")
    if code == "kept":
        return "<div class=rnext><span class=mut>Nothing to do: it is kept as it is on purpose.</span></div>"
    return ""


LEFT_ROWS_MAX = 50              # the "Left as they are" lines a confirm shows (each a title or season, with its files)


def left_groups(refused, limit=LEFT_ROWS_MAX):
    """a confirm's "Left as they are" files as one line per title (a season's episodes, Sonarr) and reason, each with
    its file count, first-seen order (1.1.2, 71: a Keep season listed once, not once per episode) -> [(row, count)]"""
    by = collections.OrderedDict()
    for x in refused or []:
        if not isinstance(x, dict):
            continue
        k = (str(x.get("library") or ""), str(x.get("title") or ""), str(x.get("why") or ""), str(x.get("code") or ""))
        if k in by:
            by[k][1] += 1
        else:
            by[k] = [x, 1]
    return [(x, c) for x, c in list(by.values())[:limit]]


def left_count(c):
    """", 12 files" beside a "Left as they are" line that stands for more than one file"""
    return f", {plural(c, 'file')}" if _int(c) > 1 else ""


# 1.1.2 (74): why an "English is in the file, just not first" tip row has no Let the upgrade search replace…
FIRST_TIP_NO_REPLACE = ("its files score like any other copy, so there is nothing to give a low score: the fix is a "
                        "player setting (your media server's preferred audio language) or MKVToolNix, nothing to "
                        "download")
# 1.1.2 (74): a ticked "just not first" row whose files have a real release group, in a Managed library: its own
# button (relabel-real's not-first), not this one
FIRST_TIP_OWN_BUTTON = ("its files have a real release group, so this button (for legacy labels) leaves them out: "
                        "Let the upgrade search find copies with the language first for the ticked… is theirs")
# a pressed row id the last check doesn't list: said in these words, never with a library read from the posted id
ROW_GONE_WORDS = "this row is no longer on the page (the last check doesn't list it; Check again to refresh)"


def replabel_left_html(p):
    """the ticked rows a Let the upgrade search replace… press leaves out, with why (N16: a read-only or add-on
    library says so, so a missing button is never a mystery)"""
    k = _int(p.get("left"))
    if not k:
        return ""
    if not p.get("left_why"):
        return (f"<p class=mut>{plural(k, 'ticked row')} can't be given the low score here (no legacy-labeled file, "
                "or a library this page doesn't change).</p>")
    return left_out_html(k, p["left_why"], "can't be given the low score here")


def low_score_after(n, held):
    """What happens after a low-score press, up to "a new copy": a held file's copy waits until its guard is lifted"""
    if not held:
        return "After that the upgrade search downloads"
    if held >= n:
        return f"Once no guard holds {'it' if n == 1 else 'them'}, the upgrade search downloads"
    return "After that, for each file no guard holds, the upgrade search downloads"


def label_held_n(rows):
    """how many of a low-score confirm's files a guard of the upgrade search would still hold (the dry run's "held")"""
    return sum(1 for x in rows if isinstance(x.get("held"), list) and x["held"])


def low_score_head(rows):
    """1.1.3 (LOOK-1): a low-score confirm's heading: it asks what the upgrade search will really do with these files"""
    n, k = len(rows), label_held_n(rows)
    if not k:
        return f"<h2>Let the upgrade search replace {plural(n, 'file')}?</h2>"
    return (f"<h2>Give {plural(n, 'file')} the low score? The upgrade search still won't replace "
            + (("it" if n == 1 else "them") if k == n else f"{k} of them") + " yet</h2>")


def label_held_html(rows):
    """1.1.3 (PROB-1): on the confirm of both Let the upgrade search replace… presses: the listed files a guard of the
    upgrade search would still hold after the press (the dry run's "held"), each with why, and what lifts it. The score
    drop the press itself makes holds nothing. Files whose library's history was never read: not known yet, said"""
    held = [x for x in rows if isinstance(x.get("held"), list) and x["held"]]
    unknown = [x for x in rows if "held" in x and x["held"] is None]
    out = ""
    if held:
        lis = "".join(f"<li><b>{_e(x.get('title'))}</b> <span class=mut>{_e(x.get('name'))}</span>: " + " ".join(
            _e(sentence(held_words(h[1])).rstrip(".") + ".") for h in x["held"] if isinstance(h, list) and len(h) == 2)
            + "</li>" for x in held)
        lift = [x for x in held if all(isinstance(h, list) and h and h[0] in arrtool.SWEEP_ALLOW_GUARDS for h in x["held"])]
        one = len(held) == 1
        alone = one and len(rows) == 1           # the page is about this file only: not named again
        why = "".join(f"<p>{_e(re.sub(r'^Its file ', 'This file ', sentence(held_words(h[1]))).rstrip('.'))}.</p>" for h in held[0]["held"]
                      if isinstance(h, list) and len(h) == 2) if alone else f"<ul class=rleft>{lis}</ul>"
        out += (f"<div class='banner warn' role=alert><b>The upgrade search would still hold "
                f"{'this file' if alone else plural(len(held), 'file') + ' here'}.</b> The low score alone doesn't make it "
                f"replace {'it' if alone else 'this one' if one else 'these'}{'.' if alone else ':'}{why}"
                + (f"<p>To let it, press <b>Allow an upgrade…</b> on {'its' if one else 'each'} title page"
                   + ("." if len(lift) == len(held) else f" ({len(lift)} of these can be allowed; the others need a look "
                      "first).") + "</p>" if lift else
                   "<p>No press here lifts that: open the title and check its file first.</p>") + "</div>")
    if unknown:
        out += ("<p class=mut>Whether a guard of the upgrade search holds "
                + ("these files" if len(unknown) > 1 else "this file")
                + " isn't known yet: it hasn't read this library's grab history. Its next run does.</p>")
    return out


def render_replabel_confirm(p):
    """Let the upgrade search replace…: every file the dry run would give the low label (title, file, library, its
    reason and what the check saw, label now → after), the files it leaves as they are and why, the plan that must be
    applied first (no button then), the cap, the undo, and the tick box. Only the To fix row ids go back; arrtool
    reads each file again."""
    rows = p.get("rows") or []
    ids = [str(i) for i in p.get("ids") or []]
    back, keep = gate_keeps(p, replabel_back(ids))

    have = {str(x.get("reason")) for x in rows} or set(arrtool.REPLABEL_REASONS)
    why_words = " or ".join(v["lead"] for k, v in arrtool.REPLABEL_REASON_TABLE.items() if k in have)

    def seen(x):
        pr = list_text(x.get("problem"))
        return lang_problem_words(pr)[1] if LANG_RX.search(pr) else pr
    label = _e(p.get("label") or "LEGACYREPLACE")
    fmt = _e(p.get("format") or "Legacy import (replace)")
    trs = "".join(f"<tr><td><b>{_e(x.get('title'))}</b><div class=mut>{_e(x.get('name'))}</div></td>"
                  f"<td>{_e(x.get('library'))}</td>"
                  # V4 / V14: a Why wide enough not to wrap word by word; label over value on a phone
                  f"<td class=rwhy data-stk><b>{_e(REPLABEL_REASON_WORDS.get(str(x.get('reason')), '?'))}</b>"
                  f"<div class=mut>{_e(seen(x))}</div></td>"
                  f"<td class=q><span class=nw>{_e(x.get('from'))}</span> → <b class=nw>{_e(x.get('to'))}</b></td></tr>"
                  for x in rows)
    refused = p.get("refused") or []
    rtr = "".join(f"<li><b>{_e(x.get('title'))}</b> ({_e(x.get('library'))}){left_count(c)}: {_e(x.get('why'))}"
                  f"{replabel_next_step(x, back)}</li>" for x, c in left_groups(refused))
    n = len(rows)
    plan = [str(x) for x in p.get("needs_plan") or []]
    alert = (f"<div class='banner warn' role=alert><b>Apply the plan first.</b> The format that gives {label} its low "
             f"score (“{fmt}”) isn't in {_e(', '.join(plan))} yet. On <a href='/changes#plan'>Changes</a>, run the "
             "plan and press Apply…, then press this button again. Until then the new label would change no "
             "score.</div>" if plan else "")
    head = (low_score_head(rows) if n else
            "<h2>Apply the plan first</h2>" if plan else "<h2>Nothing here can be given the low score</h2>")
    one = n == 1
    held_n = label_held_n(rows)
    # V4: one short lead (What happens below says the rest once); the label names stay in the table and Details
    # LOOK-1: what a guard holds is an alert like the others: above What happens, never under the fixed buttons
    body = (head + alert + (label_held_html(rows) if held_n else "")
            + (f"<p>{'This file has' if one else 'Each of these files has'} a problem a new copy would fix: "
               + why_words + f". {'Its' if one else 'Their'} legacy import label scores "
               f"{'it' if one else 'them'} so high that the upgrade search never replaces "
               f"{'it' if one else 'them'}. Right before each change the file is read again: one whose label "
               f"changed, or whose problem is gone, is left alone. At most {REPLABEL_MAX} files a press.</p>"
               if n else "")
            + ("<p class=mut>Where a language you want is in the file, setting the preferred audio language in your "
               "media server fixes playback without downloading anything. This is for when you want new copies "
               "anyway.</p>" if any(x.get("reason") == "first-track" for x in rows) else "")
            + ("<table><tr><th>title and file</th><th>library</th><th>why</th><th>label now → after</th></tr>"
               + trs + "</table>" if rows else "")
            + ("" if held_n else label_held_html(rows))
            + (f"<p class=mut>{_int(p['more'])} more are not listed here: press again for them after this.</p>"
               if p.get("more") else "")
            + (f"<p><b>Left as they are:</b></p><ul class=rleft>{rtr}</ul>" if rtr else "")
            + replabel_left_html(p))
    # the files this page lists go back with the press: the apply writes only those (replabel_shown)
    shown = [f"{x.get('library')}:{x.get('file')}:{x.get('from')}:{x.get('reason')}" for x in rows]
    inputs = "".join(f"<input type=hidden name=id value='{_e(i)}'>" for i in p.get("ids") or []) + "".join(
        f"<input type=hidden name=file value='{_e(v)}'>" for v in shown if arrtool.REPLABEL_FILE_RX.match(v))
    return render_confirm(
        "Let the upgrade search replace", body, REPLABEL_POST, keep,
        f"Give {plural(n, 'file')} the low score" if n else None, back, tone="warn",
        check=low_score_check(REPLABEL_UNDERSTOOD, n, held_n) if n else None, inputs=inputs,
        does=(f"{'The' if one else 'Each'} file's release group label in Radarr/Sonarr becomes the low-scoring legacy "
              f"label (the table shows it), and nothing else now. {low_score_after(n, held_n)} a new copy "
              f"of {'the title' if one else 'each title, a few titles an hour,'} by your profiles' usual rules, and "
              "Radarr/Sonarr replaces the file when it imports one. The language guards score releases named as dubs or "
              "dual-audio copies down; one whose name doesn't say its languages can't be told apart, so To fix "
              f"checks {'the' if one else 'each'} new copy again. The Activity log notes "
              f"{'the' if one else 'each'} file's reason."),
        keeps=(f"{'The file itself' if one else 'The files themselves'}, for now: this press deletes, moves, renames "
               f"and searches nothing. {'It' if one else 'Each file'} stays until a better copy is imported."),
        risk=("A file already replaced: Radarr/Sonarr deletes the old file when it imports the new copy (into its "
              "Recycle Bin, if you set one), and Undo can't bring it back."),
        undo=("On <a href='/activity?kind=undo'>Activity log → Undo</a> (Runs you can undo), <b>Undo this run…</b> "
              "lists each file that still has the low-scoring label, asks, and puts its old label back. Each change "
              "is recorded in the Activity log first."),
        detail=f"The low-scoring label is {label} (its format: “{fmt}”). "
               f"{cli_code('relabel-replace', '--undo', 'JOURNAL', '--apply')} "
               "(without --apply it lists what it would put back). The journal is "
               "<code>journals/replace-label-….jsonl</code>, named in the result.")


def render_realow_confirm(p):
    """Let the upgrade search replace… for files with a real release group (relabel-real): every file the dry run
    would give the low label (title, file, library, reason and what the check saw, which check listed it, group now →
    after), the release the arr's history says it came from (N5), the no-subtitle warning (N4), the files left as they
    are and why, the plan that must be applied first, the writer switch while it is off (proposed, never turned on
    here), the cap, the undo, and the danger confirm's tick box. Only the To fix row ids and the listed files go
    back; arrtool reads each file again."""
    rows = [x for x in p.get("rows") or [] if isinstance(x, dict)]
    ids = [str(i) for i in p.get("ids") or []]
    back, keep = gate_keeps(p, replabel_back(ids))
    have = {str(x.get("reason")) for x in rows}
    label = _e(p.get("label") or "LEGACYREPLACE")
    fmt = _e(p.get("format") or "Legacy import (replace)")
    on = p.get("switch_on") is True
    words = arrtool.REPLABEL_REASON_WORDS

    def seen(x):
        return list_text(x.get("problem"))

    def grab(x):
        g = str(x.get("grab") or "")
        if not g:
            return ""
        if x.get("grab_blocked"):
            return f"<div class=mut>Came from {wrap_name(g)}, which {_e(arr_word(x.get('library')))} has blocklisted.</div>"
        # 1.1.3: a long release name wraps (held on one line it made the table wider than the page, its rows tall)
        return (f"<div class=warn>Came from {wrap_name(g)}, still allowed: the upgrade search can grab "
                "this same release again.</div>")
    trs = "".join(f"<tr><td><b>{_e(x.get('title'))}</b><div class=mut>{_e(x.get('name'))}</div>{grab(x)}</td>"
                  f"<td>{_e(x.get('library'))}</td>"
                  f"<td class=rwhy data-stk><b>{_e(words.get(str(x.get('reason')), '?'))}</b>"
                  f"<div class=mut>{_e(seen(x))}</div><div class=mut>Listed by the "
                  f"{'import' if x.get('reason') == 'not-first' else 'subtitle'} check</div></td>"
                  f"<td class=q><span class=nw>{_e(x.get('from'))}</span> → <b class=nw>{_e(x.get('to'))}</b></td></tr>"
                  for x in rows)
    refused = [x for x in p.get("refused") or [] if isinstance(x, dict)]
    rtr = "".join(f"<li><b>{_e(x.get('title'))}</b> ({_e(x.get('library'))}){left_count(c)}: {_e(x.get('why'))}"
                  f"{replabel_next_step(x, back)}</li>" for x, c in left_groups(refused))
    n = len(rows)
    one = n == 1
    plan = [str(x) for x in p.get("needs_plan") or []]
    alerts = ""
    if plan:
        alerts += (f"<div class='banner warn' role=alert><b>Apply the plan first.</b> The format that gives {label} "
                   f"its low score (“{fmt}”) isn't in {_e(', '.join(plan))} yet. On <a href='/changes#plan'>Changes"
                   "</a>, run the plan and press Apply…, then press this button again.</div>")
    if n and not on:
        alerts += ("<div class='banner warn' role=alert><b>This button is off.</b> Giving a file with a real release "
                   "group the low score is off until you turn it on: <a href='/settings?tab=rules&open=sub_audit"
                   "#int-sub_audit'>Settings → Rules → Subtitle check → Turn on…</a> (its own red confirm). Then "
                   "press this button again. Nothing was changed.</div>")
    grabs = [x for x in rows if x.get("grab") and not x.get("grab_blocked")]
    if grabs:
        alerts += (f"<div class='banner warn' role=alert><b>The same release can come back.</b> Radarr/Sonarr's history "
                   f"shows {'this file' if one else plural(len(grabs), 'file')} came from a release that is still "
                   "allowed, and nothing here blocklists it: the upgrade search may grab that same release again. "
                   "If it does, the title shows on To fix under <a href='/fix?area=loops'>Replaced with worse, or back and forth</a>.</div>")
    if "no-subtitle" in have:
        alerts += ("<div class='banner warn' role=alert><b>The new copy may have no subtitles either.</b> Nothing in "
                   "the scoring looks for subtitles, and release names rarely say which they have: the upgrade search "
                   "picks the best-ranked copy, which may be as bare as this one (or a lower rank than this file). "
                   "Search subtitles (Bazarr) is the fix that downloads nothing. Use this only when that found "
                   "nothing.</div>")
    if "not-first" in have:
        # 1.1.2 (74): what the owner gets, said plainly: a whole new copy, and nothing checks its track order
        alerts += ("<div class='banner warn' role=alert><b>This downloads a whole new copy to get the language you "
                   "want first.</b> The file you have already holds that language, behind another audio track: a "
                   "setting in your media server or player, or MKVToolNix, fixes it with no download. Nothing in the "
                   "scoring looks at the order of audio tracks, and release names rarely say it, so the new copy may "
                   "have it second too.</div>")
    go = n and on and not plan
    held_n = label_held_n(rows)
    # 1.1.3: never a question with no button to answer it: the heading says what is to do first
    head = ("<h2>Apply the plan first</h2>" if n and plan else
            f"<h2>Turn this on first ({plural(n, 'file')} {'listed' if held_n else 'can be replaced'})</h2>" if n and not on else
            low_score_head(rows) if n else
            "<h2>Apply the plan first</h2>" if plan else "<h2>Nothing here can be given the low score</h2>")
    if held_n:
        alerts = label_held_html(rows) + alerts if go else alerts + label_held_html(rows)
    leads = ", or ".join(v["lead"] for k, v in arrtool.REPLABEL_REASON_TABLE.items() if k in have)
    body = (head + alerts
            + (f"<p>{'This file has' if one else 'Each of these files has'} a release group, and a problem a new copy "
               f"would fix: {leads}. "
               + ("" if held_n else f"This gives {'it' if one else 'them'} the low score, so the upgrade search "
                  f"replaces {'it' if one else 'them'}. ")
               + f"Right before each change the file is read again: one whose group "
               f"changed, or whose problem is gone, is left alone. At most {REALLOW_MAX} files a press.</p>"
               if n else "")
            + ("<table><tr><th>title and file</th><th>library</th><th>why</th><th>release group now → after</th></tr>"
               + trs + "</table>" if rows else "")
            + ("" if held_n else label_held_html(rows))
            + (f"<p class=mut>{_int(p['more'])} more are not listed here: press again for them after this.</p>"
               if p.get("more") else "")
            + (f"<p class=mut>{_e(realow_more_words(p.get('series_more')).strip())}</p>"
               if _int(p.get("series_more")) > 0 else "")
            + (f"<p><b>Left as they are:</b></p><ul class=rleft>{rtr}</ul>" if rtr else "")
            + replabel_left_html(p))
    shown = [f"{x.get('library')}:{x.get('file')}:{x.get('reason')}:{x.get('from')}" for x in rows]
    inputs = "".join(f"<input type=hidden name=id value='{_e(i)}'>" for i in ids) + "".join(
        f"<input type=hidden name=file value='{_e(v)}'>" for v in shown if arrtool.REALLOW_FILE_RX.match(v))
    return render_confirm(
        "Let the upgrade search replace", body, REALLOW_POST, keep,
        f"Give {plural(n, 'file')} the low score" if go else None, back, danger=True,
        aside=(None if go or not n else ("/changes#plan", "Open Changes to apply") if plan else
               ("/settings?tab=rules&open=sub_audit#int-sub_audit", "Open its switch on Settings")),
        check=low_score_check(realow_check(n), n, held_n) if go else None, inputs=inputs,
        does=(f"{'The' if one else 'Each'} file's release group in Radarr/Sonarr becomes the low-scoring label "
              f"{label} (the table shows it), and nothing else now. {low_score_after(n, held_n)} a new copy "
              f"of {'the title' if one else 'each title, a few titles an hour,'} by your profiles' usual rules, and "
              "Radarr/Sonarr replaces the file when it imports one; "
              + ("the checks that listed them look" if len(have) > 1 else
                 "the import check looks" if have == {"not-first"} else "the subtitle check looks")
              + " at the new copy again."),
        keeps=(f"{'The file itself' if one else 'The files themselves'}, for now: this press deletes, moves, renames "
               f"and searches nothing. {'It keeps' if one else 'Each keeps'} its name on disk (a rename leaves it "
               "out while it has the label) and stays until a better copy is imported."),
        risk=("A file already replaced: Radarr/Sonarr deletes the old file when it imports the new copy (into its "
              "Recycle Bin, if you set one), and Undo can't bring it back. The new copy is picked by rank, not by "
              "its language or subtitles alone, so check it when it arrives."),
        undo=("On <a href='/activity?kind=undo'>Activity log → Undo</a> (Runs you can undo), <b>Undo this run…</b> "
              "lists each file that still has the low-scoring label, asks, and puts its old release group back "
              "exactly. Each change is recorded in the Activity log first."),
        detail=f"The low-scoring label is {label} (its format: “{fmt}”). "
               f"{cli_code('relabel-real', '--undo', 'JOURNAL', '--apply')} (without --apply it lists what it "
               "would put back). The journal is <code>journals/replace-real-….jsonl</code>, named in the result. "
               "The switch is <code>sub_audit.low_score_real_groups</code>.")


def render_relabel_confirm(p):
    """Relabel…: every file the dry run would relabel (title, file, stored → new group), counted and capped, the
    undo, and the tick box. Amber (1.3.0): no file changes. The To fix row's id and the listed files' ids go back; arrtool reads each again."""
    back, keep = gate_keeps(p, "/fix?area=group")
    rows = p.get("rows") or []
    trs = "".join(f"<tr><td><b>{_e(x.get('title'))}</b><div class=mut>{_e(x.get('file'))}</div></td>"
                  f"<td>{_e(x.get('from') or '(none)')} → <b>{_e(x.get('to'))}</b></td></tr>" for x in rows)
    n = len(rows)
    lib = _e(p.get("library"))
    body = (f"<h2>Fix the release group of {plural(n, 'file')} in {lib}: {_e(p.get('stored') or '(none)')} → "
            f"{_e(p.get('found'))}?</h2>"
            f"<p>{lib} remembers who released each file (its release group), and a file's score depends on it. For "
            "these files it remembered a different name than the one in the file name, so they score wrong. Right "
            f"before each change the file is read again: one whose group changed since is left alone. At most "
            f"{RELABEL_MAX} files a confirm.</p>"
            "<table><tr><th>title and file</th><th>remembered now → after</th></tr>" + trs + "</table>"
            + (f"<p class=mut>{_int(p['more'])} more are not listed here: press again for them after this.</p>"
               if p.get("more") else "")
            + "".join(f"<p class=mut>{_e(x)}</p>" for x in p.get("summary") or []))
    inputs = (f"<input type=hidden name=row value='{_e(p.get('row'))}'>"
              f"<input type=hidden name=files value='{_e('.'.join(str(_int(x.get('id'))) for x in rows))}'>")
    return render_confirm(
        "Relabel files", body, RELABEL_POST, keep, f"Fix the group of {plural(n, 'file')}", back,
        tone="warn", check=one_file_words(RELABEL_UNDERSTOOD, n), inputs=inputs,       # amber: the label can be put back
        does=f"This corrects what {lib} remembers as each file's release group.",
        keeps="The files themselves: nothing is renamed, moved or deleted.",
        undo=("<b>Undo this run…</b> on <a href='/activity?kind=undo'>Activity log → Undo</a> (Runs you can undo): it "
              "lists each file whose group is still as this left it, asks, and puts the old one back. Each change is "
              "recorded in the Activity log first."),
        detail=f"{cli_code('undo-labels', 'JOURNAL', '--apply')} (without --apply it lists what it would put back). The journal is "
               "<code>journals/labels-….jsonl</code>, named in the result.")


# the confirm button's look for each header tone: red where files or a blocklist are at stake, amber where the change
# can be undone, green for Apply and the rest
CONFIRM_BUTTON = {"bad": "danger", "warn": "amber", "pri": "pri", "info": "pri"}


def queue_remove_plan(preview):
    """the dry run of one queue removal (act --do=queue-remove --preview) in a confirm's preview, {} when it couldn't
    be had"""
    p = preview.get("plan") if isinstance(preview, dict) else None
    return p if isinstance(p, dict) else {}


UNTOLD_CLIENT_RX = re.compile(r"^(?:.+ reaches (?P<kind>.+) at .+, Optimizearr at .+|.+'s download client .+ isn't set up in "
                              r"Optimizearr)(?=, so a cross-seed)")


# 1.2.6: the cross-seed check's own words for a folder or file it couldn't read (_hardlink_index, _payload_files)
UNREAD_KEEPS_RX = re.compile(r"cross-seed check incomplete \(.+ (?:could not be read|is not readable here)\)|its files could not all be read")

# 1.2.7: and for a torrent whose files are missing here, or whose file list there was no time for (_away_reason)
AWAY_KEEPS_RX = re.compile(r"cross-seed check incomplete \(the files of .+ are missing here\)|.+ has a file in Deluge that isn't here,")
LATE_KEEPS_RX = re.compile(r"cross-seed check incomplete \(\d+ file lists? not read yet\)")
LIST_KEEPS_RX = re.compile(r"cross-seed check incomplete \(the file list of .+ couldn't be read just now\)")


def untold_client_help(why, confirm=False):
    """1.2.1: ("why every torrent stays", what to do) when a torrent stays because Radarr or Sonarr names a torrent client
    at another address than Optimizearr does, or one that isn't set up here, or because it is in an app's root folder
    (a root folder that is the whole share holds every torrent), or because a folder couldn't be read; else ("", ""). confirm: said on a Remove… confirm, where
    no next check follows the button"""
    if "it is in (or holds) an app's root folder" in str(why or ""):
        return "It is in an app's root folder, or around it", (
            "If that folder isn't your library but a shared one, such as /data or /downloads, correct the root folder in Radarr "
            "or Sonarr (Settings → Media Management). If only the paths look alike, fill in Settings → General → Folders.")
    if UNREAD_KEEPS_RX.match(str(why or "")):
        return "A file or folder among the torrents couldn't be read", (
            "Let the container's user read it (the container's PUID and PGID), and check that its disk or mount is there.")
    if AWAY_KEEPS_RX.match(str(why or "")):
        return "The files of another torrent are missing here", (
            "If their disk or mount is away, bring it back and restart this container. If the files are really gone, delete that "
            "torrent in its client.")
    if LATE_KEEPS_RX.match(str(why or "")):
        return "Other torrents' files are missing here, and there was no time to read all their file lists", (
            "Cancel and press Remove… again in a minute: the check goes on from there." if confirm else
            "You don't have to do anything: the next check goes on from there.")
    if LIST_KEEPS_RX.match(str(why or "")):
        return "The file list of another torrent couldn't be read", (
            ("Cancel and press Remove… again in a minute. If it says this again, " if confirm else
             "The next check asks for it again. If this stays, ")
            + "that torrent's client doesn't answer: restart the client, or delete that torrent in it.")
    m = UNTOLD_CLIENT_RX.match(str(why or ""))
    if not m:
        return "", ""
    where = "(Settings → Download Clients)"
    return m.group(0), (
        f"If that is one {m.group('kind')}, use the same address in Radarr, Sonarr and Optimizearr {where}. If it is a "
        "second one, add it under Integrations." if m.group("kind") else
        f"Set it up under Integrations, or delete it in the app {where} if you no longer use it.")


def queue_remove_stays(f, preview):
    """1.1.3 (B-07): a Remove… confirm that says the torrent stays in the client: it posts keep=1, so the removal
    leaves it there whatever a fresh check says by then"""
    return f.get("do") == "queue-remove" and queue_remove_kind(f, preview) in ("kept", "keptblock")


def queue_remove_kind(f, preview):
    """a queue removal's consequence: "usenet" (only the arr's record goes), "kept" (1.1.3, B-07: a torrent the
    removal's own check keeps in the client, by the dry run in preview["plan"]), "keptblock" (the same, and the release
    blocklisted), "blocklist" (a torrent's files deleted and the release blocklisted), "torrent" (a torrent's files
    deleted), "unknown" (the client wasn't read)"""
    proto = (preview or {}).get("protocol") if isinstance(preview, dict) else None
    if proto == "usenet":
        return "usenet"
    plan = queue_remove_plan(preview)
    if plan.get("keep"):
        return "keptblock" if plan.get("blocklist") else "kept"
    if proto == "torrent":
        return "blocklist" if f.get("blocklist") == "1" else "torrent"
    return "unknown"


def queue_remove_blocklist(f, preview):
    """1.2.11 (press-3): what a Remove and blocklist… confirm posts as blocklist: "1" for a torrent whose files go, "kept" for
    one that stays and whose release the page says is blocklisted, "" where the page says it can't be (Usenet: never).
    act_args refuses "1" for one that stays: a page that doesn't say which"""
    kind = queue_remove_kind(f, preview)
    return "kept" if kind == "keptblock" else "" if kind in ("kept", "usenet") else f.get("blocklist")


QUEUE_REMOVE_LABEL = {"usenet": "Take it off the queue", "torrent": "Remove and delete its files",
                      "kept": "Take it off the queue, keep the torrent",
                      "keptblock": "Take it off the queue and blocklist it",
                      "blocklist": "Remove, delete its files and blocklist", "unknown": "Remove it from the queue"}
# decision 7 (2026-12-21): the Queue row's "Remove from the queue, keep the torrent and its files" (queue-keep)
QUEUE_KEEP_LABEL = "Take it off the queue, keep the torrent"
QUEUE_KEEP_UNDO = "none needed; Radarr/Sonarr may grab it again."


def queue_remove_needs_tick(f, preview):
    """8a: a Remove… confirm whose removal may delete a torrent's files (anything but a known Usenet
    download or a torrent its own check keeps in the client)"""
    return f.get("do") == "queue-remove" and queue_remove_kind(f, preview) not in ("usenet", "kept", "keptblock")


def delete_file_label(f):
    return "Replace file" if f.get("after") == "search" else "Delete this copy"


# N14: what monitoring turns on besides the flag, said on every Monitor… confirm (the title page's and the Let the
# upgrade search replace… confirm's Monitor this title…)
MONITOR_ALSO_WORDS = ("Monitoring also turns on Radarr/Sonarr's own searching for it: missing episodes (or a missing film) "
                      "and new releases on RSS are grabbed from now on, and the upgrade search looks at its files "
                      "again. If Leaving Soon unmonitored this title, it is safe for now, but Leaving Soon can offer it again "
                      "later. To keep it for good, give it a keep tag in Radarr/Sonarr, or press Stage: Keep this copy on its row "
                      "once the Leaving Soon page lists it again.")

# 1.2.8 (H2-4): turning a season on, said where a season is meant (a whole series changes only its own flag)
SEASON_ALL_ON_WORDS = "Sonarr turns on every episode of the season, also ones you turned off by hand."


ACT_BUTTON_LABEL = {"grab": "Grab it anyway", "unmonitor": "Unmonitor this title", "monitor": "Monitor this title", "unblock": "Unblock this release",
                    "plex-fix-date": "Put the date added back", "ms-fix-date": "Put the date added back",
                    "replace-corrupt": "Delete the file and search", "remove-fake": "Delete this file",
                    "sweep-allow": "Let the upgrade search replace it"}


def act_button_label(f, preview):
    """a higher-risk button's confirm button: the verb and the object, with the count where the page knows it"""
    do = f.get("do")
    p = preview if isinstance(preview, dict) else {}
    if do == "queue-remove":
        return QUEUE_REMOVE_LABEL[queue_remove_kind(f, preview)]
    if do == "queue-keep":
        return QUEUE_KEEP_LABEL
    if do == "delete-file":
        return delete_file_label(f)
    if do in arrtool.CLIENT_ACTIONS:
        return client_button_label(do, p)
    if do in arrtool.FIX_ACTIONS:
        return fix_parts(f, p)[1] if do in arrtool.FIX_FIELD_ACTIONS or do in arrtool.FIX_COMPUTED_ACTIONS else \
            FIX_CONFIRM_LABEL.get(do, "Confirm")
    if do in ("force-import", "lidarr-edition"):
        return f"Import {plural(len([x for x in p.get('files') or [] if isinstance(x, dict)]), 'file')}"
    if do == "import":
        n = len([ln for ln in str(preview or "").splitlines() if IMPORT_LINE_RX.match(ln)])
        return f"Import {plural(n, 'file')}" if n else "Import this download"
    if do == "rename":
        return f"Rename {plural(len([x for x in p.get('files') or [] if isinstance(x, dict)]), 'file')}"
    if do == "add-title":
        return "Add to Radarr" if p.get("app") == "radarr" else "Add to Sonarr"
    if do == "ms-refresh":
        return f"Refresh in {arrtool.MS_LABEL.get(f.get('server'), 'the media server')}"
    return ACT_BUTTON_LABEL.get(do, "Confirm")


# Replace file…'s confirm, when nothing looks for the title after the one search (arrtool's file_unmonitored)
REPLACE_UNMONITORED = {"movie": "This movie isn't monitored.", "series": "This series isn't monitored.",
                       "episode": "This episode isn't monitored.",
                       "episodes": "These episodes aren't monitored.",
                       "some": "Not every episode in this file is monitored.",
                       "setting": "This app stops monitoring a title when its file is deleted (Settings → Media "
                                  "Management → Unmonitor Deleted Movies or Episodes)."}


def replace_search_words(p):
    """what a file's delete is followed by, from arrtool's file_search_plan in the confirm's preview: "searches for a new
    copy of this one episode", "… of the 2 episodes in it: S01E01 and S01E02", "searches all of season 2 for a new
    copy"; plain "searches for a new copy" when the preview couldn't be had. HTML-safe"""
    p = p if isinstance(p, dict) else {}
    eps = [str(x) for x in p.get("episodes") or [] if isinstance(x, str)] if isinstance(p.get("episodes"), list) else []
    if p.get("search") == "season":
        return f"searches all of season {_int(p.get('season'))} for a new copy"
    if len(eps) > 1:
        return f"searches for a new copy of the {len(eps)} episodes in it: {_e(', '.join(eps[:-1]))} and {_e(eps[-1])}"
    return "searches for a new copy" + (" of this one episode" if len(eps) == 1 or p.get("one_episode") is True else "")


def replace_unmonitored_html(p):
    """Replace file…'s warning when nothing looks for the title (or some of its episodes) after the one search, or ''"""
    p = p if isinstance(p, dict) else {}
    why, many = p.get("unmonitored"), isinstance(p.get("episodes"), list) and len(p["episodes"]) > 1
    words = REPLACE_UNMONITORED.get("episodes" if why == "episode" and many else why)
    if not words:
        return ""
    if why == "some":
        return (f"<b>{words}</b> If this one search finds nothing, nothing looks again for the ones that aren't, and "
                "they aren't on Wanted: they stay missing until you search for them or monitor them.")
    it = "them" if many else "it"
    return (f"<b>{words}</b> If this one search finds nothing, nothing looks for {it} again and "
            f"{'they aren' if many else 'it isn'}'t on Wanted: {'they stay' if many else 'it stays'} missing until you "
            f"search for {it} or monitor {it}.")


def replace_file_aside(f):
    """Replace file…'s gentler way, beside Cancel: the title page, where its Interactive Search lists releases and
    grabs only the one picked (a link, never a write). None for any other confirm"""
    if f.get("do") != "delete-file" or f.get("after") != "search" or _int(f.get("item")) <= 0:
        return None
    return title_href(f.get("instance"), f.get("item")), "Interactive Search instead"


def file_now_html(f, preview):
    """1.2.8: the title and the file that go, as the app has them now; without the preview's answer the row's own path (the
    name is compared once more right before the delete)"""
    pv = preview if isinstance(preview, dict) else {}
    if not pv.get("title") or not pv.get("path"):
        return f"<code>{_e(f.get('path') or '')}</code>"
    return f"<b>{_e(pv['title'])}</b>, <code>{_e(short_path(pv['path']))}</code>"


def delete_file_bin(preview):
    """the arr's Recycle Bin as the preview read it: its path, "" (none set) or None (not known)"""
    if not isinstance(preview, dict) or "recycle" not in preview:
        return None
    return str(preview.get("recycle") or "").strip()


def discard_confirm_text(staged, moved=False):
    """Changes → Discard staged changes…: what goes. moved: the list changed after this page showed it"""
    return (f"<h2>Discard {plural(len(staged), 'staged change')}?</h2>" +
            ("<p class=warn>The staged list changed while this page was open. Nothing was discarded yet: this is the "
             "list now.</p>" if moved else "") + "<ul>" + "".join(f"<li>{_e(d)}</li>" for d in staged) + "</ul>" + confirm_lines(
                does="These changes are taken off Changes. They were never applied.",
                keeps="Your live settings, Radarr and Sonarr are not touched.",
                undo="none. Stage them again to get them back.", detail="The folder is <code>/config/pending/</code>."))


IMPORT_LINE_RX = re.compile(r"^\s*IMPORT (.+?) \((\d+(?:\.\d+)?) GB, ([^)]*)\)(?: (.*?))? -> (.+)$")


# the lines arrtool import-as prints for the files the library has now that go first, and its last line
IMPORT_GONE_RX = re.compile(r"^\s*REPLACES (.+) \((\d+(?:\.\d+)?) GB, ([^)]*)\)(?: ([^()]*))?$")
IMPORT_KEY_RX = re.compile(r"^KEY ([0-9a-f]{16}) \((\d+) in, (\d+) replaced\)$")


def import_replaces(txt):
    """import-as's look -> ([{"id", "file", "size", "quality", "episodes"}] it replaces, the Recycle Bin: its folder, "" for
    none, None when it couldn't be read)"""
    gone, recycle = [], None
    for ln in str(txt or "").splitlines():
        m, s = IMPORT_GONE_RX.match(ln), ln.strip()
        if m:
            gone.append({"id": len(gone), "file": m.group(1), "size": float(m.group(2)) * 1e9, "quality": m.group(3),
                         "episodes": m.group(4) or ""})
        elif s.startswith("NO RECYCLE BIN"):
            recycle = ""
        elif s.startswith("RECYCLE BIN /") or re.match(r"RECYCLE BIN ([A-Za-z]:|\\)", s):
            recycle = s[len("RECYCLE BIN "):]
    return gone, recycle


def import_preview_key(txt):
    """the fingerprint the look prints (its KEY line). Refused when the page can't show every file the look counted"""
    lines = str(txt or "").splitlines()
    m = next((m for m in map(IMPORT_KEY_RX.match, reversed(lines)) if m), None)
    if not m or (int(m.group(2)), int(m.group(3))) != (sum(1 for x in lines if IMPORT_LINE_RX.match(x)),
                                                       len(import_replaces(txt)[0])):
        raise ValueError("what this import would bring in or replace couldn't be read. Nothing was imported; import it in "
                         "Radarr/Sonarr by hand")
    return m.group(1)


def import_confirm_text(f, preview):
    """Import…'s confirm: the title in the heading, each file the import would bring in as a row (file → title ·
    quality · size), anything it refuses, what happens afterwards and the undo. The import command's own output stays
    in the Details fold"""
    lib = _e(f.get("instance", ""))
    title = str(f.get("title") or "")
    txt = str(preview or "")
    rows, refused = [], []
    for ln in txt.splitlines():
        m = IMPORT_LINE_RX.match(ln)
        if m:
            rows.append(f"<tr><td><code>{wrap_name(m.group(1))}</code></td><td>{_e(m.group(5))}"
                        + (f" <span class=mut>{_e(m.group(4))}</span>" if m.group(4) else "")
                        + f"</td><td>{_e(m.group(3))}</td><td class=num>{_e(m.group(2))} GB</td></tr>")
        elif ln.strip().startswith("REFUSED "):
            refused.append(ln.strip()[len("REFUSED "):])
    head = f"<h2>Import {_e(title)} into {lib}?</h2>" if title else f"<h2>Import this download into {lib}?</h2>"
    if rows:
        body = ("<p>Nothing has been imported yet. These files go in:</p><table><tr><th>file</th><th>as</th>"
                "<th>quality</th><th class=num>size</th></tr>" + "".join(rows) + "</table>")
    else:
        body = f"<p>What the import would do (nothing has been imported yet):</p><pre>{_e(txt)}</pre>"
    if refused:
        body += "<p class=warn>Refused:</p><ul>" + "".join(f"<li>{_e(x)}</li>" for x in refused[:20]) + "</ul>"
    gone, recycle = import_replaces(txt)
    body += force_import_replaces_html([{"replaces": gone}], recycle)
    return confirm_text(
        head + body,
        does=import_first_words(gone) + "Radarr/Sonarr copies each file into the title's folder, or links it so it takes no extra space (a hardlink).",
        keeps="The download itself stays in the download client (a torrent keeps seeding).",
        undo=import_replaced_undo(f.get("instance"), recycle) if gone else import_undo_words(f.get("instance")),
        detail=f"The import command's output:<pre>{_e(txt)}</pre>" if rows else "")


def copies_kept_html(f, freed_said=False, live=None, unchecked=""):
    """Delete this copy…: the space it frees (unless the arr's preview said it) and which copies stay. live: the
    preview's own list, read from the other libraries just now; without it (the preview couldn't be had) no copy is
    called kept: the storage report can be a week old. unchecked: arrtool's sentence on a copy nobody looked for on the
    disk (copies_unchecked_words)"""
    try:
        k = COPIES_KEPT_FN(str(f.get("instance") or ""), f.get("item"), f.get("file")) or {}
    except Exception:
        k = {}
    bits = []
    if not freed_said and isinstance(k.get("frees"), (int, float)) and k["frees"] > 0:
        bits.append(f"Frees <b>{_e(size_text(k['frees']))}</b>.")
    keeps = [x for x in live or [] if isinstance(x, (list, tuple)) and len(x) == 3]
    if live is None:
        bits.append("The other libraries couldn't be read just now. They are read again right before the delete, which "
                    "stops when none of them has a copy.")
    if keeps:
        # B7: the quality ("Bluray-1080p") and the size never break at their hyphen or space on a phone
        bits.append("Keeps: " + "; ".join(f"<b>{_e(n)}</b>" + (f", <span class=nw>{_e(q)}</span>" if q else "")
                                          + f", <span class=nw>{_e(size_text(b))}</span>"
                                          for n, q, b in keeps) + ".")
    warn = _e(unchecked).replace("set the storage folders", "<a href='/settings?tab=general#folders'>set the storage folders</a>") \
        if keeps and isinstance(unchecked, str) else ""
    return (f"<p>{' '.join(bits)}</p>" if bits else "") + (f"<p class=warn>{warn}</p>" if warn else "")


RENAME_GROUP_RX = re.compile(r"-([A-Za-z0-9][A-Za-z0-9_]{1,30})(?:\.[A-Za-z0-9]{2,4})?\Z")
RENAME_CODEC_RX = re.compile(r"(?<![A-Za-z0-9])(x\.?26[45]|h\.?26[45]|hevc|avc)(?![A-Za-z0-9])", re.I)


# a name's "-<tail>" that is part of a quality, source or audio word (WEB-DL, Blu-ray, DTS-HD MA, AAC-LC, DTS-X,
# DD-EX), a resolution or a year: never a release group, so the "loses the release group" warning skips it
RENAME_NOT_GROUP_RX = re.compile(r"(?:dl|ray|hd|ma|lc|x|es|ex|hr|rip|atmos|sdr|hdr|hdr10|dv|remux|proper|repack|"
                                 r"internal|multi|web|bluray|webrip|hdtv|\d+|\d{3,4}[pi])\Z", re.I)


def rename_name_complete(name):
    """a rename's new name carries both the codec and a release group (its last "-<word>", not a quality word)"""
    n = os.path.basename(str(name or ""))
    mg = RENAME_GROUP_RX.search(n)
    return bool(RENAME_CODEC_RX.search(n) and mg and not RENAME_NOT_GROUP_RX.match(mg.group(1)))


def rename_losses(old, new):
    """what a rename's new name drops that the old one had: ["the release group (SEV)", "the codec (x265)"]. The
    group is the old name's last "-<word>", unless that word is a quality, audio or year word (WEB-DL, Blu-ray)"""
    o, n = os.path.basename(str(old or "")), os.path.basename(str(new or ""))
    out = []
    mg = RENAME_GROUP_RX.search(o)
    if mg and RENAME_NOT_GROUP_RX.match(mg.group(1)):
        mg = None
    if mg and not re.search(r"(?<![A-Za-z0-9])" + re.escape(mg.group(1)) + r"(?![A-Za-z0-9])", n, re.I):
        out.append(f"the release group ({mg.group(1)})")
    mc = RENAME_CODEC_RX.search(o)
    if mc and not RENAME_CODEC_RX.search(n):
        out.append(f"the codec ({mc.group(1)})")
    return out


# the three lines of both rename confirms (one title and Rename selected…), what can go wrong (the Naming fix's batch says
# it too) and the tick box of a rename of many files
RENAME_DOES = "Radarr/Sonarr renames these files on disk to its naming format."
RENAME_KEEPS = "The files' contents, their folders and every other file."
RENAME_UNDO = "none by button. Rename the files back in Radarr/Sonarr."
RENAME_RISK = ("<b>What can go wrong:</b> a media server may treat a renamed file as new, and lose its watched mark or date "
               "added.")
RENAME_CHECK = "I read the new names: no button puts the old ones back"


def rename_risk_html(unchecked=()):
    """1.3.0 (X11-1): what can go wrong with a rename, and which libraries have no renamed title the owner checked in the
    media server yet (the Naming fix's pilot, step 3)"""
    libs = sorted(unchecked or ())
    return (f"<p>{RENAME_RISK} <a href='/media?server=plex'>Media servers → Plex</a> finds those.</p>" + (
        f"<p>You haven't checked a renamed title of {_e(', '.join(libs))} in your media server yet. <a href='/naming'>Naming "
        "fix</a>, step 3, renames one title for you to check first.</p>" if libs else ""))


def rename_warn_html(files, naming_todo=None):
    """a rename confirm's amber lines above its tick: the library's naming format not set yet (the Naming fix's step
    2), and each new name that loses the release group or the codec the old one had. Words only: what is sent is
    the arr's own rename, unchanged"""
    out = []
    # B4-B6: the naming-format warning only when an After name really lacks the codec or a release group (a format
    # that already gives "Drive (2011) [Bluray-1080p][x265]-Prof.mkv" needs no "may leave them out")
    if naming_todo and files and all(isinstance(x, dict) and rename_name_complete(x.get("new")) for x in files):
        naming_todo = None
    if naming_todo:
        out.append("<p class=warn>This library's naming format doesn't carry the codec and the release group yet, so "
                   "the new names may leave them out and the files still score wrong. Set it first: "
                   "<a href='/naming'>Naming fix</a>, step 2.</p>")
    lost = []
    for x in files or []:
        if isinstance(x, dict):
            ls = rename_losses(x.get("old"), x.get("new"))
            if ls:
                lost.append(f"<li><code>{wrap_name(os.path.basename(str(x.get('new') or '')))}</code> loses "
                            f"{_e(' and '.join(ls))}</li>")
    if lost:
        out.append(f"<div class=warn><p>{plural(len(lost), 'new name')} {'loses' if len(lost) == 1 else 'lose'} what "
                   "Radarr/Sonarr scores by:</p><ul>" + "".join(lost[:10]) + "</ul>"
                   + (f"<p class=mut>And {len(lost) - 10} more.</p>" if len(lost) > 10 else "") + "</div>")
    return "".join(out)


# where Unblock… is, for a queue removal's Undo (a link to the real place, not "this page")
QUEUE_BLOCKLIST_LINK = "<a href='/queue#q-blrep'>Queue → Blocklist, by reason</a>"


def grab_needs_confirm(f):
    """Grab anyway… on a torrent the indexer reported with no seeders (the release list's seeds=0): a confirm page
    that says so first. Only words: the grab itself is the same write, and a Grab without the field goes as before"""
    return f.get("do") == "grab" and f.get("seeds") == "0"


def act_confirm_text(f, preview=None, naming_todo=None):
    """what a higher-risk button will do, in words, for its confirm page. A ConfirmText: the body, and in .slots the
    What happens / What stays / Undo lines and the Details fold that render_confirm shows under the heading"""
    what = _e(f.get("title") or f"#{f.get('item')}") + (f" season {_e(f['season'])}" if f.get("season") else "")
    lib = _e(f.get("instance", ""))
    do = f.get("do")
    if do == "grab":
        rel = _e(f.get("release") or "this release")
        return confirm_text(
            f"<h2>Grab a release with no seeders for {what}?</h2>"
            f"<p class=pans>The indexer reported <b>no seeders</b> for <b>{rel}</b> when you searched. A torrent with no "
            "seeders usually stalls in the download client and never finishes; the count can be out of date, so it "
            "is yours to try.</p>",
            does=f"<b>{lib or 'Radarr/Sonarr'}</b> sends this release to your download client, as Interactive Search in "
                 "Radarr/Sonarr does.",
            keeps="Your current file, if there is one: it is replaced only when a download finishes and imports.",
            undo="remove it from Radarr/Sonarr's queue if it stalls or you change your mind (Remove… on Queue, or "
                 "Radarr/Sonarr's Activity → Queue).")
    if do == "sweep-allow":
        p = preview if isinstance(preview, dict) else {}
        holds = [h for h in p.get("holds") or [] if isinstance(h, list) and len(h) == 2]
        names = [str(x) for x in p.get("files") or []][:arrtool.SWEEP_ALLOW_NAMES]
        n_f = _int(p.get("files_n")) or len(names)
        more = n_f - len(names)
        files = ("<ul>" + "".join(f"<li><b>{_e(x)}</b></li>" for x in names)
                 + (f"<li class=mut>and {_e(plural(more, 'more file'))} of this season</li>" if more > 0 else "")
                 + "</ul>") if names else f"<p>{_e(plural(n_f, 'file'))}</p>"
        guards = "".join(f"<li><b>{_e(arrtool.SWEEP_GUARD_WORDS.get(h[0], h[0]))}</b>: "
                         f"<span class=mut>{_e(held_words(h[1]))}</span></li>" for h in holds)
        return confirm_text(
            f"<h2>Let the upgrade search replace {what}?</h2>"
            f"<p class=pans>The upgrade search holds it, so it never searches it. This lets it search for a better "
            f"release that would replace {'this file' if n_f == 1 else 'these files'}:</p>{files}"
            f"<p>The guard{'s' if len(holds) != 1 else ''} it lifts for this title only:</p><ul>{guards}</ul>",
            does=f"The upgrade search may search for {what} again, in its turn, and <b>{lib or 'Radarr/Sonarr'}</b> "
                 "downloads a better release when it finds one. Nothing is searched right now.",
            keeps="Every other guard, for this title and all others, and its until score: once its files change (an "
                  "upgrade, a new pick or a re-import), the guards hold it again by themselves.",
            risk="the downloads: a copy it grabs replaces the file(s) named above, which you may have chosen.",
            undo="Hold again, on its title page or Why not, before a download starts. A file that was already "
                 "replaced stays replaced.")
    if do in ("monitor", "unmonitor"):
        mon = do == "monitor"
        # a series with no season named: say the whole series is meant (Why not may have looked up one season)
        whole = (" (the whole series)" if not f.get("season") and arr_word(f.get("instance")) == "Sonarr" else "")
        here_ = (f"on <a href='{_e(title_href(f.get('instance'), f.get('item')))}'>its title page</a>"
                 if _int(f.get("item")) > 0 and f.get("instance") else "on its title page")
        return confirm_text(
            f"<h2>{'Monitor' if mon else 'Unmonitor'} {what}{whole}?</h2>",
            does=(f"<b>{lib or 'Radarr/Sonarr'}</b> starts watching for this title again: it downloads it when a release "
                  "shows up. It doesn't search right now (press Search for that). " + (SEASON_ALL_ON_WORDS + " " if f.get("season") else "") + MONITOR_ALSO_WORDS
                  if mon else
                  f"<b>{lib or 'Radarr/Sonarr'}</b> stops searching for it and upgrading it."),
            keeps="Its files and its other settings." if mon else "Its files stay.",
            undo=(f"Unmonitor… {here_}, or in Radarr/Sonarr." if mon else
                  f"Monitor… {here_}, or in Radarr/Sonarr (the title → Monitored)."
                  + (" " + SEASON_ALL_ON_WORDS if f.get("season") else "")))
    if do == "queue-remove":
        rel = what if f.get("title") else _e(f.get("release") or "this download")
        proto = (preview or {}).get("protocol") if isinstance(preview, dict) else None
        bl = f.get("blocklist") == "1"
        torrent = ("The torrent and its downloaded files are removed from the download client" +
                   (". It is blocklisted so Radarr/Sonarr won't grab it again, and Radarr/Sonarr searches for another release"
                    if bl else "") + ".")
        usenet = ("This is a Usenet download: it is only dropped from Radarr/Sonarr's queue. It is never blocklisted.")
        does = torrent if proto == "torrent" else usenet if proto == "usenet" else (
            "If it is a torrent: " + torrent[0].lower() + torrent[1:] + " If it is a Usenet download: it is only "
            "dropped from Radarr/Sonarr's queue, and it is never blocklisted.")
        keeps = ("The download client keeps the download and its files." if proto == "usenet" else
                 "A torrent whose files another torrent shares (a cross-seed) is not removed from the client: "
                 "only Radarr/Sonarr's queue entry goes and it keeps seeding." + (
                     "" if proto == "torrent" else " A Usenet download's files stay in the client."))
        kind = queue_remove_kind(f, preview)
        plan = queue_remove_plan(preview)
        if queue_remove_stays(f, preview):
            does = ("Only Radarr/Sonarr's queue entry goes. " + (
                "The release is blocklisted, so Radarr/Sonarr won't grab it again, and it searches for another one."
                if kind == "keptblock" else "Nothing is deleted and no search starts."))
            keeps = "The torrent, its downloaded files and its seeding stay in the download client."
        elif not plan and proto != "usenet":
            keeps = ("What happens to this one couldn't be checked just now, so it is checked right before the removal. "
                     + keeps)
        elif plan.get("from_client"):
            keeps = ("Radarr/Sonarr's title and its other files. It is checked again right before the removal: if "
                     "another torrent shares its files by then, the torrent stays.")
        head = {"usenet": f"Take {rel} off the queue?",
                "kept": f"Take {rel} off the queue and keep the torrent?",
                "keptblock": f"Take {rel} off the queue, keep the torrent and blocklist the release?",
                "torrent": f"Remove {rel} and delete its downloaded files?",
                "blocklist": f"Remove {rel}, delete its downloaded files and blocklist it?",
                "unknown": (f"Remove {rel}, delete its downloaded files and blocklist it?" if bl else
                            f"Remove {rel} from the queue?")}[kind]
        undo = {"usenet": "nothing is lost: the download client still has it. To bring it in, use Radarr/Sonarr's Wanted → "
                          "Manual Import, pointed at the client's completed folder.",
                "kept": _e(QUEUE_KEEP_UNDO[0].upper() + QUEUE_KEEP_UNDO[1:]),
                "keptblock": "the blocklist entry can be removed in Radarr/Sonarr (Activity → Blocklist), or with "
                             f"Unblock… on {QUEUE_BLOCKLIST_LINK}. The queue entry doesn't come back.",
                "torrent": "none for the deleted files. Radarr/Sonarr can search for the title again.",
                "blocklist": "the blocklist entry can be removed in Radarr/Sonarr (Activity → Blocklist), or with Unblock… "
                             f"on {QUEUE_BLOCKLIST_LINK}; the deleted files can't be brought back.",
                "unknown": "none for files the client deletes" + (
                    ". The blocklist entry can be removed in Radarr/Sonarr (Activity → Blocklist)." if bl else
                    ". Radarr/Sonarr can search for the title again.")}[kind]
        pv = preview if isinstance(preview, dict) else {}
        unpack = ""
        if queue_remove_stays(f, preview):
            # why it stays, in the check's own words, and what to do for a real removal
            no_bl = (f" It can't be blocklisted here: {_e(plan['not_blocklisted'].replace('not blocklisted (', '').rstrip(')'))}."
                     if bl and plan.get("not_blocklisted") else "")
            unpack = (f"<p><b>The torrent stays in the download client:</b> {_e(plan['keep'])}.{no_bl}</p>"
                      + (f"<p>{_e(untold_client_help(plan['keep'], True)[1])}</p>" if untold_client_help(plan["keep"])[1] else "") +
                      f"<p>To delete it and its files, remove it in {_e(plan.get('client') or 'the download client')} "
                      "itself.</p>")
        elif pv.get("unpacking"):
            # a healthy download still unpacking: its files aren't in the completed folder yet, so the usual undo
            # (Manual Import from there) can't work until the client finishes
            unpack = ("<p><b>It is still unpacking.</b> After it is removed from the queue, Radarr/Sonarr won't import it "
                      "by itself, even once the unpacking is done.</p>")
        elif pv.get("downloading") and proto == "usenet":
            # 1.2.8: a download that goes fine: only the queue entry goes, and nothing is in the completed folder yet
            unpack = ("<p><b>The download client goes on with it, or has finished by now.</b> Stop it there (SABnzbd or NZBGet) if you don't "
                      "want it. Radarr/Sonarr won't import it.</p>")
            undo = ("nothing is lost: the download client goes on with it. Once it is done, bring it in with Radarr/Sonarr's "
                    "Wanted → Manual Import, pointed at the client's completed folder.")
        if pv.get("unpacking") and not queue_remove_stays(f, preview):
            undo = {"usenet": "nothing is lost: the download client keeps it and finishes unpacking it. Once it is "
                              "done, bring it in with Radarr/Sonarr's Wanted → Manual Import, pointed at the client's "
                              "completed folder.",
                    "torrent": "none for the deleted files, including what was being unpacked. Radarr/Sonarr can search "
                               "for the title again.",
                    "blocklist": "the blocklist entry can be removed in Radarr/Sonarr (Activity → Blocklist), or with "
                                 f"Unblock… on {QUEUE_BLOCKLIST_LINK}; the deleted files, including what was being "
                                 "unpacked, can't be brought back.",
                    "unknown": "if the client keeps it, wait until it finishes unpacking, then use Radarr/Sonarr's Wanted → "
                               "Manual Import. Files the client deletes can't be brought back."}[kind]
        if pv.get("downloading") and plan.get("finished"):
            unpack = "<p><b>It has finished since the last check</b> and waits to be imported.</p>" + unpack
        priv = ("<p class=mut>Its tracker is private: removing it ends its seeding, which may count against your "
                "ratio.</p>" if pv.get("private") and not queue_remove_stays(f, preview) else "")
        # the item first: the release and its library, and why it is listed; then What happens, What stays, Undo
        lead = ((f"<code class=rel>{_wb(f.get('release'))}</code> in <b>{lib}</b>." if f.get("release") else
                 f"In <b>{lib}</b>.")
                + (f" <b>On the list because:</b> {_e(pv['why'])}" if pv.get("why") else ""))
        return confirm_text(f"<h2>{head}</h2><p class=dlg-lead>{lead}</p>{unpack}{priv}",
                            does=_e(does), keeps=_e(keeps), undo=undo)   # undo: the fixed words above (HTML)
    if do == "queue-keep":
        rel = what if f.get("title") else _e(f.get("release") or "this download")
        pv = preview if isinstance(preview, dict) else {}
        lead = ((f"<code class=rel>{_wb(pv.get('release') or f.get('release'))}</code> in <b>{lib}</b>."
                 if pv.get("release") or f.get("release") else f"In <b>{lib}</b>.")
                + (f" Download client: <b>{_e(pv['client'])}</b>." if pv.get("client") else ""))
        return confirm_text(
            f"<h2>Take {rel} off the queue and keep the torrent?</h2><p class=dlg-lead>{lead}</p>",
            does=_e("Radarr/Sonarr forgets this download: its queue entry goes. Nothing is blocklisted and no search "
                    "starts. It is never imported from here."),
            keeps=_e("The torrent, its downloaded files and its seeding stay in the download client, as they are. "
                     "For torrents only."),
            undo=_e(QUEUE_KEEP_UNDO[0].upper() + QUEUE_KEEP_UNDO[1:]),
            detail=_e(f"One write: {pv['sends']} (read again right before it is sent: still this title's, still "
                      "a torrent). Journaled in the Activity log.") if pv.get("sends") else None)
    if do == "delete-file":
        search = f.get("after") == "search"
        does = (f"Radarr/Sonarr deletes this file, then {replace_search_words(preview)}." if search else
                "Radarr/Sonarr deletes this file, then stops watching the title in this library (unmonitors it), so it "
                "isn't downloaded again.")
        keeps = ("The title itself and its other files." if search else
                 "The title in Radarr/Sonarr, and other libraries' copies.")
        freed = (preview or {}).get("freed_words") if isinstance(preview, dict) else None
        bl = (preview or {}).get("blocklist") if isinstance(preview, dict) else None
        extra = ""
        if isinstance(bl, dict) and search:
            extra = (f"<p><b>Blocklist:</b> you may also blocklist the release it came from (<code>"
                     f"{_e(bl.get('release'))}</code>{', ' + _e(bl.get('indexer')) if bl.get('indexer') else ''}), "
                     "so Radarr/Sonarr doesn't grab that one again: tick the box below. Radarr/Sonarr marks that grab failed; the "
                     "torrent stays in the download client. To take it back, remove it from Radarr/Sonarr's Activity → "
                     "Blocklist (the page's Unblock).</p>" if bl.get("ok") else
                     f"<p class=mut>The release can't be blocklisted from here: {_e(bl.get('why'))}.</p>")
        rb = delete_file_bin(preview)
        days = (preview or {}).get("recycle_days") if isinstance(preview, dict) else None
        if rb:
            gone = ("<div class='banner warn' role=alert><b>The file is deleted</b> into Radarr/Sonarr's Recycle Bin "
                    f"(<code>{_e(rb)}</code>" + (f"; Radarr/Sonarr empties it after {_int(days)} days" if _int(days) else "")
                    + ").</div>")
            undo = "move it back from the Recycle Bin, then Refresh the title in Radarr/Sonarr."
        elif rb == "":
            gone = (f"<div class='banner bad' role=alert><b>The file will be gone for good:</b> {lib or 'Radarr/Sonarr'} has "
                    "no Recycle Bin set (Settings → Media Management). Tick the box below to go ahead.</div>")
            undo = "none: with no Recycle Bin the file can't be brought back."
        else:
            gone = (f"<div class='banner bad' role=alert><b>Couldn't read {lib}'s Recycle Bin setting just now.</b> "
                    "If it has one, the file goes there and you can restore it; if it has none, the file is gone for "
                    "good.<div>Tick the box below only if that's OK (Settings → Media Management in Radarr/Sonarr shows "
                    "it).</div></div>")
            undo = ("if Radarr/Sonarr has a Recycle Bin, move the file back from it and Refresh the title. If it has none, "
                    "there is no undo.")
        ep = episode_of(f.get("path")) if search else None
        # an episode's file names the episode: "Replace S03E01 of Dark?", not "Dark's file"
        head = (f"Replace {_e(ep)} of {what}?" if ep and ep.lower() not in str(f.get("title") or "").lower() else
                f"Replace {what}'s file?" if search else f"Delete this copy of {what}?")
        sc = (preview or {}).get("score") if isinstance(preview, dict) else None
        gap = ""
        if search:
            # what the owner loses meanwhile, and the gentler way to try first
            unmon = replace_unmonitored_html(preview)
            gap = ("<p><b>Until a new copy downloads, it is gone from your media server.</b> " + (
                       unmon or
                       "If nothing is found, it stays missing (it shows on Wanted) until a copy turns up.") +
                   (f" This file scores {_e(signed(sc) if sc < 0 else f'{sc:,}')} now." if isinstance(sc, int) and not isinstance(sc, bool)
                    else "") +
                   "</p><p>To see what is out there first, use <b>Interactive Search instead</b>: it lists "
                   "releases and grabs only the one you pick, and this file stays until that one imports.</p>")
        return confirm_text(
            # the file first, before What happens and Undo (round 26, R12: the B6 lead, as Unmonitor and Remove)
            f"<h2>{head}</h2><p class=dlg-lead>In <b>{lib}</b>: {file_now_html(f, preview)}</p>{gap}{gone}"
            f"{extra}"
            + (f"<p>{_e(freed)}</p>" if isinstance(freed, str) and freed else "")
            + (f"<p>{_e(preview['found_words'])}</p>" if search and isinstance(preview, dict) and isinstance(preview.get("found_words"), str)
               and preview["found_words"] else "")
            + (copies_kept_html(f, bool(isinstance(freed, str) and freed),
                                preview.get("kept") if isinstance(preview, dict) else None,
                                preview.get("unchecked_words") if isinstance(preview, dict) else "")
               if f.get("after") == "unmonitor" else ""),
            does=does, keeps=keeps, undo=undo)
    if do == "lidarr-edition":
        return lidarr_edition_confirm_text(f, preview if isinstance(preview, dict) else {})
    if do == "force-import":
        return force_import_confirm_text(f, preview if isinstance(preview, dict) else {})
    if do == "import":
        return import_confirm_text(f, preview)
    p = preview if isinstance(preview, dict) else {}
    if do in arrtool.REPLACE_ACTIONS:
        return replace_corrupt_confirm_text(f, p)
    if do in arrtool.REMOVE_FAKE_ACTIONS:
        return remove_fake_confirm_text(f, p)
    if do in arrtool.CLIENT_ACTIONS:
        return client_confirm_text(f, p)
    if do in arrtool.FIX_ACTIONS:
        return fix_confirm_text(f, p)
    if do == "add-title":
        return add_title_confirm_text(f, p)
    if do == "unblock":
        return confirm_text(
            f"<h2>Unblock this release for {what}?</h2><p>In <b>{lib}</b>, from Radarr/Sonarr's blocklist:</p>"
            f"<table><tr><th>release</th><td>{wrap_name(p.get('release'))}</td></tr><tr><th>blocklisted</th><td>"
            f"{_when(p.get('date'))}</td></tr><tr><th>reason</th><td>"
            f"{_e(p.get('message') or '?')}</td></tr><tr><th>indexer</th><td>{_e(p.get('indexer'))} "
            f"{proto_pill(p.get('protocol'))}</td></tr></table>",
            does="Radarr/Sonarr forgets this one entry, so it may grab that release again. <b>Unblock and search</b> also "
                 "searches for the title now.",
            keeps="Nothing else on the blocklist changes.",
            undo="none from here. If Radarr/Sonarr grabs that release again, remove it from the queue with Remove… and tick "
                 "blocklist.")
    if do == "rename":
        files = [x for x in p.get("files") or [] if isinstance(x, dict)]
        held = [x for x in p.get("held") or [] if isinstance(x, dict)]
        # building block 8 / N15: a file with the low score set on purpose keeps its name, said with the reason
        kept = (f"<p class=mut>{plural(len(held), 'file')} {'keeps its name' if len(held) == 1 else 'keep their names'}"
                f": {_e(arrtool.RENAME_HELD_WHY)}.</p><ul class=mut>"
                + "".join(f"<li>{wrap_name(os.path.basename(str(x.get('old') or '')))}</li>" for x in held[:20])
                + "</ul>") if held else ""
        if not files:
            return (f"<h2>Nothing to rename for {what}</h2><p>In <b>{lib}</b>, "
                    + ("every file Radarr/Sonarr's rename preview lists keeps its name here.</p>" if held else
                       "Radarr/Sonarr's rename preview lists no file: the names already match its naming format.</p>")
                    + kept)
        # B4-B6: the library is named in What happens (no stray "In radarr." line); the note runs the card's width
        return confirm_text(
            f"<h2>Rename {plural(len(files), 'file')} of {what}?</h2><p class=rnote>The new names come from "
            "Radarr/Sonarr's own rename preview (its naming format). Only these files change.</p>"
            + rename_warn_html(files, naming_todo) + rename_risk_html([f.get("instance")] if p.get("unchecked") else ()) +
            "<table><tr><th>now</th><th>after</th></tr>" + "".join(
                f"<tr><td class='mut rnow'>{wrap_name(x.get('old'))}</td><td>{wrap_name(x.get('new'))}</td></tr>" for x in files)
            + "</table>" + kept, does=f"<b>{lib or 'Radarr/Sonarr'}</b> renames these files on disk to its naming format.", keeps=RENAME_KEEPS,
            undo=RENAME_UNDO)
    if do in ("plex-fix-date", "ms-fix-date"):
        sv = "Plex" if do == "plex-fix-date" else _e(arrtool.MS_LABEL.get(f.get("server"), "the media server"))
        cmd = "plex-addedat" if do == "plex-fix-date" else "media-addedat"
        field = "Plex library" if do == "plex-fix-date" else f"{sv} library"
        return confirm_text(
            f"<h2>Put the date added of {_e(p.get('title') or f.get('title') or '')} back?</h2>"
            f"<p>When this title was upgraded on {_date(p.get('upgraded'))}, {sv} started showing it as newly added "
            f"({_date(p.get('old'))}).</p>",
            does=f"This sets its date added back to <b>{_date(p.get('new'))}</b>, the day it first arrived"
                 + (", and locks it so a later scan keeps it" if do == "plex-fix-date" else "")
                 + f", then reads it back from {sv}.",
            keeps=f"The file, its watched state and everything else in {sv}.",
            undo="Activity log → this run → Undo this run… puts the newer date back.",
            detail=f"{field} <b>{_e(p.get('section'))}</b> (from {_e(p.get('instance'))}); the date comes from the "
                   f"{_e(p.get('source'))}; recorded in the {cmd} journal; only the field DateCreated changes.")
    if do == "ms-refresh":
        sv = arrtool.MS_LABEL.get(f.get("server"), "the media server")
        return confirm_text(
            f"<h2>Refresh {_e(f.get('title') or 'this item')} in {_e(sv)}?</h2>",
            does=f"{_e(sv)} looks at this one title again and fills in missing artwork or details. Nothing is "
                 "replaced or deleted.",
            keeps="Every file, and the details and images it already has.",
            undo="none needed.",
            detail="Only in the libraries listed under Settings → Integrations.")
    return f"<p>{_e(do)}</p>"


def kept_copy_html(r):
    """1.1.3 (SAFE-3): in a quarantine confirm's row, the file Radarr or Sonarr keeps that this one is a second copy of.
    1.2.6: a file that only the torrent check lists has none on record, and says so"""
    ks = [str(k) for k in r.get("kept_files") or []] if isinstance(r.get("kept_files"), list) else []
    if r.get("ok") and r.get("no_kept") is True:
        return "<div class=warn>No other copy is known: this may be your only copy</div>"
    if not ks or not r.get("ok"):
        return ""
    more = f" and {plural(len(ks) - 1, 'more file')}" if len(ks) > 1 else ""
    return f"<div class=mut>Kept: {wrap_path(short_path(ks[0]))}{more}</div>"


def client_confirm_target(f, p):
    """1.2.8 (151): the ids a torrent client's or quarantine's confirm sends: only the rows it says it does. One it shows as left
    alone was sent too, and done when its reason was gone by the press. A button that names a batch or a list keeps its own"""
    raw = str(f.get("target") or "")
    if f.get("do") not in arrtool.CLIENT_ACTIONS or f["do"] in CLIENT_TARGET_NOT_ROWS:
        return raw
    rows = p.get("rows") if isinstance(p, dict) and isinstance(p.get("rows"), list) else []
    ok = {str(r.get("id") or r.get("hash") or "").lower() for r in rows if isinstance(r, dict) and r.get("ok")}
    return ",".join(x.strip() for x in raw.split(",") if x.strip() and x.strip().lower() in ok)


def client_confirm_keep(f, p):
    """1.2.8 (confirms-1): the torrents a Remove with files… confirm says keep their files, each by the start of its hash.
    arrtool then keeps them whatever its new check says. First what it says of the others: QBIT_TO_QUARANTINE or QBIT_TO_DELETE"""
    rows = p.get("rows") if isinstance(p, dict) and isinstance(p.get("rows"), list) else []
    if f.get("do") == "quarantine":          # the subtitles it says go along (removes-2): arrtool moves no other
        return "s" + "".join(str(r["sub"]) for r in rows if isinstance(r, dict) and r.get("ok") and r.get("sub"))
    if f.get("do") not in arrtool.QBIT_DANGER_ACTIONS:
        return ""
    return ",".join([arrtool.QBIT_TO_QUARANTINE if rows and p.get("quarantine") else arrtool.QBIT_TO_DELETE] + [
        str(r.get("hash") or "").lower()[:arrtool.QBIT_KEEP_ID] for r in rows
        if isinstance(r, dict) and r.get("ok") and not r.get("delete_files")])


CLIENT_TARGET_NOT_ROWS = ("qbit-undo", "qbit-mover-resume", "qbit-space-resume", "quarantine-undo")


def client_confirm_text(f, p):
    """the confirm page of a torrent client button or a quarantine move: every torrent or file as read just now, what
    happens to it, and why one is left alone. A ConfirmText: the three lines ride in .slots"""
    do = f.get("do")
    rows = [r for r in p.get("rows") or [] if isinstance(r, dict)] if isinstance(p.get("rows"), list) else []
    ok = [r for r in rows if r.get("ok")]
    if do == "quarantine-expire":
        gb = sum(_int(r.get("size")) for r in ok)
        head = f"<h2>Delete {plural(len(ok), 'expired file')} from the quarantine for good?</h2>"
        days = _int(p.get("expire_days"))
        intro = ("<div class='banner bad' role=alert><b>These files are deleted for good.</b> Each file below is "
                 f"deleted from the disk ({_e(_gb(gb))}): no Recycle Bin, and Move back can't bring it back. Only "
                 f"files that have been in the quarantine longer than {days} days are deleted "
                 "<small title='Config file: quarantine.expire_days'>(the number of days is set in the config "
                 "file)</small>; each is checked again right before, and stays "
                 "unless the copy your library keeps is on the disk. A folder left empty is removed too.</div>")
        tab = "<table><tr><th>file</th><th>quarantined</th><th>size</th><th>result</th></tr>" + "".join(
            f"<tr><td>{wrap_path(short_path(r.get('path')))}</td><td>{_e(r.get('day'))} ({_int(r.get('age_days'))} days)</td>"
            f"<td>{_gb(r.get('size')) if _int(r.get('size')) > 0 else ''}</td><td>"
            + ("<b>deleted</b>" + (" (another link to it stays, so no space comes back)" if _int(r.get("links")) > 1
                                   else "") if r.get("ok") else "left alone: " + _e(r.get("why")))
            + "</td></tr>" for r in rows) + "</table>"
        return confirm_text(
            head + intro + tab + client_cap_line(p, "quarantine.max_per_confirm"),
            does="Each expired file below is deleted from the disk.",
            keeps="Files that are not past the limit yet, and everything in the library.",
            undo="none: nothing can bring these files back.",
            detail=f"Only files in a <code>{_e(arrtool.QUARANTINE_DIR)}/&lt;date&gt;/</code> folder are deleted.")
    if do in ("quarantine", "quarantine-undo"):
        back = do == "quarantine-undo"
        head = (f"<h2>Move {plural(len(ok), 'file')} back from the quarantine?</h2>" if back else
                f"<h2>Move {plural(len(ok), 'file')} into the quarantine?</h2>")
        intro = ("" if back else
                 "<div class='banner warn' role=alert><b>These files leave the library folders.</b> Each is moved (one "
                 "rename on the same disk, never copied) into the quarantine folder at the top of its media folder, "
                 "keeping its path below that. A library file goes only while the copy Radarr or Sonarr keeps is on the disk: "
                 "it is looked at again right before the move.</div>")
        tab = "<table><tr><th>file</th><th>to</th><th>size</th><th>result</th></tr>" + "".join(
            f"<tr><td>{wrap_path(short_path(r.get('src')))}{kept_copy_html(r)}</td><td class=mut>{wrap_path(short_path(r.get('dst') or ''))}</td>"
            f"<td>{_gb(r.get('size')) if _int(r.get('size')) > 0 else ''}</td><td>{'moved' if r.get('ok') else 'left alone: ' + _e(r.get('why'))}"
            + (f" <span class=mut>(its subtitle{': goes with it' if r.get('ok') else ''})</span>" if r.get("sidecar_of") else "")
            + "</td></tr>" for r in rows) + "</table>"
        return confirm_text(
            head + intro + tab + client_cap_line(p, "quarantine.max_per_confirm"),
            does=("Each file goes back to exactly where it was (one rename on the same disk)." if back else
                  "Each file below moves into the quarantine, where it waits to be put back or deleted."),
            keeps=("A file whose old place is taken again stays in the quarantine." if back else
                   "Nothing is deleted or copied."),
            undo=("move them into the quarantine again from To fix → Storage." if back else
                  "Undo (To fix → Storage) moves them back."),
            detail=f"The quarantine folder is <code>{_e(arrtool.QUARANTINE_DIR)}/&lt;date&gt;/</code>.")
    words = arrtool.QBIT_WORDS.get(do, do)
    files = do in arrtool.QBIT_DANGER_ACTIONS
    n = len(ok)
    # 4-1: the client(s) these rows are in, by name (a row without one is qBittorrent's)
    kinds = sorted({str(r.get("client") or "qbit") for r in rows}, key=arrtool.id_order)
    kinds = kinds or ["qbit"]
    # several qBittorrents: a server other than qbit says its name, "qBittorrent (qbit2)"
    cnames = [arrtool.client_label(k) for k in kinds]
    where = " and ".join([", ".join(cnames[:-1]), cnames[-1]] if len(cnames) > 1 else cnames)
    cl = _e(cnames[0] if len(cnames) == 1 else "the torrent client")
    Cl = _e(cnames[0] if len(cnames) == 1 else "The torrent client")
    cl_by_hand = _e(cnames[0] if len(cnames) == 1 else "its client")
    tor = plural(n, "torrent")
    head = f"<h2>{_e(words)}: {tor} in {_e(where)}?</h2>"
    intro = ""
    does = keeps = undo = detail = ""
    if files:
        gone = sum(1 for r in ok if r.get("delete_files"))      # R4-3: only these lose their files, the others keep them
        its = "its" if n == 1 else "their"
        if p.get("quarantine"):
            head = f"<h2>Remove {tor} from {_e(where)} and " + (
                f"move {its} files" if gone == n else f"move the files of {gone}" if gone else f"keep {its} files") + (
                " to the quarantine?</h2>" if gone else "?</h2>")
            intro = ("<div class='banner bad' role=alert><b>Files marked “to the quarantine” leave the torrent "
                     f"folders:</b> {Cl} removes the torrent only, then each file is moved (never copied) into the "
                     "quarantine folder on the same disk.</div>")
            does = (f"{Cl} removes each torrent, and its files move to the quarantine folder." if gone == n else
                    f"{Cl} removes each torrent. Only the files marked “to the quarantine” move there.")
            keeps = ("A torrent whose files another torrent shares (cross-seed), the library links to (hardlinks), or "
                     "that can't all be moved loses only the torrent. Its files stay.")
            undo = ("Undo on To fix moves the files back; the torrent itself can't come back (add it to "
                    f"{cl_by_hand} again by hand). The files stay in the quarantine until you delete them: Empty expired… "
                    "leaves files with no known second copy.")
        else:
            head = f"<h2>Remove {tor} from {_e(where)} and " + (
                f"delete {its} files" if gone == n else f"delete the files of {gone}" if gone else f"keep {its} files") \
                + "?</h2>"
            intro = ("<div class='banner bad' role=alert><b>Files marked “deleted” are deleted for good:</b> "
                     f"{Cl} removes them from the disk, with no Recycle Bin.</div>" if gone else
                     "<p>No file is deleted: each line says why its files stay.</p>")
            does = (f"{Cl} removes each torrent and deletes its downloaded files from the disk." if gone == n else
                    f"{Cl} removes each torrent only." if not gone else
                    f"{Cl} removes each torrent, and deletes the downloaded files only where the list says “deleted”.")
            keeps = ("A torrent whose files another torrent shares (cross-seed) or the library links to (hardlinks) "
                     "loses only the torrent. Its files stay.")
            undo = (("none: the deleted files are gone for good and the" if gone else "none: the")
                    + " torrent can't come back by button (add it to "
                    f"{cl_by_hand} again by hand).")
    elif do == "qbit-remove-done":
        head = f"<h2>Remove {plural(n, 'finished torrent')} from {_e(where)}?</h2>"
        does = (f"{Cl} forgets each torrent. Each has seeded as long as your seeding rules ask (its seed goal).")
        keeps = "The downloaded files stay on the disk, and the library's copy is not touched."
        undo = (f"none by button. The files are still there: add the torrent to {cl_by_hand} again by hand and it "
                "rechecks them.")
    elif do == "qbit-remove-unreg":
        head = f"<h2>Remove {plural(n, 'torrent')} their tracker no longer lists?</h2>"
        does = (f"The tracker answered “unregistered”: it deleted the torrent, so it can't seed any more. {Cl} "
                "forgets each one.")
        keeps = "The downloaded files stay on the disk, and the library's copy is not touched."
        undo = (f"none by button. The files are still there: add the torrent to {cl_by_hand} again by hand and it "
                "rechecks them.")
    elif do == "qbit-skip-files":
        head = f"<h2>Stop downloading unwanted files of {tor} in {_e(where)}?</h2>"
        does = f"{Cl} stops downloading the files listed below (priority “do not download”)."
        keeps = "Everything already downloaded. The torrents keep running."
        undo = "Undo puts each file's old priority back."
    elif do in ("qbit-tag-tracker", "qbit-tag-obsolete"):
        head = f"<h2>Tag {tor} in {_e(where)}?</h2>"
        does = f"{Cl} adds the tag shown below. Nothing else changes."
        keeps = "The torrents, their files and their other tags."
        undo = "Undo takes the tag off again."
    elif do == "qbit-recheck":
        head = f"<h2>Recheck {tor} in {_e(where)}?</h2>"
        does = (f"{Cl} reads this torrent's files again and compares them with what the torrent expects. A torrent "
                "with missing or damaged pieces downloads them again; while it checks it doesn't seed.")
        keeps = "Every file: nothing is deleted."
        undo = "none needed."
    elif do == "qbit-unlimit-seed":
        head = f"<h2>Seed {tor} without a limit in {_e(where)}?</h2>"
        does = (f"{Cl} sets each torrent's ratio, seeding-time and inactive-seeding limits to none, so it keeps "
                "seeding until you stop or remove it.")
        keeps = ("What the client does when a limit is reached (pause, remove) is not changed. No limit is "
                 "lowered.")
        undo = ("usually yes (To fix → Undo). It is refused when putting the old limit back would make the torrent "
                "count as finished right away, because Radarr or Sonarr would then remove it and its files.")
        detail = "Undo needs Remove Completed off in every app's download client settings."
    elif do == "qbit-undo":
        head = f"<h2>Undo the last change to {tor} in {_e(where)}?</h2>"
        does = ("Tags this page added come off, files it told the client to skip download again, and seeding limits "
                "go back to what they were.")
        keeps = "Nothing is removed."
        undo = "this is itself the undo. To redo a change, press its button again."
        detail = f"Change id <code>{_e(p.get('batch'))}</code>"
    elif do == "qbit-mover-resume":
        head = f"<h2>Start {tor} that were stopped for the Unraid mover?</h2>"
        does = (f"{Cl} starts these torrents again, as the pause for the mover would once the Unraid mover is done.")
        keeps = (f"Only the torrents it stopped and {cl} shows as stopped now are started; nothing else changes.")
        undo = f"none; stop them again in {cl}."
    elif do == "qbit-space-resume":
        head = f"<h2>Start {tor} that were stopped because the disk was nearly full?</h2>"
        does = (f"{Cl} starts these torrents again, as the pause for low space would once free space is back. Check "
                "the free space first: they fill the disk again.")
        keeps = (f"Only the torrents it stopped and {cl} shows as stopped now are started; nothing else changes.")
        undo = f"none; stop them again in {cl}."

    def result(r):
        if not r.get("ok"):
            return "left alone: " + _e(r.get("why"))
        if do.startswith("qbit-remove"):
            if r.get("delete_files") and p.get("quarantine"):
                return f"removed, {plural(_int(r.get('quarantine_files')), 'file')} <b>to the quarantine</b>"
            # the reason's own lead says what this line says already ("torrent only, files kept: …")
            why = re.sub(r"^torrent only, files kept: ", "", str(r.get("why") or ""))
            return ("removed, files <b>deleted</b>" if r.get("delete_files") else
                    "removed, files kept" + (f" ({_e(why)})" if why else ""))
        if do == "qbit-skip-files" or r.get("undo") == "qbit-skip-files":
            names = [str(x[2]) for x in r.get("files") or [] if isinstance(x, (list, tuple)) and len(x) == 3]
            return ("skip: " if do == "qbit-skip-files" else "download again: ") + _e(", ".join(names[:6])) + \
                (f" and {len(names) - 6} more" if len(names) > 6 else "")
        if r.get("tags"):
            return ("tag " if do != "qbit-undo" else "untag ") + _e(r.get("tags"))
        if do == "qbit-unlimit-seed" or r.get("undo") == "qbit-unlimit-seed":
            b = r.get("before") if isinstance(r.get("before"), dict) else {}
            was = f"ratio {share_limit_text(b.get('ratio_limit'))}, time {share_limit_text(b.get('seeding_time_limit'), True)}"
            return ("no ratio or time limit (now " + _e(was) + ")" if do == "qbit-unlimit-seed" else
                    "limits back to " + _e(was))
        if do in ("qbit-mover-resume", "qbit-space-resume"):
            return "start it again"
        return _e(words.lower())
    # 4-1: a client column when the rows are in several clients (one client is named in the heading): R4-3, its width
    # is the result's
    multi = len(kinds) > 1
    tab = ("<div class=tresult><table><tr><th>torrent</th>" + ("<th>client</th>" if multi else "")
           + "<th>category</th><th>tracker</th><th>size</th><th>result</th></tr>" + "".join(
               f"<tr><td>{_e(r.get('name') or r.get('hash'))}</td>"
               + (f"<td>{_e(arrtool.client_label(str(r.get('client') or 'qbit')))}</td>"
                  if multi else "")
               + f"<td>{_e(r.get('category'))}</td><td>{_e(r.get('tracker'))}"
               f"</td><td>{_gb(r.get('size')) if _int(r.get('size')) > 0 else ''}</td><td>{result(r)}</td></tr>"
               for r in rows) + "</table></div>")
    return confirm_text(head + intro + tab + client_cap_line(p, "qbit_writes.max_per_confirm"),
                        does=does, keeps=keeps, undo=undo, detail=detail)


def client_button_label(do, p):
    """the confirm button of a torrent client or quarantine page: the verb, the object and how many"""
    rows = [r for r in (p or {}).get("rows") or [] if isinstance(r, dict) and r.get("ok")] \
        if isinstance((p or {}).get("rows"), list) else []
    n = len(rows)
    tor = plural(n, "torrent")
    q = bool((p or {}).get("quarantine"))
    gone = sum(1 for r in rows if r.get("delete_files"))      # only these lose their files: never more than that said
    files = (f"Remove {tor}, keep the files" if not gone else
             f"Remove {tor}, " + ("files" if gone == n else f"the files of {gone}") + " to quarantine" if q else
             f"Delete {tor} and {'its' if n == 1 else 'their'} files" if gone == n else
             f"Remove {tor}, delete the files of {gone}")
    return {"qbit-remove-done": f"Remove {tor}", "qbit-remove-unreg": f"Remove {tor}",
            "qbit-remove-done-files": files, "qbit-remove-unreg-files": files,
            "qbit-skip-files": f"Skip files in {tor}", "qbit-tag-tracker": f"Tag {tor}",
            "qbit-tag-obsolete": f"Tag {tor}", "qbit-recheck": f"Recheck {tor}",
            "qbit-undo": f"Undo the change to {tor}", "qbit-mover-resume": f"Start {tor}",
            "qbit-space-resume": f"Start {tor}", "qbit-unlimit-seed": f"Seed {tor} without limit",
            "quarantine": f"Move {plural(n, 'file')} to quarantine",
            "quarantine-undo": f"Move {plural(n, 'file')} back",
            "quarantine-expire": f"Delete {plural(n, 'file')} for good"}.get(do, CLIENT_CONFIRM_LABEL.get(do, "Confirm"))


def share_limit_text(v, minutes=False):
    """a qBittorrent share limit as the page says it: -2 the global limit, -1 none"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return "?"
    if v == -2:
        return "global"
    if v < 0:
        return "none"
    return f"{v:g} min" if minutes else f"{v:g}"


def client_cap_line(p, key):
    """the per-press cap under a batch confirm (the service and arrtool both enforce it)"""
    cap = _int(p.get("cap"))
    return (f"<p class=mut>At most {plural(cap, 'item')} a press (<code>{_e(key)}</code>); the page and the command it "
            "runs both refuse more.</p>") if cap > 0 else ""


def queue_mark(r, marks):
    """what the page did to this queued download since the report ("removed just now"…), or "" """
    n = str(r.get("instance") or "")
    for k in (r.get("queue_id"), r.get("downloadId")):
        if k not in (None, "") and f"{n}:{k}" in (marks or {}):
            return marks[f"{n}:{k}"]
    return ""


def queue_item(r):
    """the arr's id of the title a queued download is for, or None"""
    for k in ("movieId", "seriesId"):
        v = r.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and v > 0:
            return v
    return None


def queue_healthy(r):
    """1.2.8: a download the last queue check found nothing wrong with ("Downloading normally")"""
    return not r.get("category") and str(r.get("status") or "").lower() == "downloading"


def queue_name(r):
    """1.1.2 (overnight review 17): a queued download's name for the page: the title Radarr/Sonarr matched, else its
    release name (a download it couldn't match has no title), never a bare question mark"""
    t = str((r or {}).get("title") or "").strip()
    if t and t != "?":
        return t[:200]
    rel = str((r or {}).get("release") or "").strip()
    return rel[:200] if rel else "Unmatched download"


def fix_named(i):
    """a To fix row whose name is missing ("?" from a download Radarr/Sonarr couldn't match): the release name its
    buttons carry, else plain words. Other rows as they are"""
    if not isinstance(i, dict) or i.get("area") != "queue" or str(i.get("what") or "").strip() not in ("", "?"):
        return i
    rel = next((str(a.get("release") or "").strip() for a in i.get("acts") or []
                if isinstance(a, dict) and str(a.get("release") or "").strip()), "")
    return dict(i, what=rel[:200] or "Unmatched download")


def queue_untitled(r, marks=None):
    """a download still in the queue that Radarr/Sonarr matched to no title: it gets no buttons (each names a title),
    so its row says where to import it by hand"""
    return queue_item(r) is None and not r.get("removed") and not queue_mark(r, marks)


def queue_said_name(r):
    """1.1.8 (C11-1): a queued download in its buttons' spoken names, with the episode, so that no two rows of a season's
    fold have a button of the same name"""
    return episode_name(r) if r.get("title") not in (None, "", "?") and r.get("movieId") is None else queue_name(r)


def queue_acts(r, libs, marks=None):
    """a queued download's buttons: Grab now (one held by a delay profile), Import… (a needs-you row with a title, on a
    library that isn't protected; a Usenet one only with Remove Completed known off), Remove…, and for a torrent Remove and blocklist… (each asks first). None once the page has
    acted on it (marks)."""
    n = str(r.get("instance") or "")
    if r.get("removed") or n not in (libs or {}) or queue_mark(r, marks):
        return lidarr_edition_acts(r, marks) if n not in (libs or {}) else []
    item = r.get("movieId") if isinstance(r.get("movieId"), int) else r.get("seriesId")
    base = {"instance": n, "title": queue_name(r), "release": str(r.get("release") or "")[:300]}
    said = queue_said_name(r)
    out = []
    if str(r.get("status") or "").lower() in arrtool.QUEUE_GRAB_STATES and isinstance(item, int) and \
            not isinstance(item, bool) and item > 0 and isinstance(r.get("queue_id"), int) and \
            libs[n].get("app") in ("radarr", "sonarr"):
        out.append(dict(base, do="queue-grab", item=str(item), queue=str(r["queue_id"]), label="Grab now", pri=True))
    if r.get("category") == "needs_you" and libs[n].get("mode") != "protect" and queue_item(r) is not None and \
            re.match(r"^[A-Za-z0-9_.:-]{1,100}\Z", str(r.get("downloadId") or "")) and \
            (r.get("protocol") == "torrent" or r.get("remove_completed_off") is True):
        # a Usenet download only when its client in the arr has Remove Completed known off (arrtool checks again)
        out.append(dict(base, do="import", download=str(r["downloadId"]), label="Import…", pri=True,
                        aria=f"Import {said}…"))
    if r.get("force_import") and libs[n].get("mode") != "protect" and libs[n].get("app") in ("radarr", "sonarr") and \
            isinstance(item, int) and not isinstance(item, bool) and item > 0 and isinstance(r.get("queue_id"), int):
        out.append(dict(base, do="force-import", item=str(item), queue=str(r["queue_id"]), label="Force import…",
                        aria=f"Force import {said}…"))
    if isinstance(item, int) and not isinstance(item, bool) and item > 0 and isinstance(r.get("queue_id"), int):
        q = dict(base, do="queue-remove", item=str(item), queue=str(r["queue_id"]))
        # a healthy download, one still unpacking or one held by a delay profile: a plain Remove…, not a red one (its confirm
        # says what removal costs)
        calm = r.get("category") == "unpacking" or not r.get("category") or str(r.get("status") or "").lower() in arrtool.QUEUE_GRAB_STATES
        out.append(dict(q, label="Remove…", aria=f"Remove {said} from the queue…",
                        **({"neutral": True} if calm else {})))
        if r.get("protocol") == "torrent":
            out.append(dict(q, blocklist="1", label="Remove and blocklist…",
                            aria=f"Remove {said} from the queue and blocklist it…"))
            # decision 7 (2026-12-21): the arr forgets it, the client keeps the torrent and its files (amber confirm)
            out.append(dict(base, do="queue-keep", item=str(item), queue=str(r["queue_id"]), neutral=True,
                            label="Remove from the queue, keep the torrent…",
                            aria=f"Remove {said} from the queue and keep the torrent and its files…"))
    return out


def plex_refresh_acts(rk, title):
    """Refresh in Plex for one item (its ratingKey from the report), or []"""
    if not re.match(r"^\d{1,10}\Z", str(rk or "")):
        return []
    return [{"do": "plex-refresh", "rk": str(rk), "title": str(title or "")[:200], "label": "Refresh in Plex"}]


def plex_web_item_url(url, machine):
    """1.1.3 (MEDIA-12): Plex's own web page for one item -> a function of its ratingKey, or None (no address, or a report
    without the server's id)"""
    url = arrtool.link_base(url)
    if not re.match(r"^https?://[^/\s'\"<>]+", url) or not re.match(r"^[A-Za-z0-9-]{8,80}\Z", str(machine or "")):
        return None
    return lambda rk: f"{url}/web/index.html#!/server/{machine}/details?key=%2Flibrary%2Fmetadata%2F{urllib.parse.quote(str(rk))}"


def ms_versions_words(r, sv, plex):
    """1.1.3 (MEDIA-1): a "several versions" row by whose files they are -> (what the row says, what to do). Two
    different films joined into one item are both wanted: never a word about deleting one. A report from before 1.1.3
    didn't look (no "titles"), so it says that"""
    ts = [t for t in r["titles"] if isinstance(t, dict)] if isinstance(r.get("titles"), list) else None
    split = (f"In {sv}, open the item → ⋯ → Split Apart, then Fix Match on each one" if plex else
             f"In {sv}, open the item → ⋯, split the versions, then Identify each one")
    if ts is None:
        return (f"several versions in {sv}", "Press Check again first: this check is from an older version, which didn't tell one film's "
                "copies from two different films joined by mistake. Delete nothing until then.")
    names = [title_words(t.get("title") or "?", t.get("year")) for t in ts]
    if len(ts) > 1:
        return (f"{sv} joined {len(ts)} different films into one: {', '.join(names[:-1])} and {names[-1]}",
                f"{split}. Both films are yours to keep: delete neither file.")
    if not ts:
        return (f"several versions in {sv}, none of them in Radarr/Sonarr",
                f"Play both files first: they may be two different films. If they are, split them. {split}.")
    if _int(r.get("loose")):
        return (f"several versions in {sv}: one is {names[0]} in {ts[0].get('instance') or 'Radarr'}, and "
                f"{'one is' if _int(r['loose']) == 1 else plural(_int(r['loose']), 'file') + ' are'} in no app",
                f"Play the file no app has first: it may be another film, and then your only copy of it. If it is, split "
                f"them. {split}.")
    return (f"several versions in {sv}, all of them {names[0]} in Radarr/Sonarr",
            f"Keep them all if you want each copy (a 4K and a 1080p one, for example). If not, delete the one you don't "
            f"want in Radarr/Sonarr, not in {sv}.")


def ms_refresh_acts(kind, rk, title):
    """Refresh in Jellyfin/Emby for one item (its id from the report), or []"""
    if kind not in arrtool.MS_KINDS or not arrtool.MS_ID_RX.match(str(rk or "")):
        return []
    return [{"do": "ms-refresh", "server": kind, "rk": str(rk), "title": str(title or "")[:200],
             "label": f"Refresh in {arrtool.MS_LABEL[kind]}"}]


def upgrade_acts(n, app, r, libs):
    """a looping or downgraded title's buttons (Upgrades, To fix). A real loop (imported again and again) gets
    Interactive Search only: a plain search would likely grab the same copies again. A one-time "score went down"
    gets a plain Search first (1.1.2, 68: today's scores pick a better copy, and the bulk Search the ticked… takes it),
    then Interactive Search. Sonarr's are the episode's own (the ledger's key is the episode id)"""
    if n not in (libs or {}) or _int(r.get("item")) <= 0 or _int(r.get("key")) <= 0:
        return []
    app = app or libs[n].get("app")
    base = {"instance": n, "item": str(_int(r["item"])), "title": re.sub(r" S\d+E\d+$", "", str(r.get("title") or
                                                                                              ""))[:200]}
    loop = any(str(f).startswith("imported ") for f in _strs(r.get("flags")))
    if app == "sonarr":
        # R18-10: the episode's own S01E02 rides along for the button's screen-reader name (never sent: not in ACT_FIELDS)
        sxe = re.search(r" (S\d{1,4}E\d{1,4})$", str(r.get("title") or ""))
        ep = dict(base, episode=str(_int(r["key"])), **({"sxe": sxe.group(1)} if sxe else {}))
        inter = dict(ep, do="episode-releases", label="Interactive Search episode")
        return [inter] if loop else [dict(ep, do="episode-search", label="Search episode"), inter]
    if app == "radarr":
        inter = dict(base, do="releases", label="Interactive Search")
        return [inter] if loop else [dict(base, do="search", label="Search"), inter]
    return []


def snooze_target(n, app, item, season, title, libs, snoozed=False):
    """a sweep target for the Snooze menu: {instance, item, season, title, snoozed}, or None. season "*": the whole
    series (Sonarr only)"""
    if n not in (libs or {}) or _int(item) <= 0:
        return None
    app = app or libs[n].get("app")
    if app == "sonarr" and season == arrtool.SERIES_SKIP_SEASON:
        return {"instance": n, "item": str(_int(item)), "season": "", "series": True, "title": str(title or "")[:200],
                "snoozed": bool(snoozed)}
    if app == "radarr" and season in (None, ""):
        season = ""
    elif app == "sonarr" and isinstance(season, int) and not isinstance(season, bool) and season >= 0:
        season = str(season)
    elif app == "sonarr" and re.match(r"^\d{1,4}\Z", str(season or "")):
        season = str(season)
    else:
        return None
    return {"instance": n, "item": str(_int(item)), "season": season, "title": str(title or "")[:200],
            "snoozed": bool(snoozed)}


def upgrade_snooze(n, app, r, libs, skipped=()):
    """the Snooze menu's target for an Upgrades row; skipped: the sweep keys ("library:id:season") skipped now, so a
    title the upgrade search already skips shows Stop skipping here too"""
    t = snooze_target(n, app, r.get("item"), r.get("season"), re.sub(r" S\d+E\d+$", "", str(r.get("title") or "")),
                      libs)
    if t and f"{t['instance']}:{t['item']}:{t['season']}" in skipped:
        t["snoozed"] = True
    return t


def key_snooze(key, libs, snoozed=False):
    """the Snooze menu's target for a sweep key ("library:id:season")"""
    parts = str(key or "").rsplit(":", 2)
    if len(parts) != 3 or not re.match(r"^\d{1,9}\Z", parts[1]):
        return None
    return snooze_target(parts[0], None, parts[1], parts[2], search_key_label(key), libs, snoozed)


def snooze_menu(t, back, inline=False):
    """Snooze (7 / 30 / 90 days / forever) for one upgrade-search target, or Unsnooze when it sleeps. Only this
    tool's sweep state changes. inline: the labeled row of small buttons alone, for inside a row menu (never a
    popup in a popup); else that row in its own row menu"""
    if not t:
        return ""
    base = {"instance": t["instance"], "item": t["item"], "season": t["season"], "title": t["title"]}
    whole = bool(t.get("series"))
    do, undo = ("snooze-series", "unsnooze-series") if whole else ("snooze", "unsnooze")
    if t.get("snoozed"):
        lab = "Stop skipping the series" if whole else "Stop skipping"
        season = f" season {t['season']}" if t.get("season") not in (None, "", "*") and not whole else ""
        if season and str(t.get("title") or "").endswith(f"· season {t['season']}"):
            season = ""                 # the title's label says the season already (search_key_label)
        return act_form(dict(base, do=undo, label=lab, aria=f"{lab}: {str(t['title'] or '')[:200]}{season}"), back)
    what = "Skip the whole series" if whole else "Skip in upgrade search"
    row = (f"<div class=mrow title='The upgrade search skips {'every season of this series' if whole else 'this title'} "
           f"for a while; nothing changes in Radarr/Sonarr'><span class=mut>{what}:</span> " + "".join(
               act_form(dict(base, do=do, days=d, label="Skip for good" if d == "forever" else f"Skip {d} days",
                             aria=f"{what} {'for good' if d == 'forever' else f'for {d} days'}"),
                        back, "small") for d in arrtool.SNOOZE_DAYS)
           + " <span class=mut>nothing changes in Radarr/Sonarr</span></div>")
    if inline:
        return row
    return row_menu(f"sn|{t['instance']}|{t['item']}|{'*' if whole else t['season']}", t["title"], [[row]], what)


# 1.1.1: Allow an upgrade… (sweep-allow) and its undo Hold again (sweep-hold): the owner's release of
# one target the upgrade search's guards hold (hand-picked, scored lower than when grabbed, a compact collection;
# arrtool.SWEEP_ALLOW_GUARDS). Only this tool's sweep-meta.json; the confirm (amber, a tick box) names the files and the
# guards. The until score and a block-scored file are never lifted, so a target one of them holds gets no button
SWEEP_ALLOW_LABEL = "Allow an upgrade…"
SWEEP_ALLOW_CHECK = "I understand the upgrade search may download a copy that replaces the file(s) named above"
SWEEP_HOLD_LABEL = "Hold again"


def sweep_allow_target(n, app, item, season, title, holds, allowed, libs, held=True):
    """the buttons of one held (or released) upgrade-search target -> [act dicts]: Hold again while the owner's allow
    is set (allowed); Allow an upgrade… while a guard still holds it (held) and every guard on it
    (holds: [[guard, words], ...]) is one the allow lifts. Nothing for a target the until score, a block-scored file
    or unread history holds, or one no guard holds"""
    t = snooze_target(n, app, item, season, title, libs)
    if not t or t.get("series"):
        return []
    base = {"instance": t["instance"], "item": t["item"], "season": t["season"], "title": t["title"]}
    hs = [str(h[0]) for h in holds or () if isinstance(h, (list, tuple)) and h]
    out = [dict(base, do="sweep-hold", label=SWEEP_HOLD_LABEL)] if allowed else []
    if held and hs and all(g in arrtool.SWEEP_ALLOW_GUARDS for g in hs):
        out.append(dict(base, do="sweep-allow", label=SWEEP_ALLOW_LABEL))
    return out


HELD_FIX_MAX = 300           # To fix → Held by the upgrade search's guards: rows shown (sweep-preview.json keeps 2000)


def held_cut_note(shown, total):
    """1.1.1: Held by the upgrade search's guards past its cap: how many it shows of how many ('' when all show)"""
    if _int(total) <= _int(shown):
        return ""
    return (f"Showing the first {_int(shown):,} of {_int(total):,} held titles, the blocked ones first and the ones held "
            "only because scores moved last. The rest show "
            "here as these are handled.")


def held_order(r):
    """1.1.3 (TRUTH-5): a held row's place, most worth a look first: blocked, a file that isn't what was grabbed, the
    other guards, and last the ones held only because the scores moved (nothing to look at)"""
    holds = [h for h in (r.get("holds") if isinstance(r.get("holds"), list) else []) if isinstance(h, list) and len(h) == 2]
    holds = holds or [[r.get("guard"), r.get("why")]]
    if any(g == "blocked" for g, _w in holds):
        return 0
    if any(g == "drift" and HELD_MOVED not in str(w or "") for g, w in holds):
        return 1
    return 3 if all(g == "drift" for g, _w in holds) else 2


def cut_left(rows):
    """1.1.6 (S5-1): how many rows a section's cut lists hold past the ones shown: each library's once (cut_more:
    [library, how many more], on every row of its cut list)"""
    left = {}
    for r in rows or []:
        c = r.get("cut_more") if isinstance(r, dict) else None
        if isinstance(c, (list, tuple)) and len(c) == 2:
            left[str(c[0])] = _int(c[1])
    return sum(left.values())


def section_cut_notes(rows):
    """the notes of a section whose list was cut before the page (a row's cut_note), each once, in order -> html"""
    notes = list(dict.fromkeys(str(r.get("cut_note")) for r in rows or [] if isinstance(r, dict)
                               and r.get("cut_note")))
    return "".join(f"<p class=mut>{_e(x)}</p>" for x in notes[:20])
HELD_FIX = ("Leave it, or press Allow an upgrade… if you want this one upgraded anyway: it names the file first, and Hold "
            "again undoes it. The upgrade search never searches these: it guards a file you may have chosen. Nothing is "
            "sent until you press.")
HELD_FIX_UNREAD = ("Nothing to do here: it clears by itself once Radarr/Sonarr's grab history can be read (the hand-picked "
                   "and score-drift guards need it).")
HELD_FIX_BLOCKED = ("Check the release (Why not, or the title's Diagnostics), then fix the format or replace the file "
                    "yourself. A file scored as blocked is never let through from here.")
HELD_FIX_CHOICE = ("Leave it. You chose this for the library: to have such files searched again, untick it under Settings → "
                   "Schedule, on the upgrade search's row.")
HELD_FIX_CHOICE_MORE = ("Leave it. You chose this for the library, and unticking it under Settings → Schedule isn't enough here: "
                        "the other reasons under More hold it too.")


# 1.1.3 (MEDIA-7): the block is "Not original language", and the file's own audio has that language
# LOOK-6: the reason and the fix are the first sentence: what is past it folds under More
HELD_FIX_LANG = ("{stored}: in {app}, open the title, {where}, pick the file and set its Languages to {orig}. "
                 "The file is fine: don't replace it for this. The next upgrade-search plan then drops this row.")
# 1.1.3 (MEDIA-8): drift_words' phrase for a file that is the same and scores lower: the held list's own filter
HELD_MOVED = "the scores moved, not the file"


# hold_reasons' own "a block format, maybe a false match; check it before …", once held_words split it
_HELD_MAYBE_RX = re.compile(r": a block format, maybe a false match\b.*", re.S)


def held_lang_words(r):
    """a held row's advice when its audio contradicts the block ("lang", arrtool's false_language_block), or None"""
    x = r.get("lang")
    if not isinstance(x, dict) or not x.get("orig"):
        return None
    has = [s for s in _strs(x.get("stored")) if s != x["orig"]]
    app = "Sonarr" if r.get("app") == "sonarr" else "Radarr"
    return HELD_FIX_LANG.format(orig=x["orig"], app=app, stored=f"{app} has this file as {', '.join(has)}, but its audio has "
                                f"{x['orig']}, the original language" if has else
                                f"This file's audio has {x['orig']}, the original language",
                                where="then Manage Episodes" if app == "Sonarr" else "then its Files tab")


def held_moved_line(rows, q="", lib=None):
    """Held by the upgrade search's guards: how many of its rows are held because the scores changed since the grab, with
    the link to just those ('' for none). The number is the list's own: the link filters by the words it counts. The ones
    past the list's cap (moved_cut) are counted too, and said"""
    n = here = sum(1 for r in rows or [] if isinstance(r, dict) and HELD_MOVED in str(r.get("detail") or ""))
    if not q:
        cut = next((r["moved_cut"] for r in rows or [] if isinstance(r, dict) and isinstance(r.get("moved_cut"), dict)), {})
        n += sum(_int(v) for k, v in cut.items() if not lib or k == lib)
    if not n:
        return ""
    if q:
        return (f"<p class=mut>These {plural(n, 'title')} are held because the scores changed after their files were grabbed. "
                f"The files are the same. <a href='{_e(page_url('/fix', area='held', q=''))}'>Show every held title →</a></p>"
                if q == HELD_MOVED else "")
    return (f"<p><b>{plural(n, 'title')}</b> {'is' if n == 1 else 'are'} held because the scores changed after "
            f"{'its file was' if n == 1 else 'their files were'} grabbed, so the upgrade search leaves "
            f"{'it' if n == 1 else 'them'} alone." + (f" {here:,} of them {'is' if here == 1 else 'are'} in this list."
                                                      if here < n else "")
            + (f" <a href='{_e(page_url('/fix', area='held', q=HELD_MOVED))}'>See {'it' if n == 1 else 'just those'} →</a>"
               if here else "") + "</p>")


def held_words(w):
    """a guard's reason without its config key ("(sweep.respect_handpicked)"): the docs and Why not's hover name it;
    arrtool's "a; b" as two sentences"""
    parts = re.sub(r"\s*\(sweep\.[A-Za-z_]+\)", "", str(w or "")).split("; ")
    return ". ".join(p[:1].upper() + p[1:] if i else p for i, p in enumerate(parts))[:400]


# 1.1.1 (backlog 45): a held row the guards read as the owner's own choice (hand-picked, a compact collection) offers
# one Stage: a home that keeps it settled (Keep; for a compact collection, a style of the library's built from
# Efficient, else Efficient). Only the pending overlay.json, as every Stage: nothing moves until plan → Apply
HELD_INTENT_GUARDS = ("handpicked", "compact")


def held_suggest(guards, choices, styles_from=None):
    """the one list a "looks intentional" held row suggests, or None. guards: the row's guards; choices: the lists its
    library takes (overlay_choices); styles_from: {style: "Standard" | "Efficient"} of the library"""
    gs = [g for g in guards or () if g in HELD_INTENT_GUARDS]
    ch = list(choices or ())
    if not gs or "blocked" in (guards or ()):
        return None
    if "handpicked" not in gs:
        eff = [v for v in ch if (styles_from or {}).get(v) == "Efficient"]
        for v in eff + ["Efficient"]:
            if v in ch:
                return v
    return "Keep" if "Keep" in ch else None


def held_intent_words(guards, v):
    """the row's line for its suggestion: why it looks chosen, and what the Stage does"""
    what = ("a file someone picked by hand" if "handpicked" in (guards or ()) else
            "mostly one compact group, as a collection kept on purpose usually is")
    home = ("Keep this copy keeps the file: upgrades off" if v == "Keep" else
            f"{variant_words(v)} settles compact files: they stop being upgrade targets")
    return f"Looks intentional: {what}. {home}. It waits on Changes: nothing moves until you Apply."


def held_fix_row(lib, libs, r, ov=None, styles_from=None):
    """one Held by the upgrade search's guards row's add() keywords (ident, what, detail, fix, why, acts, link,
    overlay), or None. r: a held row of sweep-preview.json. ov: overlay_choices (a "looks intentional" row's one
    Stage, and its tick box for the section's Stage selected); styles_from: {library: {style: from}}"""
    item = _int(r.get("id"))
    sn = r.get("season")
    sn = sn if isinstance(sn, int) and not isinstance(sn, bool) and sn >= 0 else None
    yr = f" ({_int(r.get('year'))})" if _int(r.get("year")) else ""
    name = f"{str(r.get('title') or '?')[:200]}{yr}"
    holds = [h for h in (r.get("holds") if isinstance(r.get("holds"), list) else [[r.get("guard"), r.get("why")]])
             if isinstance(h, list) and len(h) == 2 and isinstance(h[0], str)]
    if item <= 0 or not holds:
        return None
    acts = sweep_allow_target(lib, (libs.get(lib) or {}).get("app"), item, "" if sn is None else sn, name, holds,
                              False, libs)
    why = [f"{arrtool.SWEEP_GUARD_WORDS.get(g, g)[:1].upper()}{arrtool.SWEEP_GUARD_WORDS.get(g, g)[1:]}: "
           f"{held_words(w)}" for g, w in holds[1:]]
    names = [str(x)[:200] for x in (r.get("files_names") if isinstance(r.get("files_names"), list) else [])
             if isinstance(x, str)][:arrtool.SWEEP_ALLOW_NAMES]
    more = _int(r.get("files_n")) - len(names)
    # the first file and how many more (the confirm lists them): a season's names in a row would be a wall
    files = (names[0] + (f" and {plural(len(names) - 1 + max(more, 0), 'more file')}"
                         if len(names) - 1 + max(more, 0) > 0 else "")) if names else ""
    if files:
        why.append(f"File{'s' if len(names) + max(more, 0) > 1 else ''}: {files}.")
    gs = [g for g, _w in holds]
    fp = str(r.get("files_fp") or "")
    for a in acts:          # the bulk form's fingerprint (never a form field: the single press reads it again)
        k = f"{fp}-{'.'.join(gs)}"
        if a.get("do") == "sweep-allow" and arrtool.SWEEP_ALLOW_KEY_RX.match(k):
            a["bulk_key"] = k
            a["bulk_files"] = files
    # 1.1.3: a held row needs nothing from the owner, except one whose file is scored as blocked
    fix = held_lang_words(r) if "blocked" in gs else None
    fix = fix or (HELD_FIX_BLOCKED if "blocked" in gs else HELD_FIX_UNREAD if "unread" in gs
                  else HELD_FIX if not any(g in arrtool.SWEEP_HOLDS for g in gs)
                  else HELD_FIX_CHOICE if all(g in arrtool.SWEEP_HOLDS for g in gs) else HELD_FIX_CHOICE_MORE)
    said = held_words(holds[0][1] or arrtool.SWEEP_GUARD_WORDS.get(holds[0][0], ''))
    if gs[0] == "blocked" and held_lang_words(r):
        said = _HELD_MAYBE_RX.sub(lambda m: f", a false match: its audio has {r['lang']['orig']}", said)
    out = {"ident": f"{item}:{'' if sn is None else sn}", "what": name + (f" season {sn}" if sn is not None else ""),
           "detail": f"Held: {said}",
           "fix": fix, "why": why, "acts": acts, "link": title_href(lib, item), "needs_you": "blocked" in gs}
    fixed = [g for g in gs if g not in arrtool.SWEEP_ALLOW_GUARDS]
    if fixed and not acts:
        # 1.1.3 (FIX-8): why it has no Allow an upgrade…, for the section's bar and its confirm's Left out list
        out["allow_no"] = ("its file is scored as blocked, which is never let through from here: check the release"
                           if "blocked" in fixed else
                           "Radarr/Sonarr's grab history couldn't be read, so it stays held until it can" if "unread" in fixed
                           else f"held by {sweep_allow_words(fixed)}, which no press here lifts")
    sug = held_suggest(gs, (ov or {}).get(lib), (styles_from or {}).get(lib))
    if sug:
        why.append(held_intent_words(gs, sug))
        out["overlay"] = {"instance": lib, "item": item, "title": str(r.get("title") or "")[:200],
                          "year": _int(r.get("year")) or None, "only": sug}
    return out


def sweep_allow_words(guards):
    """the guards an allow lifts, in words: "hand-picked and a compact collection" """
    w = [arrtool.SWEEP_GUARD_WORDS.get(str(g), str(g)) for g in guards or ()]
    return " and ".join([", ".join(w[:-1]), w[-1]] if len(w) > 2 else w)


# row menus: no script, a Close inside, never a popup in a popup. Each menu is a visually hidden tick box of its own
# (class rmr) with its label as the button, so Tab stops on every row's More and Space opens it; its Close ✕ label
# unticks it. While focus is inside one menu, any other open menu is hidden (one at a time).


def row_menu(key, title, groups, label="More"):
    """one row's menu. groups: lists of item HTML (buttons, links, mrow rows), drawn top to bottom with a thin
    separator between groups; key names the row (hashed into the radio's id)"""
    groups = [[x for x in g if x] for g in groups]
    groups = [g for g in groups if g]
    if not groups:
        return ""
    rid = "rm-" + hashlib.sha1(str(key).encode("utf-8", "replace")).hexdigest()[:12]
    sr = f"More actions for {str(title or '')[:120]}" if label == "More" else f"{label}: {str(title or '')[:120]}"
    return (f"<span class=rmenu><input type=checkbox id={rid} class=rmr aria-label='{_e(sr)}'>"
            f"<label for={rid} class=rmb aria-hidden=true>{_e(label)}</label>"
            f"<span class=rmp role=group aria-label='{_e(sr)}'>"
            + "".join(f"<span class=rmg>{''.join(g)}</span>" for g in groups)
            + f"<label for={rid} class=rmc>Close ✕</label></span></span>")


def act_form(a, back, cls=""):
    """one safe-command button (POST /act). Without a page password the button is off: it reaches the arrs. A
    secondary action with an "icon" is a compact icon button; its words stay as aria-label, title and hidden text."""
    if not PAGE_AUTH_FN():
        return f"<button class='{_e(cls)}' disabled title='{_e(NOPASS_TIP)}'>{_e(a['label'])}</button>"
    hidden = "".join(f"<input type=hidden name='{k}' value='{_e(a[k])}'>" for k in ACT_FIELDS if a.get(k))
    hidden += f"<input type=hidden name=back value='{_e(back)}'>" if back else ""
    if a.get("icon") and a.get("icon") in UI_ICONS:
        return (f"<form class=inline method=post action='{ACT_POST}'>{hidden}<button "
                f"{icon_btn_html(a['label'], a['icon'], ACT_HINT.get(a.get('do'), ''))}</button></form>")
    hint = a.get("hint") or ACT_HINT.get(a.get("do"), "")
    if a.get("do") in ("delete-file", "queue-remove") + arrtool.DANGER_ACTIONS and "danger" not in cls.split() \
            and not a.get("neutral"):
        cls = (cls + " del").strip()
    if a.get("do") == "snooze" and str(a.get("days")) == "forever":
        hint = "The upgrade search skips it until you press Stop skipping (this tool's own state only)"
    if a.get("do") == "snooze-series" and str(a.get("days")) == "forever":
        hint = ("The upgrade search skips every season until you press Stop skipping the series "
                "(this tool's own state only)")
    aria = f" aria-label='{_e(a['aria'])}'" if a.get("aria") else ""
    if not aria and a.get("title") and str(a["title"]) not in str(a["label"]):
        # a row's button says which title it acts on (its visible words first, WCAG 2.5.3), so a screen
        # reader's list of buttons isn't twenty "Search now"s
        sn = str(a.get("season") or "")
        sn = f" season {sn}" if sn and sn != "*" and "season" not in str(a["label"]).lower() else ""
        if re.match(r"^S\d{1,4}E\d{1,4}\Z", str(a.get("sxe") or "")):
            sn = f" {a['sxe']}"                  # R18-10: which episode of the series (Search episode: Heat S01E02)
        lab = str(a["label"])
        dots = "…" if lab.endswith("…") else ""
        aria = f" aria-label='{_e(lab.rstrip('…'))}: {_e(str(a['title'])[:200])}{_e(sn)}{dots}'"
    wait = (f"<span class=wt> ({_e(ACT_WAIT_WORDS[a['do']][1])})</span>"
            if a.get("do") in ("releases", "episode-releases") else "")
    return (f"<form class=inline method=post action='{ACT_POST}'>{hidden}<button class='{_e(cls)}' "
            f"title='{_e(hint)}'{aria}>{_e(a['label'])}{wait}</button></form>")


def ms_web_item_url(kind, url):
    """Jellyfin's or Emby's own web page for one item -> a function of the item id, or None (http(s) only)"""
    url = arrtool.link_base(url)
    if not re.match(r"^https?://[^/\s'\"<>]+", url):
        return None
    if kind == "emby":
        base = re.sub(r"/emby$", "", url, flags=re.I)
        return lambda iid: f"{base}/web/index.html#!/item?id={urllib.parse.quote(str(iid))}"
    return lambda iid: f"{url}/web/#/details?id={urllib.parse.quote(str(iid))}"


FIX_ACTS_SHOWN = 1      # a To fix row shows its first action; the rest (and Hide this row) are in its More menu
SEASON_BUTTONS = 4      # a series row's buttons: one per season it names, up to this many (the rest: its title page)


# a To fix row's own gate (a POST with its own dry run and danger confirm), never /act
FIX_GATES = (RELABEL_POST, RESLABEL_POST, REPLABEL_POST, REMUX_POST, REALLOW_POST, LEGACYGROUP_POST)


def remuxlabel_bulk_button(items):
    """the Encodes Radarr/Sonarr holds as Remux section bar's Fix the ticked labels… (REMUX_POST with the ticked row
    ids; its confirm lists each file and leaves out any ticked row it can't fix), only when a row of the section offers
    Fix the label…; off until a page password is set"""
    if not any(isinstance(i.get("gate"), dict) and i["gate"].get("action") == REMUX_POST for i in items or ()):
        return ""
    if not PAGE_AUTH_FN():
        return f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>Fix the ticked labels…</button> "
    return (f"<button formaction='{REMUX_POST}' title='Sets the quality of the ticked files Radarr/Sonarr holds as Remux "
            f"and renames them; lists them and asks first (at most {REMUX_LABEL_MAX} files a press)' data-kind=remuxlabel>Fix the ticked "
            "labels…</button> ")


def reslabel_bulk_button(items, whole=True):
    """the 4K HDR section bar's Set the ticked to their real size… (RESLABEL_POST with the ticked row ids; its confirm
    lists each file and leaves out any ticked row it can't set), only when a row of the section offers Set to …p…;
    off until a page password is set. whole False: without the Set all N to …p… buttons (review 5, B2: they sit in
    the group's What to do box instead, reslabel_whole_buttons)"""
    if not any(isinstance(i.get("gate"), dict) and i["gate"].get("action") == RESLABEL_POST for i in items or ()):
        return ""
    if not whole:
        if not PAGE_AUTH_FN():
            return f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>Set the ticked to their real size…</button> "
        return (f"<button formaction='{RESLABEL_POST}' title='Sets the quality label of the ticked files labeled 2160p "
                f"whose video is smaller; lists them and asks first (at most {RESLABEL_MAX} files a press)' data-kind=reslabel>Set the "
                "ticked to their real size…</button> ")
    by = collections.Counter()
    rows_by = collections.Counter()
    for i in items or ():
        rl = i.get("reslabel")
        if isinstance(rl, list) and len(rl) == 2 and rl[0] in RESLABEL_ALL and not i.get("ignored"):
            by[rl[0]] += _int(rl[1])
            rows_by[rl[0]] += 1
    # Set all N to 1080p… (one per size, 1.0.7): every row of the section the button can set to that size, named by
    # the size alone (name=all): the service picks the rows from its own report, never from the request
    alls = [(r, by[r]) for r in RESLABEL_ALL if rows_by[r] >= 2]
    if not PAGE_AUTH_FN():
        return (f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>Set the ticked to their real size…</button> "
                + "".join(f"<button class=whole disabled title='{_e(NOPASS_TIP_ONE)}'>Set all {n} to {r}p…</button> "
                          for r, n in alls))
    return (f"<button formaction='{RESLABEL_POST}' title='Sets the quality label of the ticked files labeled 2160p "
            f"whose video is smaller; lists them and asks first (at most {RESLABEL_MAX} files a press)' data-kind=reslabel>Set the "
            "ticked to their real size…</button> "
            + "".join(f"<button class=whole formaction='{RESLABEL_POST}' name=all value={r} title='Every file of this list whose "
                      f"video is {r}p; lists them and asks first (at most {RESLABEL_MAX} a press)'>Set all {n} to "
                      f"{r}p…</button> " for r, n in alls))


def reslabel_whole_buttons(items, fid):
    """review 5 (B2): the 4K HDR section's Set all N to 1080p… (one per size) and its Keep it fixed link, for the What
    to do box of the group of rows they act on, beside Select these N (they sat in the section's bar, under the last
    group's rows). Each button names the section's own form (form=fid), so it sends what the bar's did, script or
    not; "" when the section has none"""
    if not re.fullmatch(r"bh-[a-z0-9_-]{1,40}", str(fid or "")):
        return ""
    whole = reslabel_bulk_button(items)[len(reslabel_bulk_button(items, whole=False)):]
    if not whole:
        return ""
    whole = whole.replace("<button class=whole ", f"<button form={fid} class=whole ")
    return f"<span class=bwhole>{with_keep_fixed(whole, 'fake_4k_labels').rstrip()}</span>"


def replabel_bulk_button(items):
    """the Audio language and Files far smaller than usual section bars' Let the upgrade search replace the ticked… (REPLABEL_POST with the ticked
    row ids; its confirm lists each file and leaves out any ticked row it can't act on), only when a row of the
    section offers it; off until a page password is set"""
    if not any(isinstance(i.get("gate"), dict) and i["gate"].get("action") == REPLABEL_POST for i in items or ()):
        return ""
    if not PAGE_AUTH_FN():
        return f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>Let the upgrade search replace the ticked…</button> "
    return (f"<button formaction='{REPLABEL_POST}' title='Gives the ticked legacy-labeled files a low score, so the "
            f"upgrade search replaces them; lists them and asks first (at most {REPLABEL_MAX} files a press)' "
            "data-kind=replabel>Let the "
            "upgrade search replace the ticked…</button> ")


# 1.1.2 (74): Audio language's bar, beside the legacy labels' Let the upgrade search replace the ticked…
REALLOW_LANG_BULK = "Let the upgrade search find copies with the language first for the ticked…"


def realow_bulk_button(items):
    """the Dubbed and Foreign-language section bars' Let the upgrade search replace the ticked… (REALLOW_POST with the
    ticked row ids, item 1 of 1.0.9): the same gate as the row's button, its red confirm listing every file (at most
    REALLOW_MAX a press) and leaving out any ticked row it can't act on; off until a page password is set, and its
    confirm has no button while sub_audit.low_score_real_groups is off"""
    if not any(isinstance(i.get("gate"), dict) and i["gate"].get("action") == REALLOW_POST and not i.get("ignored")
               for i in items or ()):
        return ""
    ours = [str(i.get("id", "")) for i in items or ()
            if isinstance(i.get("gate"), dict) and i["gate"].get("action") == REALLOW_POST]
    subs = all(x.startswith("subs:") for x in ours)
    lang = all(x.startswith("language:") for x in ours)
    label = "Let the upgrade search try other copies of the ticked…" if subs else \
        REALLOW_LANG_BULK if lang else "Let the upgrade search replace the ticked…"
    if not PAGE_AUTH_FN():
        return f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>{_e(label)}</button> "
    return (f"<button formaction='{REALLOW_POST}' title='Gives the files of the ticked rows a low score, so the upgrade "
            f"search replaces them; lists them and asks first (at most {REALLOW_MAX} files a press)' data-kind=realow>{_e(label)}"
            "</button> ")


# 1.0.9 item 15: the bulk forms of a To fix row's one-title commands. A section's bar shows a button when a row of the
# section offers that command; the press names the ticked rows only, and the service finds each row's own command in
# its own To fix list (never from the request), shows them all on one confirm page, then sends each as the single
# command (Service.act: the same checks, rate limits and journal line), at most "max" a press (arrtool.BULK_ACT_MAX
# checks it again). Only commands that change nothing for good: never a delete, move, removal or grab. Monitor the
# ticked… (1.1.1, approved by the owner 2026-12-19) is the one that turns searching on: its confirm is red ("danger")
FIX_BULK_ACT_POST = "/fix/bulk-act"
FIX_BULK_ACT_FORM_MAX = BULK_HIDE_FORM_MAX + 16 * 1024   # bytes: the ticked row ids, and the confirm's command list
FIX_BULK_NONE = "No rows ticked. Tick the rows first, then press the button again."
# the bulk confirm's tick box (owner's choice, 1.0.9; not for Search, subtitles, Rescan and Refresh in Plex since the
# owner's decision of 2026-12-21, fix_bulk_ticks): a second deliberate step, nothing to type. The go button stays
# off until it is ticked (required), the service refuses a confirmed press without understood=1 and shows the confirm
# again, and each command passes --understood with --bulk, which arrtool requires (BULK_ACT_UNTICKED)
FIX_BULK_CHECK = "I checked the list: "
FIX_BULK_UNTICKED = "Nothing was sent: tick “I checked the list” beside the button, then press it again."
# the library part is arrtool's own instance-name pattern (INSTANCE_NAME_RX, so the two always agree); only Refresh in
# Plex names no library (a Plex item is its ratingKey alone), so only its fingerprint may leave the library empty
FIX_BULK_ACT_KEY_RX = re.compile(r"^(?:[a-z-]{1,20}\|" + arrtool.INSTANCE_NAME_RX.pattern[:-len(r"\Z")] +
                                 r"|plex-refresh\|)\|\d{0,10}\|\d{0,4}\|\d{0,10}\|\d{0,10}\|[a-z0-9]{0,8}"
                                 r"(?:\|[0-9a-f]{16}-[a-z.]{1,40})?\Z"
                                 # 1.3.0: Refresh in Jellyfin/Emby has its server where the library is, and that server's id
                                 r"|^ms-refresh\|(?:" + "|".join(arrtool.MS_KINDS) + r")\|{4}" +
                                 arrtool.MS_ID_RX.pattern[1:-len(r"\Z")] + r"\|\Z")
def fix_bulk_ticks(kind):
    """whether kind's bulk confirm has the tick box: every kind but the ones that delete nothing and change no setting
    (Search, Search subtitles, Rescan, Refresh in Plex: arrtool.BULK_ACT_NO_TICK, the owner's decision of 2026-12-21).
    Their confirm page, cap and journal stay"""
    spec = FIX_BULK_ACTS.get(kind) or {}
    return not (spec.get("dos") and all(d in arrtool.BULK_ACT_NO_TICK for d in spec["dos"]))


def fix_bulk_only(kind, raw, err):
    """the confirm page's cmd= list, strict (docs/write-gates.md: a forged or oversized list refuses the whole
    press): any entry that isn't a fingerprint, any entry twice, none, or more than the kind's cap raises
    ValueError(err). -> the set of fingerprints"""
    raw = [str(k) for k in raw or ()]
    if (not raw or len(raw) > (FIX_BULK_ACTS.get(kind) or {}).get("max", 0) or len(set(raw)) != len(raw)
            or not all(FIX_BULK_ACT_KEY_RX.match(k) for k in raw)):
        raise ValueError(err)
    return set(raw)


FIX_BULK_ACTS = collections.OrderedDict([
    ("search", {"dos": ("search", "episode-search"), "button": "Search the ticked…", "row": "Search", "verb": "Search", "cap": "search",
                "head": "Search {n}?", "go": "Search {n}", "check": "search {these}",
                "does": "Radarr/Sonarr searches your indexers for each title, season or episode listed, as its Search "
                        "button does, one after another. A release it finds is grabbed by your profiles' usual rules.",
                "keeps": "Your files, settings and monitoring. Nothing is deleted.",
                "undo": "none: a search can't be taken back. A download it starts shows on Queue, where you can "
                        "remove it."}),
    ("subs", {"dos": ("subs",), "button": "Search subtitles for the ticked…", "row": "Search subtitles", "verb": "Search subtitles",
              "cap": "search subtitles",
              "head": "Search subtitles for {n}?", "go": "Search subtitles for {n}",
              "check": "search subtitles for {these}",
              "does": "Bazarr searches its providers for the missing subtitles of each title listed, as its Search "
                      "subtitles button does, one after another.",
              "keeps": "The video files, Radarr and Sonarr. Nothing is deleted.",
              "undo": "none here: a subtitle Bazarr saves stays. Delete one in Bazarr."}),
    ("refresh", {"dos": ("refresh",), "button": "Rescan the ticked…", "row": "Rescan files", "verb": "Rescan", "cap": "rescan",
                 "head": "Rescan {n}?", "go": "Rescan {n}", "check": "rescan {these}",
                 "does": "Radarr/Sonarr reads each title's files again from disk (Refresh and Scan), as its Rescan button "
                         "does.",
                 "keeps": "Everything: a rescan only reads the files again.",
                 "undo": "none needed: nothing changes but what Radarr/Sonarr knows about the files."}),
    ("plex-refresh", {"dos": ("plex-refresh",), "button": "Refresh the ticked in Plex…", "row": "Refresh in Plex", "verb": "Refresh in Plex",
                      "cap": "refresh in Plex",
                      "head": "Refresh {n} in Plex?", "go": "Refresh {n} in Plex",
                      "check": "refresh {these} in Plex",
                      "does": "Plex reads each item's metadata and files again, as its Refresh button does.",
                      "keeps": "Your files, Radarr and Sonarr.",
                      "undo": "none needed: Plex only reads the item again."}),
    # 1.3.0 (M7-1, the owner's yes of 2026-12-29): the same for Jellyfin and Emby, 20 a press, with the tick box
    ("ms-refresh", {"dos": ("ms-refresh",), "button": "Refresh the ticked in Jellyfin or Emby…", "row": "Refresh in Jellyfin/Emby",
                    "verb": "Refresh in Jellyfin or Emby", "cap": "refresh in Jellyfin or Emby",
                    "head": "Refresh {n} in Jellyfin or Emby?", "go": "Refresh {n}", "check": "refresh {these}",
                    "does": "The media server each row names reads that item's metadata and files again, as its Refresh button does.",
                    "keeps": "Your files, the metadata you edited, Radarr and Sonarr.",
                    "undo": "none needed: the media server only reads the item again."}),
    ("unmonitor", {"dos": ("unmonitor",), "button": "Unmonitor the ticked…", "row": "Unmonitor…", "verb": "Unmonitor", "cap": "unmonitor",
                   "head": "Unmonitor {n}?", "go": "Unmonitor {n}", "check": "unmonitor {these}",
                   "does": "Each title (or season) listed is set to unmonitored in Radarr/Sonarr, as its Unmonitor… "
                           "button does: Radarr/Sonarr stops searching for it, and the upgrade search skips it.",
                   "keeps": "The files: unmonitoring deletes nothing.",
                   "undo": "Monitor… on each title's page, one at a time (it also turns Radarr/Sonarr's own search back "
                           "on). For a season, " + SEASON_ALL_ON_WORDS}),
    ("monitor", {"dos": ("monitor",), "button": "Monitor the ticked…", "row": "Monitor…", "verb": "Monitor", "cap": "monitor",
                 "danger": True,
                 "head": "Monitor {n}?", "go": "Monitor {n}", "check": "monitor {these}; each may download a new copy",
                 "does": "Each title (or season) listed is set to monitored in Radarr/Sonarr, as its Monitor… button "
                         "does. " + "Monitoring turns Radarr/Sonarr's own searching on for each: missing episodes (or "
                         "a missing film) and better releases on RSS are grabbed from now on, and the upgrade search "
                         "looks at its files again. For a season, " + SEASON_ALL_ON_WORDS + " Nothing is searched right now.",
                 "keeps": "The files you have: a new copy replaces one only when it downloads and imports. If Leaving "
                          "Soon unmonitored a title, it can offer it again later. To keep one for good, give it a "
                          "keep tag in Radarr/Sonarr, or press Stage: Keep this copy on its row once the Leaving Soon page "
                          "lists it again.",
                 "risk": "the downloads: each title or season listed may download a new copy, a whole season for a "
                         "season. A download that started stays until you remove it on Queue.",
                 "undo": "Unmonitor the ticked… (or Unmonitor… on each title's page). It stops further searching; it "
                         "doesn't take back a download that already started."}),
    ("snooze", {"dos": ("snooze", "snooze-series"), "button": "Skip the ticked for 30 days…", "row": "Skip in upgrade search", "cap": "skip",
                "verb": "Skip in upgrade search for 30 days",
                "head": "Skip {n} in the upgrade search for 30 days?", "go": "Skip {n} for 30 days",
                "check": "skip {these} in the upgrade search for 30 days",
                "does": "The upgrade search skips each title (or season, or whole series) listed for 30 days, as "
                        "its Skip 30 days button does.",
                "keeps": "Everything in Radarr and Sonarr: only this tool's own upgrade-search state changes.",
                "undo": "Stop skipping the ticked… on this bar (or Stop skipping on each title). Or wait 30 days."}),
    # 1.3.0 (X11-3, the owner's yes of 2026-12-29): the way back for several, with the same page, tick box and cap
    ("unsnooze", {"dos": ("unsnooze", "unsnooze-series"), "button": "Stop skipping the ticked…", "row": "Stop skipping",
                  "cap": "stop skipping", "verb": "Stop skipping",
                  "head": "Stop skipping {n} in the upgrade search?", "go": "Stop skipping {n}",
                  "check": "stop skipping {these} in the upgrade search",
                  "does": "The upgrade search may pick each title (or season, or whole series) listed again in its turn, "
                          "as its Stop skipping button does. Nothing is searched right now.",
                  "keeps": "Everything in Radarr and Sonarr: only this tool's own upgrade-search state changes. A season "
                           "you skipped on its own stays skipped when its series is listed.",
                  "undo": "Skip the ticked for 30 days… on this bar, or Skip on each title."}),
    ("sweep-allow", {"dos": ("sweep-allow",), "button": "Allow upgrades for the ticked…", "row": "Allow an upgrade…", "tone": "warn",
                     "verb": "Let the upgrade search replace", "cap": "let through",
                     "head": "Let the upgrade search replace {n}?", "go": "Let it replace {n}",
                     "check": "let the upgrade search replace {these}; each may download a new copy",
                     "does": "The upgrade search's guards that hold each title (or season) listed are lifted for it, "
                             "as its Allow an upgrade… button does: the upgrade search may then "
                             "search for it in its turn, and a better release it finds replaces the files named. Nothing is "
                             "searched right now. Only this tool's own upgrade-search state changes.",
                     "keeps": "Every other guard, and each title's until score. Once a title's files change (an "
                              "upgrade, a new pick or a re-import), the guards hold it again by themselves.",
                     "risk": "the downloads: each title or season listed may download a copy that replaces a file you "
                             "may have chosen.",
                     "undo": "Hold again on each title's page (or Why not), one at a time, before a download starts. A "
                             "file already replaced stays replaced."}),
])
for _k, _v in FIX_BULK_ACTS.items():
    # the cap per press: the lowest arrtool allows for any of the kind's commands (arrtool checks it again)
    _v["max"] = min(arrtool.BULK_ACT_MAX[d] for d in _v["dos"])
del _k, _v


def fix_row_bulk_fs(i, kind):
    """the single commands a To fix row offers for a bulk kind, as /act forms (its own acts, or its Skip in upgrade
    search for 30 days); [] when it offers none. Never a hidden row or a Broken now row"""
    spec = FIX_BULK_ACTS.get(kind)
    if not spec or not isinstance(i, dict) or i.get("ignored") or i.get("area") == "problem" or \
            str(i.get("id") or "").startswith("problem:"):
        return []
    if kind == "unsnooze":
        return fix_row_unskip_fs(i)
    if kind == "snooze":
        t = i.get("snooze")
        if not isinstance(t, dict) or t.get("snoozed") or not t.get("instance") or _int(t.get("item")) <= 0:
            return []
        whole = bool(t.get("series"))
        f = {"do": "snooze-series" if whole else "snooze", "instance": str(t["instance"]),
             "item": str(_int(t["item"])), "title": str(t.get("title") or "")[:200], "days": "30"}
        if t.get("season") not in (None, "", "*") and not whole:
            f["season"] = str(t["season"])            # a series' season; a whole series and a movie name none
        return [f]
    out = []
    for a in i.get("acts") or []:
        if isinstance(a, dict) and a.get("do") in spec["dos"]:
            f = {k: str(a[k]) for k in ("do", "instance", "item", "season", "episode", "rk", "title", "server")
                 if a.get(k) not in (None, "")}
            if a.get("do") == "sweep-allow":
                # the files' fingerprint and the guards, from the service's own read of sweep-preview.json; without
                # one the row has no bulk form (the single button's confirm reads them again)
                if not arrtool.SWEEP_ALLOW_KEY_RX.match(str(a.get("bulk_key") or "")):
                    continue
                f["key"] = str(a["bulk_key"])
                f["files_words"] = str(a.get("bulk_files") or "")[:400]
            out.append(f)
    return out


def fix_row_unskip_fs(i):
    """Stop skipping the ticked…: the row's own Stop skipping as an /act form ([] when the upgrade search doesn't skip
    it now)"""
    t = i.get("snooze")
    if not isinstance(t, dict) or not t.get("snoozed") or not t.get("instance") or _int(t.get("item")) <= 0:
        return []
    whole = bool(t.get("series"))
    f = {"do": "unsnooze-series" if whole else "unsnooze", "instance": str(t["instance"]),
         "item": str(_int(t["item"])), "title": str(t.get("title") or "")[:200]}
    if t.get("season") not in (None, "", "*") and not whole:
        f["season"] = str(t["season"])
    return [f]


def fix_bulk_key(f):
    """one bulk command's fingerprint, carried by the confirm page: do|library|item|season|episode|rk|days, and for
    Allow upgrades for the ticked… |key (the files' fingerprint and the guards: files that changed since
    the confirm are left out)"""
    if f.get("do") == "ms-refresh":
        f = dict(f, instance=f.get("server"))
    return "|".join(str(f.get(k) or "") for k in ("do", "instance", "item", "season", "episode",
                                                                   "rk", "days")) + \
        (f"|{f['key']}" if f.get("do") == "sweep-allow" and f.get("key") else "")


def fix_bulk_act_kinds(items):
    """the FIX_BULK_ACTS kinds some row of a To fix section offers, in FIX_BULK_ACTS order"""
    return [k for k in FIX_BULK_ACTS if any(fix_row_bulk_fs(i, k) for i in items or ())]


def fix_bulk_act_buttons(items):
    """a To fix section bar's bulk buttons for the one-title commands its rows offer (FIX_BULK_ACTS), each opening
    the confirm page that lists every command first; off until a page password is set"""
    out = []
    for kind in fix_bulk_act_kinds(items):
        spec = FIX_BULK_ACTS[kind]
        tip = f"Lists the ticked rows' commands and asks first (at most {spec['max']} a press)"
        if not PAGE_AUTH_FN():
            out.append(f"<button disabled title='{_e(NOPASS_TIP_ONE)}'>{_e(spec['button'])}</button> ")
            continue
        out.append(f"<button formaction='{FIX_BULK_ACT_POST}' name=kind value='{_e(kind)}' title='{_e(tip)}' data-kind='{_e(kind)}'>"
                   f"{_e(spec['button'])}</button> ")
    return "".join(out)


# a To fix section bar's buttons beside Hide and Stage, by area (None: every area), and the caps they take a press
# for the bar's caps line (bulk_caps_line: the same constants the gates check). Adding a bulk action to a list is one
# line here; each function gets the section's rows and returns "" when no row offers it
FIX_BULK_BUTTONS = (
    (("hdr",), lambda rows, whole=True: (with_keep_fixed(reslabel_bulk_button(rows), "fake_4k_labels") if whole
                                         else reslabel_bulk_button(rows, whole=False)),
     lambda rows: [("files to set", RESLABEL_MAX)]),
    (("mislabeled-remux",), remuxlabel_bulk_button, lambda rows: [("files to fix", REMUX_LABEL_MAX)]),
    (("legacy-group", "legacy-risk"), legacygroup_bulk_button, lambda rows: [("files to change", LEGACYGROUP_MAX)]),
    (("language",), lambda rows: with_keep_fixed(replabel_bulk_button(rows), "audio_language"),
     lambda rows: [("files to replace", REPLABEL_MAX)]),
    # 1.1.2 (74): real-group "just not first" files in a Managed library (relabel-real's not-first)
    (("language",), realow_bulk_button, lambda rows: [("files for a new copy with the language first", REALLOW_MAX)]),
    (("size",), replabel_bulk_button, lambda rows: [("files to replace", REPLABEL_MAX)]),
    (("dubbed", "subs"), realow_bulk_button, lambda rows: [("files to replace", REALLOW_MAX)]),
    (None, fix_bulk_act_buttons,
     lambda rows: [("to " + FIX_BULK_ACTS[k]["cap"], FIX_BULK_ACTS[k]["max"]) for k in fix_bulk_act_kinds(rows)]),
)


def fix_bulk_extra(area, rows, whole=True):
    """the section's own bulk buttons (FIX_BULK_BUTTONS), for its bar. whole False: 4K HDR's Set all N to …p… and
    its Keep it fixed are in its group's What to do box (reslabel_whole_buttons), not in the bar"""
    return "".join((fn(rows) if whole or areas != ("hdr",) else fn(rows, whole=False))
                   for areas, fn, _c in FIX_BULK_BUTTONS if areas is None or area in areas)


def fix_bulk_caps(area, rows):
    """the caps of the section's own bulk buttons, [(words, cap)], for the bar's caps line: only for a button the bar
    shows"""
    return [c for areas, fn, caps in FIX_BULK_BUTTONS if areas is None or area in areas if fn(rows)
            for c in caps(rows)]


# ---- 1.1.3 (G-01): what a row's button, its section's bar and the server's press accept, from one place -------------
# the bar buttons that act through a gate of their own: the kind -> its POST. Service.fix_items asks each gate's own
# table (replabel_rows, realow_rows, remuxlabel_rows, reslabel_rows) and keeps the answer on the row ("refuses")
FIX_GATE_KINDS = collections.OrderedDict((("replabel", REPLABEL_POST), ("realow", REALLOW_POST),
                                          ("remuxlabel", REMUX_POST), ("reslabel", RESLABEL_POST),
                                          ("legacygroup", LEGACYGROUP_POST)))
FIX_AREA_GATES = {"language": ("replabel", "realow"), "size": ("replabel",), "dubbed": ("realow",),
                  "subs": ("realow",), "mislabeled-remux": ("remuxlabel",), "hdr": ("reslabel",),
                  "legacy-group": ("legacygroup",), "legacy-risk": ("legacygroup",)}
# the buttons' words in "Tick a row with …" and the count line
FIX_GATE_WORDS = {"replabel": ("Let the upgrade search replace…", "to replace"),
                  "realow": ("Let the upgrade search find or replace…", "for another copy"),
                  "remuxlabel": ("Fix the label…", "to fix"), "reslabel": ("Set to 1080p… (or 720p…)", "to set"),
                  "legacygroup": ("Give the real group…", "to change")}
MARKED_WHY = "already marked for replacement: it waits for the upgrade search"
NO_BUTTON = "this row has no "          # a reason that says no more than that (the bar joins those in one line)


def gate_refusal(it, kind, tables):
    """why a To fix row takes no `kind` button (FIX_GATE_KINDS), "" when it takes it: the answer of the gate's own
    table (tables: {kind: its *_rows()}), and where the table has no such row, why, from the row's own facts"""
    t = (tables.get(kind) or {}).get(it.get("id"))
    if t and t.get("ok"):
        return ""
    if t and t.get("why") and t.get("lib_ok") is not True:
        return str(t["why"])
    area, m = it.get("area"), it.get("marked")
    if (isinstance(m, (list, tuple)) and len(m) == 2 and 0 < _int(m[1]) <= _int(m[0])) or (t and t.get("all_marked")):
        return MARKED_WHY
    lkind = it.get("lkind")

    def takes(k):
        return bool(((tables.get(k) or {}).get(it.get("id")) or {}).get("ok"))
    if kind == "replabel":
        if area == "size":
            return ("it has a real release group, not a legacy label: its button is Replace file… on the row (for a "
                    "season, on each episode)")
        if lkind == "tag":
            return "only its language label is wrong, not its sound: fix the label, then Rescan files"
        if lkind == "first":
            return FIRST_TIP_OWN_BUTTON if takes("realow") else FIRST_TIP_NO_REPLACE
        return ("no legacy-labeled file in it, as the last check saw it, so a plain search can replace it: use Search "
                "on the row")
    if kind == "realow":
        if lkind == "tag":
            return "only its language label is wrong, not its sound: fix the label, then Rescan files"
        if lkind == "missing":
            return "no track in a language you want, so there is nothing to put first: use its own button on the row"
        if lkind == "first":
            return ("a legacy label: Let the upgrade search replace the ticked… is its button" if takes("replabel")
                    else "no file with a real release group in it: use Interactive Search on the title page"
                    if (it.get("gspec") or {}).get("who") else
                    "the track that isn't first is its original language, not one you asked for: pick it in the player")
        if t:
            return ("no file with a real release group in it: use Interactive Search on the row" +
                    (" (a legacy label has its own button on Audio language)" if t.get("legacy") else ""))
        if area == "subs" and not it.get("acts"):
            return "it is about Bazarr, not about a title's file"
        return ("the subtitle check that listed it named no files (it ran on an older version, or doesn't know the "
                "original language): press Check again")
    if kind == "legacygroup":
        return "its files were changed or looked at again since: open the page again"
    if kind == "remuxlabel":
        return "the audit that found it gave no file id: press Check again first"
    return "its finding isn't a wrong 2160p label, so there is no size to set: open the title"


def fix_row_refuses(i, kind, ov=None, libs=None):
    """why one To fix row takes nothing from a bar button, "" when it takes it. The one answer the row's tick box, the
    bar and the press on the server share (1.1.3, G-01). kind: a FIX_BULK_ACTS kind, a FIX_GATE_KINDS kind, or
    "stage:<Keep, Efficient or a style>" (ov: overlay_choices). A group row is asked through its titles
    (fix_rows_refuse)"""
    if kind.startswith("stage:"):
        return stage_refusal(i, kind[6:], ov, libs)
    if kind in FIX_GATE_KINDS:
        r = i.get("refuses")
        if isinstance(r, dict) and kind in r:
            return str(r[kind] or "")
        g = i.get("gate")
        return "" if isinstance(g, dict) and g.get("action") == FIX_GATE_KINDS[kind] else \
            f"{NO_BUTTON}{FIX_GATE_WORDS[kind][0]} button"
    if fix_row_bulk_fs(i, kind):
        return ""
    verb = (FIX_BULK_ACTS.get(kind) or {}).get("row") or "such"
    if i.get("ignored") or i.get("area") == "problem":
        return f"{NO_BUTTON}{verb} button (hidden rows and Broken now rows are left out)"
    if i.get("area") == "loops" and kind == "search" and loop_row_kind(i) == "loop":
        return ("a back-and-forth loop: a plain search would grab the same copies again, so it has Interactive Search "
                "only (on its row)")
    if kind == "search" and i.get("lkind") == "first":
        return "a language you want is already in the file, just not first: nothing to search for"
    if kind == "snooze" and isinstance(i.get("snooze"), dict) and i["snooze"].get("snoozed"):
        return "the upgrade search skips it already"
    if kind == "unsnooze" and isinstance(i.get("snooze"), dict):
        return "the upgrade search isn't skipping it"
    if kind == "sweep-allow" and any(isinstance(a, dict) and a.get("do") == "sweep-allow" for a in i.get("acts") or ()):
        return "the last look at the upgrade search didn't read its files: use Allow an upgrade… on the row"
    if kind == "sweep-allow" and isinstance(i.get("allow_no"), str) and i["allow_no"]:
        return i["allow_no"]                # 1.1.3 (FIX-8): the guard that no press lifts, in words
    return f"{NO_BUTTON}{verb} button"


def stage_refusal(i, v, ov, libs=None):
    """why a To fix row can't be staged as v, "" when it can: it names one title, its library takes v
    (overlay_choices), and v is what the row suggests where it suggests one"""
    o = i.get("overlay")
    words = variant_words(v)
    if not isinstance(o, dict) or not o.get("instance") or not re.match(r"^[1-9]\d{0,8}\Z", str(o.get("item"))):
        return (f"no {words} suggestion (held for another reason): use Allow upgrades…, or open the title"
                if i.get("area") == "held" else f"{NO_BUTTON}Stage button")
    n = str(o["instance"])
    if v not in ((ov or {}).get(n) or ()):
        u = variant_unavailable(n, v, libs, ov)
        return (u[3] if u else f"{n} has no {words}")
    only = o.get("only")
    only = (only,) if isinstance(only, str) else tuple(only or ())
    if only and v not in only:
        return f"only {' or '.join(variant_words(x) for x in only)} is suggested for it: open the title to pick {words}"
    return ""


def fix_rows_refuse(rows, kind, ov=None, libs=None):
    """fix_row_refuses for a group row's titles (or [the one row]): "" when any of them takes it, else the reason most
    of them give"""
    whys = [fix_row_refuses(r, kind, ov, libs) for r in rows]
    if not whys or "" in whys:
        return "" if whys else f"{NO_BUTTON}such button"
    return collections.Counter(whys).most_common(1)[0][0]


def left_out_words(left, rows_max=6):
    """the rows a press leaves out, in words, each reason once with its rows: "2 rows of radarr (Alien, Heat): why".
    left: [(library, title, why)]. Every reason is said (up to rows_max of them, the rest counted)"""
    by = collections.OrderedDict()
    for lib, title, why in left or ():
        by.setdefault((str(lib or ""), str(why)), []).append(str(title or ""))
    out = []
    for (lib, why), ts in list(by.items())[:rows_max]:
        names = [t[:80] for t in dict.fromkeys(ts) if t]
        said = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        out.append(plural(len(ts), "row") + (f" of {lib}" if lib else "") + (f" ({said})" if said else "")
                   + f": {why.rstrip('.')}")
    more = len(by) - rows_max
    return "; ".join(out) + (f"; and {plural(more, 'other reason')}" if more > 0 else "")


def left_out_refusal(kind, left):
    """the one refusal of a gate's bulk press with nothing to act on: which ticked rows, and why each"""
    said = left_out_words(left)
    return ("No rows ticked that this can act on. " + (said + ". " if said else "")
            + f"Tick a row with {FIX_GATE_WORDS[kind][0]}, then press it again.")


def left_out_html(k, whys, lead):
    """a confirm page's list of the ticked rows it leaves out, each reason with its count (whys: [(library, why)])"""
    by = collections.Counter((str(w[0]), str(w[1])) for w in whys or () if isinstance(w, (list, tuple)) and len(w) == 2)
    if not _int(k):
        return ""
    if not by:
        return f"<p class=mut>{plural(k, 'ticked row')} {lead}.</p>"
    return (f"<p class=mut>{plural(k, 'ticked row')} {lead}:</p><ul class=mut>" + "".join(
        f"<li>{plural(c, 'row')}{f' of <b>{_e(lib)}</b>' if lib else ''}: {_e(why)}</li>"
        for (lib, why), c in list(by.items())[:10]) + "</ul>")


class BarTakes:
    """one To fix section's bar: which of its buttons each ticked row takes (fix_row_refuses). rows: the rows with a
    tick box in the bar's section. The tick boxes carry what they refuse (box), the bar the reasons (attrs) and, for a
    page without script, how many rows each button takes (line)"""

    def __init__(self, area, rows, ov=None, libs=None, only=None, stage=True):
        self.ov, self.libs, self.whys = ov, libs, [""]
        vs = stage_variants(ov, {str(i["overlay"].get("instance")) for i in rows if isinstance(i.get("overlay"), dict)},
                            only) if stage and ov else []
        self.kinds = ["stage:" + v for v in vs] + [k for k in FIX_AREA_GATES.get(area, ()) if any(
            isinstance(i.get("gate"), dict) and i["gate"].get("action") == FIX_GATE_KINDS[k] for i in rows)] + \
            fix_bulk_act_kinds(rows)
        self.takes, self.n = collections.Counter(), 0

    def box(self, i, members=()):
        """a row's data-no for its tick box: " data-no='search:0 stage:Keep:2'", "" when it takes every button"""
        self.n += 1
        no = []
        for k in self.kinds:
            why = fix_rows_refuse([i] if k.startswith("stage:") or not members else members, k, self.ov, self.libs)
            if not why:
                self.takes[k] += 1
                continue
            why = "" if why.startswith(NO_BUTTON) else why
            if why not in self.whys:
                self.whys.append(why)
            no.append(f"{k.replace(' ', '%20')}:{self.whys.index(why)}")
        return f" data-no='{_e(' '.join(no))}'" if no else ""

    def attrs(self):
        return f" data-whys='{_e(json.dumps(self.whys, ensure_ascii=False))}'" if len(self.whys) > 1 or any(
            self.takes[k] < self.n for k in self.kinds) else ""

    def line(self, staged=()):
        """"Of these 111 rows: 2 to search · 34 to replace": the buttons that don't take every row here. staged: the
        styles the bar has a Stage button for"""
        def words(k):
            return (f"for {variant_words(k[6:])}" if k.startswith("stage:") else FIX_GATE_WORDS[k][1]
                    if k in FIX_GATE_WORDS else "to " + FIX_BULK_ACTS[k]["cap"])
        some = [f"{self.takes[k]:,} {words(k)}" for k in self.kinds if self.takes[k] < self.n and
                (not k.startswith("stage:") or k[6:] in staged)]
        return f"<span class='mut caps btk'>Of these {plural(self.n, 'row')}: {_e(' · '.join(some))}</span>" if some else ""


def fix_bulk_what(f):
    """one bulk command in words: "Search season 2", "Skip the whole series for 30 days" """
    do = f.get("do")
    if do == "snooze-series":
        return "Skip the whole series for 30 days"
    if do == "unsnooze-series":
        return "Stop skipping the whole series"
    if do == "episode-search":
        return f"Search episode #{f.get('episode')}" if f.get("episode") else "Search the episode"
    if do == "sweep-allow":
        sn = str(f.get("season") or "")
        gs = str(f.get("key") or "").partition("-")[2].split(".")
        return (f"Let the upgrade search replace{' season ' + sn if sn else ''}"
                + (f": {f['files_words']}" if f.get("files_words") else "")
                + (f" (lifts: {sweep_allow_words([g for g in gs if g])})" if any(gs) else ""))
    words = {"search": "Search", "subs": "Search subtitles", "refresh": "Rescan", "plex-refresh": "Refresh in Plex",
             "ms-refresh": f"Refresh in {arrtool.MS_LABEL.get(f.get('server'), 'the media server')}", "unmonitor": "Unmonitor", "monitor": "Monitor", "snooze": "Skip for 30 days", "unsnooze": "Stop skipping"}.get(do, str(do))
    sn = str(f.get("season") or "")
    return words + (" Specials" if sn == "0" else f" season {sn}" if sn else "")


def fix_bulk_noun(cmds):
    """a bulk press's count in words: "3 titles", "2 titles or seasons"; one command names what it is: "1 season",
    "1 episode", "1 title" """
    n = len(cmds)
    if n == 1:
        f = cmds[0][3]
        return "1 episode" if f.get("episode") else "1 season" if f.get("season") else "1 title"
    seasons = any(f.get("season") or f.get("episode") for _r, _t, _l, f in cmds)
    return plural(n, "title or season", "titles or seasons") if seasons else plural(n, "title")


def fix_bulk_check(kind, cmds):
    """the bulk confirm's tick box words, with the count: "I checked the list: search these 3 titles" """
    noun = fix_bulk_noun(cmds)
    these = ("this " + noun.split(" ", 1)[1]) if len(cmds) == 1 else "these " + noun
    return FIX_BULK_CHECK + FIX_BULK_ACTS[kind]["check"].format(these=these)


def fix_bulk_at(back, ids):
    """R2 S02-R2-07, S05-14: a To fix bulk press's way back to its own section: back (a FIX_BACKS page) with at=<the
    area of the first ticked row> (the Hide route's allowlist: FIX_AREAS, in back's tab), so the section opens with the
    result inside it. back itself when no area fits"""
    a_ = str((list(ids or ()) or [""])[0]).split(":", 1)[0]
    at_ = re.search(r"[?&](tab|area)=([a-z-]+)\Z", back) if fix_list_back(back) else None
    if a_ not in FIX_AREAS or not at_ or at_.groups() == ("area", a_):
        return back
    if at_.group(1) == "tab" and at_.group(2) != FIX_TAB_OF.get(a_, "suggestions"):
        return back
    return back_with(back, "at", a_)


def render_fix_bulk_confirm(p, back, error=None):
    """the confirm page of a To fix bulk press: every command it sends (title, library, what), the rows it leaves out
    and why, the cap, the three fixed lines (what happens, what stays, undo) and the tick box "I checked the list: …"
    (fix_bulk_check) the go button needs. Blue: each command is one the row sends with one click or after a blue
    confirm; red for a kind marked "danger" (Monitor the ticked…: it turns searching on, so it says how many may
    download, in a red banner); amber for a kind with "tone": "warn" (Allow upgrades for the ticked…: the
    files it may replace are named in each line). error: one line above the list (a press without the tick box comes
    back here with FIX_BULK_UNTICKED)"""
    spec = FIX_BULK_ACTS[p["kind"]]
    cmds = p["cmds"]
    n = len(cmds)
    noun = fix_bulk_noun(cmds)
    trs = "".join(f"<tr><td>{_e(t)}</td><td>{_e(lib)}</td><td>{_e(fix_bulk_what(f))}</td></tr>"
                  for _r, t, lib, f in cmds)
    left = "".join(f"<li>{_e(t) + ': ' if t else ''}{_e(w)}</li>" for t, w in p.get("left") or [])
    danger = bool(spec.get("danger"))
    warn = (f"<div class='banner bad' role=alert><b>Monitoring turns searching on.</b> Up to {_e(noun)} listed "
            "here may download a new copy: Radarr/Sonarr grabs a better release when one shows up on RSS, and the "
            "upgrade search searches for them.</div>" if danger and n else "")
    body = (f"<h2>{_e(spec['head'].format(n=noun))}</h2>"
            + (f"<div class='banner warn' role=alert>{_e(error)}</div>" if error else "") + warn
            + f"<p>{_e(plural(n, 'command'))}{', sent one after another' if n != 1 else ''}. At most {spec['max']} a "
              "press.</p>"
            + (f"<p>Your daily limit leaves room for {_int(p['room'])} more now.</p>" if p.get("room") is not None else "")
            + (f"<table><tr><th>Title</th><th>Library</th><th>What is sent</th></tr>{trs}</table>"
               if trs else "")
            + (f"<p class=mut>{_int(p.get('over'))} more are not in this press: press again for them after this.</p>"
               if p.get("over") else "")
            + (f"<p><b>Left out:</b></p><ul class=rleft>{left}</ul>" if left else ""))
    inputs = "".join(f"<input type=hidden name=id value='{_e(i)}'>" for i in p.get("ids") or []) + "".join(
        f"<input type=hidden name=cmd value='{_e(fix_bulk_key(f))}'>" for _r, _t, _l, f in cmds)
    # R2 S05-14: Cancel goes back to the section the rows were ticked in, open (at=), at its anchor
    at_back = fix_bulk_at(back, p.get("ids") or [])
    cancel = at_back + ("#" + at_back.rsplit("at=", 1)[1] if at_back != back else "")
    return render_confirm(
        "Confirm", body, FIX_BULK_ACT_POST, {"kind": p["kind"], "back": back},
        spec["go"].format(n=noun) if n else None, cancel, tone="bad" if danger else spec.get("tone") or "info",
        inputs=inputs,
        check=fix_bulk_check(p["kind"], cmds) if n and fix_bulk_ticks(p["kind"]) else None,
        does=_e(spec["does"]) + " Each one is checked again right before it is sent, and a row fixed since is left "
                               "out.",
        keeps=_e(spec["keeps"]), undo=_e(spec["undo"]), risk=_e(spec["risk"]) if spec.get("risk") else None,
        detail=(f"<p class=mut>Each command is the row's own button (POST /act, do={_e(', '.join(spec['dos']))}), "
                "logged first in the Activity log. The page sends at most 40 commands in 10 minutes, all buttons "
                "together; one over that is named in the result.</p>"))


# 1.1.1 (plan item A9): To fix → Unmonitored but upgradable and At your quality and still monitored, from the audit's
# monitor-review.json (arrtool_parts/monitor_review.py). Each row offers the single Monitor… / Unmonitor… (its blue
# confirm page); the section's bar has Monitor the ticked… (red) and Unmonitor the ticked…
MONITOR_LOW_FIX = ("Press Monitor… if it was turned off by mistake: Radarr/Sonarr and the upgrade search then look for a "
                   "better copy (one may download). If you meant it, hide the row, or stage the title as Keep or "
                   "Efficient.")
MONITOR_DONE_FIX = ("Nothing to do: nothing would replace it. Unmonitor… only tidies it away in Radarr/Sonarr. The "
                    "files stay, and Monitor… on its page turns it back on.")


def _monitor_name(r):
    yr = f" ({_int(r.get('year'))})" if _int(r.get("year")) else ""
    return f"{str(r.get('title') or '?')[:200]}{yr}"


def monitor_low_row(lib, app, r):
    """one Unmonitored but upgradable row's add() keywords (ident, what, detail, fix, why, acts, link), or None"""
    item, sn = _int(r.get("item")), _int(r.get("season"))
    score, until = r.get("score"), r.get("until")
    if item <= 0 or not isinstance(score, int) or not isinstance(until, int):
        return None
    name = _monitor_name(r)
    base = {"instance": lib, "item": str(item), "title": name[:200]}
    acts = []
    if app == "Sonarr":
        if r.get("series_on") is False:
            acts.append(dict(base, do="monitor", label="Monitor the series…"))
        if r.get("season_on") is False and sn:
            acts.append(dict(base, do="monitor", season=str(sn), label=f"Monitor season {sn}…"))
    else:
        acts.append(dict(base, do="monitor", label="Monitor…"))
    if not acts:
        return None
    off = ("The series and this season are" if r.get("series_on") is False and r.get("season_on") is False else
           "The series is" if r.get("series_on") is False else "This season is" if app == "Sonarr" else "It is")
    files = _int(r.get("files"))
    detail = (f"{off} unmonitored, so nothing upgrades it. Its lowest-scoring file scores {score:,}. "
              f"{str(r.get('profile') or 'its profile')} upgrades until {until:,} ({until - score:,} under).")
    why = []
    g = str(r.get("group") or "")
    if g:
        share = r.get("share")
        pct = f", {round(share * 100)}% of the files" if isinstance(share, (int, float)) and files > 1 else ""
        why.append(f"Release group: {g}{pct}.")
    if r.get("history") is False:
        why.append("How it was grabbed: not read this time (the audit reads the history of the first "
                   f"{arrtool.MONITOR_REVIEW_HISTORY_MAX} a library).")
    else:
        hand, auto = _int(r.get("hand")), _int(r.get("auto"))
        if hand or auto:
            why.append(f"Grabbed {plural(hand, 'time')} by hand (Interactive Search), {plural(auto, 'time')} by an "
                       "automatic search or RSS.")
        else:
            why.append("No grab in Radarr/Sonarr's history: imported or added by hand.")
    also = [str(_int(x)) for x in _lst(r.get("also_on")) if _int(x) > 0]
    if r.get("series_on") is False and also:
        why.append(f"Monitoring the series also turns on season{'s' if len(also) > 1 else ''} {', '.join(also)} "
                   "(their own monitor flag is on).")
    return {"ident": f"{item}:{sn or 0}", "what": name + (f" season {sn}" if sn else ""), "detail": detail,
            "fix": MONITOR_LOW_FIX, "why": why, "acts": acts, "link": title_href(lib, item)}


def monitor_done_row(lib, app, r):
    """one At your quality and still monitored row's add() keywords, or None"""
    item, sn = _int(r.get("item")), _int(r.get("season"))
    score, until = r.get("score"), r.get("until")
    if item <= 0 or not isinstance(score, int) or not isinstance(until, int):
        return None
    name = _monitor_name(r)
    q, cq = str(r.get("quality") or "?"), str(r.get("cutoff_quality") or "?")
    files = _int(r.get("files"))
    if app == "Sonarr" and r.get("whole"):
        detail = (f"The series has ended and all {plural(_int(r.get('seasons')), 'season')} are complete, every file "
                  "at your quality.")
        what, label, extra = name + " (the whole series)", "Unmonitor the series…", {}
    elif app == "Sonarr":
        detail = f"Season {sn} is complete, every file at your quality."
        what, label, extra = name + f" season {sn}", f"Unmonitor season {sn}…", {"season": str(sn)}
    else:
        detail = "Its file is at your quality."
        what, label, extra = name, "Unmonitor…", {}
    detail += f" Neither {app} nor the upgrade search would replace it."
    act = dict({"instance": lib, "item": str(item), "title": name[:200], "do": "unmonitor", "label": label}, **extra)
    many = files > 1
    why = [f"Score: {'the lowest of ' + plural(files, 'file') + ' ' if many else ''}{score:,}, at least the until "
           f"score {until:,}.",
           f"Quality: {'the lowest ' if many else ''}{q}, at least the cutoff {cq}.",
           f"Profile: {str(r.get('profile') or '?')[:100]}."]
    if r.get("status") == "continuing":
        why.append("The series is still running: only this finished season would stop. Its last season stays "
                   "monitored for new episodes.")
    return {"ident": f"{item}:{sn or 0}", "what": what, "detail": detail, "fix": MONITOR_DONE_FIX, "why": why,
            "acts": [act], "link": title_href(lib, item)}


# 1.1.1: To fix → Efficient would refuse its own file, from the audit's efficient-refuse.json (arrtool_parts/
# monitor_review.py). The Efficient copy scores some formats at -10000 (AI upscale, extra-language dual audio); a title
# in Efficient (its profile, its list, or staged) whose file carries one scores far under the -1000 minimum on its own
# file, and while it is monitored the arr's own RSS replaces it with almost anything. Each row offers the existing
# Stage: Keep this copy (pending overlay.json; no new write), and the bar only Stage selected: Keep this copy
FIX_STAGE_ONLY = {"effrefuse": ("Keep",)}
EFFREFUSE_HOW = {"profile": "is in Efficient", "listed": "is on your Efficient list",
                 "staged": "is staged for Efficient on Changes",
                 "suggested": "is suggested for Efficient (watch history), not moved yet"}
EFFREFUSE_SAFER = "Keep (upgrades off) is the safer home: in Efficient and monitored, Radarr's or Sonarr's own RSS would replace it."
EFFREFUSE_WHY = ("In Efficient and monitored, {app}'s own RSS would replace it with almost any release (the upgrade "
                 "search's guards don't cover RSS).")
EFFREFUSE_FIX = ("Stage Keep this copy: upgrades off, so nothing replaces the file. " + EFFREFUSE_WHY)


def effrefuse_words(r):
    """'Its file carries AI upscale, which Efficient refuses: it scores -7,800 there, 2,200 on Standard.' for one
    row"""
    fm = ", ".join(_strs(r.get("formats"))[:4]) or "a format Efficient refuses"
    eff, std = r.get("efficient"), r.get("standard")
    if not isinstance(eff, int) or isinstance(eff, bool):
        return f"Its file carries {fm}, which Efficient refuses."
    return (f"Its file carries {fm}, which Efficient refuses: it scores {eff:,} there"
            + (f", {std:,} on Standard." if isinstance(std, int) and not isinstance(std, bool) else "."))


def effrefuse_row(lib, app, r, how):
    """one Efficient would refuse its own file row's add() keywords (ident, what, detail, fix, why, link, overlay), or
    None. how: EFFREFUSE_HOW's key (why the title is listed)"""
    item = _int(r.get("item"))
    if item <= 0 or how not in EFFREFUSE_HOW:
        return None
    name = _monitor_name(r)
    why = []
    if r.get("file"):
        more = _int(r.get("files")) - 1
        why.append(f"File: {str(r['file'])[:200]}" + (f" (and {plural(more, 'more file')})" if more > 0 else ""))
    seasons = [str(_int(x)) for x in _lst(r.get("seasons")) if _int(x) > 0]
    if seasons:
        why.append(f"Season{'s' if len(seasons) > 1 else ''} {', '.join(seasons[:12])}.")
    why.append(f"Profile: {str(r.get('profile') or '?')[:100]}. "
               + ("Monitored." if r.get("monitored") else "Not monitored: RSS leaves it alone until it is monitored."))
    return {"ident": str(item), "what": name, "detail": f"It {EFFREFUSE_HOW[how]}. {effrefuse_words(r)}",
            "fix": EFFREFUSE_FIX.format(app=app), "why": why, "link": title_href(lib, item),
            "overlay": {"instance": lib, "item": item, "title": name[:200], "year": r.get("year"), "only": "Keep"}}


def effrefuse_title_html(r, ov, lib, item, name, year, back, staged=(), current=()):
    """the title page's amber line for a title whose file Efficient refuses: shown while it is in Efficient, listed
    or staged for it (and as a heads-up beside the Efficient button otherwise), with Stage Keep instead (the existing
    Stage: Keep this copy) unless Keep is already in effect or staged. Never stages anything by itself"""
    if not isinstance(r, dict) or "Keep" in set(current or ()) | set(staged or ()):
        return ""
    on = "Efficient" in set(current or ()) | set(staged or ())
    lead = "Efficient would refuse its own file. " if on else "Before you stage Efficient: "
    btn = ""
    if "Keep" in ((ov or {}).get(lib) or ()):
        btn = " " + post_form("/changes/overlay", {"instance": lib, "item": item, "title": name or "",
                                                   "year": "" if year is None else year, "variant": "Keep",
                                                   "back": back}, "Stage Keep instead", "small")
    return (f"<div class=effw><p class=warn>{_e(lead + effrefuse_words(r))}</p><p class=mut>{_e(EFFREFUSE_SAFER)}"
            f"</p>{btn}</div>")


def gate_form(action, fields, label, cls="del"):
    """a button that opens a gate's confirm page (its dry run); off until a page password is set"""
    if not PAGE_AUTH_FN():
        return f"<button class='{_e(cls)}' disabled title='{_e(NOPASS_TIP_ONE)}'>{_e(label)}</button>"
    return post_form(action, fields, label, cls)


FIX_HIDE_TIED_NOTE = ("Hides this downgrade, not the title: a new import of it brings the row back. Nothing else "
                      "changes.")


def loop_row_kind(i):
    """a Replaced with worse row's kind (loop_kind): "loop" for a title going back and forth, "down", "legacy", …"""
    flags = [x for x in str(i.get("detail") or "").split("; ") if x]
    return loop_kind(flags, i.get("chain") if isinstance(i.get("chain"), dict) else None)


def fix_tied(i):
    """what a To fix row's Hide is tied to: "set" (each thing it sums up), "file" (one copy) or "" (the row)"""
    tok = str(i.get("hide_for") or "")
    return "set" if i.get("hide_sets") or tok.startswith(HIDE_SET) else "file" if tok else ""


def fix_hide_row(item_id, back="", title="", tied=False, loop=False):
    """Hide this row, for inside a To fix row's More menu: a labeled row of small buttons (never a popup in a popup).
    Only this service's own state changes. back: the page it was pressed on (hide_back), so the result shows there.
    title: the row's name, in each button's screen-reader name ("Hide Heat for 30 days"). tied (1.1.2, 67): the row
    is about one copy (Replaced with worse): its buttons say they hide that copy, until a new import; "set" (1.1.9): it
    sums up several things (hide_set). loop (R04-12): a
    title going back and forth is a loop, not a downgrade: the words say so"""
    bk = {"back": back} if back and hide_back(back) == back else {}
    t = str(title or "this row")[:120]
    if tied == "set":
        # 1.1.9 (P2-1): a row that sums up several things: the Hide is for the ones it lists now
        return ("<div class=mrow title='Takes this row off To fix until something new joins it. Nothing else changes.'>"
                "<span class=mut>Hide what it lists now:</span> "
                + post_form("/fix/ignore", dict({"id": item_id, "days": "30"}, **bk), "Hide 30 days", "small",
                            aria=f"Hide {t} for 30 days")
                + post_form("/fix/ignore", dict({"id": item_id, "days": "forever"}, **bk), "Hide until something new",
                            "small", aria=f"Hide {t} until something new joins it")
                + " <span class=mut>Something new in it brings the row back. Nothing else changes.</span></div>")
    if tied:
        what = "loop" if loop else "downgrade"
        return ("<div class=mrow title='Takes this row off To fix until a new import of it. Nothing else changes.'>"
                f"<span class=mut>Hide this {what}:</span> "
                + post_form("/fix/ignore", dict({"id": item_id, "days": "30"}, **bk), "Hide 30 days", "small",
                            aria=f"Hide this {what} of {t} for 30 days")
                + post_form("/fix/ignore", dict({"id": item_id, "days": "forever"}, **bk), "Hide until a new import",
                            "small", aria=f"Hide this {what} of {t} until a new import")
                + f" <span class=mut>{_e(FIX_HIDE_TIED_NOTE.replace('this downgrade', 'this loop') if loop else FIX_HIDE_TIED_NOTE)}"
                "</span></div>")
    return ("<div class=mrow title='Takes this row off To fix only. Nothing else changes.'><span class=mut>Hide this "
            "row:</span> " + post_form("/fix/ignore", dict({"id": item_id, "days": "30"}, **bk), "Hide 30 days", "small",
                                       aria=f"Hide {t} for 30 days") +
            post_form("/fix/ignore", dict({"id": item_id, "days": "forever"}, **bk), "Hide for good", "small",
                      aria=f"Hide {t} for good") + " <span class=mut>Only here. Nothing else changes.</span></div>")


# the mis-scored causes a rename fixes (the name lacks the codec or the group); a group with no rank is placed instead
MISMATCH_RENAME_CAUSES = ("scores_as_x264", "name_lacks_group", "no_release_name")


def fix_rename_form(picks, back, more=False):
    """a To fix mis-scored row's Rename these… : Mis-scored files' Rename selected… (BULK_RENAME_POST, its cap
    and confirm page) with the row's titles ticked; it comes back to this row"""
    n = len(picks)
    label = (f"Rename the first {n} titles…" if more else
             "Rename…" if n == 1 else f"Rename these {n} titles…")
    if not PAGE_AUTH_FN():
        return f"<button class='pri rowpri' disabled title='{_e(NOPASS_TIP_ONE)}'>{_e(label)}</button>"
    sel = "".join(f"<input type=hidden name=sel value='{_e(p)}'>" for p in picks[:BULK_RENAME_MAX])
    bk = f"<input type=hidden name=back value='{_e(back)}'>" if back and act_back(back) == back else ""
    return (f"<form class=inline method=post action='{BULK_RENAME_POST}'>{sel}{bk}<button class='pri rowpri' title='The next "
            "page shows every file&#39;s old and new name and asks first'>" + _e(label) + "</button></form>")


def keep_off_words(n, inst):
    """why a library offers no Keep this copy, and where that is changed -> (words, link, link words). 1.1.3 (FIX-3):
    the link only where the library's row on Settings → Libraries has the Keep switch (variants_settable); a Read only
    or 4K library, or one of another type, says what it is, and what can be done instead"""
    if not variants_settable(n, inst):
        return (f"{n} has no Keep profile yet.", f"/settings?tab=libraries#lib-{urllib.parse.quote(str(n), safe='-_.')}",
                "Tick one on Settings → Libraries")
    adv = variant_unavailable(n, "Keep", {n: inst}, {})
    if adv and adv[1]:
        return adv[:3]                      # a type whose copies are set in the config file: how
    app = arr_words(inst.get("app") if isinstance(inst, dict) else "")
    kind = f" ({adv[3].split(':')[0]})" if adv else ""
    return (f"{n} has no Keep copy{kind}. To stop upgrades for this title, pick a profile with upgrades off in {app}.",
            "", "")


def fix_done_html(i, sent=None):
    """(what was done about a To fix row already, as its label, "" for nothing; whether that answers the row for now).
    "Search sent 2 min ago" from the page's own commands (commands_sent), then "Fixed just now: checking…" until its
    check ran again (1.0.7). A command that failed, or a row still found after the fix, still waits for an answer"""
    ref, job, out, done = fix_ref(i), RECHECK_FIX_JOBS.get(i.get("area")), "", False
    if ref and sent and tuple(ref) in sent:
        out = f" <span class='pill p-run'>{_e(sent_label(sent[tuple(ref)]))}</span>"
        done = sent[tuple(ref)].get("phase") == "ok"
    if job:
        # a button pressed on this row; a bulk or slow button names the row by its id
        st = (recheck_state(job, ref[0], item=ref[1]) if ref else None) or recheck_state(job, row=i["id"])
        out += recheck_fix_line(st, i["area"])
        done = st["state"] == "checking" if st else done
    return out, done


def keep_off_html(lib, title="", off=None):
    """F3-06: a Replaced with worse row's Keep this copy… where its library has no Keep profile: shown, off, with the
    reason and, where the page can change it, the one place to fix it (off: keep_off_words). No new write: the
    Settings save is the one it always was"""
    words, href, go = off if isinstance(off, (list, tuple)) and len(off) == 3 else (f"{lib} has no Keep profile.", "", "")
    t = str(title or "this title")[:120]
    link = f" <a href='{_e(href)}'>{_e(go)} →</a>" if href else ""
    return (f"<div class=mrow><button type=button class=small disabled aria-label='Keep this copy of {_e(t)}: off, "
            f"{_e(lib)} has no Keep profile'>Keep this copy…</button> <span class=mut>Off: {_e(words)}{link}</span></div>")


def stage_hint_html(i):
    """a suggested rank's words (a new group's estimate, 1.0.8) with its What if link. 1.1.3 (B4): under the group's
    name in the row (and over the buttons of Review one by one), never among the buttons, where it had the width they
    left and ran to twenty lines"""
    st = i.get("stage") if isinstance(i.get("stage"), dict) else {}
    if not isinstance(st.get("hint"), str) or not st["hint"]:
        return ""
    wi = st.get("whatif") if isinstance(st.get("whatif"), str) and st["whatif"].startswith("/what-if?") else ""
    return (f"<div class='stagehint mut'>{_e(st['hint'])}"
            + (f" · <a class=nw href='{_e(wi)}'>Open What if →</a>" if wi else "") + "</div>")


def play_links_html(i):
    """1.3.0 (X2-3): where to play the file a row asks you to play: "Find it in Plex ↗", one for each media server"""
    return " · ".join(f"<a href='{_e(u)}' target=_blank rel='noopener noreferrer' title='If the page doesn&#x27;t open, open "
                      f"{_e(n)} yourself and search for the title'>Find it in {_e(n)} ↗</a>" for n, u in i.get("play") or ())


def looks_fine_form(i, fields, cls=""):
    """1.3.0 (X2-2): the answer "it looks fine" for a file the row asks you to judge: this row's own Hide for good, which
    is for that one file (its id). fields: where the press goes back to. "" on any other row"""
    if not i.get("judge") or i.get("ignored") or i.get("filed") or i.get("members"):
        return ""
    return post_form("/fix/ignore", dict({"id": i["id"], "days": "forever"}, **fields), "Looks fine", cls,
                     aria=f"Looks fine: {str(i.get('what') or 'this file')[:120]}")


def fix_actions(i, ov=None, arrs=None, back=None, hide="", flat=False, see="", fine=""):
    """a To fix row's buttons: the first one (the row's way to fix it), then its More menu (row_menu), grouped: what
    to look at (the page that shows it, Open in the arr), what to change (the other safe commands, Stage as
    Keep/Efficient), Skip in upgrade search and Hide this row (inline rows), and a button whose confirm deletes last.
    see: a group row's own open and close links. fine: its Looks fine (looks_fine_form), first, with Replace file… right
    after it. flat: every button in a row (the review card: "bar" gives its main answer and the others apart)"""
    # the first command keeps its words (the row's way to fix it); a Refresh after it is a compact icon button
    acts = [a for a in i.get("acts") or [] if isinstance(a, dict) and a.get("label")]
    # an open problem: Run again runs its own check (the config check for "Config check failed", the job for "X
    # failed"), first on the row
    rj = i.get("run") if i.get("run") in RUN_NOW else None
    ji = JOB_INFO_FN(rj) if rj else None
    run = [run_now_cell(rj, ji, back, RUN_AGAIN_WORDS.get(rj, "Run again"))] if ji else []
    out = [act_form(dict(a, icon="refresh") if n > 0 and a.get("do") == "refresh" else a, back,
                    "pri" if a.get("pri") else "")
           for n, a in enumerate(acts)]
    # the buttons whose confirm deletes (red when on; a plain disabled button while the page has no password)
    del_html = {h for a, h in zip(acts, out) if a.get("do") in ("delete-file", "queue-remove") + arrtool.DANGER_ACTIONS}
    out = run + out
    g = i.get("gate") if isinstance(i.get("gate"), dict) else None
    if g and g.get("action") in FIX_GATES and isinstance(g.get("fields"), dict):     # its own confirm page asks first
        # "" (a plain button): Let the upgrade search replace…, a choice beside the row's advice, not its one fix.
        # "after": the row's own first action stays first (Bazarr's Search subtitles, Interactive Search; N4)
        at = len(run) + 1 if g.get("after") and len(out) > len(run) else 0
        out.insert(at, gate_form(g["action"], g["fields"], g.get("label") or "Go on…",
                                 g["cls"] if g.get("cls") in ("pri", "del", "") else "del"))
    if isinstance(i.get("notify_test"), int):          # 1.2.7: a notification target that takes no messages
        out.append(post_form("/settings/notify-test", {"index": i["notify_test"]}, "Send test", "pri rowpri"))
    if isinstance(i.get("rename"), list) and i["rename"]:
        out.insert(0, fix_rename_form(i["rename"], back, bool(i.get("rename_more"))))
    # a Stage is the row's own fix (nothing reaches the arrs until Apply): before a link to another page, and the
    # row's primary when it has no command
    st = i.get("stage") if isinstance(i.get("stage"), dict) else None
    if st and st.get("action") == "/changes/move" and isinstance(st.get("fields"), dict):
        # 1.1.2 (the owner's decision of 2026-12-21): a group's rank is staged on the Ladder only. The row links to its
        # Move a release group, the group and the suggested rank filled in (a GET: nothing is staged here)
        grp = str(st["fields"].get("group", ""))
        t_ = st["fields"].get("tier") or (st.get("default") if st.get("default") in (st.get("pick") or ()) else "")
        # a row with a rank to pick is named for the action, never the suggestion (the owner may pick another there)
        lbl = (st.get("label") if t_ and not st.get("pick") and st.get("label") else "Pick its rank")
        # core-6 (live review): outlined like every other Stage and link on To fix; it opens the Ladder, nothing is
        # staged by the press, so it is never the green main button
        out.append(f"<a class='btn{' small' if out or i.get('area') == 'problem' else ''}' "
                   f"href='{_e(ladder_move_href(grp, t_ or None))}' aria-label='{_e(lbl)} for {_e(grp)} on the "
                   f"Ladder'>{_e(lbl)} on the Ladder →</a>")
        st = None
    if st and st.get("action") in CHANGE_POSTS and isinstance(st.get("fields"), dict) and st.get("pick"):
        # a rank to pick, then Stage (the Changes form, its group filled in)
        hidden = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(v)}'>" for k, v in st["fields"].items())
        cur = st.get("default") if st.get("default") in st["pick"] else ""
        opts = tier_options(st["pick"], cur, suggested=cur)
        if not cur:                      # no suggestion: a blank first choice the browser won't send (required)
            opts = f"<option value='' selected disabled>{_e(st.get('blank') or 'pick a rank…')}</option>" + opts
        # the button stages whatever rank is picked (the page has no script to follow the select), so it is named
        # for the action, not the suggestion; green outline like Import… and Rename… (round 26, D5)
        grp = str(st["fields"].get("group", ""))
        out.append(f"<form class='inline stagepick' method=post action='{_e(st['action'])}'>{hidden}"
                   "<select name=tier required "
                   f"aria-label='rank for {_e(grp)}'>{opts}</select> "
                   f"<button class='{'small' if out else 'pri rowpri'}' aria-label='Stage the picked rank for "
                   f"{_e(grp)}'>Stage this rank</button></form>")
    elif st and st.get("action") in CHANGE_POSTS and isinstance(st.get("fields"), dict):   # staged on Changes: plan → Apply
        # Broken now's Run plan again is a recovery button like its siblings (Check apps again, Run again): neutral
        # there (M11)
        out.append(post_form(st["action"], st["fields"], st.get("label") or "Stage it",
                             "small" if out or i.get("area") == "problem" else "pri rowpri"))
    link = ""
    if i.get("link"):
        words = i.get("go") or FIX_GO.get(re.split(r"[?#]", i["link"])[0], "Details")
        link = f"<a class=btn href='{_e(i['link'])}'>{_e(nav_words(words))}</a>"
        # A13: a row whose change is made on another page (TRaSH) has that page as its first button
        if i.get("link_first"):
            out.insert(0, link)
        else:
            out.append(link)
    ot = i.get("open_title")
    if isinstance(ot, (list, tuple)) and len(ot) == 2 and isinstance(ot[0], str) and ot[0] and _int(ot[1]) > 0:
        # the advice says "Open the title": that is the row's first button, its list page under More (round 26, R3)
        out.insert(0, f"<a class=btn href='{_e(title_href(ot[0], _int(ot[1])))}'>Open the title →</a>")
    lib = (i.get("library") if isinstance(i.get("library"), str) else "").split(", ")[0]
    a = (arrs or {}).get(lib) or {}
    where = i.get("arr_path") or FIX_ARR_PATH.get(i["area"])
    if a.get("ui") and where and where != "/" and str(a["ui"]).startswith(("http://", "https://")):
        app_ = APP_NAMES.get(a.get("app"), lib) if isinstance(a.get("app"), str) else lib
        # a title's own page in the arr says so; an area page of the arr names the app only
        words = (f"Open the series in {app_} ↗" if where.startswith("/series/") else
                 f"Open the movie in {app_} ↗" if where.startswith("/movie/") else f"Open in {app_} ↗")
        url = _e(str(a["ui"]).rstrip("/") + where)
        arr_btn = (f"<a class=btn href='{url}' target=_blank rel='noopener noreferrer' "
                   f"title='opens Radarr/Sonarr in a new tab'>{_e(words)}</a>")
        # an arr health message is fixed in the arr: its page first, Apps (to check again) after
        if i.get("area") == "health" and link in out:
            out.insert(out.index(link), arr_btn)
        else:
            out.append(arr_btn)
    for lbl, url in i.get("ext") or []:
        if str(url).startswith(("http://", "https://")):
            out.append(f"<a class=btn href='{_e(url)}' target=_blank rel='noopener noreferrer'>{_e(lbl)} ↗</a>")
    o, keep_ = i.get("overlay") if isinstance(i.get("overlay"), dict) else None, ""
    if o:
        def stage_(only):
            return overlay_buttons(ov, o.get("instance"), o.get("item"), o.get("title") or "", o.get("year"),
                                   only=only, back=back if flat else None)
        # 1.3.0 (X2-5): a Replaced with worse card shows Search and Keep this copy; the rest is under Other actions
        keep_ = stage_("Keep") if flat == "bar" and i.get("area") == "loops" and not o.get("only") else ""
        if keep_:
            out.append(keep_)
        b_ = stage_("Efficient") if keep_ else stage_(o.get("only"))
        sv = i.get("setup_variant") if isinstance(i.get("setup_variant"), dict) else {}
        if not b_ and sv.get("href") and o.get("instance"):
            # a Keep / Efficient row in a library that can't stage it yet: where to read how, instead of nothing
            b_ = f"<a class='btn small' href='{_e(sv['href'])}'>{_e(sv.get('words') or 'How')} →</a>"
        out.append(b_)
        if i.get("area") == "loops" and o.get("instance") and "Keep" not in ((ov or {}).get(o["instance"]) or ()):
            out.append(keep_off_html(str(o["instance"]), o.get("title") or i.get("what"), i.get("keep_off")))
    if isinstance(i.get("snooze"), dict):
        out.append(snooze_menu(i["snooze"], back, inline=True))
    out = [x for x in out if x]
    if fine:
        # both answers to the row's question, side by side; what only shows the file goes under More
        rep = [x for x in out if x in del_html][:1]
        rest_ = [x for x in out if x not in rep]
        if flat == "bar":
            return fine + "".join(rep), "".join(rest_)
        out = [fine] + rep + rest_

    def is_del(x):
        return x in del_html or " del'" in x or "class='del" in x or "class=del" in x
    if i.get("qcat") == "needs_you" and out and is_del(out[0]):
        # review 5 (A3): a download waiting for a person leads with the arr's own queue, as on Queue
        # (queue_act_cell): Open in Radarr ↗ (else See it on Queue) first, Remove… under More, never the loud button
        lead_q = next((x for x in out if x.startswith("<a ") and "target=_blank" in x), "") or \
            next((x for x in out if x.startswith("<a ")), "")
        if lead_q:
            out = [lead_q] + [x for x in out if x != lead_q]
    # a row whose buttons are one per season (Interactive Search season 1, season 2, …) shows them all
    shown = max(FIX_ACTS_SHOWN, min(_int(i.get("acts_shown")), SEASON_BUTTONS + 1), 1 + len(rep) if fine else 0)
    if i.get("area") == "problem" and link in out:
        # Broken now: the action first (Run again, Check apps again; Apply failed's Run plan again), then the place
        # it is fixed (Apps, Its log, Changes), both on the row in Status' order, never under More (round 26, D6;
        # review 6, F2 5: one order on both pages and every row)
        lead = [x for x in out if x not in run and x != link][:1] if st else []
        lead += [x for x in run if x in out] + [link]
        out = lead + [x for x in out if x not in lead]
        shown = len(lead)
    if out and is_del(out[0]):
        # never a lone red button: a way to look first (the row's page, or its title), then the delete beside it
        look_first = next((x for x in out[1:] if x.startswith("<a ")), "")
        if not look_first:
            ref = fix_ref(i)
            if ref:
                look_first = (f"<a class=btn href='{_e(title_href(ref[0], ref[1]))}'>Open the title →</a>")
        if look_first:
            out = [look_first] + [x for x in out if x != look_first]
            shown = 2
    first, rest = out[:shown], out[shown:]
    if flat:
        # the review card has room: the safe buttons in a row; the ones whose confirm removes or deletes (red) fold
        # under "Other actions", so the recommended one is the loud one. A Storage ideas delete the list shows on the
        # row (the advice there: Duplicates' Delete the other copy…) stays on the card too (round 26, D11)
        shown_del = [x for x in first if is_del(x)] if i.get("area") in FIX_TABS["storage"][1] else []
        safe_ = [x for x in out if not is_del(x) or x in shown_del]
        dels_ = [x for x in out if is_del(x) and x not in shown_del] if safe_ else [x for x in rest if is_del(x)]
        lead_ = safe_ if safe_ else first
        # one main-button style on a card: the row's first action solid, any other green one outlined (D11)
        lead_ = [re.sub(r"class='((?:small )?)pri rowpri'", r"class='\1pri'", x, count=1) if n_ == 0 else
                 x.replace("class='pri'", "class='pri rowpri'") for n_, x in enumerate(lead_)]
        if lead_ and not is_del(lead_[0]) and not lead_[0].startswith("<a ") and \
                not re.search(r"class='[^']*\bpri\b", lead_[0]):
            # every area's card has a main action: a plain first button turns solid too (round 26, R11); a link
            # (Open the title, a page to go to) stays secondary: green is for the action, not for looking (§9.2)
            lead_[0] = re.sub(r"<button class='((?:small)?)'", lambda m: f"<button class='{(m.group(1) + ' pri').strip()}'",
                              lead_[0], count=1)
        if i.get("area") == "loops" and flat == "bar":
            show_ = [x for x in lead_[1:] if x == keep_]
            dels_, lead_ = [x for x in lead_[1:] if x not in show_] + dels_, lead_[:1] + show_
        others = "".join(lead_[1:]) + (
            "<details class=rvother><summary>Other actions</summary><div class=acts>" + "".join(dels_) +
            "</div></details>" if dels_ else "")
        return ("".join(lead_[:1]), others) if flat == "bar" else "".join(lead_[:1]) + others
    if see:
        # LOOK-11: a group row's See the N … is what its advice says to press: first on the row, or right after the
        # row's own action; a link to a page (Open the title) then goes under More, so the buttons stay on one row
        first, rest = ([], first + rest) if all(x.startswith("<a ") for x in first) else (first, rest)
        first = first + [f"<span class=gsee>{see}</span>"]
    # Hide this row always goes in the More menu, even as the only other action: beside the first button its two
    # buttons and label took about 600 px and squeezed the item column to a tall narrow strip (round 26, D1)
    rest += [hide] if hide else []
    look = [x for x in rest if x.startswith("<a ")]
    rows = [x for x in rest if x.startswith("<div class=mrow")]
    dels = [x for x in rest if is_del(x)]
    change = [x for x in rest if x not in look and x not in rows and x not in dels]
    return "".join(first) + row_menu("fx|" + str(i.get("id")), i.get("what"), [look, change, rows, dels])


# the torrent buttons' "off" sentence as the Storage ideas rows carry it (fix_items' words), said once at the top
_TORRENT_OFF_RX = re.compile(r"\s*No (?:Remove… )?buttons?: (?:qBittorrent's|the torrent) buttons are off\. Turn them "
                             r"on at (?:" + re.escape(QBIT_SWITCH_WHERE) + "|" + re.escape(TORRENT_SWITCH_WHERE) + r")\.")
_GB_RX = re.compile(r"(\d+(?:\.\d+)?) GB")
# "turn them on at <where>", whole, for the Storage ideas rows under the off-note
_TORRENT_WHERE_RX = re.compile(r"[Tt]urn them on at (?:" + re.escape(QBIT_SWITCH_WHERE) + "|" +
                               re.escape(TORRENT_SWITCH_WHERE) + r")")
_TORRENT_BTN_OFF_RX = re.compile(r"\s*Its button is off while [^:]{1,120}: turn them on at (?:" +
                                 re.escape(QBIT_SWITCH_WHERE) + "|" + re.escape(TORRENT_SWITCH_WHERE) +
                                 r"), or start them in the torrent client\.")
# a stored-twice row's last step, and what it says when the torrent buttons are off
REMOVE_ASKS = "remove it (Remove… asks first, once its seed goal is met)."
# (the note at the top says there is no Remove… button: not again in every band, round 26, D8)
REMOVE_OFF = "remove it in the torrent client."
# a file-not-in-any-arr row's note while quarantine is off: Storage ideas says it once at the top instead (A6)
STORAGE_QOFF = " · No Quarantine… button: quarantine is off (Settings → Rules → Quarantine rules)"


def storage_ideas_head(live, items):
    """To fix → Storage ideas: one line with how many ideas and about how much space they could free (a duplicate
    counts its smaller copy), the torrent buttons' off-note once with its place, and the rows without that sentence
    -> (html, items)"""
    gb = 0.0
    for i in live:
        if i.get("area") != "storage":
            continue
        nums = [float(x) for x in _GB_RX.findall(str(i.get("detail") or ""))]
        if "free_gb" in i:
            gb += i["free_gb"] or 0          # 1.1.3 (MEDIA-3): only a proven second copy counts as space to free
        elif nums:
            gb += min(nums) if str(i.get("id") or "").split(":")[2:3] == ["dup"] else nums[0]
    off = False
    qoff = False
    out_items = []
    for i in items:
        if i.get("area") in FIX_TABS["storage"][1] and STORAGE_QOFF in str(i.get("detail") or ""):
            # A6: "No Quarantine… button: quarantine is off" is said once at the top, not on every row
            qoff = True
            i = dict(i, detail=str(i["detail"]).replace(STORAGE_QOFF, ""))
        f = str(i.get("fix") or "")
        if i.get("area") in FIX_TABS["storage"][1] and (QBIT_SWITCH_WHERE in f or TORRENT_SWITCH_WHERE in f):
            off = True
            nobtn = bool(_TORRENT_OFF_RX.search(f))
            f = _TORRENT_OFF_RX.sub("", f)
            # a band's "Its button is off while …: turn them on at …" is the note at the top again: only the way
            # round it stays (R13)
            f = _TORRENT_BTN_OFF_RX.sub(" Until then, start them in the torrent client.", f)
            # what is left names the place once, short (the note at the top has the button's name): the whole
            # "turn them on at …" goes, never "turn them on at see the note"
            f = _TORRENT_WHERE_RX.sub("see the note at the top", f)
            f = f.replace(QBIT_SWITCH_WHERE, "see the note at the top").replace(TORRENT_SWITCH_WHERE,
                                                                               "see the note at the top")
            if nobtn and REMOVE_ASKS in f:
                # a stored-twice row: no Remove… here while the buttons are off, so no "Remove… asks first"
                f = f.replace(REMOVE_ASKS, REMOVE_OFF)
            i = dict(i, fix=f)
        out_items.append(i)
    size = f", up to about {num_text(round(gb, 1))} GB to free" if gb >= 0.1 else ""
    html_ = (f"<p class=pans><b>{plural(len(live), 'idea')}{size}.</b> Nothing here is removed for you: each row says "
             "what to do.</p>" if live else "")
    if off:
        # the sentence, then its button on a line of its own (the A10 pattern, round 26, R13)
        html_ += ("<div class=tbtnoff><p class=warn>The torrent client's buttons are off, so torrent rows here have "
                  "no Remove… or Start… button.</p><p class=btnrow><a class='btn small' "
                  "href='/settings?tab=integrations&amp;open=qbit#int-qbit' title='Settings → Integrations'>Turn them on in "
                  "Settings →</a>"
                  "</p></div>")
    if qoff:
        html_ += ("<p class=mut>Quarantine is off, so files not in any app have no Quarantine… button: turn it on at "
                  "<a href='/settings?tab=rules&amp;open=quarantine#int-quarantine'>Settings → Rules → Quarantine rules</a>.</p>")
    return html_, out_items


def fix_report_kind(job):
    """the report (REPORTS) a check job writes: its file is the job's name ("import-check" -> import-check.json); None
    for a job with no report of its own"""
    return next((k for k, f in REPORTS.items() if f == f"{job}.json"), None)


def report_lib_at(rep, lib):
    """when a check's report read one library: a library that didn't answer the last run keeps its rows and their own
    time (arrtool.keep_last), so nothing about it was looked at when the report was made"""
    rep = rep if isinstance(rep, dict) else {}
    v = rep["instances"].get(lib) if isinstance(rep.get("instances"), dict) else None
    return str((v.get("kept_at") if isinstance(v, dict) else None) or rep.get("at") or "") or None


def not_read_libs(rep):
    """{library: when its rows are from} for the libraries that didn't answer a report's last run"""
    insts = rep.get("instances") if isinstance(rep, dict) else None
    return {str(n): report_lib_at(rep, n) for n, v in sorted(insts.items()) if isinstance(v, dict)
            and v.get("not_read") is True} if isinstance(insts, dict) else {}


def not_read_note(rep, only=None):
    """a report page's line about the libraries that didn't answer its last run ("" when all did). only: the library
    the page is filtered to"""
    down = {n: at for n, at in not_read_libs(rep).items() if not only or n == only}
    if not down:
        return ""
    return ("<section class=warn><p>Not read by the last check, because Radarr/Sonarr didn't answer: "
            + ", ".join(f"{_e(n)} (its rows are from {when_text(at)})" for n, at in down.items())
            + ".</p></section>")


def fix_check_parts(area, back, cls="", report_at=None):
    """an area's "checked 10 h ago" and its Check again (or "checking now") -> (when, btn, job info). A list from before
    the update whose check can't run now (it is off) says where it is turned on instead of offering nothing (A7).
    R04-4: a check whose last run failed says so, and how old its rows are: report_at(job) -> the time of the report
    the rows come from (None: unknown)"""
    job = fix_check_job(area, JOB_INFO_FN)
    j = JOB_INFO_FN(job) if job else None
    btn = run_now_cell(job, j, back, "Check again", cls) if j else ""
    if j and not btn and old_result_kind(job, j) and not j.get("enabled") and not (j.get("running") or j.get("queued")):
        btn = (f"<span class=mut>its check, {_e(job_label(job)[0])}, is off: <a href='/system/tasks#job-{_e(job)}'>"
               "turn it on on Tasks</a></span>")
    if j and (j.get("running") or j.get("queued")):
        btn = (f"<span class='pill p-run'>{'checking now' if j.get('running') else 'check queued'}</span> "
               f"<span class=mut>updates when it is done</span>{REFRESH_MARK}")   # 1.1.1: page() and the script reload
    when = f"<span class=mut>checked {when_text(j.get('last'))}</span> " if j and j.get("last") else ""
    if j and j.get("last") and job_pill(job, j)[0] == "failed":
        try:
            rat = report_at(job) if callable(report_at) else None
        except Exception:                        # noqa: BLE001  an odd report only loses the time
            rat = None
        when = (f"<span class='warn fxfailed'>last check failed {when_text(j.get('last'))}; rows from "
                + (f"the run of {when_text(rat)}" if rat else "an earlier run") + "</span> ")
    return when, btn, j


_FIX_CHK_FORM_RX = re.compile(r"<form class=inline method=post action='(/jobs/run)'>((?:<input type=hidden [^>]*>)+)"
                              r"<button ([^>]*)>([^<]*)</button></form>\Z")


def fix_check_in_summary(area, when, btn):
    """(G1 S8) a section with nothing but its check to say: ("checked … Check again" for the section's heading row, the
    form its button sends) -> (summary html, body html). A check that is running (a pill, no form) is said there as
    is; anything else keeps its own line"""
    btn = str(btn or "")
    if not btn:
        return f" <span class='fxsum mut'>{str(when).strip()}</span>", ""
    m = _FIX_CHK_FORM_RX.match(btn)
    if m:
        fid = "fxchk-" + re.sub(r"[^a-z0-9-]", "-", str(area).lower())[:40]
        return (f" <span class='fxsum mut fxsumb'>{str(when).strip()} <button form={fid} {m.group(3)}>{m.group(4)}"
                f"</button></span>",
                f"<form id={fid} class=fxchkf method=post action='{m.group(1)}'>{m.group(2)}</form>")
    if "<form" not in btn:
        return f" <span class='fxsum mut fxsumb'>{str(when).strip()} {btn}</span>", ""
    return "", f"<div class='btnrow fxchkl fxsolo'><span class=fxchk>{when}{btn}</span></div>"


def fix_check_line(area, back, lead="", cls="rv"):
    """a section with no advice box: its lead (Review one by one, or "Nothing here now.") and "checked … · Check
    again" on one line, never an empty tinted box holding only the check (round 26, D2)"""
    when, btn, _j = fix_check_parts(area, back, "small")
    if not when and not btn:
        return f"<p{' class=' + cls if cls else ''}>{lead}</p>" if lead else ""
    tail = f"<span class=fxchk>{when}{btn}</span>"
    lead = lead if not lead or lead.startswith("<") else f"<span>{lead}</span>"
    return f"<div class='btnrow {cls + ' ' if cls else ''}fxchkl'>{lead}{tail}</div>"


def fix_has_howto(area, shared, means=None, cmd=None):
    """does the box above an area's rows have words in it (advice, a meaning, a command, an old-list note)?"""
    if shared or means or cmd:
        return True
    job = fix_check_job(area, JOB_INFO_FN)
    j = JOB_INFO_FN(job) if job else None
    return bool(j and (old_result_kind(job, j) or (j.get("last") and stale_report_html(job, j.get("last")))))


READ_MORE_SENTENCES = 2        # a "What to do" shows this many sentences (about three lines) before Read more
READ_MORE_CHARS = 220
_READ_MORE_IDS = itertools.count(1)
_SENTENCE_END_RX = re.compile(r"[.!?](?:\s|\Z)")


def read_more(text):
    """1.0.8 (F5): the Read more switch that goes right after a long "What to do" block (a <p> or div.fxone): the
    block shows about its first two sentences until it is pressed (CSS only: the block is clamped while the tick box
    after it is off; a browser without :has() shows it whole). The words stay in the page either way, for a screen
    reader and for Find. "" for advice short enough to read at once"""
    t = str(text or "")
    if len(t) <= READ_MORE_CHARS or len(_SENTENCE_END_RX.findall(t)) <= READ_MORE_SENTENCES:
        return ""
    rid = f"rmo-{next(_READ_MORE_IDS)}"
    return (f"<input type=checkbox class=rmt id={rid} aria-label='Read the whole advice'>"
            f"<label class=rml for={rid} aria-hidden=true>Read more</label>")


_ADVICE_LINK_RX = re.compile(r"<a href='[^'<>]*'>(.*?)</a>", re.S)
_ADVICE_SPLIT_RX = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
ADVICE_STEPS_MIN = 3             # sentences: a What to do this long shows its first, then the rest as a list
ADVICE_STEPS_LONG = 480          # characters: longer advice is shown as steps even where Read more would fold it


# a sentence that warns, names a condition or asks to look before a file goes: every band says it, however often it was said
# ("asks first" is about the button)
_BAND_KEEP_RX = re.compile(r"can't|couldn't|\b(?:don't|never|not|nothing|only|(?<!asks )first|before|until|once|unless|if|compare|"
                           r"check|play|keep|safe|delet\w+|remov\w+)\b", re.I)


def band_words(text, said):
    """a To fix band's What to do without a first sentence an earlier band of its section already said (said: those
    first sentences, added to here). Only when more is left: a band is never left empty. 1.2.1: and never a warning"""
    parts = [x for x in _ADVICE_SPLIT_RX.split(str(text or "").strip()) if x]
    if not parts:
        return text
    first = parts[0]
    if first in said and len(parts) > 1 and not _BAND_KEEP_RX.search(first):
        return " ".join(parts[1:])
    said.add(first)
    return text


def advice_steps_html(text):
    """a What to do as its first sentence, then each further one as a step in a list (one fact a line); shorter
    advice as running text (fix_advice_html)"""
    parts = [x for x in _ADVICE_SPLIT_RX.split(str(text or "").strip()) if x]
    if len(parts) < ADVICE_STEPS_MIN:
        return fix_advice_html(text)
    return Html(f"{fix_advice_html(parts[0])}<ul class=fxsteps>"
                + "".join(f"<li>{fix_advice_html(x)}</li>" for x in parts[1:]) + "</ul>")


def advice_lines_html(text, over=220):
    """a What to do in a row with no Read more: as steps (a sentence a line) when longer than over, else running text
    (1.0.10, 36: never one long block in a row)"""
    t = str(text or "")
    return advice_steps_html(t) if len(t) > over else fix_advice_html(t)


def fix_advice_block(text, start, end):
    """a What to do block (start + the advice + end) and its Read more. When Read more folds it, the links the advice
    names (Settings places, the Naming fix) move out of the folded words into a Go to line under it: a link cut off
    by the fold would be hidden yet still take a Tab press"""
    # 1.0.10 (36): advice this long is several facts: its first sentence, then the rest as steps behind Read more
    # (the owner's call: rows stay short). A closed <details> hides its links from Tab, so they stay in the steps
    long_ = len(str(text or "")) > ADVICE_STEPS_LONG and len(_ADVICE_SPLIT_RX.split(str(text).strip())) >= \
        ADVICE_STEPS_MIN
    if long_:
        first, _, steps = str(advice_steps_html(text)).partition("<ul class=fxsteps>")
        n = steps.count("<li>")
        tag = "div class=fxp" if start.startswith("<p>") else None
        head = f"<{tag}>{start[3:]}" if tag else start
        tail = "</div>" if tag else end
        return (f"{head}{first}<details class=fxmore><summary>Read more <span class=mut>({n} steps)</span></summary>"
                f"<ul class=fxsteps>{steps}</details>{tail}")
    rm = read_more(text)
    if not rm:
        # a <p> can't hold a list: its steps go in a div of the same look
        steps = str(advice_steps_html(text))
        if "<ul class=fxsteps>" in steps and start.startswith("<p>"):
            return f"<div class=fxp>{start[3:]}{steps}</div>"
        return f"{start}{steps}{end}"
    body = str(fix_advice_html(text))
    links = [m.group(0) for m in _ADVICE_LINK_RX.finditer(body)]
    go = f"<div class='mut rmgo'>Go to: {' · '.join(links)}</div>" if links else ""
    return f"{start}{_ADVICE_LINK_RX.sub(lambda m: m.group(1), body)}{end}{rm}{go}"


FIX_ADVICE_WHOLE = 200           # advice this long or shorter (two lines) is shown whole: a More for it only hides


def fix_advice_first(text, label="<b>What to do:</b> ", wrap=True):
    """1.1.2 (F5-10): a section's What to do as its first sentence, the rest behind More (a <details>, no script): the
    first screen shows rows, not six lines of advice. Advice of one sentence is shown whole (in a <p>, or bare with
    wrap=False: a band's words)"""
    parts = [x for x in _ADVICE_SPLIT_RX.split(str(text or "").strip()) if x]
    if len(parts) < 2 or len(str(text or "")) <= FIX_ADVICE_WHOLE:
        return f"<p>{label}{fix_advice_html(text)}</p>" if wrap else f"{label}{fix_advice_html(text)}"
    return (f"<div class=fxp>{label}{fix_advice_html(parts[0])} <details class=fxmore><summary>More <span class=mut>"
            f"({len(parts) - 1} more {'step' if len(parts) == 2 else 'steps'})</span></summary><ul class=fxsteps>"
            + "".join(f"<li>{fix_advice_html(x)}</li>" for x in parts[1:]) + "</ul></details></div>")


def fix_steps_first(steps):
    """the steps said once above a section's rows (Replaced with worse): the first one, the rest behind More"""
    if not isinstance(steps, list) or len(steps) < 2:
        return fix_steps_html(steps)
    return (fix_steps_html(steps[:1]) + f"<details class=fxmore><summary>More <span class=mut>({len(steps) - 1} more "
            f"{'step' if len(steps) == 2 else 'steps'})</span></summary>{fix_steps_html(steps[1:])}</details>")


def fix_guide_fold(area, howto, steps):
    """mobile-6 (second live check): a section's What to do box and its steps, behind a "What to do" switch on a phone
    (a tick box and its label, no script, like the bar's More actions), so the first row is on the first screen. On a
    wider window the switch is hidden and both show as before. A warning that the list is old (div.hold) stays on
    show either way"""
    if not (howto or steps):
        return ""
    tid = f"wtd-{re.sub(r'[^A-Za-z0-9_-]+', '-', str(area or 'x'))}"
    return (f"<input type=checkbox class=wtdt id='{_e(tid)}' aria-label='Show what to do'>"
            f"<label class=wtdl for='{_e(tid)}' aria-hidden=true>What to do</label>{howto}{steps}")


def fix_howto(area, shared, back, means=None, cmd=None):
    """the box above an area's rows: what to do (when every row shares it), what it means and the command (when every
    row has the same). Its check ("checked … Check again") is in the section's heading row (fix_check_in_summary) or,
    on a page with no section head, on its own line (fix_check_line), never in this box (review 2, item 13)"""
    if not fix_has_howto(area, shared, means, cmd):
        return ""
    job = fix_check_job(area, JOB_INFO_FN)
    j = JOB_INFO_FN(job) if job else None
    # one paragraph each, joined: never a tag closed inside a string (an empty <p></p> when only the meaning is shared)
    paras = ([fix_advice_first(shared)] if shared else []) + \
        ([f"<p class=mut><b>What it means:</b> {_e(means)}</p>"] if means else [])
    cmd = (fix_area_cmd(area, shared) if shared else "") + fix_cmd_html(area, cmd)
    old = stale_report_html(job, j.get("last")) if j and j.get("last") else ""
    # a list an older version made (or Edits in Radarr or Sonarr from before the last Apply) says so first (1.2, 1.3)
    if j and old_result_kind(job, j):
        old = (f"<p class=mut><b>{_e(OLD_RESULT_WORDS[old_result_kind(job, j)][:1].upper() + OLD_RESULT_WORDS[old_result_kind(job, j)][1:])}"
               f":</b> {_e(OLD_RESULT_WHY[old_result_kind(job, j)])} Check again makes it anew.</p>") + old
    # mobile-6 (second live check): a warning that the list is old stays on show when a phone folds the advice
    old = f"<div class=hold>{old}</div>" if old else ""
    return f"<div class=howto><div>{old}{''.join(paras)}{cmd}</div></div>"


def fix_lib_match(i, lib):
    """does a To fix row belong to library lib? A row of several libraries ("radarr, radarr-4k") names each; a row
    tied to no library (a release group, a setting) shows under every library"""
    names = [x.strip() for x in str(i.get("library") or "").split(",") if x.strip()]
    return not names or lib in names


_FIXT_RX = re.compile(r"<table class=fixt>.*?</table>", re.S)


# what a row's folded list holds ("5 files", "5 series", "24 titles"): its noun and plural
FILES_NOUNS = {"file": "files", "series": "series", "title": "titles", "request": "requests", "episode": "episodes",
               "library": "libraries", "key": "keys", "folder": "folders"}


def fix_file_li(f):
    """one entry of a row's folded list: a line of text, or {"text", "href" (this page), "ext" (the arr's own page,
    opens a new tab)}"""
    if not isinstance(f, dict):
        return _e(f)
    t = _e(f.get("text") or "?")
    h = str(f.get("href") or "")
    if h.startswith("/") and not h.startswith("//"):
        t = f"<a href='{_e(h)}'>{t}</a>"
    x = f.get("ext") if isinstance(f.get("ext"), (list, tuple)) and len(f["ext"]) == 2 else None
    if x and str(x[1]).startswith(("http://", "https://")):
        t += f" · <a href='{_e(x[1])}' target=_blank rel='noopener noreferrer'>{_e(x[0])} ↗</a>"
    return t + (f" <span class=mut>· {_e(f['note'])}</span>" if f.get("note") else "")


def fix_row_href(i):
    """To fix, at one row: its area, filtered to its title (so the row is on the first page), its library (lib= always
    in the address, empty for a row with no library: /fix reads a remembered library back only when lib= is absent)
    and its row's anchor"""
    q = filter_q(str(i.get("what") or "")[:100])
    lib = str(i.get("library") or "")
    u = page_url("/fix", area=i.get("area") or "", q=q, lib=lib)
    if not lib:
        u += ("&" if "?" in u else "?") + "lib="
    if i.get("filed") and re.match(r"^[a-z0-9_-]{1,40}\Z", str(i.get("area") or "")):
        return u + f"#filed-{i['area']}"           # 1.1.3 (LIB-7): its row is in the Filed as fine fold, opened by this
    return u + "#" + row_id("fix", i.get("id"))


# 1.1.1: a Read only library's row: no Keep profile step there (the tool writes no profile to it)
LOOP_READ_ONLY_STEP = "Read only library"
# 1.1.3 (FIX-3): a library of a type with no Keep copy at all (4K, add-on, set in the file): why, never "tick one there"
LOOP_NO_KEEP_STEP = "No Keep copy"
LOOP_STEP_ORDER = ("Search", "Interactive Search", "Keep this copy", "Settings → Libraries", LOOP_READ_ONLY_STEP,
                   LOOP_NO_KEEP_STEP,
                   "Skip in upgrade search", "Stop skipping", "See the grabs")


def loop_steps_once(rows):
    """Replaced with worse's steps said once above the section's rows (A1), not on every row: each kind of step once, in a
    fixed order; the Keep profile step names every library without one; See the grabs is each row's own button"""
    by, libs, ro, nk = {}, [], [], []
    for r in rows:
        for st in r.get("steps") or []:
            if not isinstance(st, (list, tuple)) or not st:
                continue
            w = str(st[0])
            if w == "Settings → Libraries" and r.get("library") and r["library"] not in libs:
                libs.append(r["library"])
            if w == LOOP_READ_ONLY_STEP and r.get("library") and r["library"] not in ro:
                ro.append(r["library"])
            if w == LOOP_NO_KEEP_STEP and r.get("library") and r["library"] not in nk:
                nk.append(r["library"])
            by.setdefault(w, tuple(st))
    if len(nk) > 1:
        by[LOOP_NO_KEEP_STEP] = (LOOP_NO_KEEP_STEP, None, f": {', '.join(nk[:6])}"
                                 + (f" and {len(nk) - 6} more" if len(nk) > 6 else "") + " have none. To stop upgrades "
                                 "for a title there, pick a profile with upgrades off in Radarr/Sonarr.")
    if LOOP_READ_ONLY_STEP in by and len(ro) > 1:
        # 1.1.1: Read only libraries, named apart from the Keep profile step: the tool sets no profile there
        by[LOOP_READ_ONLY_STEP] = (LOOP_READ_ONLY_STEP, None,
                                   f": {', '.join(ro[:6])}" + (f" and {len(ro) - 6} more" if len(ro) > 6 else "")
                                   + " are Read only, so Optimizearr sets no profile there. Set the profile in "
                                   "Radarr/Sonarr yourself, or make the library Managed.")
    if "Settings → Libraries" in by and len(libs) > 1:
        by["Settings → Libraries"] = ("Settings → Libraries", "/settings?tab=libraries",
                                      f": Keep this copy is off until {', '.join(libs[:6])}"
                                      + (f" and {len(libs) - 6} more" if len(libs) > 6 else "")
                                      + " have a Keep profile: tick one there.")
    if "See the grabs" in by:
        by["See the grabs"] = ("See the grabs", None, " (each row's button): the chain of copies on Upgrades.")
    return [by[w] for w in LOOP_STEP_ORDER if w in by] + [v for w, v in by.items() if w not in LOOP_STEP_ORDER]


def fix_steps_html(steps, flat=False):
    """a row's advice as short bullets, each with its link (this page's own, or the arr's in a new tab): [(words,
    href or None)]. flat: the review card, whose buttons are all on the card: no "(More)" after a button's name"""
    if not isinstance(steps, list) or not steps:
        return ""
    li = []
    for st in steps:
        if not isinstance(st, (list, tuple)) or not st:
            continue
        if flat and len(st) > 2 and isinstance(st[2], str) and st[2].startswith(" (More)"):
            st = tuple(st[:2]) + (st[2][len(" (More)"):],) + tuple(st[3:])
        words, href = str(st[0]), (str(st[1]) if len(st) > 1 and st[1] else "")
        if href.startswith("/") and not href.startswith("//"):
            li.append(f"<li><a href='{_e(href)}'>{_e(words)}</a>{_e(st[2]) if len(st) > 2 and st[2] else ''}</li>")
        elif href.startswith(("http://", "https://")):
            li.append(f"<li><a href='{_e(href)}' target=_blank rel='noopener noreferrer'>{_e(words)} ↗</a>"
                      f"{_e(st[2]) if len(st) > 2 and st[2] else ''}</li>")
        else:
            li.append(f"<li>{_e(words)}{_e(st[2]) if len(st) > 2 and st[2] else ''}</li>")
    return f"<ul class=steps>{''.join(li)}</ul>" if li else ""


def fix_kinds_line(area, ordered, cap, pg, srt, href=None):
    """the import check's kinds at the top of its section, worst first, each with its count ("3 kinds, worst first:
    Unreadable 1 · Low bitrate 50 · Shorter than expected 390"), so a long first page of one kind never hides the
    others. On the area's own pages (cap, href) a kind that starts on another page links there. "" for one kind or
    another area"""
    if area != "import":
        return ""
    # R04-8: the kinds add up to the heading's number: the rows to do (a resolved row is said in the heading)
    c = collections.Counter(i.get("igroup") for i in ordered if i.get("igroup") and fix_row_live(i))
    if len(c) < 2:
        return ""
    first = {}
    for k, i in enumerate(ordered):
        first.setdefault(i.get("igroup"), k)
    parts = []
    for g in sorted(c, key=lambda g: first[g] if not srt else IMPORT_KIND_RANK.get(g, 9)):
        pgn = first[g] // cap + 1 if cap and not srt else None
        lbl = f"{_e(g)} <b>{c[g]:,}</b>"
        parts.append(f"<a href='{_e(href(pgn))}'>{lbl}</a> <span class=mut>(page {pgn})</span>"
                     if href and pgn and pgn != pg else lbl)
    # 1.3.0 (F2-8): what only measures small or short is counted apart from what looks broken
    fine = sum(c[k] for k in IMPORT_MAY_BE_FINE)
    split = (f"<b>{sum(c.values()) - fine:,}</b> {'looks' if sum(c.values()) - fine == 1 else 'look'} broken, <b>{fine:,}</b> may be "
             "fine: play one to know. ") if 0 < fine < sum(c.values()) else ""
    return (f"<p class=kinds>{split}{len(c)} kinds here, worst first: " + " · ".join(parts) + "</p>")


FILED_SHOWN = 200


_FILED_SEASON_RX = re.compile(r"^(.+?) (S\d{1,4})(?: · (\d+) episodes?)?\Z")


def filed_fold(rows, libs=None, a=""):
    """a To fix section's "Filed as fine (N)" fold: the rows its checks filed on their own (1.0.7), as a compact table
    (title, library, why, muted), the seasons of one series on one line (V13). Nothing was changed for them; Hide and
    the other buttons stay on the title page"""
    if not rows:
        return ""
    groups, order = {}, []
    for i in rows[:FILED_SHOWN]:
        ref = fix_ref(i)
        m = _FILED_SEASON_RX.match(str(i.get("what") or ""))
        # the seasons of one series in one library group together (by its arr id, else its name)
        key = (str(i.get("library") or ""), ref or (m.group(1) if m else None) or id(i))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((i, ref, m))
    trs = []
    for key in order:
        g = groups[key]
        i, ref, m = g[0]
        if all(x[2] for x in g):
            # one season or several: the series' name, then its seasons and episodes muted, the same on every row
            name = m.group(1)
            eps = sum(_int(x[2].group(3)) for x in g)
            tail = ", ".join(x[2].group(2) for x in g) + (f" · {plural(eps, 'episode')}" if eps else "")
        else:
            name, tail = str(i.get("what") or ""), ""
            if len(g) > 1:
                tail = plural(len(g), "row")
        what = title_link(name, ref[0], ref[1], libs, frm=f"fix-{a}") if ref else _e(name)
        whys = []
        for x in g:
            w = str(x[0].get("filed") or "")
            if w and w not in whys:
                whys.append(w)
        short = [_FILED_SHORT_RX.match(str(x[0].get("filed") or "")) for x in g]
        if len(g) > 1 and all(short):
            # several seasons, each filed for its short runtime: one reason for the series, not "this season"
            mins = [int(v) for sm in short for v in sm.group(2, 3, 4) if v]
            lo, hi = min(mins), max(mins)
            whys = [FILED_SHORT_SERIES.format(n=sum(int(sm.group(1)) for sm in short), s=len(g),
                                              run=f"about {lo} min" if hi - lo <= 3 else f"{lo} to {hi} min")]
        trs.append((what, tail, str(i.get("library") or ""), tuple(w[:400] for w in whys[:3])))
    more = (f"<p class=mut>… and {len(rows) - FILED_SHOWN} more</p>" if len(rows) > FILED_SHOWN else "")
    # A5: a reason shared by several titles is said once, as a heading, with the titles under it (the library only
    # where they come from more than one); a reason of its own stays a row of the table, with its why
    by_why = collections.OrderedDict()
    for t in trs:
        by_why.setdefault(t[3], []).append(t)
    many_libs = len({t[2] for t in trs}) > 1
    blocks, lone = [], []
    for whys, ts in by_why.items():
        if len(ts) < 2 or not whys:
            lone += ts
            continue
        # a short h3 (the fold sits under the section's h2), the reasons in the body under it (a11y: no h2 -> h4)
        blocks.append(f"<h3 class=fwhy>{_e(plural(len(ts), 'title'))}, one reason</h3>"
                      "<p class=fwhyr>" + "<br>".join(wb_text(w) for w in whys) + "</p>"
                      "<ul class=fcols>" + "".join(
                          f"<li>{w}" + (f" <span class=mut>{_e(tl)}</span>" if tl else "")
                          + (f" <span class='mut flib'>· {_e(lb)}</span>" if lb and many_libs else "") + "</li>"
                          for w, tl, lb, _ in ts) + "</ul>")
    table = ("<table class=filedt><tr><th>title</th><th>library</th><th>why it's fine</th></tr>" + "".join(
        f"<tr><td>{w}" + (f" <span class=mut>{_e(tl)}</span>" if tl else "")
        + f"</td><td class=mut>{_e(lb)}</td><td class=mut>{'<br>'.join(_e(x) for x in ws)}</td></tr>"
        for w, tl, lb, ws in lone) + "</table>" if lone else "")
    # (6): the fold opens when its link is followed: an explicit CSS rule (:target), never a browser's own handling of
    # a closed <details>; "hide the list" targets the empty anchor just above it
    fa = f"filed-{a}" if a and re.match(r"^[a-z0-9_-]{1,40}\Z", str(a)) else "filed"
    return (f"<span class=fanch id='{fa}-x'></span><div class=filed id='{fa}'><p class=fsum>"
            f"<a class=fopen href='#{fa}'>Filed as fine ({len(rows)})</a>"
            f"<a class=fclose href='#{fa}-x'>Filed as fine ({len(rows)}) · hide the list</a></p><div class=fbody>"
            "<p class=mut>The checks filed these on their own. They aren't counted, and nothing was changed for "
            "them.</p>" + "".join(blocks) + table + more + "</div></div>")


def fix_queue_split_line(rows):
    """To fix → Downloads that need you: how its rows split into Queue's own groups ("On Queue these are in 2
    groups: 3 under Needs you, 1 under Fake."), with Queue's group names (queue_head), when they are more than one
    group; "" else. The rows counted are the ones the heading counts (head_n's to do)"""
    live = [r for r in rows if not r.get("staged") and not r.get("info") and not r.get("resolved")
            and isinstance(r.get("qcat"), str)]
    by = collections.Counter(r["qcat"] for r in live)
    if len(by) < 2:
        return ""
    order = ["needs_you"] + sorted(c for c in by if c != "needs_you")
    parts = [f"{by[c]} under {queue_head(c)}" for c in order if by.get(c)]
    return (f"<p class=mut>On <a href='/queue'>Queue</a> these are in {len(parts)} groups: "
            f"{_e(', '.join(parts))}.</p>")


def show_again_bar(fid, back, sel_url, select_all, area, n, part):
    """1.3.0 (F2-5): the bar of a section's hidden rows, on the Hidden view: Show the ticked again (days=show, this tool's own
    Hide taken back; nothing is sent)"""
    where_ = "on this page" if part else "in this section"
    base, _h, frag = sel_url.partition("#")
    sel = base if select_all else f"{base}&select_all={area}"
    words = "Clear the ticks" if select_all else f"Select all {n} {where_}" if n > 1 else f"Select all {where_}"
    return bulk_bar(fid, BULK_HIDE_POST, back, [
        f"<button name=days value=show class=bfirst title='At most {BULK_HIDE_MAX} rows a press'>Show the ticked again</button> "],
        "<span class='mut tkoff'>Tick rows first. </span>" + bulk_caps_line([("to show again", BULK_HIDE_MAX)])
        + f"<span class=bsall><a href='{_e(sel + '#' + frag)}' aria-label='{words}: {_e(FIX_AREAS.get(area, area))}'>{words}</a></span>",
        more=[])


def head_n(rows):
    """an area's count in its heading: the number Status and the tab count (a staged row isn't counted: it waits on
    Changes), and the staged ones said apart. The Hidden view's hidden rows are said by their own number"""
    hid = sum(1 for r in rows if r.get("ignored"))
    if hid:
        rows = [r for r in rows if not r.get("ignored")]
        return (f"{head_n(rows)}, " if rows else "") + f"{hid:,} hidden"
    st = sum(1 for r in rows if r.get("staged"))
    inf = sum(1 for r in rows if r.get("info") and not r.get("staged"))
    # a row a newer import made stale is shown, not counted (fix_row_live): said apart, so the heading's number is
    # the tab's and Status' (A8: 18 here, 17 on the link above, for one resolved row)
    res = sum(1 for r in rows if r.get("resolved") and not r.get("staged") and not r.get("info"))
    # 1.1.3: rows that need nothing from you are said by their own number, never as "to do"
    facts = sum(1 for r in rows if fix_row_fact(r) and not (r.get("staged") or r.get("info") or r.get("resolved")))
    cut = cut_left(rows) if facts else 0         # 1.1.6 (S5-1): a list cut before the page counts what it left out
    n = len(rows) - st - inf - res - facts
    facts += cut
    if facts and not n:
        return f"{facts:,} not counted" + (f", {st} staged" if st else "") + (
            f", {res} resolved since the scan" if res else "")
    extra = ", ".join(x for x in ((f"{facts:,} not counted" if facts else ""),
                                  (f"{st} staged" if st else ""), (plural(inf, "note") if inf else ""),
                                  (f"{res} resolved since the scan" if res else "")) if x)
    return f"{n} to do, {extra}" if extra else str(n)       # never "(1, 1 staged)" (round 26, R14)


def one_primary(body):
    """at most one emerald (filled) button per view: when the To fix rows hold more than one row's primary button,
    each becomes the tonal row primary (emerald outline), so no single row shouts louder than the rest"""
    if sum(t.count("<button class='pri'") for t in _FIXT_RX.findall(body)) <= 1:
        return body
    return _FIXT_RX.sub(lambda m: m.group(0).replace("<button class='pri'", "<button class='pri rowpri'"), body)


# To fix's text filter looks in these fields of a row
FIX_Q_FIELDS = ("what", "detail", "path", "library")


def render_fix(items, area=None, show_ignored=False, ov=None, tab=None, sort=None, pg=1, arrs=None, note="", err="",
               d="asc", libs=None, sent=None, lib=None, select_all=False, at=None, bad_area=None, checked=True, q="",
               split=None, broken=None, lib_remembered=False, report_at=None, row=None):
    """the hub: everything that needs you, in three tabs (Problems / Suggestions / Storage), by area. Read-only apart
    from Ignore (state.json only). lib: only one library's rows (a configured name); q: only rows that hold this text
    (FIX_Q_FIELDS). Every /fix link page_url builds keeps both (url_keep). at: the area a Hide was pressed in, where
    its result (and Undo) is shown. broken: Status' Broken now (Service.broken_now): its rows are To fix's Broken now
    section and every count of it (1.1.2, R04-1); None: the rows of the problem area, as before. lib_remembered: the
    library filter came from the remembered cookie, not the address (said at the top, R04-5)"""
    q = filter_q(q)
    items = [fix_named(i) for i in items or []]
    # the mis-scored files in all, before a filter, Hide or Stage leaves rows out: To fix says "shown (T in all)"
    mis = [i for i in items if i.get("area") == "misscored" and i.get("nfiles") and not i.get("resolved")]
    mis_all = {"files": sum(_int(i.get("nfiles")) for i in mis), "groups": len(mis)}
    # a library or text filter: each tab says "80 of 137", the number in every library beside it (the sidebar badge
    # and Status count every library), so a filter remembered from last time can't pass for a different count
    all_n = fix_tab_numbers(items)[4] if lib or filter_q(q) else None
    # R2 S05-01: the rows of Status' Broken now areas in every library, taken out of all_n where Broken now's own rows
    # go in (never the filtered count's: the "of N" is then the unfiltered Problems tab)
    gone_all = sum(_int(fix_tab_numbers(items)[0].get(a_)) for a_ in FIX_BROKEN_AREAS) if all_n else 0
    if lib:
        items = [i for i in items if fix_lib_match(i, lib)]   # rows for every library (no library) stay
    items = row_filter(items, q, FIX_Q_FIELDS)
    if q:                                # which of the rows a cut list left out hold the text isn't known
        items = [dict(i, cut_more=None) if i.get("cut_more") else i for i in items]
    with url_keep(("/fix", "/fix/export"), lib=lib or "", q=q):
        return _render_fix(items, area, show_ignored, ov, tab, sort, pg, arrs, note, err, d, libs, sent, lib or None,
                           select_all, at, bad_area, checked, q, mis_all=mis_all,
                           split=(broken or {}).get("split") or split if not (lib or q) else None,
                           all_n=all_n, broken=broken, lib_remembered=lib_remembered, report_at=report_at,
                           row=row, gone_all=gone_all)


FIX_LIB_RX = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}\Z")
# pages that remember their last library filter (a cookie each; GET only, never a write)
LIB_MEMORY = {"/storage": "oa_lib_storage", "/fix": "oa_lib_fix", "/queue": "oa_lib_queue",
              "/upgrades": "oa_lib_upgrades", "/mismatches": "oa_lib_mismatches"}
LIB_MEMORY_AGE = 90 * 86400


def fix_tab_numbers(items):
    """To fix's tab numbers from its rows, the one rule for the tab bar (filtered or not) and the sidebar badge's
    Problems: (counts {area: n} of the rows that count (fix_row_live), {tab: n} of them, the areas from before the
    update (old_fix_areas), {tab: n} of those, {tab: n} shown: the tab's rows less its lists from before the update).
    Each tab counts what Status and the badge count: a list from before the update is said apart in every tab (A7)"""
    counts = collections.Counter(i["area"] for i in items if fix_row_live(i))
    tabs = tab_counts(counts)
    old_areas = old_fix_areas(counts, JOB_INFO_FN)
    old_by_tab = tab_counts({a: counts[a] for a in old_areas})
    return counts, tabs, old_areas, old_by_tab, {t: tabs[t] - old_by_tab[t] for t in tabs}


def fix_lib_picker(libs, lib, area, tab, q=""):
    """To fix: a GET form (filter_bar) that shows the rows holding some text, of one library (or all)"""
    names = sorted(n for n in (libs or {}) if config_library(n, (libs or {}).get(n)))
    return filter_bar("/fix", {"q": q, "lib": lib or ""}, names, keep={"area": area} if area else {"tab": tab or ""},
                      placeholder="filter by title, detail or path")


def fix_tools_open(opened, tab, area, shown_n):
    """1.0.8 (A27): the start of To fix's top tools' fold. Above the phone line the label is hidden and the tools always
    show; on a phone a one-line label opens them (CSS: input.fxtt). The caller closes the <div>"""
    what = FIX_AREAS.get(area) if area else FIX_TABS.get(tab, ("To fix",))[0]
    n = shown_n.get(tab) if not area and isinstance(shown_n, dict) else None
    head = f"{_e(what)}" + (f" · {n:,}" if isinstance(n, int) else "")
    return (f"<input type=checkbox id=fxtt class=fxtt aria-label='Show the filter, sort and checks'"
            f"{' checked' if opened else ''}><label for=fxtt class=fxttl aria-hidden=true><span>{head}</span>"
            "<span class=fxttw>Filter, sort and checks</span></label><div class=fxtools>")


def fix_area_rank(tab, a, counts, old_areas=()):
    """the place of an area in its To fix tab's order, for To fix's sections and chips and Status' tiles both.
    Problems: most important first (problem_rank, review 6 F1-10). Suggestions (A9): the areas that wait on a decision
    first, then the rest by how many rows each has. Storage ideas: the tab's own order. In every tab the lists from
    before the update come after the ones that count (1.1.3, STATUS-5). Review 7 (2): Status' To decide tiles sorted by count alone, so the two pages listed one tab two ways"""
    if tab == "problems":
        return (a in old_areas, problem_rank(a))
    own = FIX_TABS[tab][1]
    i = own.index(a) if a in own else len(own)
    if tab == "suggestions":
        # 1.1.3: the lists that need nothing from you come last, after everything that counts
        return (a in FIX_FACT_AREAS and not _int(counts.get(a, 0)), a in old_areas, a not in FIX_DECISION_AREAS,
                -_int(counts.get(a, 0)), i)
    return (a in old_areas, i)


def fix_answer_counts(items, area, broken=None, lib=None, q=""):
    """R04-6: To fix's counts after a Hide in place, as the page would draw them anew (Service.fix_answer_counts):
    {"area", "head": the area's heading words (head_n, without the brackets), "chip": its count, "tabs": {tab: n},
    "badge": (broken now, more problems) or None, "lead": the tab's lead sentence as plain text (fix_lead_text; None
    on Storage ideas, whose lead is its own), "all": {tab: n} in every library under a filter (the tabs' " of N")
    or None, "bsall": the section's rows left (its "Select all N"; 0: nothing left here)}. Text only: the page writes
    each as text. lib, q: the page's library and text filter (render_fix's), so a filtered page gets its own filtered
    numbers back (R2 S05-02)"""
    every = items
    if lib:
        items = [i for i in items if fix_lib_match(i, lib)]
    items = row_filter(items, filter_q(q), FIX_Q_FIELDS)
    if filter_q(q):
        items = [dict(i, cut_more=None) if i.get("cut_more") else i for i in items]
    counts, _tabs, old_areas, _old_by_tab, shown_n = fix_tab_numbers(items)
    shown_n = dict(shown_n)
    all_n = dict(fix_tab_numbers(every)[4]) if lib or filter_q(q) else None
    n_bk = len((broken or {}).get("red") or []) + len((broken or {}).get("amber") or [])
    if broken is not None:
        gone_ = sum(_int(counts.get(a_)) for a_ in FIX_BROKEN_AREAS)
        shown_n["problems"] = max(0, shown_n.get("problems", 0) - gone_) + n_bk
        if all_n:
            # R2 S05-01: every library's Broken now areas out, Broken now's own rows in, as render_fix does
            gone_all = sum(_int(fix_tab_numbers(every)[0].get(a_)) for a_ in FIX_BROKEN_AREAS)
            all_n["problems"] = max(0, all_n.get("problems", 0) - gone_all) + n_bk
    # R2 S11-09: as render_fix, a hidden group's members leave with it (a group id hidden without its members too)
    grp = {i["id"] for i in items if i.get("members") and not i["ignored"]}
    grp_hidden = {i["id"] for i in items if i.get("members") and i["ignored"]}
    rows = [i for i in items if i["area"] == area and not i["ignored"] and not i.get("filed")
            and not (i.get("grouped") and (i["grouped"] in grp or i["grouped"] in grp_hidden))]
    split = (broken or {}).get("split")
    tab = FIX_TAB_OF.get(area, "suggestions")
    lead = None
    if tab in FIX_TABS and tab != "storage":
        c_ = collections.Counter(counts)
        if broken is not None:
            c_["problem"] = len(broken.get("red") or [])
            c_["health"] = 0
        areas = tuple(sorted(FIX_TABS[tab][1], key=lambda a_: fix_area_rank(tab, a_, c_, old_areas)))
        lead = fix_lead_text(fix_tab_lead(
            tab, c_, areas, split=split if tab == "problems" and not (lib or filter_q(q)) else None, old=old_areas,
            total=shown_n.get("problems") if tab == "problems" and broken is not None else None))
    return {"area": area, "head": head_n(rows) if rows else "nothing left here",
            # 1.1.3: a list that isn't counted keeps its chip's words ("483 not counted")
            "chip": None if any(fix_row_fact(i) for i in rows) and not counts.get(area) else _int(counts.get(area)),
            "chipw": fix_facts_words(rows) if not counts.get(area) else "",      # 1.1.9 (S5-5): its new number too
            "tabs": {t: _int(n) for t, n in shown_n.items()},
            "badge": [_int(x) for x in split] if isinstance(split, (list, tuple)) and len(split) == 2 else None,
            "lead": lead, "all": {t: _int(n) for t, n in all_n.items()} if all_n else None,
            "bsall": sum(1 for i in rows if not i.get("info"))}


def fix_facts_words(rows):
    """a list's chip when it needs nothing from you: "483 not counted", what a cut list left out in it; "" for none"""
    n = sum(1 for i in rows if fix_row_fact(i) and fix_row_open(i))
    return f"{n + cut_left(rows):,} not counted" if n else ""


def fix_lead_text(h):
    """R2 S05-02: the part of a To fix tab lead (fix_tab_lead) that holds its numbers, as plain text: the Suggestions
    lead's span.fxln, else the Problems lead's bold words. "" when there is no lead (nothing left to count)"""
    m = re.search(r"<span class=fxln>(.*?)</span>", h or "", re.S) or re.search(r"<p class=pans><b>(.*?)</b>", h or "",
                                                                                re.S)
    return html.unescape(_TAG_RX.sub("", m.group(1))).strip() if m else ""


FIX_STOPS_LABEL = "Stopped itself, nothing removed"     # Broken now's amber rows (AMBER_ALERTS), with the Problems
FIX_PRE_WIZARD_STEPS = ("page password", "config edited", "every library reachable")  # before these, no check can run


def fix_stops_label(amber):
    """the amber rows' heading: a config check that couldn't finish after an Apply that worked, or an update's changes
    to apply, stopped nothing itself"""
    return ("Worth a look, nothing is broken" if any("Config check not finished" in str(r) or "has changes to apply" in str(r)
                                                     for r in amber or [])
            else FIX_STOPS_LABEL)


def fix_broken_section(red, amber):
    """1.1.2 (R04-1): To fix's Broken now, Status' own rows (Service.broken_now; server-made html), every one shown:
    the red ones counted in its heading, the amber ones (a stop that worked, nothing broken) a section of their own
    right under it, counted with the Problems as Status counts them (R20-09)"""
    out = ""
    if red:
        out += (f"<section class='fold bad' id=problem><details open><summary><h2>{_e(FIX_AREAS['problem'])} "
                f"<span class=mut>({len(red)})</span></h2></summary><p class=mut>Each row clears itself when its check "
                "passes. These are the rows <a href='/'>Status</a> lists.</p><ol class='todo fxbk'>"
                + "".join(red) + "</ol></details></section>")
    if amber:
        out += (f"<section class=fold id=stops><details open><summary><h2>{_e(fix_stops_label(amber))} "
                f"<span class=mut>({len(amber)})</span></h2></summary><ol class='todo fxbk'>" + "".join(amber)
                + "</ol></details></section>")
    return out


FIX_DECIDE_NAMED = 4          # lists a tab names in the to decide line; the chips under it name every one


def fix_decide_line(counts, old=(), filtered=False):
    """1.1.2 (owner, 2026-12-21, decision 6): To fix's Suggestions and Storage tabs say Status' "N to decide" (each list
    once, decide_count) and how it splits between the two tabs, so the link from Status lands on its own number.
    1.1.3 (STATUS-5): each tab's lists by name, in the page's order, each a link that opens its section.
    filtered (a library or text filter): the lists shown here, said as such (Status counts every library)"""
    by = decide_by_tab(counts, old)
    n = by["suggestions"] + by["storage"]
    if not n:
        return ""
    def named(t, where):
        mine = sorted((a for a in decide_areas(counts, old) if FIX_TAB_OF.get(a, "suggestions") == t),
                      key=lambda a: fix_area_rank(t, a, counts, old))
        links = [f"<a href='{_e(page_url('/fix', tab=t, at=a))}#{_e(a)}'>{_e(FIX_AREAS.get(a, a))}</a>"
                 for a in mine[:FIX_DECIDE_NAMED]]
        left = len(mine) - len(links)
        return f"{plural(by[t], 'list')} on {where} ({', '.join(links)}{f' and {left} more' if left else ''})"
    split_ = " and ".join(named(t, w) for t, w in (("suggestions", "Suggestions"), ("storage", "Storage ideas"))
                          if by[t])
    return (f"<p class='mut fxdec' id=to-decide{data_counts(decide=n)}><b>{_e(decide_words(n))}</b>"
            + (" in what this filter shows" if filtered else "")
            + f": {split_}. Each list counts once, however many rows it has.</p>")


def fix_pre_wizard_html(broken):
    """R20-10: before Setup's keys are saved nothing can be checked: To fix says so, with Setup's next step, never
    "No problems right now". "" once those steps are done (or with no Setup facts)"""
    left = (broken or {}).get("setup") or []
    if not left or left[0] not in FIX_PRE_WIZARD_STEPS:
        return ""
    done, total = ((broken or {}).get("setup_done") or (0, 0))[:2]
    nxt = left[0]
    step = f"Step {_int(done) + 1} of {_int(total)}: " if _int(total) else ""
    return ("<section class=empty id=setup-first><h2>Nothing to fix yet: finish Setup first</h2><p><span class=ln>"
            f"{_e(step)}<a href='{_e(SETUP_STEP_PAGE.get(nxt, '/setup'))}'>{_e(SETUP_STEPS.get(nxt, (nxt,))[0])} →</a>"
            "</span><span class=ln>Checks start once the keys are saved.</span></p></section>")


def _render_fix(items, area=None, show_ignored=False, ov=None, tab=None, sort=None, pg=1, arrs=None, note="", err="",
                d="asc", libs=None, sent=None, lib=None, select_all=False, at=None, bad_area=None, checked=True, q="",
                mis_all=None, split=None, all_n=None, broken=None, lib_remembered=False, report_at=None,
                row=None, gone_all=None):
    """To fix's page. v: what was asked for, and what its parts work out for the ones after them. Each part adds its piece to
    out; the order they run in is the order on the page"""
    v = types.SimpleNamespace(**locals())
    _fix_page_numbers(v)
    bar, links, more = _fix_page_tabs(v)
    out, rv_phone = _fix_page_tools(v, bar)
    flash_at, top_flash = _fix_page_notices(v, out, rv_phone, links, more)
    _fix_page_list(v, out)
    flash_at = _fix_page_sections(v, out, flash_at)
    in_tab, bulk_at, tab = v.in_tab, v.bulk_at, v.tab
    if flash_at:                         # its area is empty now (the last row was hidden): the result above the list
        out.insert(bulk_at, flash_html(note))
    fback = page_url("/fix", area=area) if area else page_url("/fix", tab=tab)
    if not area or area == "watch":
        forms = rule_stage_forms([i for i in in_tab if i["area"] == "watch"], ov,
                                 fback)
        if forms:
            out.insert(bulk_at, forms)
    if in_tab:
        # review 6: the rows' help and the download links only under rows (an empty list showed both)
        out.append("<p class='mut endnote'>Hide only hides a row here. <b>new</b> = first seen in the last two days. Every "
                   "button is logged in the <a href='/activity'>Activity log</a>.</p>")
        out.append(export_links("/fix/export", tab=None if area else tab, area=area))
    # the browser tab names the tab or area showing ("Storage ideas · To fix")
    view = FIX_AREAS.get(area, area) if area else (FIX_TABS.get(tab) or ("",))[0]
    return page("To fix", one_primary(top_flash + "".join(out)), doc_title=f"{view} · To fix" if view else None)


def _fix_page_numbers(v):
    """the numbers per tab and area, the tab and areas shown, and Status' Broken now rows on this page"""
    items, area, tab, broken, all_n, gone_all = v.items, v.area, v.tab, v.broken, v.all_n, v.gone_all
    # a row a later import has made stale ("resolved since the scan") is shown but no longer counted
    # a row marked info (a summary with nothing to do yet, a file listed in another area too) is shown, not counted
    live = [i for i in items if fix_row_live(i)]
    counts, tabs, old_areas, old_by_tab, shown_n = fix_tab_numbers(items)
    new_n = sum(1 for i in live if i.get("new"))
    hidden_by_tab = collections.Counter(FIX_TAB_OF.get(i["area"], "suggestions") for i in items if i["ignored"])
    if area:
        tab = FIX_TAB_OF.get(area, "suggestions")
    elif tab not in FIX_TABS and tab != FIX_NEW_TAB:
        tab = next((t for t in FIX_TABS if tabs[t]), "problems")
    areas = tuple(FIX_AREAS) if tab == FIX_NEW_TAB else FIX_TABS[tab][1]
    # the lists from before the update, the ones holding only notes too (old_areas has the ones with a count)
    old_secs = set(old_areas) | old_fix_areas({i["area"]: 1 for i in items if not i["ignored"]}, JOB_INFO_FN)
    if tab in FIX_TABS and not area:
        # one order per tab, shared with Status' tiles (fix_area_rank): its sections and jump chips both follow it
        areas = tuple(sorted(areas, key=lambda a_: fix_area_rank(tab, a_, counts, old_secs)))
    hidden = sum(1 for i in items if i["ignored"] and i["area"] == area) if area else \
        0 if tab == FIX_NEW_TAB else hidden_by_tab[tab]
    # an area holding only notes (rows shown, not counted) is listed too, with its notes said apart; a tab holding only
    # notes is in the bar too ("0 · 2 notes"), so its notes can be reached
    notes_n = collections.Counter(i["area"] for i in items if i.get("info") and not i["ignored"]
                                  and not i.get("resolved") and not i.get("staged") and not i.get("grouped"))
    tab_notes = tab_counts(notes_n)
    facts_n = collections.Counter(i["area"] for i in items if fix_row_fact(i) and fix_row_open(i))     # 1.1.3
    for a_ in facts_n:
        facts_n[a_] += cut_left([i for i in items if i["area"] == a_ and not i["ignored"]])     # 1.1.6 (S5-1)
    # 1.1.2 (R04-1, F5-1, R20-09, R20-10): Broken now is Status' own list (Service.broken_now), its red rows counted,
    # its amber ones (a stop that worked) leading the Problems apart; arr health errors are one of its rows (with
    # Open →), as on Status. Every count of it on this page (tab, chip, heading, headline) is len() of these lists
    bk_on = broken is not None and ((tab == "problems" and not area) or area == "problem")
    bk_red = [str(x) for x in (broken or {}).get("red") or []] if bk_on else []
    bk_amber = [str(x) for x in (broken or {}).get("amber") or []] if bk_on else []
    bk_drop = (set(FIX_BROKEN_AREAS) if not area else {"problem"}) if bk_on else set()
    if broken is not None:
        gone_ = sum(_int(counts.get(a_)) for a_ in FIX_BROKEN_AREAS)
        n_bk = len((broken or {}).get("red") or []) + len((broken or {}).get("amber") or [])
        shown_n = dict(shown_n, problems=max(0, shown_n.get("problems", 0) - gone_) + n_bk)
        if all_n:
            all_n = dict(all_n, problems=max(0, all_n.get("problems", 0)
                                             - (gone_ if gone_all is None else _int(gone_all))) + n_bk)
        counts = collections.Counter(counts)
        counts["problem"] = len((broken or {}).get("red") or [])
        counts["health"] = 0
        notes_n["problem"] = notes_n["health"] = 0
    v.tab, v.areas, v.counts, v.tabs, v.shown_n, v.all_n = tab, areas, counts, tabs, shown_n, all_n
    v.old_areas, v.old_by_tab, v.old_secs, v.new_n, v.live = old_areas, old_by_tab, old_secs, new_n, live
    v.hidden, v.notes_n, v.tab_notes, v.facts_n, v.bk_on, v.bk_red = hidden, notes_n, tab_notes, facts_n, bk_on, bk_red
    v.bk_amber, v.bk_drop = bk_amber, bk_drop


def _fix_page_tabs(v):
    """-> the tab bar, the links to its sections, and the link to the hidden rows"""
    area, tab, areas, counts, tabs, shown_n, all_n = v.area, v.tab, v.areas, v.counts, v.tabs, v.shown_n, v.all_n
    old_areas, old_by_tab, new_n, notes_n, tab_notes = v.old_areas, v.old_by_tab, v.new_n, v.notes_n, v.tab_notes
    facts_n, bk_amber, hidden, show_ignored = v.facts_n, v.bk_amber, v.hidden, v.show_ignored
    bar = "<div class=tabs>" + "".join(
        f"<a href='{_e(page_url('/fix', tab=t))}'{' aria-current=page' if t == tab else ''}>{_e(lbl)}<span class=sr> </span><span class={fix_count_cls(shown_n[t])}>{shown_n[t]}</span>"
        + (f"<span class=mut> of {all_n[t]}</span>" if all_n and all_n.get(t, 0) != shown_n[t] else "")
        + (f"<span class=mut> · {old_by_tab[t]} from before the update</span>" if old_by_tab.get(t) else "")
        + (f"<span class=mut> · {plural(tab_notes[t], 'note')}</span>" if not tabs[t] and tab_notes[t] else "") + "</a>"
        # live review core-15: every tab always, New too (0 in gray), so the bar never gains or loses a tab
        for t, (lbl, _) in FIX_TABS.items()) + (
        f"<a href='{_e(page_url('/fix', tab=FIX_NEW_TAB))}'{' aria-current=page' if tab == FIX_NEW_TAB else ''} title='First seen in "
        f"the last two days, in every tab'>New<span class=sr> </span><span class={fix_count_cls(new_n)}>{new_n}</span></a>") + \
        "</div>"
    # 1.0.8 (B2, item 7): one row of pills, in the tab's order, each with the count its heading says. On a tab a pill
    # jumps to its section on this page (at= opens a folded one); on one area's page it opens that area. The area
    # shown is marked, and listed even with nothing in it: one name in the row and the heading (D15)
    links = [(page_url('/fix', area=a) if area else page_url('/fix', tab=tab, at=a) + "#" + a, FIX_AREAS[a],
              (f"{counts[a]:,} · from before the update" if a in old_areas else
               f"{facts_n[a]:,} not counted" if facts_n[a] and not counts[a] else
               counts[a] if counts[a] or not notes_n[a] else plural(notes_n[a], 'note')), a == area,
              tab == "problems" and a not in old_areas)
             for a in areas if (counts[a] or notes_n[a] or facts_n[a] or a == area) and (tab != FIX_NEW_TAB)]
    if bk_amber and not area:
        at_ = next((k + 1 for k, l_ in enumerate(links) if l_[1] == FIX_AREAS["problem"]), 0)
        links.insert(at_, (page_url('/fix', tab=tab) + "#stops", fix_stops_label(bk_amber), len(bk_amber), False, True))
    more = []
    if hidden:
        here_ = {"area": area} if area else {"tab": tab}
        more.append(f"<a href='{_e(page_url('/fix', **here_, ignored='1'))}'>Hidden ({hidden})</a>"
                    if not show_ignored else
                    f"Showing hidden rows · <a href='{_e(page_url('/fix', **here_))}'>"
                    "Hide them again</a>")
    return bar, links, more


def _fix_page_tools(v, bar):
    """the tab bar and what folds away on a phone: the filter, the plain answer, Review all, Check all again and the sort.
    -> (the page's pieces so far, a phone's Review button)"""
    items, area, tab, areas, counts, tabs, shown_n = v.items, v.area, v.tab, v.areas, v.counts, v.tabs, v.shown_n
    all_n, old_areas, live, bk_red, bk_amber, broken = v.all_n, v.old_areas, v.live, v.bk_red, v.bk_amber, v.broken
    split = v.split
    q, lib, libs, lib_remembered, bad_area, sort = v.q, v.lib, v.libs, v.lib_remembered, v.bad_area, v.sort
    show_ignored = v.show_ignored
    # 1.0.8 (A27, F22): on a phone the filter, the plain answer, Review all, Check all again and the sort sit behind one
    # line (a tick box and its label, no JS), so the first screen shows rows; open while a filter or a note is on
    tools_open = bool(q or lib or bad_area)
    out = [bar, fix_tools_open(tools_open, tab, area, shown_n), fix_lib_picker(libs, lib, area, tab, q)]
    # A30: every tab in one order: its plain answer, then Review all one by one, then Check all again
    if tab == "storage":
        # the plain answer, and the torrent buttons' "off" said once here instead of on every row
        head_, items = storage_ideas_head([i for i in live if i["area"] in areas], items)
        out.append(head_)
    elif not area:
        # R2 S05-01: the Problems lead says the tab's own number (Broken now's amber rows in it), as its chips add up
        out.append(fix_tab_lead(tab, counts, areas, split=split if tab == "problems" else None, old=old_areas,
                                total=shown_n.get("problems") if tab == "problems" and broken is not None else None))
    if lib and lib_remembered:
        # R04-5: a library filter from the remembered pick (the cookie), not the address: said first, with the way out
        # R2 S05-13: one line for the filter, its one way out (the "Filtered to" line below is left out then)
        of_ = (" Each tab says how many of all the rows it shows." if all_n and any(
            all_n.get(t, 0) != shown_n[t] for t in FIX_TABS) else "")
        out.append(f"<p class='mut fxlibmem'>Showing {_e(lib)} only (your last pick).{of_} · <a href='"
                   f"{_e(clear_url('/fix', {'area': area} if area else {'tab': tab}))}'>Show every library</a></p>")
    # M12: each tab's one way in, at its top (the sections of a tab have none of their own; an area's page has its own)
    # the review opens every library's rows: not offered while a library or text filter leaves rows out (P1)
    rv_phone = ""
    if tab in FIX_TABS and not area and FIX_REVIEW_MIN <= tabs[tab] <= FIX_REVIEW_ALL_MAX and not lib and not q:
        # G1 S5: the cards are every open row, the ones from before the update too: said, so N matches the tab's
        old_t = tabs[tab] - shown_n.get(tab, tabs[tab])
        # 1.1.2 (overnight review 14): on Problems the tab counts Broken now's rows (Status' own) in place of the
        # rows they stand for; the cards are To fix's own rows, so a number that differs from the tab's says why
        bk_n = len(bk_red) + len(bk_amber)
        bk_w = (f"; Broken now ({bk_n:,}) above isn't in the cards" if tab == "problems" and bk_n
                and shown_n.get(tab, 0) != tabs[tab] and old_t <= 0 else "")
        out.append(f"<p class=rvall><a class='btn rvall' href='/fix/review?area={FIX_REVIEW_TAB_AREA[tab]}'>Review all "
                   f"{tabs[tab]} one by one</a> <span class=mut>(one card per screen"
                   + (f": {shown_n.get(tab, 0):,} and the {old_t:,} from before the update" if old_t > 0 else "")
                   + f"{bk_w})</span></p>")
        # live review mobile-6: a phone's best way through a long list, so on a phone it is a button under the tabs,
        # outside the closed fold (CSS shows it under 761 px only; the line above stays the fold's, as on a wide screen)
        rv_phone = (f"<p class=rvph><a class='btn rvall' href='/fix/review?area={FIX_REVIEW_TAB_AREA[tab]}'>Review "
                    f"{tabs[tab]:,} one by one →</a></p>")
    elif tab in FIX_TABS and not area and tabs[tab] > FIX_REVIEW_ALL_MAX and not lib and not q:
        # 1.3.0 (F2-7): too many to go through at once: the first section, a list one can finish
        a1 = next((a_ for a_ in areas if a_ not in FIX_BROKEN_AREAS and counts[a_] >= FIX_REVIEW_MIN), None)
        if a1:
            go_ = f"<a class='btn rvall' href='/fix/review?area={_e(a1)}'>Review the first list one by one</a>"
            out.append(f"<p class=rvall>{go_} <span class=mut>({_e(FIX_AREAS[a1])}: {counts[a1]:,} of the {tabs[tab]:,}, one card "
                       "per screen)</span></p>")
            rv_phone = f"<p class=rvph>{go_.replace('</a>', ' →</a>')}</p>"
    out.append(fix_check_all_html())
    # A2: the main tab's order (Storage ideas: the biggest saving first, A6); an area's own page sorts by its headings
    tab_sort = fix_tab_sort(tab, sort) if not area else None
    if tab_sort:
        out.append(fix_sort_bar(tab, tab_sort, [i for i in items if i["area"] in areas and (show_ignored or not
                                                                                             i["ignored"])]))
    if bad_area:
        out.append(f"<p class=warn>No area called “{_e(str(bad_area)[:40])}”: here is everything instead.</p>")
    if area:
        out.append(f"<p class=arealinks2><a href='{_e(page_url('/fix', tab=tab))}'>← all {_e(FIX_TABS[tab][0].lower())}</a></p>")
    v.items, v.tab_sort = items, tab_sort
    return out, rv_phone


def _fix_page_notices(v, out, rv_phone, links, more):
    """what a filter leaves out, a press's result, the jump links and Storage's lines. -> (the section the result goes in,
    the result shown above the tabs)"""
    items, area, tab, areas, counts, shown_n, all_n = v.items, v.area, v.tab, v.areas, v.counts, v.shown_n, v.all_n
    old_areas, live, q, lib, lib_remembered, note, err = v.old_areas, v.live, v.q, v.lib, v.lib_remembered, v.note, v.err
    at, row = v.at, v.row
    if all_n and any(all_n.get(t, 0) != shown_n[t] for t in FIX_TABS) and not (lib and lib_remembered and not q):
        by = " and ".join(x for x in ((f"to {_e(lib)}" if lib else ""), (f"by “{_e(q)}”" if q else "")) if x)
        out.append(f"<p class='mut fxfilt'>Filtered {by}: each tab says how many of all the rows it shows. The sidebar "
                   "badge and Status count every library. <a href='"
                   f"{_e(clear_url('/fix', {'area': area} if area else {'tab': tab}))}'>"
                   "Show every library</a></p>")
    if lib:
        loose = sum(1 for i in live if i["area"] in areas and not str(i.get("library") or "").strip())
        if loose:
            out.append(f"<p class=mut>Showing {_e(lib)}, and {plural(loose, 'row')} not tied to one library (a release "
                       "group, a setting).</p>")
    # a Hide's result goes inside the section it was pressed in (where the browser lands), the rest at the top
    flash_at = at if note and not err and at in areas and (not area or at == area) else ""
    # a result that isn't a section's goes first, above the tabs: the browser lands on it (#msg) with the page's
    # tabs, filter and links right under it, never scrolled out of sight (round 26, D16)
    top_flash = flash_html(note, err) if (note and not flash_at) or err else ""
    if top_flash and fix_row_param(row) and any(row_id("fix", i["id"]) == row for i in items if not i["ignored"]):
        # R16-6, R14-F5: the result first (#msg), and one link back to the row the button was on
        top_flash += f"<p class='mut fxback'><a href='#{_e(row)}'>Back to the row ↓</a></p>"
    out.append("</div>")                                             # the end of fix_tools_open's fold
    if rv_phone:
        out.append(rv_phone)
    if tab in DECIDE_TABS and not area:
        # decision 6: outside the phone's tools fold, so Status' "N to decide" link lands on a line that shows
        out.append(fix_decide_line(counts, old_areas, filtered=bool(all_n)))
    if links:
        # live review core-7: on a tab the chips are a short jump row, the rest behind "+N more": the folds below
        # list every section again, so a dozen chips were the same list twice before the first row
        k_ = len(links) if area else FIX_CHIPS_SHOWN
        out.append(section_index(links[:k_], f"{FIX_TABS.get(tab, ('To fix',))[0]}: sections", more=links[k_:]))
    if more:
        out.append("<p class='mut arealinks2'>" + " · ".join(more) + "</p>")
    if tab == "storage":
        none_ = not any(i["area"] == "storage" and fix_row_live(i) for i in items)
        out.append(folders_note(page_url("/fix", area=area) if area else page_url("/fix", tab=tab), empty=none_))
        out.append("<p class=mut>Browse the whole library on <a href='/storage'>Storage</a>: the biggest files, GB per "
                   "hour, files not in x265 yet, <a href='/storage?view=space'>what could free up space</a>, "
                   "<a href='/storage?view=copies'>copies side by side</a> and the "
                   "<a href='/storage?view=quarantine'>quarantine</a>.</p>")
    return flash_at, top_flash


def _fix_page_list(v, out):
    """the rows of this tab or area, and what is said when there are none"""
    items, area, tab, areas, tabs, show_ignored, bk_on = v.items, v.area, v.tab, v.areas, v.tabs, v.show_ignored, v.bk_on
    bk_red, bk_amber, bk_drop, broken, q, lib, checked = v.bk_red, v.bk_amber, v.bk_drop, v.broken, v.q, v.lib, v.checked
    in_tab = [i for i in items if i["area"] in areas and (show_ignored or not i["ignored"]) and
              (tab != FIX_NEW_TAB or (i.get("new") and not i.get("resolved") and not fix_row_fact(i))) and i["area"] not in bk_drop]
    bulk_at = len(out)
    has_bk = bool(bk_red or bk_amber)
    # only over an empty list: once a check has found something, its rows are the page (and Status' setup line says
    # what is left)
    pre_wiz = fix_pre_wizard_html(broken) if bk_on and not has_bk and not in_tab else ""
    if pre_wiz:
        out.append(pre_wiz)
    if q and not in_tab:
        # the text filter left nothing here: say so, not "all clear"
        out.append(nothing_matches(q, page_url("/fix", **({"area": area} if area else {"tab": tab}), q=""),
                                   f" in {lib}" if lib else ""))
    elif has_bk and not in_tab:
        pass                     # Broken now's rows below: never an all-clear over them (R20-10)
    elif pre_wiz and not in_tab:
        pass                     # nothing has been checked before Setup's keys: the line above says so
    elif area and not any(i["area"] == area for i in in_tab):
        # a link from Status, Tasks or a page lands here: say so, with when it was checked and Check again
        # "Nothing here now · checked 13 h ago [Check again]" on one line (round 26, D15)
        here_url = page_url("/fix", area=area)
        none_ = "Nothing here now."
        kept_ = sum(1 for i in items if i["area"] == "keep" and not i["ignored"]) if area == "watch" else 0
        if kept_:
            # watch history's other list is beside it in the jump links: say how the two go together (round 26, R10)
            none_ = (f"Nothing to free here. Watch history has {_e(plural(kept_, 'note'))} on often-watched titles "
                     f"to protect: <a href='/fix?area=keep'>see {'it' if kept_ == 1 else 'them'} →</a>")
        out.append(f"<section class=ok id='{_e(area)}'><h2>{_e(FIX_AREAS[area])}</h2>"
                   + (f"<p>{none_}</p>" + fix_howto(area, None, here_url) + fix_check_line(area, here_url, cls="")
                      if fix_has_howto(area, None) else fix_check_line(area, here_url, none_, cls="")) + "</section>")
    elif not in_tab:
        if tab == "problems" and not checked:
            # nothing has looked yet (first start): no all-clear before a check has run
            try:
                aj = JOB_INFO_FN("audit") or {}
            except Exception:
                aj = {}
            busy = job_busy_line("audit", aj) if aj.get("running") or aj.get("queued") else ""
            out.append("<section class=empty><h2>Not checked yet</h2><p>No job has run yet, so nothing has been "
                       "looked at. The audit and the other checks fill this page: see <a href='/system/tasks'>Tasks"
                       f"</a> for when they run next.</p>{busy}</section>")
        elif tab == "problems":
            head, _sep, rest = fix_empty_words(tab, lib).partition(". ")
            # point to the other tabs only when one is listed
            when_, stale_ = fix_checked_state()
            rest_ = _e(rest) if tabs["suggestions"] or tabs["storage"] else ""
            if stale_:
                # review 6 (F1-12): an empty list whose checks haven't all run since is no all-clear: said, no tick
                out.append("<section class=empty><h2>" + _e(head) + ", as far as the last checks saw</h2><p>"
                           + "<span class=ln>" + _e(f"{plural(len(stale_), 'check')} behind this list "
                                                   f"{'is' if len(stale_) == 1 else 'are'} out of date or not run "
                                                   f"yet: {', '.join(stale_)}.") + "</span>"
                           + (f"<span class=ln>{when_}</span>" if when_ else "") + "</p>"
                           # review 7 (10): Status' button for them, the same here, not a link to Tasks
                           + ((lambda b_: f"<div class=btnrow>{b_}</div>" if b_ else
                               "<p><span class=ln>Run them on <a href='/system/tasks?show=ood'>Tasks</a>.</span></p>")(
                                   fix_update_run_html()))
                           + "</section>")
            else:
                # review 6 (F1-12): when it was looked at, as Queue's empty page says it
                out.append(all_clear(head + ".", (f"<span class=ln>{when_}</span>" if when_ else "")
                                     + (f"<span class=ln>{rest_}</span>" if rest_ else "")))
        else:
            # 1.1.3 (A-02): folders not looked in are no all-clear
            none_ = "No storage ideas from what was checked." if tab == "storage" and folders_note("/fix", True) else \
                fix_empty_words(tab, lib)
            out.append(f"<section class={'empty' if none_.endswith('what was checked.') else 'ok'}>{_e(none_)}"
                       # a "New on To fix" message opens this tab: its rows may have left it since
                       + (" <a href='/fix'>See all of To fix →</a>" if tab == FIX_NEW_TAB else "") + "</section>")
    v.in_tab, v.bulk_at, v.has_bk = in_tab, bulk_at, has_bk


def _fix_page_sections(v, out, flash_at):
    """every section with rows. -> the area a press's result is still to be shown for ("" once a section showed it)"""
    items, areas, in_tab, old_secs = v.items, v.areas, v.in_tab, v.old_secs
    # 1.0.8: a group row's members sit in its own fold, not as rows of their own; a member of a hidden group (not
    # shown) goes with it; a member whose group row a filter left out is a row of its own
    grp_rows = {i["id"] for i in in_tab if i.get("members")}
    grp_hidden = {i["id"] for i in items if i.get("members") and i["ignored"]}
    members_of = collections.defaultdict(list)
    in_tab_ = []
    for i in in_tab:
        g_ = i.get("grouped")
        if g_ and g_ in grp_rows:
            members_of[g_].append(i)
        elif not (g_ and g_ in grp_hidden):
            in_tab_.append(i)
    in_tab = in_tab_
    n_sections = sum(1 for a in areas if a not in old_secs and any(i["area"] == a for i in in_tab))
    v.in_tab, v.members_of, v.n_sections = in_tab, members_of, n_sections
    # what one section leaves for the next. first_open, 1.1.2 (F1-11): the Problems tab opens Broken now and its first area only
    st = types.SimpleNamespace(sec_no=0, fact_said=False, first_open=None, flash_at=flash_at)
    for a in areas:
        _fix_section(v, st, out, a)
    return st.flash_at


def _fix_section(v, st, out, a):
    """one area's section, when it has rows. st: what one section leaves for the next (_fix_page_sections)"""
    area, tab, in_tab, old_secs, n_sections, at, libs = v.area, v.tab, v.in_tab, v.old_secs, v.n_sections, v.at, v.libs
    bk_on, bk_red, bk_amber, has_bk = v.bk_on, v.bk_red, v.bk_amber, v.has_bk
    lbl = FIX_AREAS[a]
    if area and a != area:
        return
    if a == "problem" and bk_on:
        if has_bk:
            out.append(fix_broken_section(bk_red, bk_amber))
        return
    rows = [i for i in in_tab if i["area"] == a]
    if not rows:
        return
    # 1.0.7: the rows a check filed as fine on its own go into one fold under the table, each with its reason
    # (shown, never counted; a hidden one stays with the hidden rows)
    filed_ = [i for i in rows if i.get("filed") and not i["ignored"]]
    rows = [i for i in rows if not (i.get("filed") and not i["ignored"])]
    fold_ = filed_fold(filed_, libs, a)
    if not rows:
        out.append(f"<section class=fold id='{_e(a)}'><h2>{_e(lbl)} <span class=mut>(0 to do)</span></h2>"
                   f"{fold_}</section>")
        return
    st.sec_no += 1
    # a tab with many sections opens the first three; the rest fold to their heading and count. A9: Suggestions
    # opens the sections that wait on a decision instead (the bulk information lists start folded)
    dec_ = tab == "suggestions" and any(any(i["area"] == x for i in in_tab) for x in FIX_DECISION_AREAS
                                        if x not in old_secs)
    fact_sec = a in FIX_FACT_AREAS and not any(fix_row_live(i) for i in rows)
    if fact_sec and not area and not st.fact_said:
        # 1.1.3: one plain line before the lists that need nothing from you
        st.fact_said = True
        out.append(f"<p class='mut fxfacts' id=not-counted><b>{_e(FIX_FACT_LABEL)}.</b> True of your library, and "
                   "nothing to do. The buttons work if you want to change one.</p>")
    if tab == "problems" and not area:
        if st.first_open is None and a != "problem" and a not in old_secs:
            st.first_open = a
        open_ = a in ("problem", st.first_open, at)
    else:
        # 1.1.3 (STATUS-5): a list from before the update starts closed: it isn't counted, and may not hold any more
        open_ = bool(area) or a == at or a not in old_secs and not fact_sec and n_sections <= 4 or a not in old_secs and not fact_sec and (
            a in FIX_DECISION_AREAS if dec_ and not area else st.sec_no <= 3)
    s = _fix_section_order(v, a, rows)
    _fix_section_top(v, st, s, out, open_)
    whole_at = _fix_section_rows(v, s, out)
    _fix_section_foot(v, s, out, whole_at, fold_)


def _fix_section_order(v, a, rows):
    """which of a section's rows are shown, in what order, and what is said once for all of them. -> s, what the parts of
    the section share"""
    area, ov, libs, show_ignored, select_all, sort = v.area, v.ov, v.libs, v.show_ignored, v.select_all, v.sort
    tab_sort, d, pg = v.tab_sort, v.d, v.pg
    stageable = set()                # libraries of this section's rows with a Stage-as tick box
    hideable = False                 # a row of this section with a "Hide selected" tick box
    ticks_n = 0                      # rows of this section with a tick box (its bar's "Select all N")
    # the rows with a tick box: a note (counted elsewhere) or a hidden row has none, so no button is there for it
    bar_rows = [i for i in rows if not i["ignored"] and (
        not i.get("info") or (isinstance(i.get("overlay"), dict) and i["overlay"].get("instance") in (ov or {})))]
    takes = BarTakes(a, bar_rows, ov, libs, only=FIX_STAGE_ONLY.get(a))      # 1.1.3 (G-01): who takes which button
    hid_sec = show_ignored and a != "problem" and any(i["ignored"] for i in rows)     # its bar shows rows again
    fid = "bh-" + re.sub(r"[^a-z0-9_-]", "", a.lower())       # this section's own bulk form
    sa = select_all in (True, "1") or select_all == a
    cls = " class='fold bad'" if a == "problem" else " class=fold"
    # one area on its own page shows 200 rows a page, sortable; the tab a few per area, with a link to the rest
    # review 6 (F1-4): Broken now shows every row on the tab too, as Status does (it is never long, and a row
    # it would cut, such as the failed config check that holds the upgrade search, is the one to see)
    cap = max(1, len(rows)) if a == "problem" else fix_page_size(a) if area else FIX_PREVIEW
    if not area and len(rows) == FIX_PREVIEW + 1:
        # live review core-4: a tab never cuts one row ("Showing 4 of 5"): the heading, the bar's Select all and
        # the rows then count the same N
        cap = len(rows)
    # rows with the same advice are grouped under it, so it is printed once: above the table when the whole
    # area shares it, else as a heading row per group (in the order the advice first appears)
    order = list(dict.fromkeys(i["fix"] for i in rows))
    shared = order[0] if len(order) == 1 else None
    srt = (sort if sort in FIX_SORTS else None) if area else (tab_sort if tab_sort in FIX_SORTS else None)
    dd = "desc" if srt and d == "desc" else "asc"
    # A6: biggest saving first keeps the advice bands (said once each): the band with the biggest row first, and
    # the biggest first inside each band
    banded = srt == "saving" and dd == "asc"
    ordered = (fix_advice_order(sorted(rows, key=FIX_SORTS[srt])) if banded else
               sorted(rows, key=FIX_SORTS[srt], reverse=dd == "desc") if srt else fix_advice_order(rows))
    pages = max(1, -(-len(rows) // cap)) if area else 1
    p = min(max(1, pg), pages)
    shown = ordered[(p - 1) * cap:p * cap]
    per_row = bool(srt) and not shared and not banded    # sorted rows can't sit under advice headings
    # the same "What it means" and command on every row: said once, above the rows
    means_all = {i.get("means") for i in rows}
    one_means = next(iter(means_all)) if len(rows) > 1 and len(means_all) == 1 else None
    # the same steps on every row (loops of one kind of library): said once, above the rows
    steps_all = {json.dumps(i.get("steps"), sort_keys=True) for i in rows}
    one_steps = rows[0].get("steps") if len(rows) > 1 and len(steps_all) == 1 else None
    if a == "loops" and len(rows) > 1:
        # A1: Replaced with worse's help is said once above the rows (each row says what replaced what instead)
        one_steps = loop_steps_once(rows)
    cmd_all = {i.get("cmd") for i in rows}
    one_cmd = next(iter(cmd_all)) if len(rows) > 1 and len(cmd_all) == 1 else None
    ig = "1" if show_ignored else ""
    return types.SimpleNamespace(
        a=a, rows=rows, bar_rows=bar_rows, takes=takes, hid_sec=hid_sec, fid=fid, sa=sa, cls=cls, cap=cap, shared=shared, srt=srt,
        dd=dd, ordered=ordered, pages=pages, p=p, shown=shown, per_row=per_row, one_means=one_means,
        one_steps=one_steps, one_cmd=one_cmd, ig=ig, stageable=stageable, hideable=hideable, ticks_n=ticks_n)


def _fix_section_sorts(v, s):
    """-> the heading of a section's item column, with an area page's sort links"""
    area = v.area
    a, rows, srt, dd, ig = s.a, s.rows, s.srt, s.dd, s.ig

    def fhref(k, nd, a=a, ig=ig):
        return page_url("/fix", area=a, ignored=ig, sort=k, dir=nd if nd == "desc" else "")
    if area:
        # clickable headings (?sort=&dir=): the item column sorts by name; library, new first and the default
        # (grouped by advice) sit beside it
        def other(k, lbl_):
            if not k:
                return f"<a class='{'on' if not srt else ''}' href='{_e(fhref('', ''))}'>{lbl_}</a>"
            cur = k == srt
            return (f"<a class='srt{' on ' + dd if cur else ''}' href='"
                    f"{_e(fhref(k, 'desc' if cur and dd == 'asc' else 'asc'))}'>{lbl_}</a>")
        # sort by library only where the rows' libraries differ
        many = len({str(r.get("library") or "") for r in rows}) > 1
        # one label on both widths: "Sort: Title · Library · Newest · Suggested order" (round 26, D10)
        th_ = sort_th("title", "what", srt, dd, fhref)
        th_ = th_.replace(">", "><span class=srts>Sort:</span> ", 1)       # (a card label leaves it out)
        head = (th_[:-len("</th>")] + " <span class=srts>· " +
                " · ".join(other(k, lbl_) for k, lbl_ in ((("library", "Library"),) if many else ()) +
                           (("new", "Newest"),) +
                           ((("saving", "Biggest saving"),) if any(fix_row_gb(r) is not None for r in rows)
                            else ()) + (("", "Suggested order"),)) + "</span></th>")
    else:
        head = "<th>item</th>"
    return head


def _fix_section_top(v, st, s, out, open_):
    """a section's heading row, its counts, its advice and the head of its table"""
    area, tab, tabs, tab_sort, lib, q, note, mis_all = v.area, v.tab, v.tabs, v.tab_sort, v.lib, v.q, v.note, v.mis_all
    report_at = v.report_at
    a, rows, ordered, cap, cls, p, srt, dd, ig = s.a, s.rows, s.ordered, s.cap, s.cls, s.p, s.srt, s.dd, s.ig
    shared, one_means, one_steps, one_cmd = s.shared, s.one_means, s.one_steps, s.one_cmd
    lbl, head = FIX_AREAS[a], _fix_section_sorts(v, s)
    back = page_url("/fix", area=a) if area else page_url("/fix", tab=tab)
    # Hide comes back to this very page: its area or tab, sort, direction and page
    hide_url = page_url("/fix", area=a, ignored=ig, sort=srt, dir="desc" if srt and dd == "desc" else "",
                        page=p if p > 1 else "") if area else \
        page_url("/fix", tab=tab, ignored=ig,          # R2 S05-14: the tab's own order kept, as its sort bar says it
                 sort=tab_sort if tab_sort and tab_sort != fix_tab_sort(tab, None) else "")
    live_n = sum(1 for r in rows if fix_row_open(r))
    review = (f"<span><a href='/fix/review?area={_e(a)}'>Review one by one →</a> <span class=mut>one "
              "card at a time, with Next and Hide</span></span>") if live_n >= FIX_REVIEW_MIN and not lib \
        and not q and not (tab in FIX_TABS and not area and tabs[tab] >= FIX_REVIEW_MIN) else ""
    # the advice box when there is advice, then Review one by one on its own line. Review 2 (13): "checked …"
    # and Check again are in the section's heading row in every section (below), never in the box or this line
    howto = fix_howto(a, shared, back, one_means, one_cmd) if fix_has_howto(a, shared, one_means, one_cmd) else ""
    review = f"<p class=rv>{review}</p>" if review else ""
    here = flash_html(note) if a == st.flash_at else ""
    if here:
        st.flash_at = ""                                 # shown: not again at the end
    # a staged row is counted apart (head_n), as Status and the area link count only the rows to place
    # mis-scored rows stand for files: the same "N files in M groups" Status and Mis-scored files say
    # (a note that stands for no files, such as 1.2.3's wait for the first Apply, is no group)
    shown_ = {"files": sum(_int(r.get("nfiles")) for r in rows), "groups": sum(1 for r in rows if r.get("nfiles"))}
    # a filter, Hide or Stage that leaves rows out says so: the count then differs from Status's
    part_ = (f" shown ({mismatch_count_words(mis_all)} in all)" if mis_all and mis_all.get("files") and
             (mis_all["files"], mis_all["groups"]) != (shown_["files"], shown_["groups"]) else "")
    mis_n = (f"<p class=mut{data_counts(files=shown_['files'], groups=shown_['groups'])}>"
             f"{_e(mismatch_count_words(shown_) + part_)}"
             ". <a href='/mismatches'>Mis-scored files</a> lists every file.</p>"
             if a == "misscored" and any(r.get("nfiles") for r in rows) else "")
    # review 2 (13): one place for "checked … Check again" in every section: the right of its heading row (G1 S8).
    # A summary holds phrasing content only, so the button sits there and its form (hidden, the same fixed
    # fields) in the section (form=); a check running now says so there as a pill
    when_, btn_, _j = fix_check_parts(a, back, "small", report_at)
    sum_chk, chk_form = fix_check_in_summary(a, when_, btn_) if when_ or btn_ else ("", "")
    review = chk_form + review
    # review 5 (A3): Downloads that need you holds Queue's Needs you rows and the ones queue cleaning would
    # remove; Queue counts them in groups of their own, so the head's number says how it splits there
    if a == "queue":
        mis_n += fix_queue_split_line(rows)
    mis_n += section_cut_notes(rows)
    if a == "held":
        mis_n += held_moved_line(rows, q, lib)
    kinds_ = fix_kinds_line(a, ordered, cap, p, srt, lambda n, a=a, ig=ig: page_url(
        "/fix", area=a, ignored=ig, page=n if n > 1 else "")) if area else fix_kinds_line(a, ordered, 0, 1, srt)
    out.append(f"<section{cls} id='{_e(a)}'><details{' open' if open_ else ''}><summary><h2>{_e(lbl)} "
               f"<span class=mut>({head_n(rows)})</span></h2>{sum_chk}</summary>" + here + mis_n + kinds_
               + ("<p class=mut>Each row clears itself when its check passes.</p>" if a == "problem" else "")
               + fix_guide_fold(a, howto, (f"<div class=stepsall>{fix_steps_first(one_steps)}</div>"
                                           if one_steps else "")) + review
               + f"<table class=fixt><tr><th class=pk><span class=sr>Select</span></th>{head}"
                 "<th class=act>actions</th></tr>")
    s.back, s.hide_url, s.live_n = back, hide_url, live_n


def _fix_section_rows(v, s, out):
    """a section's rows, under their advice. -> where in out the box is that takes 4K HDR's Set all N button, or None"""
    area, tab, sort, d, pg, members_of = v.area, v.tab, v.sort, v.d, v.pg, v.members_of
    a, rows, shown, ig, shared, per_row = s.a, s.rows, s.shown, s.ig, s.shared, s.per_row
    last = None
    # R4: a band only over two or more rows that share it; a row alone with its advice says it in the row
    band_n = collections.Counter(i["fix"] for i in shown)
    band_all = collections.Counter(i["fix"] for i in rows)
    # N9: "Select all N in this group" under each band ticks that band's rows on this page, for the section's bar
    sel_base = page_url("/fix", area=area or "", tab="" if area else tab, ignored=ig, sort=sort or "",
                        dir="desc" if d == "desc" else "", page=str(pg) if pg and pg > 1 else "")
    s.band_n, s.band_all, s.sel_base = band_n, band_all, sel_base
    # G1 S9: once a section has a band over two or more rows, a row alone with its advice gets a band too
    # (without Select all), so one section shows one kind of guidance and "Select all 3" counts what it heads
    any_band = any(v >= 2 for k, v in band_n.items() if k)
    said = set()          # review 4 (B1): first sentences a band of this section already said
    # review 5 (B2): 4K HDR's Set all N to …p… goes in the What to do box of the first group with rows it sets
    # (a marker here, filled in once the loop knows whether the section has its bar)
    whole_at, whole_fix = None, None
    if a == "hdr":
        whole_fix = next((r["fix"] for r in shown if isinstance(r.get("gate"), dict)
                          and r["gate"].get("action") == RESLABEL_POST and r.get("fix")), None)
    said_wtd = []         # review 5 (C4): "What to do:" is said once a section; later blocks are just the words

    def wtd_label():
        return "" if said_wtd else (said_wtd.append(1) or "<b>What to do:</b> ")
    # 1.1.2 (F1-03): on an area's own page a band of more than FIX_BAND_SHOWN rows shows that many, the rest behind
    # "Show N more in this group" (a link to the fold's own row: CSS :target opens it, no script). A band whose
    # later rows hold a group row is shown whole (a group's own fold can't sit inside another)
    bands_ = collections.defaultdict(list)
    for r in shown:
        bands_[r["fix"]].append(r)
    fold_bands = {k for k, v in bands_.items() if area and a != "problem" and not per_row
                  and len(v) > FIX_BAND_SHOWN and not any(r.get("members") and r["id"] in members_of
                                                          for r in v[FIX_BAND_SHOWN:])}
    band_pos = collections.Counter()
    for i in shown:
        bk_ = i["fix"] if i["fix"] in fold_bands else None
        bpos = band_pos[bk_] if bk_ is not None else 0
        if bk_ is not None:
            band_pos[bk_] += 1
            if bpos == 0:
                out.append("</tbody><tbody class=fxband>")
        alone = not shared and not per_row and band_n[i["fix"]] < 2 and not (any_band and i["fix"])
        if not shared and not per_row and not alone and i["fix"] != last:
            # no count in the band: it would be only the first band's, and say nothing the rows don't (R9)
            # review 3 (B1): a band is a sub-heading row over its rows (not a second boxed What to do), its
            # "Select all N in this group" at its right, the same place in every group
            # review 4 (B1): a band that opens with the sentence an earlier band of this section opened with
            # (4K HDR's "The arr counts this smaller video as 4K.") says only what differs
            btxt = band_words(i["fix"], said)
            whole_here = whole_at is None and whole_fix is not None and i["fix"] == whole_fix
            if whole_here:
                whole_at = len(out)
            out.append(f"<tr class=grp><td colspan=3><div class=bgrp><div class=bgtx>"
                       f"{fix_advice_first(btxt, wtd_label(), wrap=False)}{fix_area_cmd(a, i['fix'])}</div>"
                       + ("\x00whole\x00" if whole_here else "") + f"{_fix_band_select(v, s, i)}</div></td></tr>")
            last = i["fix"]
        # 1.0.10 (36): a long one a sentence a line (steps), never one block in the row
        advice = f"<div class='mut fxadv'>{wtd_label()}{advice_lines_html(i['fix'])}</div>" if per_row else ""
        if alone and i["fix"]:
            acmd = fix_area_cmd(a, i["fix"])
            # Read more folds the words only: a row whose box holds a command fold too shows it whole
            advice = (f"<div class=fxone>{wtd_label()}{fix_advice_html(i['fix'])}{acmd}</div>" if acmd
                      else fix_advice_block(i["fix"], f"<div class=fxone>{wtd_label()}", "</div>"))
            last = None
        xcls = ""
        if bk_ is not None and bpos >= FIX_BAND_SHOWN:
            xcls = "bx"
            if bpos == FIX_BAND_SHOWN:
                bid = row_id("bm", f"{a}:{len(out)}")
                more_n = len(bands_[bk_]) - FIX_BAND_SHOWN
                out.append(f"<tr class=bmorer id='{bid}'><td colspan=3><a class='btn small bmore' href='#{bid}'>"
                           f"Show {more_n:,} more in this group</a></td></tr>")
        if i.get("members") and i["id"] in members_of:
            ms_ = members_of[i["id"]]
            out.append(f"</tbody><tbody class=grp id='{row_id('grp', i['id'])}'>")
            out.append(_fix_row_html(v, s, i, advice, group=ms_))
            for m in ms_[:FIX_GROUP_SHOWN]:
                # a member whose advice differs from its group's says its own
                madv = (fix_advice_block(m["fix"], f"<div class=fxone>{wtd_label()}", "</div>")
                        if m.get("fix") and m["fix"] not in (i["fix"], i.get("fix_each")) else "")
                out.append(_fix_row_html(v, s, m, madv, member=True))
            if len(ms_) > FIX_GROUP_SHOWN:
                out.append(f"<tr class=gm><td></td><td colspan=2 class=mut>… and {len(ms_) - FIX_GROUP_SHOWN} "
                           "more</td></tr>")
            out.append("</tbody><tbody>")
        else:
            out.append(_fix_row_html(v, s, i, advice, xcls=xcls))
        if bk_ is not None and bpos == len(bands_[bk_]) - 1:
            out.append("</tbody><tbody>")
    return whole_at


def _fix_band_select(v, s, i):
    """the "Select these N" link of the band row i heads"""
    area, select_all = v.area, v.select_all
    a, shown, live_n, sel_base, band_n, band_all = s.a, s.shown, s.live_n, s.sel_base, s.band_n, s.band_all
    if a == "problem" or not all(len(r["id"]) <= 400 and not r["ignored"] for r in shown
                                 if r["fix"] == i["fix"]):
        return ""
    gk = i.get("gkey") or fix_group_key(i)
    n_ = band_n[i["fix"]]
    if n_ < 2:
        return ""                       # a band over one row: nothing to select all of
    if all(r.get("info") and not r.get("overlay") for r in shown if r["fix"] == i["fix"]):
        return ""                       # 1.1.3: a band of notes has no tick boxes (A29)
    if select_all == f"{a}:{gk}":
        return (f"<a class=bsel-g href='{_e(sel_base + '#' + a)}' aria-label='Clear the ticks: "
                f"{_e(FIX_AREAS.get(a, a))}'>Clear the ticks</a>")
    sep_ = "&" if "?" in sel_base else "?"
    more_ = " on this page" if band_all[i["fix"]] > n_ else ""
    if not area and not more_ and len(band_all) > 1 and n_ < live_n:
        # live review core-4: on a tab, a group's count is said as part of the section's one number
        # ("Select these 3 of 5"), the heading's
        more_ = f" of {live_n}"
    # review 4 (B1): "Select these N" for a group's rows, so it never reads as a second "Select all" beside
    # the section's own "Select all N in this section" at the bar's foot
    return (f"<a class=bsel-g href='{_e(sel_base + sep_ + 'select_all=' + urllib.parse.quote(a + ':' + gk) + '#' + a)}'>"
            f"Select these {n_}{more_}</a>")


def _fix_row_html(v, s, i, advice, member=False, group=None, xcls=""):
    """one row of the section's table (a group row's members too, in its fold)"""
    libs, sent, ov, arrs, select_all = v.libs, v.sent, v.ov, v.arrs, v.select_all
    a, back, hide_url, fid, sa, hid_sec, takes = s.a, s.back, s.hide_url, s.fid, s.sa, s.hid_sec, s.takes
    stageable, one_means, one_steps, one_cmd = s.stageable, s.one_means, s.one_steps, s.one_cmd
    src_ = i                         # as fix_items lists it: what the bar's buttons are asked about
    # item 10: a Replaced with worse row says its verdict and its Was / Now pair (the finding card's), not its flags
    lkind = loop_row_kind(i) if a == "loops" else ""        # before loop_row_item empties the flags
    i, loop_card = loop_row_item(i) if a == "loops" else (i, "")
    sa_row = sa or (not member and isinstance(select_all, str) and
                    select_all == f"{a}:{i.get('gkey') or fix_group_key(i)}")
    new = " <span class='pill p-find'>new</span>" if i.get("new") else ""
    # a list in the row's words (an open problem naming several libraries): one line each, never one sentence
    lines = [str(x) for x in i.get("lines") or [] if str(x).strip()] if isinstance(i.get("lines"), list) else []
    lines = ("<ul class=fxlines>" + "".join(f"<li class=lh>{_e(x)}</li>" if x.endswith(":") else f"<li>{_e(x)}</li>"
                                       for x in lines[:30]) + "</ul>") if lines else ""
    if i.get("resolved"):
        new += (f" <span class='pill p-ok' title='A newer file was imported {_e(when_plain(i['resolved']))}, "
                "after the report that found this; the next run of its check drops it'>resolved since the "
                "scan</span> <span class=mut>A newer file arrived.<br>This row goes at the next check.</span>")
    if i.get("staged"):
        new += (f" <a class='pill p-ok' href='/changes' title='Staged on Changes: it is placed when that change "
                f"is applied'>Staged: move {'' if i['staged'] == STAGED_BACK_WORDS else 'to '}{_e(i['staged'])}</a>")
    ign, hide = "", ""
    if i["ignored"]:
        until = i.get("ignored_until")
        new += (" <span class='pill p-off'>hidden" + (f" · until {_e(until)}" if until else
                                                     f" {HIDE_UNTIL[fix_tied(i)]}" if i.get("ignored_forever")
                                                     and fix_tied(i) else
                                                     " for good" if i.get("ignored_forever") else "")
                + "</span>")
    if a != "problem":
        if i["ignored"]:
            ign = post_form("/fix/ignore", {"id": i["id"], "days": "0", "back": hide_url}, "Show again",
                            "small")
        else:
            # R18-05: the row rides along (&row=), so the keys go on from the next row after the page loads
            hide = fix_hide_row(i["id"], f"{hide_url}&row={row_id('fix', i['id'])}", i["what"],
                                tied=fix_tied(i), loop=lkind == "loop")
    rid = row_id("fix", i["id"])
    files = ""
    if isinstance(i.get("files"), list) and i["files"]:
        fl = i["files"]
        noun = i.get("files_noun") if i.get("files_noun") in FILES_NOUNS else "file"
        files = (f"<details><summary>{plural(len(fl), noun, FILES_NOUNS[noun])}</summary><ul>" +
                 "".join(f"<li>{fix_file_li(f)}</li>" for f in fl[:FILES_SHOWN]) +
                 (f"<li class=mut>… and {len(fl) - FILES_SHOWN} more</li>" if len(fl) > FILES_SHOWN else "") +
                 "</ul></details>")
    kind = f" {kind_tag(i)}" if i.get("kind") else ""
    kind += legacy_tag() if i.get("legacy") else ""
    path = f"<div class=path>{wbr_path(i['path'])}</div>" if i.get("path") else ""
    ref = fix_ref(i)
    # the title page's crumb comes back to this row of this area
    what = title_link(i["what"], ref[0], ref[1], libs, frm=f"fix-{a}", row=rid) if ref else _e(i["what"])
    what += fix_done_html(i, sent)[0]
    o = i.get("overlay") if isinstance(i.get("overlay"), dict) else {}
    cb = bulk_cb(fid, ov, o.get("instance"), o.get("item"), sa_row, i["what"]) if not i["ignored"] \
        else ""
    stageable.update([o.get("instance")] if cb else [])
    pick = ""
    if hid_sec:
        # 1.3.0 (F2-5): on the Hidden view the tick boxes are the hidden rows' own, for Show the ticked again
        cb = ""
        if i["ignored"] and len(i["id"]) <= 400:
            pick = hide_cb(i["id"], sa_row, i["what"], fid=fid).replace("Hide selected", "Show the ticked again")
    elif i.get("info") and not cb:
        # A29: a note ("17 requests aren't released yet") has nothing to tick for: Hide is under More
        pass
    elif a != "problem" and not i["ignored"] and len(i["id"]) <= 400:
        s.hideable = True
        pick, cb = hide_cb(i["id"], sa_row, i["what"], stage=bool(cb), fid=fid,
                           no=takes.box(src_, group or ())), ""
    elif cb:
        cb = f"<label class='mut pick'>{cb}<span class=sr>Select</span></label> "
    means = f"<div class=means>What it means: {_e(i['means'])}</div>" if i.get("means") and not one_means else ""
    if i.get("why"):
        means = "".join(f"<div class=mut>{wb_text(w)}</div>" for w in i["why"]) + means
    if isinstance(i.get("also"), str) and i["also"].startswith("/fix?"):
        means += f"<div class=mut><a href='{_e(i['also'])}'>See it under Audio language →</a></div>"
    means += "" if one_steps else fix_steps_html(i.get("steps"))
    means += loop_card
    ttl = fix_titles_html(i, libs, f"fix-{a}")
    if i.get("arr_says"):
        means += f"<div class='mut arrsays'>{_e(i.get('arr_app') or arr_word(i.get('library')))} says: {_e(str(i['arr_says'])[:300])}</div>"
    if i.get("exact"):
        # 1.0.8: the plain words first, the exact text the check wrote kept in a fold (round 18)
        means += (f"<details class=errd><summary>The exact change</summary><code>{_e(str(i['exact'])[:400])}"
                  "</code></details>")
    see = ""
    if group is not None:
        # the group row's fold opens when its link is followed (CSS :target, no script) and closes from the
        # row's own link (it targets the row, not the fold)
        nn = plural(len(group), i.get("members_noun") or "title", FILES_NOUNS.get(i.get("members_noun"))
                    if i.get("members_noun") in FILES_NOUNS else None)
        gan = row_id("grp", i["id"])
        see = (f"<a class='btn gopen' href='#{gan}' aria-controls='{gan}'>See the {_e(nn)}</a>"
               f"<a class='btn gclose' href='#{rid}'>Hide the {_e(nn)}</a>")
    acts = fix_actions(i, ov, arrs, row_back(back, rid), hide, see=see,
                       fine=looks_fine_form(i, {"back": f"{hide_url}&row={rid}"}))
    # 1.0.10 (36): a long exact error is its own line (or fold) under the plain words, never run on after them
    # review 6: a detail that is only the exact error (no plain words before it) is split the same way
    det_plain, _sep, det_exact = (" " + plural_fix(i["detail"] or "")[:400]).partition(" The exact error: ")
    det_plain = det_plain.strip()
    # (a row with lines keeps its exact error too, under them, as Status → Broken now shows it)
    det_exact = f"<div>{error_detail_html(det_exact)}</div>" if det_exact else ""
    s.ticks_n += 1 if pick or cb else 0
    cls_ = " ".join(x for x in (("ign" if i["ignored"] else ""), ("gm" if member else ""),
                                ("grow" if group is not None else ""), xcls) if x)
    return (f"<tr id='{rid}'{(' class=' + chr(39) + cls_ + chr(39)) if cls_ else ''}><td class=pk>{pick}{cb}</td><td>"
            f"{mon_icon(i.get('monitored'))}<span class=t>{what}</span>{kind}{new}<div class=mut>{_e(i['library'] or '')}"
            f"{' · ' if i['library'] and det_plain and not lines else ''}"
            f"{'' if lines else semi_lines(det_plain)}{' · ' + play_links_html(i) if i.get('play') else ''}"
            f"{' · ' if ttl and (i['library'] or det_plain) else ''}{ttl}</div>{lines}{det_exact}{stage_hint_html(i)}{means}"
            f"{path}{advice}"
            f"{files}{fix_cmd_html(a, i['cmd']) if i.get('cmd') and not one_cmd else ''}</td>"
            f"<td class='act fx'><div class=acts>{acts}{ign}</div></td></tr>")


def _fix_section_foot(v, s, out, whole_at, fold_):
    """what comes after a section's rows: how many more there are, its bar, its pages and the rows filed as fine"""
    area, tab, sort, d, pg, ov, show_ignored = v.area, v.tab, v.sort, v.d, v.pg, v.ov, v.show_ignored
    a, rows, bar_rows, shown, cap, srt, dd, ig, p = s.a, s.rows, s.bar_rows, s.shown, s.cap, s.srt, s.dd, s.ig, s.p
    pages, fid, sa, hid_sec, takes, stageable = s.pages, s.fid, s.sa, s.hid_sec, s.takes, s.stageable
    hideable, ticks_n = s.hideable, s.ticks_n
    if not area and len(rows) > cap:
        # A20: the one "show more" wording: how many are shown, and where the rest are (in the same order).
        # R04-8: it counts what the heading counts (the rows to do), the others said apart
        out.append(f"<tr><td colspan=3 class=mut>{fix_more_todo(shown, rows, page_url('/fix', area=a, ignored='1' if show_ignored else '', sort=srt or ''))}"
                   "</td></tr>")
    out.append("</table>")
    pager_ = pager(lambda n, a=a, ig=ig, srt=srt, dd=dd: page_url(
        "/fix", area=a, ignored=ig, sort=srt, dir="desc" if dd == "desc" else "", page=n), p, pages) if area else ""
    whole_ = reslabel_whole_buttons(rows, fid) if whole_at is not None and (hideable or stageable) else ""
    if whole_at is not None:
        out[whole_at] = out[whole_at].replace("\x00whole\x00", whole_)
    if hid_sec:
        sel_url = page_url("/fix", area=area or "", tab="" if area else tab, ignored="1", sort=sort or "",
                           dir="desc" if d == "desc" else "", page=str(pg) if pg and pg > 1 else "") + f"#{a}"
        out.append("" if not ticks_n else show_again_bar(fid, page_url("/fix", area=area, ignored="1") if area else
                                  page_url("/fix", tab=tab, ignored="1"), sel_url, sa, a, ticks_n,
                                  len(shown) < len(rows)))
    elif hideable or stageable:
        # the section's own bar, inside its card: it acts only on this section's ticked rows (their tick boxes
        # name its form), and sticks to the bottom of the window only while this section is on screen
        fback = page_url("/fix", area=area) if area else page_url("/fix", tab=tab)
        sel_url = page_url("/fix", area=area or "", tab="" if area else tab, ignored="1" if show_ignored else "",
                           sort=sort or "", dir="desc" if d == "desc" else "",
                           page=str(pg) if pg and pg > 1 else "") + f"#{a}"
        out.append(hide_form(fback, sel_url, sa, ov, stageable, hide=hideable, fid=fid, area=a, n=ticks_n,
                             only=FIX_STAGE_ONLY.get(a), part=len(shown) < len(rows), takes=takes,
                             extra=fix_bulk_extra(a, bar_rows, whole=not whole_), caps=fix_bulk_caps(a, bar_rows),
                             stage_note=bool(area) or tab != "suggestions"))
    # A4: the bar sits right under the rows it acts on; the pager and Filed as fine come after it
    out.append(pager_)
    out.append(fold_)
    out.append("</details></section>")


# /help: the words this app uses, once each, in plain language. Each entry has an id (/help#<id>) that pages link
# their first use of the word to (gloss_link).
GLOSSARY = (
    ("Arr (Radarr and Sonarr)", "Short for Radarr and Sonarr (and Lidarr, Prowlarr): the apps that find, download and file "
     "your movies and shows. Optimizearr never downloads anything itself. It changes settings in Radarr and Sonarr and asks "
     "them to search."),
    ("Indexer", "A site Radarr and Sonarr search for releases (a Usenet indexer or a torrent tracker). Prowlarr is the app "
     "that keeps the list of them for every app. Too many searches can get you banned, which is why the upgrade "
     "search is slow."),
    ("Grab and import", "Grab: Radarr/Sonarr sends a release to the download client. Import: the finished download is "
     "moved into your library, replacing the old file if there was one."),
    ("Monitored", "Radarr/Sonarr only looks for releases of a monitored title. Unmonitor… stops it looking. The files "
     "stay."),
    ("Blocklist", "Radarr/Sonarr's list of releases it must not grab again."),
    ("RSS", "Radarr/Sonarr's regular check of each indexer's newest releases (every 15 minutes or so), as opposed to a "
     "search for one title."),
    ("Findings", "A job's result: it worked and found something for you to look at that no other page counts. Not a failure. A "
     "job whose findings another page counts says done, with a link there."),
    ("Held", "Waiting on purpose because a rule or check says wait: a job that ran and did nothing this time, or the "
     "upgrade search while the nightly config check has failed. The reason is beside it. It tries again by itself at "
     "its next run, or once the check passes. Nothing is wrong unless it stays held for days."),
    ("Report only", "A job that lists what it would do and changes nothing. It changes things only after you tick "
     "its box on Settings → Schedule (a red confirm page first). Next to a command, the same thing is called a dry "
     "run. To stop every job and button at once, see Pause all changes."),
    ("Pause all changes", "One switch on Settings → General that stops every writer at once. While it is on, nothing is "
     "changed, sent or deleted in your apps by Optimizearr: jobs run as reports, the upgrade search waits, and buttons that "
     "change things are refused, except Skip in upgrade search. Alerts and checks that only read still run, and so does "
     "Interactive Search, which asks your indexers when you press it. Radarr, Sonarr and your download clients go on with "
     "what they do by themselves. Each job keeps its own setting. The config file and the logs call it report only."),
    ("Buttons (… asks first)", "A button whose name ends in … shows what it will do on the next page (a preview) "
     "and asks first. A button without … acts at once: Search now, Rescan files, Grab now, Skip 30 days. They "
     "delete nothing themselves, but after a search Radarr/Sonarr may download a better copy that replaces your file. A gray button is off. The line at the top of the page says why (most often: the page "
     "has no password yet, and these buttons reach Radarr and Sonarr)."),
    ("Upgrade search states", "Searching: it is searching now. Between runs: the last round finished and it starts "
     "again by itself at the time shown. Quiet hours: it goes on by itself when they end. Limit reached: it has used "
     "its searches for the hour or the day and goes on as older ones age out. Waiting on a safety check: a check "
     "says wait (the page names it) and the search goes on when it clears. Paused: the nightly config check is "
     "running, a plan is being applied, or the settings file has an error. Held: the config check failed, so the "
     "search waits until it passes. Finishing its batch: a stop was asked for (by you, or for the nightly config "
     "check) and the current batch ends first. Stopped on an error: the last run hit an error, the page says "
     "which, and it starts again after the next config check passes. Stopped by you: you pressed Stop upgrade "
     "search. It starts again after the next nightly config check passes. Off: turn it on under Settings → Schedule."),
    ("Library", "One Radarr or Sonarr app, for example radarr or radarr-4k."),
    ("Connection (static or local)", "How Optimizearr finds Radarr and Sonarr. Static: a fixed list, each library's address "
     "and key typed in (anywhere). Local (Unraid): it reads each app's address and key from its appdata folder, can "
     "find new libraries, and reads the cache, mover and parity for the upgrade search's safety checks. Set it on "
     "Settings → General → Connection."),
    ("Language guards", "Formats that keep a library from grabbing a release in the wrong language (dubbed only, "
     "foreign only, not the original language). A Managed library gets them with its ladder. A library set to "
     "Language guards only gets just these and keeps its own formats."),
    ("Read only and Managed (library type)", "Whether this tool may change a library's formats and scores. Read "
     "only: never changed by plan and Apply. Reports still read it. The page's one-title buttons still work: Search, "
     "Grab, Rescan files, Remove…, Replace file…, Delete this copy… and the Apps fixes. So you can still delete a file "
     "there yourself (a button ending in … asks first). Managed: its formats and scores follow the ladder after you apply a plan. Language "
     "guards only: the library keeps its own formats. Only the language guards are added. Managed (4K) and Managed "
     "(anime): the library keeps its own formats and profiles. TRaSH's 2160p or anime formats are added and scored "
     "(the 4K and anime packs). Managed, own ladder: a kids or cartoon ladder of its own, set in the config file. (In "
     "the config file: protect, tiered, addon, addon with \"pack\": \"uhd\" or \"anime\", and ladder.)"),
    ("Release-group rank", "How good a release group's encodes are. Higher ranks score more, so Radarr/Sonarr "
     "prefers and upgrades to them. x265 ranks are for HEVC files, x264 ranks for AVC. The format names in Radarr/Sonarr "
     "(x264 Tier 1, x265 Prof) keep their old word."),
    ("Ladder", "This tool's ranking of release groups and encoders, best first. For each rank it builds a custom "
     "format in Radarr/Sonarr, worth more points the better the group, so Radarr/Sonarr picks the better release and "
     "upgrades to it later. The movie ladder is for movies (standard in the config file). The tv ladder also ranks "
     "MeGusta's episode encodes."),
    ("x265 and x264 (HEVC and AVC)", "Two video codecs. x265 (HEVC) files are usually about half the size of x264 "
     "(AVC) files at the same quality, which is why this tool prefers good x265 encodes by default."),
    ("Custom format and score", "A custom format is a rule in Radarr/Sonarr that matches release names (a group, a "
     "codec, a language). Each one adds points to a profile's score. Radarr/Sonarr grabs and upgrades to the release with "
     "the higher score."),
    ("Cutoff", "The quality at which Radarr/Sonarr stops upgrading a title for its quality. Below it, the title is on "
     "Radarr/Sonarr's Cutoff unmet list. That list looks at the quality only: a file with a low score isn't on it. The score "
     "where upgrades stop has a name of its own: Upgrade until score (cutoff score before 1.3.0)."),
    # review 6 (F1-14): the quality cutoff only; Organize's count is the score cutoff, said there by name
    ("Below your quality", "What Trends calls Radarr/Sonarr's Cutoff unmet: titles whose file is still below the quality "
     "cutoff the profile wants. Radarr/Sonarr keeps looking for an upgrade to them. The Ladder counts something else: "
     "files below their upgrade until score."),
    ("Min score, Upgrade until score, Min upgrade step", "A quality profile's three score settings, in Radarr/Sonarr: "
     "Minimum Custom Format Score (a release scoring less is never grabbed), Upgrade Until Custom Format Score (Radarr/Sonarr "
     "stops upgrading once a file scores this much) and Minimum Custom Format Score Increment (an upgrade must beat "
     "the file by at least this much)."),
    ("Mis-scored file", "A file whose score in Radarr/Sonarr differs from what its name should score now, usually because "
     "the name lacks the codec or the release group."),
    ("Legacy import (LEGACY264, LEGACY265)", "A label Optimizearr gives a file in place of a release group, so "
     "the file scores as the kind of file it is. LEGACY264 and LEGACY265: the file had no release group when it was "
     "labeled (an old import, or one renamed by hand), or its group was really a piece of the episode title. The "
     "number says its codec (x264 or x265). LEGACY264HQ: an x264 file big enough for its run time to count as a "
     "Large x264 file, so no other x264 copy replaces it. LEGACY264LO: an x264 file small for its run time "
     "(an old one, or a big one whose bitrate is low). "
     "LEGACYREPLACE: an old file with a problem a new copy would fix (its audio starts in, or is only in, a language "
     "you don't want, or it is far smaller than your other LEGACY265 files, or a dubbed or unsubtitled file whose "
     "release group was real, once you turn that on), given a low score on purpose from To fix so the upgrade search "
     "replaces it. Its name is kept when a file is renamed. Otherwise nothing is wrong with these files: the label "
     "only sets their score. To fix → Legacy files with a known group lists the group some of them really came from."),
    ("Low quality (LQ)", "Release groups whose encodes are known to be poor. LQ, blocked scores −10,000, so Radarr/Sonarr "
     "never grabs them. LQ, last resort scores just below zero, so Radarr/Sonarr takes one only when nothing better is out."),
    ("Upgrade search", "A slow, steady search, a few titles per hour, paced to lower the risk of an indexer limit or ban. It looks "
     "for four kinds: missing titles, x264 files that could be x265, files scoring below the best rank their profile "
     "allows, and titles whose cutoff is unmet (Radarr/Sonarr's own Cutoff unmet list). Three fix kinds (wrong audio "
     "language, 4K HDR, broken files) are off until you set a daily limit for them. It pauses while a safety check says "
     "no. In logs and the config file: sweep."),
    ("Lanes", "The upgrade search splits its daily searches into kinds, each with its own share. Four upgrade kinds "
     "look for a better copy of a file that is fine: x264 files, x265 files well below their profile's best rank, "
     "Radarr/Sonarr's cutoff-unmet list and its missing list. Your own scores looks for files that score under a number "
     "you set, in libraries that keep their own custom formats. Three fix kinds look for a copy without a problem a report "
     "found: a wrong audio language the file's name shows, a 4K file with poor HDR, and a broken file. The fix kinds "
     "and Your own scores are off (0) until you set a daily limit for them. All of them only search."),
    ("Safety checks", "Things that pause the upgrade search: too many downloads queued, and on Unraid the "
     "cache pool filling up or the mover or a parity check running, or a disabled array disk (with fixed addresses, the static connection, "
     "those three don't run. The queue, free space, health, indexer and cap checks do). Each shows OK, says wait "
     "(it is why the search waits now), not used here, or couldn't check. In logs and the config file: guards."),
    ("Mover and parity", "Unraid's mover moves new files from the fast cache to the array (they leave the cache "
     "once they are there). A parity check reads every disk. Both make the server slow, so the upgrade search waits for them."),
    ("Config check", "Checks that the custom formats and scores in Radarr/Sonarr match what this tool set "
     "up, and that its sample release names score as expected. Runs nightly and right after each Apply. In logs "
     "and the config file: verify."),
    ("Edits in Radarr or Sonarr", "A format, score or profile was edited in Radarr/Sonarr since the last apply. The "
     "next plan shows how to put it back, or you keep the edit. In logs and the config file: drift."),
    ("Stage", "Add a change to the list on Changes instead of sending it to Radarr/Sonarr. Nothing changes until you run "
     "the plan, read it and press Apply. Unstage takes one back. Discard staged changes… drops them all."),
    ("Decision", "One of the tool's optional choices (decisions in the config file), set on Changes with the "
     "Decision row and applied like any staged change. Not the same as Settings → Rules, which hold the queue "
     "cleaning and Leaving Soon rules."),
    ("Plan and Apply", "A plan lists every change this tool would make in Radarr/Sonarr. Nothing is changed until you "
     "press Apply on it (Changes to apply). A backup is taken first."),
    ("Keep this copy and Efficient (two styles)", "Keep this copy: never replace the file you have. "
     "Efficient: prefer a smaller file for this title. They live in the overlay file, one list per library, or in "
     "the profile you set in Radarr or Sonarr (on Radarr from 1.1.1, when the library's styles list them). "
     "The list only adds: a title Radarr or Sonarr already holds in Keep or Efficient stays there when the list "
     "doesn't name it. To move one back, set its profile in Radarr or Sonarr, or list it under `Standard` in the "
     "overlay file. A movie named in Keep or Efficient goes there even when its file would take it to Lossless."),
    ("Overlay", "The file (overlay.json) with your list of titles for each style, such as Keep and Efficient. Staged "
     "changes are added to it. Radarr and Sonarr never see it directly."),
    ("Styles (Standard, Efficient, Lossless, Keep)", "What you pick for a title: how its files are chosen. Standard is "
     "the library's own ladder. In Radarr and Sonarr each other style is a copy of the quality profile. Efficient "
     "prefers smaller files, Lossless keeps big audio tracks until a top x265 rank turns up, and Keep never replaces "
     "what you have. You can add styles of your own. Before 1.3.0 the pages also called them variants or per-title copies."),
    ("Lossless audio", "TrueHD, DTS-HD MA and FLAC tracks: the studio's audio, bit for bit, and large. The Lossless "
     "style keeps them. The default ranks prefer smaller files."),
    ("TRaSH Guides", "A popular community set of custom formats and scores. TRaSH compare (Ladder → Other guides) compares its lists with "
     "this tool's. Nothing is copied from the network."),
    ("Skip in upgrade search", "Rest one title in the upgrade search for 7, 30 or 90 days or for good. "
     "Only this tool's own search state changes. Stop skipping ends it (the upgrade search may then pick it again)."),
    (LOOPS_NAME, "Titles Radarr/Sonarr replaced with a lower-scoring copy, or swapped back and forth again and again: two "
     "formats keep outscoring each other, or a release keeps coming back under a new name. They are on To fix with a "
     "search and Skip in upgrade search, and their chain of grabs is on Upgrades. Not the same as Grab loops on Queue: "
     "a download grabbed again and again that never imports."),
    ("Keep this copy and Hold out (Leaving Soon)", "Keep this copy takes a title off Leaving Soon for good: it is "
     "staged on Changes and stays once you Apply it. Hold out (this run only) is what a library with no Keep profile "
     "shows: the title leaves the list for now and can come back at the next run."),
    ("Hide", "Takes a row off To fix for 30 days or for good, one row at a time or every ticked row of a section. "
     "Nothing else changes. A row that sums up several things (edits, files, tags, torrents) comes back when something "
     "new joins it. Hidden above the list brings a row back."),
    ("Filed as fine", "Titles To fix looked at and left alone on purpose, each with its reason (a short-runtime "
     "season, an old low-bitrate file, a change Optimizearr made itself). They are not counted as problems."),
    ("Group row (See the N titles)", "One finding that shows up in several places (the episodes of a season, "
     "a library's titles, one setting changed in several libraries) is one row, counted once. See the N titles "
     "opens the rows under it, each with its own buttons and tick box."),
    ("No seeds (Interactive Search)", "A torrent the indexer reports with no seeders will likely stall, so its row "
     "is dimmed and marked no seeds (1-2 seeders: few seeds). A ? means the indexer did not say, which is not the "
     "same as none. Grab anyway… asks first."),
    ("Saves this card only", "On a Settings tab with several cards, each card is its own form: its Save sends that "
     "card's fields and leaves every other card as saved. Edits typed into another card and not saved are not kept."),
    ("Problems, suggestions, storage ideas", "The three tabs on To fix. Problems are wrong now and count on the "
     "sidebar badge. Suggestions are worth a look. Storage ideas are ways to get disk space back."),
    ("Strike", "One failed check on a stuck or stalled download. After the number of strikes the queue rules allow "
     "(3 by default), it may be removed, and only when removals are on."),
    ("Cross-seed", "Another torrent sharing the same files, often on a second tracker. Removing one never deletes "
     "the files the other still seeds."),
    ("Private trackers", "Torrent sites that track your upload ratio. Removing a torrent from the client can hurt "
     "it, so their downloads are only taken off Radarr/Sonarr's queue when you list them in the queue rules."),
    ("Quarantine", "Moves a file aside into a dated folder in the same share instead of deleting it. You empty "
     "expired folders yourself, on a confirm page."),
    ("Leaving Soon", "A collection in your media server of titles your rules say nobody watches. After the grace "
     "period the plan offers to unmonitor them, and you apply it or stage Keep this copy. Nothing is deleted unless "
     "you turn Delete on and then delete each title yourself, behind a confirm page."),
    ("Grace period", "The days a title stays on Leaving Soon before anything is offered."),
    ("Apps", "Every Radarr, Sonarr, Lidarr and Prowlarr this tool reads: health, version and risky settings."),
    ("Activity log and backups", "Every change this tool makes is logged with what was there before, so it can be "
     "undone. Before each Apply, a snapshot of each app's settings is saved. Undo an apply (on Changes) puts it "
     "back. Config backups (Settings → General) are copies of this tool's own config file."),
    ("x265 share", "How many of a library's files are x265 (HEVC), the smaller format, as a share of all its files. "
     "It rises as the upgrade search replaces x264 files."),
    ("Last night", "What ran and changed between 20:00 and 08:00: the button on Status and the Last night filter on the "
     "Activity log show it."),
    ("Interactive Search", "Radarr/Sonarr's own list of every release its indexers have for one title, with its score "
     "and why it would or wouldn't grab each. Opening it searches the indexers once. Nothing is grabbed until you "
     "press Grab on a release."),
    ("Delay profile", "An app setting that holds a new release back for a while (minutes or hours) so a better one "
     "can turn up first. The Queue lists downloads waiting on one. Grab now sends one at once."),
    ("Remove Failed", "An app setting (Settings → Download Clients) that deletes a failed download's files from the "
     "download client. A blocklisted download counts as failed, so this tool never blocklists a Usenet download, and "
     "blocklists a shared (cross-seeded) torrent only when Remove Failed is known to be off."),
    ("Staged changes", "Changes you staged and haven't applied yet. Nothing in Radarr and Sonarr changes until you plan "
     "and Apply them on Changes, or you discard them. They are kept in /config/pending (instances.json, "
     "rank-moves.json, overlay.json)."),
    ("State database", "One SQLite file in the state folder (optimizearr.db). It holds Find's title index and "
     "nothing else: every page and every Undo reads the log files themselves. Nothing is lost without it, and Find builds it "
     "again. Keep /config on a local disk, not a network share."),
    ("Optional", "A Setup step any server may skip, such as phone alerts. It has no number and isn't counted in "
     "\"N of M steps done\". It is listed in its own fold."),
    ("Not needed here", "A Setup step this server doesn't need, such as private trackers with no torrent client, or "
     "the naming fix while no library is Managed. It isn't counted in \"N of M steps done\". It is listed in its own "
     "fold."),
    ("Your formats and the ladder", "A read-only page, linked from Setup, that shows for each library what the next "
     "plan does with every custom format it already has: kept, replaced, renamed, held or deleted. It also shows what "
     "the ladder adds and which profiles get Upgrades Allowed. Each row links to the control that changes it."),
    ("Room for your own formats", "On Profiles: how many points your own custom formats may add together in a "
     "Managed library (about 20 on Radarr and 40 on Sonarr), which formats use it, and a warning when they go past "
     "it. A format you chose to keep is only noted. One made for a few titles isn't counted. Read only."),
    ("Wanted", "Radarr and Sonarr's missing and cutoff-unmet lists and the coming 14 days, read on request."),
    ("Naming fix", "A library's file names must carry the codec and the release group, or this tool can't tell what "
     "a file is and scores it wrong. The Naming fix (on Mis-scored files) sets Radarr/Sonarr's naming format, renames one "
     "pilot title for you to check in your media server, then renames the rest in batches. Each step asks first."),
    ("Quality profile", "An app setting that says which qualities (1080p Blu-ray, 2160p WEB…) a title may have, which "
     "one it stops upgrading at (the cutoff) and which custom-format scores count. A library's titles each use one."),
    ("Remux", "A copy of a disc's video and audio put into a new file without re-encoding: the full quality of the "
     "disc and a very large file. Compare an encode, which is re-compressed to be smaller."),
    ("Writers", "The jobs that change something (formats, names, searches, tags) rather than only read. They are "
     "grouped under Writers on Settings → Schedule, all off until you turn each one on yourself."),
    ("Dictionarry", "A community database of custom formats and quality profiles, like TRaSH's. This tool reads it "
     "(Templates, Tasks and logs: Dictionarry compare) and never copies anything in without you staging it."),
    ("Recommendation", "A card on Apps → Recommendations: another tool you run that does one of Optimizearr's jobs "
     "too, so the two can cause each other's warnings. It says what turning that part off would change, and how, in "
     "that app. Only a suggestion: Optimizearr never changes another app. This is mine, stop telling me hides it."),
    ("Your own rank", "A rank you make on the Ladder, under Your own ranks: release groups you pick, at a score you pick, in one "
     "library. After plan and Apply it is one custom format, Your rank: NAME. Its groups leave the ranks they had in "
     "that library. If you remove the rank later, they stay on no rank until you move them back."),
    ("Level (on the Ladder)", "Ranks that share one score. They share a row on the Ladder, and none of them replaces "
     "another."),
    ("Stop line", "The line across the Ladder where upgrades stop, a profile's upgrade until score. Once a file "
     "has the quality its profile asks for, nothing replaces it on a rank at or above the line. Move line picks the rank to stop at."),
    ("Zone", "One of the Ladder's four parts: Kept, Replaced when better shows up, Only when nothing else is on offer, "
     "and Never grabbed. A rank's score, the stop line and the minimum score decide which one it is in."),
    ("Organize", "The old Organize page, part of the Ladder since 1.1.2: one library's whole ladder by score "
     "(this tool's ranks, your legacy labels, your own ranks and the upgrade until score), with the files on each. Each move is "
     "staged on Changes."),
    ("Hardlink", "A second name for the same file on disk, so the same bytes are not stored twice. When Radarr/Sonarr "
     "imports a finished download it hardlinks it into your library, so a torrent keeps seeding while the library copy "
     "exists without double the space. It only works inside one file system, so Radarr/Sonarr containers should mount the "
     "media share as one bind."),
)


def gloss_id(term):
    """a glossary term's id: 'Upgrade search (sweep)' -> 'upgrade-search'"""
    head = re.split(r"[(,]", str(term))[0].strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", head).strip("-") or "term"


GLOSSARY_IDS = {gloss_id(t) for t, _ in GLOSSARY}


# 8.3: the labels Optimizearr itself gives a file with no usable release group (arrtool label-files).
# Shown with a neutral "legacy import" tag that links its Help entry
LEGACY_GROUPS = ("LEGACY264", "LEGACY265", "LEGACY264HQ", "LEGACY264LO", "LEGACYREPLACE")
LEGACY_RX = re.compile(r"(?<![A-Za-z0-9])LEGACY(?:26[45](?:HQ|LO)?|REPLACE)(?![A-Za-z0-9])", re.I)


def is_legacy_group(name):
    return str(name or "").strip().upper() in LEGACY_GROUPS


def legacy_tag():
    """the neutral tag next to a LEGACY group name: what it is, on hover and on Help"""
    return (" <a class='pill p-mut lgtag' href='/help#legacy-import' title='A label Optimizearr gave this file "
            "in place of a release group: it only sets the score. Help explains it.'>legacy import</a>")


def group_html(name, empty="-"):
    """a release group's name for a table cell, with the legacy import tag on Optimizearr's own labels"""
    g = str(name or "").strip()
    if not g:
        return _e(empty)
    return _e(g) + (legacy_tag() if is_legacy_group(g) else "")


def gloss_link(word, gid, title=""):
    """a jargon word linked to its Help entry (dotted underline, its meaning on hover)"""
    if gid not in GLOSSARY_IDS:
        return _e(word)
    t = title or dict((gloss_id(k), v) for k, v in GLOSSARY).get(gid, "")
    return f"<a class=gl href='/help#{_e(gid)}' title='{_e(t[:200])}'>{_e(word)}</a>"


def help_index():
    """Help's in-page index: one chip per letter A to Z (LY40). C27 (1.0.8): a letter with words links to its heading
    (g-<letter>) and the first word under it is the link's title; a letter with none is a grayed chip, not a link"""
    seen = {}
    for t, _ in glossary_az():
        k = t[:1].upper()
        if k.isalpha() and k not in seen:
            seen[k] = gloss_id(t)
    chips = []
    for k in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if k in seen:
            chips.append(f"<a class=chip href='#g-{k.lower()}' title='from {_e(seen[k])}'>{k}</a>")
        else:
            chips.append(f"<span class='chip chipoff' aria-hidden=true>{k}</span>")
    return "<div class='chips gaz' role=navigation aria-label='Words by letter'>" + "".join(chips) + "</div>"


def glossary_html():
    """C27 (1.0.8): Help's words A to Z under a heading per letter, each group ending in a way back to the letters"""
    groups = {}
    for t, d in glossary_az():
        k = t[:1].upper() if t[:1].isalpha() else "#"
        groups.setdefault(k, []).append((t, d))
    out = []
    for k in sorted(groups):
        out.append(f"<h3 class=glet id='g-{_e(k.lower())}'>{_e(k)}</h3><dl class=gloss>"
                   + "".join(f"<dt id='{_e(gloss_id(t))}'>{_e(t)}</dt><dd>{_e(d)}</dd>" for t, d in groups[k])
                   + "</dl><p class=gtop><a href='#words'>↑ Letters A–Z</a></p>")
    return "".join(out)


def glossary_az():  # the glossary as Help lists it: A–Z, case ignored
    return sorted(GLOSSARY, key=lambda x: x[0].lower())


