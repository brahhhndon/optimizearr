# ---- Changes after a good Apply: the next Setup step the applied card names, and the config check's words
def setup_next_step(st):
    """the first open Setup step in Setup's order as (title, page); () when every needed step is done"""
    na = (st or {}).get("setup_na") or {}
    for x in (st or {}).get("checklist") or []:
        if isinstance(x, (list, tuple)) and len(x) >= 2 and x[0] not in na and x[0] not in SETUP_OPTIONAL and \
                not x[1]:
            return SETUP_STEPS.get(x[0], (str(x[0]),))[0], SETUP_STEP_PAGE.get(x[0], "/setup")
    return ()


def verify_why(summary):
    """a failed config check's reason without arrtool's "VERIFY FAILED - the sweep is locked. Why:" lead"""
    s = str(summary or "")
    m = re.search(r"\bWhy:\s*(.+)", s)
    return m.group(1) if m else "" if s.upper().startswith("VERIFY") else s


BACKUP_WRITTEN_RX = re.compile(r"^backup written to (\S{1,400})\s*\Z")


def apply_backup_from(lines):
    """the pre-apply backup an apply run printed ("backup written to <folder>"): its folder name, or None"""
    for ln in lines or []:
        m = BACKUP_WRITTEN_RX.match(str(ln).strip())
        if m:
            name = os.path.basename(m.group(1).rstrip("/"))
            if BACKUP_DIR_RX.match(name) and name.startswith("pre-apply-"):
                return name
    return None


def apply_card(ap, nxt=None, libs=None):
    """the all-clear card after a good Apply whose config check passed, else "". nxt: Setup's next step as (title,
    page), () when setup is done, None when not known (a link to Setup); libs: the libraries the plan wrote to"""
    ok = ap.get("rc") == 0 and ap.get("verify_rc") == 0 and not ap.get("promote_error") and \
        not (ap.get("running") or ap.get("queued"))
    rb = ap.get("rolled_back") if isinstance(ap.get("rolled_back"), dict) else None
    if not ok or not ap.get("at") or rb or apply_part1(ap) or check_failed_after(ap.get("verify_job"), ap.get("at")):
        return ""                       # S05-06: a newer config check that failed outranks this Apply's own
    libs = [str(x) for x in libs or []]
    where = (" in " + _e(", ".join(libs[:-1]) + " and " + libs[-1] if len(libs) > 1 else libs[0])) if libs else ""
    # who pressed it and from where stay in the service log and the Activity log, not on the card
    # the summary card pattern: one fact a line, the amber note apart, then the Undo line, then the buttons
    facts = [f"Applied {_when(ap['at'])} and checked: the formats and scores are live{where}.",
             "The config check passed.", "No file was touched."]
    if ap.get("promoted"):
        facts.append(_e(promoted_words(ap["promoted"])))
    line = "<ul class=sc-facts>" + "".join(f"<li>{f}</li>" for f in facts) + "</ul>"
    if nxt:
        btn = f"<a class='btn small nav' href='{_e(nxt[1])}'>Next: {_e(nxt[0])} →</a>"
    elif nxt == ():
        btn = "Setup is done: <a href='/'>Status</a> shows how it is going."
    else:
        btn = "<a class='btn small nav' href='/setup'>Next: Setup's next step →</a>"
    bk = str(ap.get("backup") or "")
    undo = (f"<p class=sc-quiet>Undo: Restore… on <a href='/backups?show={_e(bk)}#b-{_e(bk)}'>Undo an apply</a> (backup "
            f"<code>{_e(bk)}</code>), one library at a time.</p>" if BACKUP_DIR_RX.match(bk) else "") + \
        apply_undo_line(ap, libs)
    if ap.get("config_changed"):
        # the check vouched for the settings as they were: the upgrade search waits until one passes again
        vj = ap.get("verify_job") if isinstance(ap.get("verify_job"), dict) else {}
        again = run_now_cell("verify", vj, "/changes", "Check config again", "small") or \
            "<a class='btn small nav' href='/system/tasks#job-verify'>Check config again →</a>"
        line += ("<p class=sc-warn>The settings changed since that check, so the upgrade search waits for the next "
                 "one.</p>")
        btn = again + " " + btn
    return (f"<div class='allclear sc' role=status>{_ALLCLEAR_TICK}<div><b class=ach>Applied and checked</b>"
            f"{line}{undo}<p class=sc-actions>{btn}</p></div></div>")


def apply_where_words(ap):
    """which libraries a stopped Apply did, in a sentence each; "" when it doesn't say"""
    w = (ap or {}).get("where")
    if not isinstance(w, dict) or not w:
        return ""
    if not w.get("at"):                        # cut off before a library was begun, or its log doesn't tell which
        return cut_apply_words(w) + "."
    done, left, how = _strs(w.get("done")), _strs(w.get("left")), str(w.get("how"))
    said = ("its check failed" if how == "failed its check" else
            "its changes were sent, but it couldn't be read back" if how == "sent, not checked" else
            "it couldn't be read back" if how == "not checked" else "part way")
    return (f"It stopped at {w['at']} ({said}). "
            + (f"Done and checked: {', '.join(done)}. " if done else "")
            + (f"Not touched: {', '.join(left)}." if left else "No other library was left to do.")).strip()


def older_backup_html(older):
    """C1-8: {library: {"backup", "at", "what"}}: the run before this one didn't finish there, so this run's own backup
    holds that library half written. The older backup is named, with its own Restore…"""
    return "".join(
        f"<p class=sc-quiet>{_e(n)}: the {_e(str(u.get('what') or 'Apply'))} before this one ({_when(u.get('at'))}) didn't "
        f"finish, so this run's backup holds {_e(n)} part way. As it was before both: {_e(u['backup'])} "
        f"{restore_button(u['backup'], n)}</p>"
        for n, u in (older.items() if isinstance(older, dict) else ())
        if isinstance(u, dict) and BACKUP_DIR_RX.match(str(u.get("backup") or "")))


def apply_undo_line(ap, libs=None):
    """1.1.2 (decision 13 of 2026-12-21): "Undo this Apply…" on the Apply's card and result: Restore… of the backup
    that Apply took first, a button a library it changed (the Restore gate's own form: its first press shows the dry
    run on its danger confirm), and the Undo list. "" while it runs or when it named no backup"""
    bk = str((ap or {}).get("backup") or "")
    if not BACKUP_DIR_RX.match(bk) or (ap or {}).get("running") or (ap or {}).get("queued"):
        return ""
    btns = undo_apply_buttons(bk, libs)
    q = urllib.parse.quote(bk)
    if not btns:
        btns = f"<a class='btn small' href='/backups?show={_e(q)}#b-{_e(q)}'>Undo this Apply…</a>"
    return (f"<p class='sc-actions undoap'>{btns} <span class=mut>each shows what goes back first, then asks</span>"
            "<span class=dsep> · </span><a class=nw href='/undo'>Every undo →</a></p>"
            + older_backup_html((ap or {}).get("older")))


def _apply_changed_words(m):
    return f"Nothing was applied: {m.group(1).strip()} was edited after this plan was made. Run plan again."


def apply_checks_failed(summary):
    """Apply wrote its changes, then a check after them failed (POST-APPLY CHECKS FAILED): not a refused write"""
    return bool(re.match(r"(?:STOP:\s*)?POST-APPLY CHECKS FAILED", str(summary or "").strip()))


def _apply_check_items(text):
    """the things a check after Apply found, one each, from what follows "POST-APPLY CHECKS FAILED:" """
    return [x.strip().lstrip("- ").strip() for x in str(text or "").split(";") if x.strip().lstrip("- ").strip()]


def apply_check_items(summary):
    """the things a check after Apply found (POST-APPLY CHECKS FAILED), one each: [] when it names none"""
    m = re.match(r"(?:STOP:\s*)?POST-APPLY CHECKS FAILED:?\s*(.*)", str(summary or "").strip(), re.S)
    return _apply_check_items(m.group(1)) if m else []


def _apply_checks_words(m):
    items = _apply_check_items(m.group(1))
    return (f"Applied, but a check after it found {plural(len(items), 'thing')}" if items else
            "Applied, but a check after it failed") + (": " + "; ".join(items) if items else "") + \
        ". Run plan again to see whether they're still there."


def _apply_blocked_words(m):
    return "Nothing was applied: " + m.group(1).strip().rstrip(".") + "."


# apply's "this plan was made with a different …": which part, in the page's words
PLAN_PART_WORDS = {"tool": "Optimizearr was updated", "rank data": "the rank data changed",
                   "config": "the settings changed", "overlay": "the style lists changed",
                   "config or overlay": "the settings or the style lists changed"}


# the last line apply printed, by what it says, in words (first match wins; the line itself stays in the fold under
# "What Apply printed"). The page's own refusals ("refused: ...") already read as sentences
APPLY_KEPT_RX = re.compile(r"(?:STOP:\s*)?APPLY OK: invariants hold, and a re-plan only deletes (.+?), which the app kept\..*", re.S)
APPLY_OK_RX = re.compile(r"(?:STOP:\s*)?APPLY OK(?! \(part 1 of 2\b)\b")
APPLY_LEFT_RX = re.compile(r"(?:STOP:\s*)?APPLY OK\b.*? Left out: (.+)\. Next: ", re.S)      # 168e: apply_left_out's sentence
APPLY_WORDS = (
    (re.compile(r"(?:STOP:\s*)?APPLY OK \(part 1 of 2\b"), f"{PART1_DONE}. {PART1_NEXT}"),
    (APPLY_KEPT_RX, lambda m: f"Every change was made and read back, but the app didn't delete {m.group(1)}. Until you take it off "
                              "the library's delete_profiles in the config file, or change what uses it, the config check fails."),
    (APPLY_OK_RX,
     "Every change was made and read back, and a fresh plan finds nothing left to change."),
    (re.compile(r"(?:STOP:\s*)?this plan was made with a different (tool|rank data|config or overlay|config|overlay)(?= \(|\.)(.*?)\."
                r" Run plan again"), lambda m: "Nothing was applied: " + PLAN_PART_WORDS[m.group(1)]
     + (f" ({m.group(2).strip(' ()').replace('->', '→')})" if m.group(2).strip(" ()") else "")
     + " after this plan was made. Press Run plan again, read it, then Apply."),
    (re.compile(r"(?:STOP:\s*)?this plan was made with a different tool/data/config/overlay"),
     "Nothing was applied: the settings or the rank data changed after this plan was made. Press Run plan again, "
     "read it, then Apply."),
    (re.compile(r"(?:STOP:\s*)?(\S.*?) changed since the plan was made"), _apply_changed_words),
    (re.compile(r"(?:STOP:\s*)?BLOCKED before any write:\s*(.*?)(?:\s*Nothing was applied\.)?\Z", re.S),
     _apply_blocked_words),
    (re.compile(r"(?:STOP:\s*)?POST-APPLY CHECKS FAILED:?\s*(.*)", re.S), _apply_checks_words),
    (re.compile(r"(?:STOP:\s*)?ended by SIGTERM before anything was written"),
     "Nothing was applied: it was stopped before the first change."),
    (re.compile(r"refused: the upgrade search is running\b"),
     "Nothing was applied: the upgrade search was in the middle of a batch. Press Apply\u2026 again: it pauses the "
     "search first."),
    (re.compile(r"refused:\s*(.*)", re.S), lambda m: "Nothing was applied: " + m.group(1).strip()),
)


def apply_words(summary):
    """the last Apply's printed last line as a sentence. A line this table doesn't know goes through summary_text, so
    it is never invented"""
    t = str(summary or "").strip()
    for rx, words in APPLY_WORDS:
        m = rx.match(t)
        if m:
            left = APPLY_LEFT_RX.match(t)
            return (words(m) if callable(words) else words) + (f" Left out: {left.group(1)}." if left else "")
    return summary_text(t)


APPLY_STEPS = ("backups", "write", "check what was written", "config check")
PLAN_STEPS = ("read Radarr and Sonarr", "work out the changes", "write the plan file")
REFRESH_EVERY = 5           # seconds: Changes looks again while a plan or an Apply runs (with script off)
# 1.1.1 (item 43): true both ways: with script the page reloads once the job is done; without, it refreshes every
# REFRESH_EVERY s until then
RELOADS_WHEN_DONE = "this page reloads when it is done"


def apply_busy_words(ap):
    """the one line for an Apply that runs or waits; 1.1.3: one waiting for the upgrade search to pause says so"""
    return (f"Apply runs once the upgrade search pauses: {RELOADS_WHEN_DONE}." if ap.get("waits_search")
            else f"Apply is running: {RELOADS_WHEN_DONE}.")


def job_running_html(what, steps, started=None, queued=False, extra=""):
    """a job that is working, not a warning: a CSS spinner (still under prefers-reduced-motion), the bold line, its
    steps as a muted list, and when it started"""
    when = (f"waiting to start · {RELOADS_WHEN_DONE}" if queued else
            (f"started {when_text(started)} · " if started else "") + RELOADS_WHEN_DONE)
    return (f"<div class=running role=status><span class=spin aria-hidden=true></span><div><p><b>{_e(what)}</b></p>"
            f"<p class='mut runsteps'>{' → '.join(_e(x) for x in steps)}</p><p class=mut>{when}</p>{extra}"
            "</div></div>")


def after_activity_html(rows, after="the Apply"):
    """1.1.2 (62): what still runs after an Apply or a plan, so a wait reads as progress: "Still running after the
    Apply: Library audit of bravo (running, started 2 min ago), the Estimate". rows: Service.after_activity.
    "" when nothing runs"""
    rows = [r for r in rows or [] if isinstance(r, dict) and r.get("label")]
    if not rows:
        return ""
    items = []
    for r in rows:
        only = [str(x) for x in r.get("only") or [] if isinstance(x, str)]
        what = str(r["label"]) + (f" of {', '.join(only[:4])}" + (" …" if len(only) > 4 else "") if only else "")
        st = r.get("state")
        when = (f"running, started {when_text(r['since'])}" if st == "running" and r.get("since") else
                "running" if st == "running" else "waiting to start" if st == "queued" else "starts in a moment")
        items.append(f"<li><b>{_e(what)}</b> <span class=mut>({when})</span></li>")
    return (f"<div class='running afterrun' role=status><span class=spin aria-hidden=true></span><div><p><b>Still "
            f"running after {_e(after)}</b> <span class=mut>(only reads; one at a time, in this order)</span></p>"
            f"<ol class=alist>{''.join(items)}</ol><p class=mut>{RELOADS_WHEN_DONE}</p></div></div>")


APPLY_RUN_HEAD_RX = re.compile(r"^=====\s.*\barrtool\b.*\sapply\b")
APPLY_RUN_FAILED_RX = re.compile(r"FAILED|\bSTOP\b|\bFAIL\b|BLOCKED|refused|TIMED OUT|CRASHED|Traceback")


def apply_log_runs(lines):
    """apply.log's last lines -> (this run's lines: from the last "===== … arrtool … apply" header on; the lines of
    the runs before it, or []). The config check after an Apply writes to verify.log, not here. An earlier run's
    restore command never sits above the result of the run the page reports"""
    lines = [str(x) for x in lines or []]
    heads = [i for i, x in enumerate(lines) if APPLY_RUN_HEAD_RX.match(x.strip())]
    if not heads or heads[-1] == 0:
        return lines, []
    earlier = [x for x in lines[:heads[-1]]]
    return lines[heads[-1]:], earlier if any(x.strip() for x in earlier) else []


def earlier_apply_fold(lines):
    """the runs before the last one in apply.log, closed, under their own name: never read as this run's result"""
    if not lines:
        return ""
    n = sum(1 for x in lines if APPLY_RUN_HEAD_RX.match(x.strip()))
    failed = any(APPLY_RUN_FAILED_RX.search(x) for x in lines)
    name = ("Earlier Applies" if n > 1 else "An earlier Apply") + (" (one failed)" if failed and n > 1 else
                                                                  " (failed)" if failed else "")
    # the restore warning only where the earlier lines print one
    restore = any("restore" in x.lower() for x in lines)
    return (f"<details class=earlierapply><summary>{_e(name)}</summary><p class=mut>Printed before the Apply above, "
            "so it says nothing about it." + (
                " Its restore line would undo that later Apply too: to put an app back, use Restore… on "
                "<a href='/backups'>Undo an apply</a>, which shows what it would change first." if restore else "")
            + "</p>"
            f"<pre>{_e(chr(10).join(lines))}</pre></details>")


# the files an Apply copies into place, in the page's words
PROMOTED_WORDS = {"instances.json": "your settings file", "overlay.json": "your style lists",
                  arrtool.RANK_MOVES_FILE: "your rank moves"}


def promoted_words(names, cap=True):
    """"Your settings file is updated." for the files an Apply copied into place, or "". cap=False: "your settings
    file is updated", for the middle of a line"""
    w = list(dict.fromkeys(PROMOTED_WORDS.get(str(n), "a settings file") for n in names or []))
    if not w:
        return ""
    t = w[0] if len(w) == 1 else ", ".join(w[:-1]) + " and " + w[-1]
    t += (" is" if len(w) == 1 and "lists" not in t and "moves" not in t else " are") + " updated"
    return sentence_case(t) + "." if cap else t


def apply_part1_html(ap, libs=None):
    """1.1.3 (U3-02): step 3 after an Apply that nothing failed in and that isn't the last one: part 1 of 2, or one
    library applied while another waits for its own. Neutral, never the red of a failed check"""
    part1 = apply_part1(ap)
    head = PART1_DONE if part1 else "applied"
    facts = [f"Last Apply {_when(ap['at'])}: <span class='pill p-ok'>{_e(head.lower())}</span>",
             _e(PART1_NEXT if part1 else setup_waiting_said(ap.get("verify_summary")))]
    if part1:
        facts.append("The plan for part 2 runs by itself (it only reads). Read it above, then press Apply….")
    if ap.get("verify_rc") != 0:
        facts.append("The config check and the upgrade search wait until then.")
    if ap.get("promoted"):
        facts.append(_e(promoted_words(ap["promoted"])))
    run, earlier = apply_log_runs(ap.get("log"))
    return ("<div class=sc><ul class=sc-facts>" + "".join(f"<li>{f}</li>" for f in facts) + "</ul>"
            "<p class=sc-quiet>To put an app back as it was, <a href='/backups'>Undo an apply</a> has Restore…</p>"
            + apply_undo_line(ap, libs) + "</div>"
            + (f"<details><summary>What Apply printed, line by line (last 60)</summary><pre>"
               f"{_e(chr(10).join(run))}</pre></details>" if run else "") + earlier_apply_fold(earlier))


def render_apply_state(ap, nxt=None, lead=False, libs=None, updated=""):
    """the last Apply from the page, or the one running now. lead: its all-clear card is at the top of the page
    already, so step 3 keeps the plain line. updated (html, stale_after_update_words): an update since made its plan
    out of date, so the line says that, not "nothing left to change" and "the config check passed" (F5-7)"""
    w = ap.get("waits_search") if isinstance(ap.get("waits_search"), dict) else None
    if w:
        t1, t2 = local_dt(w.get("since")), local_dt(w.get("until"))
        return job_running_html("Waiting for the upgrade search to pause", ("search pauses",) + APPLY_STEPS, queued=True,
                                extra=f"<p class=mut>Asked at {t1:%H:%M}. If it hasn't paused by {t2:%H:%M}, "
                                      "nothing is applied.</p>" if t1 and t2 else "")
    if ap.get("running") or ap.get("queued"):
        return job_running_html("Applying the plan…", APPLY_STEPS, ap.get("started"), not ap.get("running"))
    if not ap.get("at"):
        return ""
    if updated and ap.get("rc") == 0 and not ap.get("promote_error"):
        run, earlier = apply_log_runs(ap.get("log"))
        # 1.1.2 (overnight review 5): the Apply's own result first (it went through), then why its plan is out of
        # date now, so the card says OK without opening What Apply printed
        said = ("Every change was made and read back." if APPLY_OK_RX.match(str(ap.get("summary") or "").strip())
                and not APPLY_KEPT_RX.match(str(ap.get("summary") or "").strip())
                else re.sub(r"^Apply failed:\s*", "", apply_words(ap.get("summary")), flags=re.I).strip())
        vrc = ap.get("verify_rc")
        chk = ("" if vrc is None else " The config check right after it <span class='pill p-ok'>passed</span>."
               if vrc == 0 else " The config check right after it <span class='pill p-bad'>failed</span>.")
        return (f"<div class=sc><ul class=sc-facts><li>Last Apply {_when(ap['at'])}: <span class='pill p-ok'>"
                f"applied OK</span> {_e(said if not said or said[-1] in '.!?' else said + '.')}{chk}</li>"
                f"<li>{updated}</li></ul>"
                "<p class=sc-quiet>To put an app back as it was, <a href='/backups'>Undo an apply</a> has Restore…</p>"
                + apply_undo_line(ap, libs) + "</div>" + (f"<details><summary>What Apply printed, line by line (last 60)</summary><pre>"
                            f"{_e(chr(10).join(run))}</pre></details>" if run else "") + earlier_apply_fold(earlier))
    if apply_outcome(ap) == "waiting" or apply_outcome(ap) == "ok" and apply_part1(ap):
        return apply_part1_html(ap, libs)
    ok = ap.get("rc") == 0 and ap.get("verify_rc") in (0, None) and not ap.get("promote_error")
    # the writes landed and a check after them found something: amber "applied, check found…", not red "failed"
    landed = not ok and ap.get("rc") not in (0, None) and apply_checks_failed(ap.get("summary"))
    # 1.1.2 (65): every change was made and read back; only the config check after it failed. The Apply says
    # "applied", the check line says what failed (amber when a library only didn't answer) with Check config again
    written = not ok and ap.get("rc") == 0 and not ap.get("promote_error")
    vj = ap.get("verify_job") if isinstance(ap.get("verify_job"), dict) else {}
    vpass = local_dt(vj.get("passed"))
    rechecked = written and vpass is not None and local_dt(ap.get("at")) is not None and vpass > local_dt(ap["at"])
    down = [str(x) for x in ap.get("verify_down") or [] if isinstance(x, str)] if written else []
    # failed: the plain words after the red word (not "failed Apply failed: …"); the exact line is in the fold below
    fw = None if ok or landed or written else apply_failed_words(ap)
    # part 1 of 2, or one library of two, and nothing waits any more (apply_wait_over): never "press Apply" again
    was_waiting = written and bool(setup_waiting(ap.get("verify_summary")))
    said = fw[2] + "." if fw else "Its changes were made and read back." if was_waiting else re.sub(r"^Apply failed:\s*", "", apply_words(ap.get("summary")), flags=re.I)
    # B18: each state a pill (its word, never color alone), then whole sentences: never "change.; the config
    # check" run on after a sentence that has already ended
    def stop(t):
        t = str(t or "").strip()
        return t if not t or t[-1] in ".!?:" else t + "."
    # the summary card pattern: each fact its own line (Apply, then the config check, then the files updated)
    found = apply_check_items(ap.get("summary")) if landed else []
    facts = [f"Last Apply {_when(ap['at'])}: "
             + ("<span class='pill p-warn'>applied, check found something</span> " if landed else
                f"<span class='pill {'p-ok' if ok or written else 'p-bad'}'>"
                f"{'applied' if ok or written else 'failed'}</span> ")
             # 1.0.9 item 17: what the check found, one a line (Run plan again is the button under the card)
             + (f"Applied, but a check after it found {plural(len(found), 'thing')}:<ul class=sc-sub>"
                + "".join(f"<li>{_e(stop(x))}</li>" for x in found) + "</ul>" if found else _e(stop(said)))]
    again = (run_now_cell("verify", vj, "/changes", "Check config again", "small") or
             ("<span class=mut>The config check is running again now.</span>" if vj.get("running") or vj.get("queued")
              else "<a class='btn small nav' href='/system/tasks?show=failed#jobs'>Check config again on Tasks →</a>")
             ) if written else ""
    if rechecked:
        facts.append(f"The config check <span class='pill p-ok'>passed</span> when it ran again {_when(vj['passed'])}.")
    elif down:
        facts.append(f"<span class='pill p-warn'>check not finished</span> {html.escape(applied_down_words(down), quote=False)}.")
    elif ap.get("verify_rc") is not None and not was_waiting:
        why = verify_why(ap.get("verify_summary")) if ap["verify_rc"] != 0 else ""
        facts.append(f"The config check <span class='pill {'p-ok' if ap['verify_rc'] == 0 else 'p-bad'}'>"
                     f"{'passed' if ap['verify_rc'] == 0 else 'failed'}</span>"
                     + (f": {_e(stop(why))}" if why else "."))
    if apply_where_words(ap):
        facts.append(_e(apply_where_words(ap)))
    if ap.get("promoted"):
        facts.append(_e(promoted_words(ap["promoted"])))
    if ap.get("promote_error"):
        facts.append(f"<b class=bad>{_e(stop(ap['promote_error']))}</b>")
    # the rest of the card (1.0.9 item 17), each its own block as on Applied and checked: the amber note, what to
    # read next, the Undo line, the button
    rest = ""
    rb = ap.get("rolled_back") if isinstance(ap.get("rolled_back"), dict) else None
    if (ok or was_waiting) and rb:
        # the config was rolled back after this Apply, so "live and checked" no longer holds
        rest += (f"<div class=sc-warn><p>The config changed after this Apply (rolled back to {_e(rb.get('name'))} "
                 f"{_when(rb.get('at'))}).</p><p>Run plan to see where Radarr and Sonarr and the config differ.</p></div>")
    undo = ("<p class=sc-quiet>To put an app back as it was, <a href='/backups'>Undo an apply</a> has Restore…</p>"
            + apply_undo_line(ap, libs))
    if written and not rechecked and not was_waiting:
        if down:
            app_ = " and ".join(dict.fromkeys(arr_word(n) for n in down))
            rest += (f"<div class=sc-warn><p>The changes are in {_e(app_)}. The upgrade search waits until the "
                     f"config check passes. Check that {_e(down[0] if len(down) == 1 else 'they')} "
                     f"{'is' if len(down) == 1 else 'are'} running and answering (restart the container if it hangs), "
                     "then check again.</p></div>")
        else:
            rest += ("<div class=sc-block><p>Read the <a href='/system/logs?job=verify&amp;level=error'>config check "
                     "log</a>: the changes are made, and the upgrade search waits until the check passes.</p></div>")
        rest += f"<p class=sc-actions>{again}</p>" + undo
    elif written:
        rest += undo                             # checked again since, and it passed
    elif landed:
        rest += undo + ("<div class=sc-actions>" + post_form("/changes/plan", {}, "Run plan again", "small")
                        + " <span class=mut>to see whether they're still there.</span></div>")
    elif not ok:
        # what next: the output below, the config check's log, and the arrs' own backups taken before the write
        rest += ("<div class=sc-block><p>Read what Apply printed below"
                 + (", then the <a href='/system/logs?job=verify&amp;level=error'>config check log</a>"
                    if ap.get("verify_rc") not in (0, None) else "") + ".</p></div>" + undo)
    out = ["<div class=sc><ul class=sc-facts>" + "".join(f"<li>{f}</li>" for f in facts) + f"</ul>{rest}</div>"]
    if ok and not rb and ap.get("verify_rc") == 0 and not lead:     # the goal state gets the all-clear card
        out = [apply_card(ap, nxt, libs)]
    raw = str(ap.get("summary") or "").strip()
    run, earlier = apply_log_runs(ap.get("log"))
    if run or (raw and not ok and (fw or raw != apply_words(raw))):
        out.append(f"<details{'' if ok or written else ' open'}><summary>What Apply printed, line by line (last 60)"
                   "</summary>"
                   f"<pre>{_e(chr(10).join(run or [raw]))}</pre></details>")
    out.append(earlier_apply_fold(earlier))
    return "".join(out)


def plan_applied(cs, pl):
    """the last Apply from the page applied this very plan (its plan id is the plan's time) and succeeded, and nothing
    was staged since that the plan doesn't hold: the plan is live, not out of date (read from the saved results only)"""
    ap = (cs or {}).get("apply") or {}
    if not pl.get("at") or ap.get("running") or ap.get("queued") or ap.get("rc") != 0 or ap.get("promote_error"):
        return False
    planned = pl.get("edits") or []
    return str(ap.get("plan") or "") == str(pl["at"]) and not [e for e in (cs or {}).get("edits") or []
                                                              if e not in planned]


_FP_CACHE = {}


def _file_fp(path, what):
    """(sha256 hex, data version) of one file, cached by path, size and mtime: the image's files don't change while
    the service runs, and a hand-edited tiers copy gets a new key. what: "sha" or "version". None when unreadable"""
    try:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns, what)
        if key not in _FP_CACHE:
            if what == "sha":
                _FP_CACHE[key] = arrtool.sha256_file(path)
            else:
                with open(path, encoding="utf-8") as fh:
                    v = (json.load(fh) or {}).get("version")
                _FP_CACHE[key] = v if isinstance(v, (str, int)) else None
        return _FP_CACHE[key]
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def plan_tool_moved(tool):
    """a plan file's recorded fingerprint (arrtool tool_info: sha, version, data, data_sha, data_version, rank_moves)
    against the tool and rank data running now, worked out the same way (file hashes only, no key, no subprocess)
    -> why the plan is out of date, in words, or "" (also for an old plan with no fingerprint: apply still checks)"""
    if not isinstance(tool, dict):
        return ""
    sha = tool.get("sha")
    try:
        now = arrtool.tool_sha256()
    except OSError:
        now = None
    if isinstance(sha, str) and sha and now and now[:16] != sha:
        old, new = tool.get("version"), arrtool.VERSION
        if isinstance(old, str) and old and old == new:
            # 1.1.2 (overnight review 6): a test build or rebuild keeps the version number: never "was updated to"
            # the version it already ran
            return f"Optimizearr's code changed (still version {new}) after this plan was made"
        return ("Optimizearr was updated" + (f" ({old} → {new})" if isinstance(old, str) and old != new else "")
                + " after this plan was made")
    dsha, data = tool.get("data_sha"), tool.get("data")
    if isinstance(dsha, str) and dsha and isinstance(data, str) and data:
        d_now = _file_fp(data, "sha")
        moves = tool.get("rank_moves")
        if d_now and isinstance(moves, str) and moves:
            m_now = _file_fp(moves, "sha")
            d_now = hashlib.sha256((d_now + m_now).encode()).hexdigest() if m_now else None
        if d_now and d_now[:16] != dsha:
            old, new = tool.get("data_version"), _file_fp(data, "version")
            return ("the rank data changed" + (f" (v{old} → v{new})" if old is not None and new is not None
                                               and old != new else "") + " after this plan was made")
    return ""


def check_failed_after(vj, *ats):
    """1.1.2 (S05-06): the config check's newest run ended later than every time in ats (the plan, the last Apply)
    and failed -> its time (ISO), else None. Not while it runs or waits again, and not when it passed since"""
    vj = vj if isinstance(vj, dict) else {}
    if vj.get("running") or vj.get("queued") or vj.get("rc") in (0, None) or setup_waiting(vj.get("summary")):
        return None
    last = local_dt(vj.get("last"))
    passed = local_dt(vj.get("passed"))
    if last is None or (passed is not None and passed >= last):
        return None
    for t in ats:
        d = local_dt(t)
        if d is not None and d >= last:
            return None
    return vj.get("last")


def check_state(cs, pl=None):
    """1.1.2 (S05-06, S06-07): the one reading of plan, Apply and config check that Changes' top line, its step
    strip, step 3 and the Apply card share: (tone, sentence) when the newest config check ran after this plan (and
    after the last Apply) and failed while the plan has nothing left to apply or was applied already, else None. Then
    nothing on the page may say the check passed or that there is nothing to apply: the plan is out of date"""
    cs = cs or {}
    pl = (cs.get("plan") or {}) if pl is None else pl
    ap = cs.get("apply") or {}
    if not pl.get("at") or pl.get("rc") != 0 or pl.get("running") or pl.get("queued") or \
            ap.get("running") or ap.get("queued"):
        return None
    if not (plan_applied(cs, pl) or plan_has_nothing(cs.get("plan_details"), pl)):
        return None                     # a plan with changes to apply: the check fails until Apply, as expected
    if plan_applied(cs, pl) and ap.get("verify_rc") not in (0, None):
        return None                     # the Apply's own check failed: plan_freshness's applied line says how
    vj = cs.get("verify_job") or ap.get("verify_job")
    at = check_failed_after(vj, pl.get("at"), ap.get("at"))
    if not at:
        return None
    n = (vj or {}).get("diffs")
    ago = f"{age_words(at)} ago" if age_words(at) else when_plain(at)       # plain text: the sentence is escaped
    if isinstance(n, int) and not isinstance(n, bool) and n > 0:
        return "warn", f"The config check found {plural(n, 'difference')} after this plan ({ago}): run plan again."
    return "warn", f"The config check failed after this plan ({ago}): run plan again to see what differs."


def check_after_apply_words(cs):
    """step 3's line for the last Apply while check_state holds: applied, then a later check found differences"""
    ap = (cs or {}).get("apply") or {}
    st = check_state(cs)
    if not st or not ap.get("at") or ap.get("rc") != 0:
        return ""
    return f"Applied {_when(ap['at'])}. " + _e(st[1])


# 1.1.3 (RANKS-5): the plan file holds no fingerprint of what the plan builds apart from the code's own (desired_hash
# covers arrtool's code, and Apply compares that), so the page can't say whether an update changes anything: it says
# what to press, and that an empty plan is a good end
PLAN_AFTER_UPDATE = ("Run plan again (it only reads) to see if that changes anything. Often it doesn't: then you are "
                     "done, with nothing to apply.")
PLAN_FILE_MOVED = "a settings file changed after this plan was made"          # apply_refusal's words for it


def plan_freshness(cs, pl):
    """("current" | "applied" | "stale" | "failed" | "none", headline, one line) for the Changes page: does the last
    plan hold every staged change? "applied": the page applied it, until the next plan"""
    if not pl.get("at"):
        return "none", "", ""
    if pl.get("rc") != 0:
        return "failed", "", ""
    if plan_applied(cs, pl) and pl.get("tool_moved"):
        # 1.1.1 (live check 2026-12-20): an update since this Apply (a new image, new rank data) can change formats,
        # so "live and checked" no longer holds: the config check fails until a new plan is applied
        return ("stale", "Plan is out of date:", f"{pl['tool_moved']} and applied. " + PLAN_AFTER_UPDATE)
    chk = check_state(cs, pl)
    if chk:
        return "stale", "", chk[1]
    if plan_applied(cs, pl):
        ap_ = (cs or {}).get("apply") or {}
        if apply_part1(ap_) or apply_outcome(ap_) == "waiting":
            return ("applied", "Applied:", (f"{PART1_DONE}. {PART1_NEXT}" if apply_part1(ap_) else
                                            setup_waiting_said(ap_.get("verify_summary"))) + " Run plan to go on.")
        vrc = ((cs or {}).get("apply") or {}).get("verify_rc")
        down = [str(x) for x in ((cs or {}).get("apply") or {}).get("verify_down") or [] if isinstance(x, str)]
        return ("applied", "Applied:", "this plan was applied already, so it is live now" + (
                    ". The config check passed." if vrc == 0 else
                    f". The config check couldn't reach {', '.join(down)} (not responding)." if down else
                    ". The config check failed." if vrc is not None else ".") +
                (" " + whose_waits_words((cs or {}).get("plan_details")) if whose_unproven((cs or {}).get("plan_details"))
                 else " Stage a change, then plan it."))
    if pl.get("stale"):
        if pl.get("tool_moved") and (pl.get("edits") or []) == (cs.get("edits") or []) and not pl.get("config_moved"):
            return "stale", "Plan is out of date:", f"{pl['tool_moved']}. Run plan again before you apply."
        planned = pl.get("edits") or []
        new = [e for e in cs.get("edits") or [] if e not in planned]
        gone = [e for e in planned if e not in (cs.get("edits") or [])]
        bits = ([plural(staged_count(new), "change") + " staged after this plan"] if new else []) + \
            ([plural(staged_count(gone), "change") + " taken out since"] if gone else []) + \
            (["the settings changed after this plan"] if pl.get("config_moved") else [])
        return ("stale", "Plan is out of date:",
                (", ".join(bits) or "the staged changes differ from this plan") +
                ". Run plan again. Apply waits for a " + ("plan that holds them." if new else "new plan."))
    if apply_spent(cs.get("apply"), pl):
        return ("stale", "Plan is out of date:", "the last Apply took it and didn't finish, or an app has changed since. "
                "Run plan again before you apply.")
    if str(cs.get("apply_block") or "") and PLAN_FILE_MOVED in str(cs["apply_block"]):
        # 1.1.3: Apply refuses this plan because a settings file isn't what it was: never "current" and "ready" beside it
        return ("stale", "Plan is out of date:", "a settings file changed after this plan was made. Run plan again "
                "before you apply.")
    notes = (cs.get("simulate") or {}).get("notes") if isinstance(cs.get("simulate"), dict) else None
    if any("made from another config" in str(n) for n in notes or []):
        # the estimate saw the live config change after the plan: never call that plan current
        return ("stale", "Plan is out of date:", "the config changed after this plan. Run plan again before you "
                "apply.")
    return "current", "Plan is current:", ("it holds every staged change." if cs.get("edits") else
                                           "it checks the live config (nothing is staged).")


def plan_out_of_date(cs, pl):
    """the plan doesn't hold the staged changes: Apply waits for a new plan"""
    return bool(pl.get("at")) and pl.get("rc") == 0 and ((pl.get("edits") or []) != (cs.get("edits") or []) or
                                                         bool(pl.get("config_moved")) or bool(pl.get("tool_moved")))


def plan_moved_by_formats(cs, pl):
    """the plan is out of date only because format choices (fmtkeep) were staged or unstaged since it was made"""
    if not (pl.get("at") and pl.get("rc") == 0) or pl.get("config_moved") or pl.get("tool_moved"):
        return False
    planned, now = pl.get("edits") or [], cs.get("edits") or []
    if planned == now:
        return False
    new = [e for e in now if e not in planned]
    gone = [e for e in planned if e not in now]
    rest = lambda lst: [e for e in lst if not (isinstance(e, dict) and e.get("kind") == "fmtkeep")]  # noqa: E731
    return bool(new or gone) and all(isinstance(e, dict) and e.get("kind") == "fmtkeep" for e in new + gone) \
        and rest(planned) == rest(now)


def fmt_choices_moved(cs, pl):
    """1.1.3 (RANKS-9): were format choices (fmtkeep) staged or unstaged since this plan, whatever else changed? Only
    then does a new plan show what they change"""
    pick = lambda lst: [e for e in lst or [] if isinstance(e, dict) and e.get("kind") == "fmtkeep"]  # noqa: E731
    return bool((pl or {}).get("at")) and pick(pl.get("edits")) != pick((cs or {}).get("edits"))


def fmt_pointer(pd, staged=None):
    """step 2's one line about the formats this tool didn't build, while some are undecided: the choices are above"""
    n = sum(len(v) for v in fmt_undecided(pd, staged).values())
    if not n:
        return ""
    return (f"<p class=mut><a href='#formats'>{plural(n, 'optional choice')} about formats you didn't build "
            f"↑</a> ({_e(fmt_safe_words(pd, staged))})</p>")


def plan_other_config(cs):
    """the estimate saw the live config change after the plan: Apply stays possible (arrtool apply refuses a plan whose
    libraries changed) but is no longer the main button, and Run plan again is"""
    notes = (cs.get("simulate") or {}).get("notes") if isinstance(cs.get("simulate"), dict) else None
    return any("made from another config" in str(n) for n in notes or [])


def apply_refused_plan(cs):
    """why Apply (its confirm page, then the Apply itself) refuses the shown plan for being out of date, or None"""
    pl = (cs or {}).get("plan") or {}
    if plan_out_of_date(cs or {}, pl):
        return "the plan is out of date: press Run plan again on Changes, then apply the new plan"
    return None


def staged_title_words(es):
    """one staged change (a row of staged_rows), short, for the Apply confirm's title: a decision by its name, anything else as step 1 says it"""
    e = es[0]
    if e.get("kind") == "decision":
        return decision_word(e.get("key")) + ("" if e.get("enabled") in (True, "on", "1", "true") else " off")
    return describe_row(es)


def apply_confirm_counts(libs):
    """the Apply confirm's per-library lines: counts in words and the updated formats by name; libraries whose
    changes are the same collapse into one line"""
    def counts(x):
        # 1.1.10: "1 delay profile changed", as What Apply changes names it, never "1 other change"
        said = _strs(x.get("other_words"))
        if not (_int(x["summary"].get("other")) and said):
            return plan_counts_words(x["summary"])
        named = plan_counts_words(dict(x["summary"], other=0))
        return ("" if named == "no changes" else named + ", ") + "also changed: " + ", ".join(said)
    rows = [(str(x.get("instance")), counts(x),
             (tuple(_strs(x.get("renamed_names"))), tuple(_strs(x.get("updated_names")))))
            for x in libs if _int(x.get("changes")) or plan_counts_words(x["summary"]) != "no changes"]
    if not rows:
        return ""

    def tail(names):
        # 1.0.6 M16: Renamed (yours, taken over) and Updated said apart, each by name; 1.0.9 item 17: each on its
        # own line, the names as chips (the summary card pattern), never run on after the counts
        ren, upd = names
        return "".join(f"<div class=sc-names>{w}: {sc_chips(xs, 6)}</div>" for w, xs in (("Renamed", ren),
                                                                                         ("Updated", upd)) if xs)
    if len(rows) > 1 and len({(c, n) for _, c, n in rows}) == 1:
        return (f"<div class=sc><ul class='sc-facts plancounts'><li><b>In each of the {len(rows)} libraries</b> "
                f"({_e(', '.join(r[0] for r in rows))}): {_e(rows[0][1])}{tail(rows[0][2])}</li></ul></div>")
    same = {}                                  # 1.3.0 (F4-8): the libraries that say the same share a line
    for n, c, nm in rows:
        same.setdefault((c, nm), []).append(n)
    return "<div class=sc><ul class='sc-facts plancounts'>" + "".join(
        f"<li><b>{_e(', '.join(ns))}</b>: {'each ' if len(ns) > 1 else ''}{_e(c)}{tail(nm)}</li>"
        for (c, nm), ns in same.items()) + "</ul></div>"


# what a failed write was saving, by the arr API path it sent ("PUT /customformat/12" -> "a format")
APPLY_PATH_WORDS = (("customformat", "a format"), ("qualityprofile", "a quality profile"),
                    ("qualitydefinition", "the size limits"), ("config/naming", "the naming settings"),
                    ("config/mediamanagement", "the media management settings"), ("delayprofile", "a delay profile"),
                    ("releaseprofile", "a release profile"), ("movie", "a title"), ("series", "a title"))
_APPLY_REQ_RX = re.compile(r"(?:^|: )([A-Za-z][\w.-]{0,40}): (GET|PUT|POST|DELETE) /(?:api/v\d/)?([\w/]{1,80})")


def plan_after_apply(pl, ap):
    """a good plan was made after the last Apply ran: it already holds what failed, so no new plan is needed"""
    pa = local_dt((pl or {}).get("at")) if isinstance(pl, dict) and pl.get("rc") == 0 else None
    aa = local_dt((ap or {}).get("at")) if isinstance(ap, dict) else None
    return bool(pa and aa and pa > aa)


# a write whose answer never came (arrtool's "no answer (timed out)", a reset connection): it may or may not have
# landed, unlike a write the app answered with an error
_APPLY_LOST_RX = re.compile(r"no answer|timed out|timeout|connection (?:reset|aborted)|remote end closed|"
                            r"may or may not have been applied|answer is cut short or can't be read", re.I)


def apply_failed_words(ap, when=None, pl=None, cs=None):
    """the last Apply stopped part way with an error (not a refusal that wrote nothing, not a check after it): ->
    (plain words, the exact line, the error alone in words) to say first on Changes and on the Apply confirm, or
    None. when: the time as said in the words (default: its date and time, plain text). pl: the plan job; one made
    after the failed Apply is already current, so the words say Apply, not run plan again. 1.1.2 (R20-07): the one
    wording of a failed Apply (Changes' answer, step 3 and the confirm; Status and To fix may call it too): a write
    whose answer was lost may or may not have gone through (run plan again shows what is still different); an HTTP
    5xx is the app's own error (its log says why). cs: changes_status, so a plan the page calls out of date is never "already
    current" here, and one with nothing left asks for no Apply (1.3.0, U8-5)"""
    ap = ap if isinstance(ap, dict) else {}
    if not ap.get("at") or ap.get("running") or ap.get("queued") or ap.get("rc") in (0, None):
        return None
    raw = str(ap.get("summary") or "").strip()
    if not raw or apply_checks_failed(raw) or apply_words(raw).startswith("Nothing was applied"):
        return None
    body = re.sub(r"^(?:STOP:\s*)?(?:apply failed|APPLY FAILED):\s*", "", raw, flags=re.I)
    m = _APPLY_REQ_RX.search(body)
    lib = m.group(1) if m else ""
    app = arr_word(lib) if lib else "Radarr/Sonarr"
    app = lib if lib and app == "Radarr/Sonarr" else app
    code = _ERR_HTTP_RX.search(body)
    stopped = "ended by SIGTERM" in body or raw == CUT_APPLY       # the time limit or a container stop, part way
    lost = stopped or bool(_APPLY_LOST_RX.search(body)) or ap.get("phase") == "unknown"
    if m and m.group(2) != "GET":
        what = next((w for k, w in APPLY_PATH_WORDS if m.group(3).startswith(k)), "a setting")
        ing = "deleting" if m.group(2) == "DELETE" else "saving"
        err = (f"{app} didn't answer while {ing} {what}, so that change may or may not have gone through" if lost
               and not code else f"{app} returned an error" + (f" (HTTP {code.group(1)})" if code else "") +
               f" while {ing} {what}")
    else:
        err = "it was stopped before it was done" if stopped else said_mid(error_words(body).head)
    where = f" in {lib}" if lib else ""
    now = plan_after_apply(pl, ap) and not (cs and (check_state(cs, pl) or plan_out_of_date(cs, pl)))
    if now and cs and plan_has_nothing(cs.get("plan_details"), pl):
        todo = (f"The plan made since finds nothing left to change, so there is nothing to press. To put {app} back: "
                "Restore… on Undo an apply.")
    elif lost and not code:
        todo = ("The plan made since shows what is still different: read it, then press Apply, or put "
                f"{app} back with Restore… on Undo an apply." if now else
                "Run plan again: it shows what is still different. Then Apply, or put "
                f"{app} back with Restore… on Undo an apply.")
    elif code and code.group(1).startswith("5"):
        todo = (f"Read the log in {app} (System → Logs), then " +
                ("press Apply again: the plan is already current. Or put " if now else
                 "run plan again and Apply, or put ") + f"{app} back with Restore… on Undo an apply.")
    elif now:
        todo = (f"Once {app} answers again (System → Status), press Apply: the plan is already current. Or "
                f"put {app} back with Restore… on Undo an apply.")
    else:
        todo = (f"Check {app} is running (System → Status), then run plan again and Apply, or put {app} "
                "back with Restore… on Undo an apply.")
    return (f"The last Apply failed {when_plain(ap['at']) if when is None else when}{where}: {err}. What was "
            f"changed before the error is still in {app}. " + todo, raw,
            (f"in {lib}. " if lib else "") + sentence_case(err))


def apply_failed_html(ap, pl=None, cs=None):
    """apply_failed_words as the red line first in Changes' answer card and on the Apply confirm ("" when the last
    Apply didn't fail part way). pl: the plan job, cs: changes_status (see apply_failed_words)"""
    w = apply_failed_words(ap, "\x00", pl, cs)
    if not w:
        return ""
    head, _, rest = w[0].partition(": ")
    # 1.0.9: what failed, what is still written, what to do, each on its own line (the same words)
    err, sep, after = rest.partition(" What was changed before the error is still in ")
    still, _, todo = after.partition(". ")
    lines = [err, f"What was changed before the error is still in {still}.", todo] if sep and todo else [rest]
    lines = [_e(x).replace("Undo an apply", "<a href='/backups'>Undo an apply</a>") for x in lines]
    return (f"<div class=applyfail><p><b class=bad>{_e(head).replace(chr(0), when_text(ap['at']))}:</b> {lines[0]}</p>"
            + "".join(f"<p>{x}</p>" for x in lines[1:]) + "</div>")


def changes_lib_health(fleet, allowed=()):
    """1.1.2 (R20-14, R20-15): {library: (kind, words)} from the last Apps check (fleet.json; nothing is read from an
    arr here): "unread" for a library it couldn't read, "untested" for one on a Radarr/Sonarr major this version wasn't
    tested with (arrtool's version gate refuses every write there; this only says so first)"""
    fl = fleet if isinstance(fleet, dict) else {}
    errs = fl.get("connect_errors") if isinstance(fl.get("connect_errors"), dict) else {}
    out = {}
    for n in fl.get("unreachable") or []:
        if isinstance(n, str) and n:
            out[n] = ("unread", f"{n} ({unread_reason(errs.get(n))})")
    for n, v in (fl.get("instances") or {}).items() if isinstance(fl.get("instances"), dict) else ():
        if n in out or not isinstance(v, dict) or v.get("app") not in ("radarr", "sonarr"):
            continue
        try:
            w = arrtool.version_words(v["app"], v.get("version"), None, allowed)[0]
        except Exception:                                # noqa: BLE001  only words
            w = None
        if w:
            app = v["app"].capitalize()
            out[n] = ("untested", f"{n} runs {app} {str(v.get('version') or '?')[:30]}, which this version wasn't "
                      f"tested with (it was tested with {app} {arrtool.TESTED_MAJOR.get(v['app'], '?')}): Apply "
                      f"refuses to change anything in {n}. An Optimizearr update, or allowing that version in the "
                      "config, lifts this.")
    return out


def lib_health_note(n, health):
    """the ⚠ line for a library the plan changes that the last Apps check couldn't read or that runs an untested
    version, or "" """
    h = (health or {}).get(n)
    if not h:
        return ""
    if h[0] == "unread":
        return (f"⚠ The last Apps check couldn't read {_e(h[1])}: Apply will likely stop there. Check it on "
                "<a href='/apps'>Apps</a> first.")
    return "⚠ " + _e(h[1])


def plan_file_deletes(path):
    """True when the plan file plans a format delete in any library, False when it plans none, None when it can't
    be read (a scoped plan is then made again in full)"""
    try:
        with open(str(path or ""), encoding="utf-8") as fh:
            insts = (json.load(fh) or {}).get("instances")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(insts, dict):
        return None
    return any(isinstance(v, dict) and isinstance(v.get("ops"), dict) and v["ops"].get("cf_delete")
               for v in insts.values())


def staged_libraries(staged):
    """the libraries the staged changes name, or None when one of them is not for one library (a rank move for
    every library, a decision): then which planned change comes from staging can't be told by library. An entry may be
    a row of staged_rows (a list of the changes it shows)"""
    out = set()
    for e in [x for e in staged or [] for x in (e if isinstance(e, list) else [e])]:
        if not isinstance(e, dict) or not isinstance(e.get("instance"), str) or not e["instance"]:
            return None
        out.add(e["instance"])
    return out


def unstaged_change_note(names, staged, first=()):
    """1.1.2 (R16-3): the amber line when the plan changes libraries no staged change names: those changes put
    Radarr/Sonarr back to the saved config. When that can't be told (1.2.8: a rank move for every library), it says so,
    in gray: it isn't known that anything else is in it. "" when every changed library is named"""
    sl = staged_libraries(staged)
    if not staged:
        return ""
    if sl is None:
        return ("<p class='mut morechg'>This plan can hold more than what you staged: the rest puts Radarr/Sonarr back to "
                "your saved config (something changed in the app since, or a setting this version sets). Read it before you "
                "apply.</p>") if any(n not in first for n in names) else ""
    rest = [n for n in names if n not in sl]
    new = [n for n in rest if n in first]      # 1.2.3: a first Apply puts nothing back
    rest = [n for n in rest if n not in first]
    said = f"<p class='mut morechg'>The other changes set up {_e(names_words(new))} for the first time.</p>" if new else ""
    if not rest:
        return said
    return said + (f"<p class='warn morechg'>The changes in {_e(names_words(rest))} don't come from what you staged: they "
            "put Radarr/Sonarr back to your saved config (something changed in the app since, or a setting this "
            "version sets). Read them before you apply.</p>")


def plan_does_words(names, first):
    """what a plan with nothing staged does, for its confirm: it sets up a library before its first full Apply (1.2.3),
    and makes the others match the saved config"""
    new, old = [n for n in names if n in first], [n for n in names if n not in first]
    return " and ".join(([f"sets up {_e(names_words(new))} for the first time"] if new else []) + (
        [f"makes {_e(names_words(old)) if new else 'the libraries'} match your saved config"] if old or not new else []))


def apply_confirm_text(f, pd, cfg, other_config=False, staged=None, failed="", plan_at=None, health=None, only=None,
                       search="", import_lines=None):
    """Apply's confirm page: what you staged, per library what changes (formats by name), which libraries it leaves
    alone, and the undo. plan_at: the plan job's time, the one Changes shows (else the form's). health:
    changes_lib_health; only: the libraries a scoped plan read (the rest weren't planned this time); search: what
    happens to a running upgrade search (Service.apply_search_note); import_lines: what a staged import adds to and
    replaces (import_effect_lines)"""
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict)]
    total = sum(_int(x.get("changes")) for x in libs)
    names = [str(x.get("instance")) for x in libs if _int(x.get("changes"))]
    health = health if isinstance(health, dict) else {}
    planned_names = {str(x.get("instance")) for x in libs}
    insts = ((cfg or {}).get("instances") or {}) if isinstance(cfg, dict) else {}
    alone = [(n, (c or {}).get("mode") or "?", (c or {}).get("ladder")) for n, c in sorted(insts.items())
             if isinstance(c, dict) and n not in names]
    dels = (pd or {}).get("deletes") or []
    staged = [es for _, es in staged_rows([e for e in staged or [] if isinstance(e, dict)])]
    head = (f"Apply {staged_title_words(staged[0])} ({plural(total, 'change')} in "
            f"{plural(len(names), 'library', 'libraries')})?" if len(staged) == 1 and names else
            # up to 3 libraries by name (a hyphen that never breaks); more: a count, the list below names them
            f"Apply {plural(total, 'change')} to {', '.join(n.replace('-', chr(0x2011)) for n in names)}?"
            if names and len(names) <= 3 else
            f"Apply {plural(total, 'change')} to {plural(len(names), 'library', 'libraries')}?" if names else
            "Apply the plan?")
    first = [str(x.get("instance")) for x in libs if x.get("setup")]
    made = _when(plan_at or f.get('plan', ''))
    # 1.2.10: the ones that do more than the list says elsewhere come first, never in "and N more"
    staged.sort(key=lambda es: not any(e.get("kind") in ("import", "unlist") for e in es))
    # 1.0.10 (17): one staged change a line, never joined into one sentence
    lead = ("<p><b>You staged:</b></p><ul class=alist>" + "".join(
        f"<li>{_e(describe_row(es))}{(import_lines or {}).get(es[0].get('key'), '')}</li>" for es in staged[:10])
            + (f"<li class=mut>and {len(staged) - 10} more</li>" if len(staged) > 10 else "") + "</ul>") \
        if staged else ""
    fresh = (f"<p class=warn><b>The config changed after this plan</b> (made {made}): titles moved "
             "between profiles (Keep this copy, Efficient) since then are not in it. Cancel and press Run plan again unless you "
             "know why.</p>" if other_config else
             # 1.1.2 (59): with nothing staged, say what the plan does instead
             f"<p class=ok><b>Plan is current:</b> made {made}. No staged changes: this plan "
             f"{plan_does_words(names, first)}.</p>" if not staged and total else
             f"<p class=ok><b>Plan is current:</b> made {made}. No staged changes, and the plan finds nothing to "
             "change: Apply only runs the config check.</p>" if not staged else
             f"<p class=ok><b>Plan is current:</b> made {made} and it holds every staged change.</p>")
    # a failed last Apply first: pressing Apply again meets the same error unless its cause is fixed
    if plan_part1(pd):
        fresh += f"<p><b>Part 1 of 2.</b> {PART1_WORDS}</p>"
    out = [f"<h2>{_e(head)}</h2>{failed}{lead}{fresh}{search}", confirm_lines(
        does="Optimizearr backs up each library's settings, then makes the changes listed below in Radarr and "
             "Sonarr, reads them back to make sure they took, and runs the config check."
             + ("" if other_config else " Apply refuses if anything changed since the plan."),
        keeps="Your files: nothing is downloaded, renamed or deleted by Apply.",
        undo="Restore… on <a href='/backups'>Undo an apply</a> puts each app back (each library's backup is taken "
             "right before its changes, and a confirm page shows what it would change). The config files it copied in "
             "roll back separately, on <a href='/settings?tab=general#config-backups'>Settings → General → Config "
             "backups</a>." + (" Restore… also monitors the titles again that this Apply unmonitors (Leaving Soon), "
                               "except those without a file by then."
                               if any("unmonitored" in w for x in libs for w in _strs(x.get("other_words"))) else ""))]
    warn_ = [lib_health_note(n, health) for n in names if lib_health_note(n, health)]
    if warn_:
        out.append("<div class=sc><ul class='sc-facts libwarn'>" + "".join(f"<li class=warn>{w}</li>" for w in warn_)
                   + "</ul></div>")
    out.append(unstaged_change_note(names, staged, first))
    if libs:
        out.append(render_plan_summary(pd, words=True))
        out.append(apply_confirm_profile_lines(libs, staged=staged))
        out.append(apply_confirm_other_lines(libs))
    if dels:
        names = list(dict.fromkeys(str(d.get("name")) for d in dels if isinstance(d, dict) and d.get("name")))
        out.append(f"<p class=bad>It deletes {plural(len(dels), 'format')} (custom formats you no longer use)"
                   + (f": {_e(names_cut(names))}" if names else "") + ".<br>The list is on Changes → the plan.</p>")
    out.append(change_effect_html(pd) + first_line_html(pd))
    if plan_demotions(pd):
        out.append(render_demotions(plan_demotions(pd), short=True, first=plan_all_first(pd)))
    # the libraries Apply sends nothing to, in two kinds: Read only ones are never written; the rest simply have
    # nothing to change in this plan (a Managed library is not "left alone")
    ro_ = [n for n, m, _ in alone if m == "protect"]
    calm = [(n, m, ld) for n, m, ld in alone if m != "protect"]
    # 1.1.2 (R20-15): a library the last Apps check couldn't read is "Not read", never "Nothing to change"; one a
    # scoped plan didn't read is said apart too
    unread = [n for n, _, _ in calm if (health.get(n) or ("",))[0] == "unread"]
    skipped = [n for n, _, _ in calm if n not in unread and only and n not in planned_names]
    calm = [(n, m, ld) for n, m, ld in calm if n not in unread and n not in skipped]
    if unread:
        out.append("<div class=sc><div class=sc-block><p><b>Not read:</b></p>" + sc_chips(
            [health[n][1] for n in unread]) + "</div></div>")
    if skipped:
        out.append("<div class=sc><div class=sc-block><p><b>Not planned this time</b> (no staged change touches "
                   "them; they matched your config at the last full plan):</p>" + sc_chips(skipped) + "</div></div>")
    # 1.0.9: each kind its own line, the libraries as chips (sc_chips), never a list inside a sentence
    if calm:
        out.append("<div class=sc><div class=sc-block><p><b>Nothing to change:</b></p>" + sc_chips(
            [n + (f" ({mode_words(m, ld)})" if m not in ("tiered", "?") else "") for n, m, ld in calm]) + "</div></div>")
    if ro_:
        out.append(f"<div class=sc><div class=sc-block><p><b>Read only, never changed:</b></p>{sc_chips(ro_)}"
                   "</div></div>")
    # the fine print last, under the lists it is about
    out.append(confirm_lines(detail="The config files are <code>instances.json</code> and <code>rank-moves.json</code>, "
                                    "kept in <code>state/config-backups</code>."))
    return "".join(out)


def plan_changed_libraries(pd):
    """1.1.2 (61): the libraries a plan changes, sorted, or None when that can't be told (no plan details, an
    unreadable plan file, an odd entry): the checks after Apply then read every library. R02-5: a readable plan that
    changes none -> [] (the scoped audit after Apply is skipped; drift and the Apps check still run)"""
    if not isinstance(pd, dict) or pd.get("error"):
        return None
    libs = pd.get("libraries")
    if not isinstance(libs, list) or not libs:
        return None
    out = set()
    for x in libs:
        if not isinstance(x, dict) or not isinstance(x.get("instance"), str) or not x["instance"]:
            return None
        if _int(x.get("changes")):
            out.add(x["instance"])
    return sorted(out)


def library_kinds(path):
    """{library: (app, mode, ladder)} of a config file, or None when it can't be read: an Apply whose staged config
    changes any of them makes the checks after it read every library"""
    try:
        with open(path, encoding="utf-8") as fh:
            insts = (json.load(fh) or {}).get("instances")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(insts, dict):
        return None
    return {str(n): (c.get("app"), c.get("mode"), json.dumps(c.get("ladder"), sort_keys=True, default=str))
            if isinstance(c, dict) else None for n, c in insts.items()}


APPLY_PROFILE_LINES_CAP = 12      # profile lines the Apply confirm shows; the rest fold under Details


def plan_profile_lines(ops):
    """1.1.2 (58): a plan's profile changes in one library, a line each: [[profile, "x265 MeGusta: 650 -> 3400"]]"""
    out = []
    for q in (ops.get("profile_update") if isinstance(ops, dict) else None) or []:
        if not isinstance(q, dict):
            continue
        for c in q.get("changes") or []:
            if isinstance(c, (str, int, float)):
                out.append([str(q.get("name") or "?")[:100], str(c)[:300]])
    return out


_SCORE_LINE_RX = re.compile(r"(?!(?:min|cutoff|minUpgrade)FormatScore:).+: (?:-?\d+|None|\(new\)) -> -?\d+\Z", re.S)


def settings_first(rows, cap, line=str):
    """1.2.8: a profile's settings (Upgrades Allowed, minimum, cutoff, language, qualities) are never the part that folds:
    -> (the rows shown: every setting, then scores up to cap rows; the scores that fold)"""
    left = cap - sum(1 for r in rows if not _SCORE_LINE_RX.match(line(r)))
    shown, rest = [], []
    for r in rows:
        score = bool(_SCORE_LINE_RX.match(line(r)))
        (rest if score and left <= 0 else shown).append(r)
        left -= score
    return shown, rest


def staged_change_line(staged, lib, prof, ch):
    """1.3.0 (F4-8): does this profile line come from a staged change, as far as its words tell: that profile's own settings, or
    the score of the rank or format it names. False is only "not known"."""
    for e in [x for es in staged or [] for x in (es if isinstance(es, list) else [es]) if isinstance(x, dict)]:
        k, v = e.get("kind"), e.get("value") if isinstance(e.get("value"), dict) else {}
        if e.get("instance") not in (None, "", lib):
            continue
        if k == "profile" and e.get("section") == THRESHOLD_SECTION:
            if SCORE_FIELD_RX.match(ch) and not ch.startswith(("language", "cutoff:", "items", "upgradeAllowed")):
                return True
        elif k == "profile":
            if e.get("match") == prof and not _SCORE_LINE_RX.match(ch):
                return True
        elif k in ("score", "place", "cformat", "ctier"):
            name = v.get("name") if k in ("cformat", "ctier") else tier_word(str(e.get("key")))
            if name and ch.startswith(f"{name}: "):
                return True
    return False


def apply_confirm_profile_lines(libs, cap=APPLY_PROFILE_LINES_CAP, staged=()):
    """the Apply confirm's profile lines (1.1.2, 58): what a staged change makes first, the rest under "Also changes" (1.3.0,
    F4-8). A change that is the same in more than one library is one line ("…: 8 profiles in 7 libraries"), the others stand
    by library: "1080p: x265 MeGusta: 650 → 3400". Every setting and the scores up to `cap` lines, the rest under Details.
    "" when no profile changes"""
    where = {}                                 # (yours, the change) -> [(library, profile)]
    for x in libs or []:
        for pl in x.get("profile_lines") or [] if isinstance(x, dict) else ():
            if isinstance(pl, (list, tuple)) and len(pl) == 2:
                n, prof, ch = str(x.get("instance")), str(pl[0]), str(pl[1])
                where.setdefault((staged_change_line(staged, n, prof, ch), ch), []).append((n, prof))
    if not where:
        return ""
    rows = []                                  # (yours, library or "", profile, change, places)
    for (mine, ch), at in where.items():
        same = len({n for n, _ in at}) > 1
        rows += [(mine, "", "", ch, at)] if same else [(mine, n, prof, ch, at) for n, prof in at]
    order = [str(x.get("instance")) for x in libs if isinstance(x, dict)]
    rows.sort(key=lambda r: (not r[0], order.index(r[1]) if r[1] else -1))

    def block(part):
        html, lib = ["<ul class=alist>"], ""
        for _mine, n, prof, ch, at in part:
            said = _e(score_field_words(ch).replace(" -> ", " → "))
            if n != lib:
                html.append(f"</ul><p class=sc-names><b>{_e(n)}</b></p><ul class=alist>")
                lib = n
            in_ = list(dict.fromkeys(x for x, _ in at))
            html.append(f"<li>{_e(prof)}: {said}</li>" if n else
                        f"<li>{said}: {plural(len(at), 'profile')} in {plural(len(in_), 'library', 'libraries')} "
                        f"<span class=mut>({_e(', '.join(in_))})</span></li>")
        return "".join(html).replace("<ul class=alist></ul>", "") + "</ul>"

    def blocks(part):
        mine, rest_ = [r for r in part if r[0]], [r for r in part if not r[0]]
        return (("<p><b>From what you staged:</b></p>" + block(mine) if mine else "") +
                (("<p><b>Also changes:</b></p>" if mine else "") + block(rest_) if rest_ else ""))
    shown, rest = settings_first(rows, cap, lambda r: r[3])
    return ("<div class='sc proflines'><div class=sc-block><p><b>Profile changes:</b></p>" + blocks(shown)
            + (f"<details class=hfold><summary>Details: {plural(len(rest), 'more profile line')}</summary>"
               + blocks(rest) + "</details>" if rest else "") + "</div></div>")


_CONFIRM_ROW_RX = re.compile(r"(?:Size limits? |Media management\Z|Delay profile |Release profile )")
_MOVE_HELD_RX = re.compile(r"\d+ titles? not moved into ")


def names_cut(names):
    """names in a sentence, the first PLAN_NAMES_MAX and how many more"""
    return ", ".join(names[:PLAN_NAMES_MAX]) + (f" and {len(names) - PLAN_NAMES_MAX} more" if len(names) > PLAN_NAMES_MAX else "")


def apply_confirm_other_lines(libs):
    """1.3.0 (F4-5): what the Apply confirm only counted: sizes, Media Management, delay and release profiles with their values,
    the titles moved or no longer monitored by name, and one line for what the plan holds back"""
    same, off, held = {}, [], {}
    for x in libs or []:
        n = str(x.get("instance"))
        for what, change in x.get("rows") or []:
            what, change = str(what), str(change)
            if change.startswith("stop monitoring it"):
                off.append((n, what))
            elif _CONFIRM_ROW_RX.match(what) or change.startswith("move from "):
                same.setdefault((what, change), []).append(n)
        for k, t in plan_note_items(x.get("notes")):
            if k == "held" or _MOVE_HELD_RX.match(t):
                said = held.setdefault(held_short(t), [])
                said += [n] if n not in said else []
    lines = [f"<li><b>{_e(', '.join(ns))}</b>: {_e(what)}: {semi_lines(change)}</li>" for (what, change), ns in same.items()]
    for n in dict.fromkeys(a for a, _ in off):
        names = [b for a, b in off if a == n]
        lines.append(f"<li><b>{_e(n)}</b>: {plural(len(names), 'title')} no longer monitored (the files stay): {_e(names_cut(names))}</li>")
    return (("<div class=sc><div class=sc-block><p><b>Other changes:</b></p><ul class=alist>" + "".join(lines) + "</ul></div></div>"
             if lines else "") +
            ("<p class='mut heldline'><b>Held back, not in this Apply</b> (the plan on Changes says why):" + "".join(
                f"<span class=ln>{_e(w)} ({_e(', '.join(ns))})</span>" for w, ns in held.items()) + "</p>" if held else ""))


def apply_confirm_label(pd):
    total = sum(_int(x.get("changes")) for x in (pd or {}).get("libraries") or [] if isinstance(x, dict))
    return f"Apply {plural(total, 'change')}" if total else "Apply"


PLAN_AGAIN_AT_TOP = ("Apply waits for a plan that holds every staged change: <a href='#main'>Run plan again, at the "
                     "top ↑</a>")


def render_apply_form(cs, pl, short=False):
    """the Apply button: only for the plan shown above, a confirm page next, never --confirm-deletes. short: step 3's
    copy of it (the same form and confirm), with no repeat of what Apply does (the top of the page says it)"""
    why = cs.get("apply_block")
    if (cs.get("apply") or {}).get("running") or (cs.get("apply") or {}).get("queued"):
        return ""
    if why:
        p_, d_ = split_said(why)
        return (f"<div class='warn errbox'><p><span class=errp>Apply from the page is off: {_e(said_mid(p_).rstrip('.'))}."
                f"</span></p>{error_detail_html(d_)}</div>")
    if plan_out_of_date(cs, pl):
        # an out-of-date plan gets no Apply. 1.1.2 live review (core-8): out of date, the stepper card at the top
        # holds the page's one Run plan again, so this line points there; else the way forward is right here
        if plan_freshness(cs, pl)[0] == "stale":
            return f"<div class=pline>{PLAN_AGAIN_AT_TOP}</div>"
        return ("<div class=pline>Apply waits for a plan that holds every staged change. " +
                post_form("/changes/plan", {}, "Run plan again", "pri") + "</div>")
    dels = (cs.get("plan_details") or {}).get("deletes") or []
    ack = (f"<p><label><input type=checkbox name=ack required> I read the {plural(len(dels), 'format delete')} above</label>"
           "</p>" if dels else "")
    if short and not plan_other_config(cs):
        return ("<form method=post action='/changes/apply' class=applyform>"
                f"<input type=hidden name=plan value='{_e(pl.get('at'))}'>" + ack +
                # V1: step 3's copy is secondary: the summary at the top holds the view's one filled Apply…
                "<p><button>Apply…</button> <span class='mut bhint'>a confirm page comes next · "
                "<a href='#summary' class=nw>what it changes ↑</a></span></p></form>")
    return ("<form method=post action='/changes/apply' class=applyform>"
            f"<input type=hidden name=plan value='{_e(pl.get('at'))}'>"
            # review 5 (C8): the steps are a list, one a line, not a list inside a sentence; review 6: numbered, the
            # order is the point
            "<p>Apply the plan:</p><ol class=alist><li>Backups first.</li><li>The changes.</li>"
            "<li>A check of what was changed.</li>"
            + ("<li>Copying the staged files into place.</li>" if pl.get("promote") else "") +
            ("<li>Keeping the old tiers copy in state/config-backups (it is no longer read).</li>" if pl.get("convert") else "")
            + "<li>The config check.</li></ol>"
            + ("" if plan_other_config(cs) else "<p>Apply refuses if anything changed since the plan.</p>")
            + ack +
            ("<p><button>Apply anyway…</button> <span class=mut>a confirm page comes next</span></p></form><p>"
             "<a href='#plan'>↑ Run plan again</a> <span class=mut>the safer way: a plan from the config as it is "
             "now</span></p>"
             if plan_other_config(cs) else
             "<p><button class=pri>Apply…</button> <span class=mut>a confirm page comes next</span></p></form>"))


PLAN_SUMMARY_COLS = (("created", "formats created"), ("adopted", "formats adopted (renamed)"),
                     ("updated", "formats updated"), ("deleted", "formats deleted"),
                     ("profiles", "profiles changed"), ("moves", "titles moved"), ("other", "other changes"))


def _cf_adopted(u):
    """a plan's format update that renames one of the owner's formats into this tool's (plan_summary's "adopted")"""
    return u.get("old_name") != (u.get("body") or {}).get("name")


def plan_summary(ops):
    """one library's plan as counts: what the Changes page shows above the plan text"""
    upd = [u for u in ops.get("cf_update") or [] if isinstance(u, dict)]
    adopted = sum(1 for u in upd if _cf_adopted(u))
    profiles = sum(len(ops.get(k) or []) for k in ("profile_create", "profile_update", "profile_delete"))
    main = (len(ops.get("cf_create") or []) + len(upd) + len(ops.get("cf_delete") or []) + profiles
            + len(ops.get("moves") or []))
    try:
        total = arrtool.count_ops(ops)
    except (KeyError, TypeError):
        total = main
    return {"created": len(ops.get("cf_create") or []), "adopted": adopted, "updated": len(upd) - adopted,
            "deleted": len(ops.get("cf_delete") or []), "profiles": profiles, "moves": len(ops.get("moves") or []),
            "other": max(0, total - main)}


def plan_other_words(ops):
    """review 4 (A1): what a plan's "other" count is, in words, so What Apply changes names it ("1 delay profile")
    instead of a bare number; [] when the plan has none or a kind this doesn't know (the caller then says it as
    before)"""
    if not isinstance(ops, dict):
        return []

    def n(k):
        v = ops.get(k)
        return len(v) if isinstance(v, list) else 0
    out = []
    for k, one, many in (("delay_profiles", "delay profile", "delay profiles"),
                         ("release_profiles", "release profile", "release profiles"),
                         ("size_update", "profile's sizes", "profiles' sizes"),
                         ("qsize_update", "quality size", "quality sizes"),
                         ("qsize_profile_update", "profile's sizes", "profiles' sizes"),
                         ("unmonitor", "title unmonitored", "titles unmonitored")):
        if n(k):
            out.append(f"{n(k)} {one if n(k) == 1 else many}")
    if ops.get("qdef_update"):
        out.append("quality sizes")
    if ops.get("mm_update"):
        out.append("media management")
    return out


def plan_upgrades_on(ops):
    """the profiles whose Upgrades Allowed this plan turns on (arrtool's own words in a profile's changes)"""
    return [str(q.get("name")) for q in (ops.get("profile_update") or []) if isinstance(q, dict)
            and any(str(c).startswith("Upgrades Allowed:") and "-> on" in str(c) for c in q.get("changes") or [])]


PLAN_NEW_FORMAT = "add it (new)"
SCORE_FIELD_RX = re.compile(r"(^|; )(minFormatScore|cutoffFormatScore|minUpgradeFormatScore|upgradeAllowed|cutoff|items|language)(?=:)")
SCORE_FIELD_WORDS = {"minFormatScore": "Min score (Minimum Custom Format Score)",
                     "cutoffFormatScore": "Upgrade until score (Upgrade Until Custom Format Score)",
                     "minUpgradeFormatScore": "Min upgrade step (Minimum Custom Format Score Increment)",
                     "upgradeAllowed": "Upgrades Allowed", "cutoff": "Upgrade until quality", "items": "Qualities",
                     "language": "Language"}
_ON_OFF_RX = re.compile(r"(Upgrades Allowed: )(True|False|None)( (?:->|→) )(True|False)")


def score_field_words(text):
    """a plan's profile change with the glossary's name for each setting, and the app's own label beside a score's"""
    word = {"True": "on", "False": "off", "None": "not set"}
    return _ON_OFF_RX.sub(lambda m: m[1] + word[m[2]] + m[3] + word[m[4]],
                          SCORE_FIELD_RX.sub(lambda m: m.group(1) + SCORE_FIELD_WORDS[m.group(2)], str(text)))


PLAN_NAMES_MAX = 10          # titles and formats a plan's row, and the Apply confirm, say by name
_SIZE_WORD = {"min": "minimum", "preferred": "preferred", "max": "maximum"}


def size_change_words(ch):
    """a declared quality size's change, {"min": [old, new]}: "minimum 2 → 5, maximum no limit → 90 MB a minute"; "" when it
    isn't in that shape"""
    if not isinstance(ch, dict) or not ch or not all(isinstance(v, list) and len(v) == 2 for v in ch.values()):
        return ""
    return ", ".join(f"{_SIZE_WORD.get(k, k)} {arrtool._qs_v(a)} → {arrtool._qs_v(b)}" for k, (a, b) in ch.items()) + " MB a minute"


def mm_change_words(new, was=None):
    """1.3.0 (U1-6): a plan's Media Management change with both values, in the app's own words, and why. was: the values
    now (a plan from before 1.3.0 hasn't them)"""
    if not isinstance(new, dict):
        return "change its settings"
    was, out = was if isinstance(was, dict) else {}, []
    for k, v in new.items():
        name = "Propers and Repacks" if k == "downloadPropersAndRepacks" else str(k)
        out.append(f"{name}: " + (f"{arrtool.arr_value_words(was[k])} → " if was.get(k) is not None else "→ ") +
                   arrtool.arr_value_words(v) + (". A repack or proper then counts by its format's score only"
                                                 if name == "Propers and Repacks" and v == "doNotPrefer" else ""))
    return "; ".join(out)


def plan_rows(ops):
    """one library's plan in plain words, one (what, change) row per thing it would do (the raw text stays folded
    under it). Reads defensively: a field it doesn't know is left out, never guessed"""
    rows = []

    def g(x, k, d=""):
        return x.get(k, d) if isinstance(x, dict) else d

    def each(k):
        v = ops.get(k) if isinstance(ops, dict) else None
        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
    for b in each("cf_create"):
        rows.append((f"Format {g(b, 'name')}", PLAN_NEW_FORMAT))
    for u in each("cf_update"):
        old, new = g(u, "old_name"), g(g(u, "body", {}), "name")
        rows.append((f"Format {old}", (f"rename to {new}, then " if new and new != old else "") +
                     # S3-3: the groups added and removed, by name (a plan from before 1.1.9 has no "diff")
                     (str(g(u, "why")) or "update its conditions" + (
                         ": " + "; ".join(str(x) for x in g(u, "diff")) if g(u, "diff") and
                         isinstance(g(u, "diff"), list) else ""))))
    for c in each("cf_delete"):
        rows.append((f"Format {g(c, 'name')}", f"delete it ({g(c, 'why')})" if g(c, "why") else "delete it"))
    for q in each("profile_create"):
        rows.append((f"Quality profile {g(q, 'name')}", f"add it, a copy of {g(q, 'base')} with the "
                                                        f"{g(q, 'variant')} rules"))
    for q in each("profile_update"):
        rows.append((f"Quality profile {g(q, 'name')}", "; ".join(str(x) for x in g(q, "changes", []) or [])))
    for q in each("profile_delete"):
        rows.append((f"Quality profile {g(q, 'name')}", "delete it (kept if a title uses it)"))
    for q in each("qdef_update"):
        pref = g(q, "preferred", None)
        rows.append((f"Size limit {g(q, 'quality')}", f"raise the minimum from {g(q, 'old')} to {g(q, 'new')} MB a "
                     "minute" + (f", and the preferred size from {pref[0]} to {pref[1]}"
                                 if isinstance(pref, list) and len(pref) == 2 else "")))
    for q in each("size_update"):
        rows.append((f"Size limits in {g(q, 'name')}", "raise the minimum for " + ", ".join(
            f"{g(r, 'quality')} ({g(r, 'old')} → {g(r, 'new')})" for r in g(q, "sizes", []) or []
            if isinstance(r, dict)) + " MB a minute"))
    for q in each("qsize_update"):
        rows.append((f"Size limit {g(q, 'quality')}", size_change_words(g(q, "changes", None)) or "change the limits"))
    for q in each("qsize_profile_update"):
        said = [(g(r, "quality"), size_change_words(g(r, "changes", None))) for r in g(q, "sizes", []) or []]
        rows.append((f"Size limits in {g(q, 'name')}", "; ".join(f"{a}: {b}" for a, b in said if b) or "change the limits"))
    if isinstance(ops, dict) and ops.get("mm_update"):
        rows.append(("Media management", mm_change_words(ops["mm_update"], ops.get("mm_was"))))
    for d in each("delay_profiles"):
        rows.append((f"Delay profile {g(d, 'label')}", ("add it: " if d.get("id") is None else "") +
                     "; ".join(str(x) for x in g(d, "changes", []) or [])))
    for r in each("release_profiles"):
        rows.append((f"Release profile {g(r, 'name')}", ("add it: " if r.get("id") is None else "") +
                     "; ".join(str(x) for x in g(r, "changes", []) or [])))
    moves = each("moves")
    if moves:
        by = collections.Counter((g(m, "from"), g(m, "to")) for m in moves)
        for (a, b), k in sorted(by.items()):
            # which titles, up to 10 by name
            names = [str(g(m, "title")) for m in moves if (g(m, "from"), g(m, "to")) == (a, b) and g(m, "title")]
            rows.append((plural(k, "title"), f"move from {a} to {b}" + (
                f": {', '.join(names[:PLAN_NAMES_MAX])}" + (f" and {len(names) - PLAN_NAMES_MAX} more"
                                                            if len(names) > PLAN_NAMES_MAX else "")
                if names else "")))
    for u in each("unmonitor"):
        rows.append((f"{g(u, 'title')}" + (f" ({g(u, 'year')})" if g(u, "year") else ""),
                     "stop monitoring it (Leaving Soon's grace ended). Its files stay."))
    return rows


_HELD_MOVES_RX = re.compile(r"OUTBOUND MOVES SUPPRESSED \(([^)]*)\):\s*(.*?), so no title leaves")
_OVERLAY_GONE_RX = re.compile(r"(\d+) overlay titles not found live \(deleted or renamed\):\s*(.*)\Z", re.S)
_NOT_DELETED_OFF_RX = re.compile(r"not deleted \(decisions\.delete_unmanaged_formats is off\):\s*(\d+) format\(s\) "
                                 r"the tool doesn't use:\s*(.*)\Z", re.S)
_NOT_DELETED_SHAPE_RX = re.compile(r"not deleted \(its conditions aren't the old format of that name; yours\?\):\s*(.*)\Z",
                                   re.S)
_KEPT_RX = re.compile(r"kept \(keep_formats\):\s*(.*)\Z", re.S)
_NO_SCORES_RX = re.compile(r"NO PROFILE CARRIES FORMAT SCORES\b")
_UPG_OFF_RX = re.compile(r"'(.+?)' has Upgrades Allowed off: its new scores never upgrade a file")


def _names_words(t):
    """'a', 'b' (arrtool's repr list) -> a, b"""
    return re.sub(r"'([^']*)'", r"\1", str(t or "")).strip()


class NoteText(str):
    """a plan note's sentence that also carries the names it lists, exactly as arrtool wrote them (1.0.10): the page
    lists them one a line without splitting the sentence at commas, so a title or format with a comma in its name
    ("Love, Death & Robots") stays whole. names None: the note's names can't be told apart (an older plan's unquoted
    titles), so it stays one line"""
    names = None
    more = False


def note_text(text, names=None, more=False):
    t = NoteText(text)
    t.names, t.more = names, more
    return t


_REPR_STR_RX = re.compile(r"'(?:[^'\\]|\\.)*'" + "|" + r'"(?:[^"\\]|\\.)*"')   # one quoted Python repr


def repr_names(text):
    """arrtool's names list ('A', 'B, the sequel' ...) -> (["A", "B, the sequel"], cut) where cut is True when it ends
    in " ..."; (None, cut) when it isn't such a list (an older plan wrote titles unquoted)"""
    t = str(text or "").strip()
    cut = t.endswith("...")
    t = t[:-3].rstrip() if cut else t
    if not t or t[0] not in "'\"":
        return None, cut
    names, i = [], 0
    while i < len(t):
        m = _REPR_STR_RX.match(t, i)
        if not m:
            return None, cut
        try:
            names.append(str(ast.literal_eval(m.group(0))))
        except (ValueError, SyntaxError):
            return None, cut
        i = m.end()
        if t.startswith(", ", i):
            i += 2
        elif i < len(t):
            return None, cut
    return names, cut


# a plan made before 1.1.2 kept the overlay's old words for the titles it leaves in Keep/Efficient ("…, though overlay.json
# doesn't list them: the overlay only adds. To move one back, set …, or list it under …"), which the page split into
# three list items: said as the plan says it now (live re-check core-21: the owner's plan was 20 h old)
_OLD_HELD_LIVE_RX = re.compile(r"(\d+) titles stay in the Keep/Efficient profile (Radarr|Sonarr) has them in, though "
                               r"overlay\.json doesn't list them: the overlay only adds\. To move one back, set its "
                               r"profile in \2, or list it under \"Standard\" in overlay\.json\.?\Z")


def plan_note_items(notes):
    """a library's plan `note:` lines -> [(kind, sentence)]: "held" (something the plan holds back: moves out of
    Keep / Efficient, formats not deleted, a size floor not raised), "warn" (something to fix before it helps) or
    "info". The titles-not-found line goes into the held moves' sentence; "Read only" is said elsewhere. A line this
    doesn't know is shown as it is, never guessed at"""
    notes = [str(x).strip() for x in notes or [] if str(x).strip()]
    gone = next((m for m in (_OVERLAY_GONE_RX.match(x) for x in notes) if m), None)
    out = []
    for x in notes:
        if x.startswith("Read only:") or _OVERLAY_GONE_RX.match(x):
            continue
        m = _OLD_HELD_LIVE_RX.match(x)
        if m:
            out.append(("info", f"{m.group(1)} titles stay in the Keep/Efficient profile {m.group(2)} has them in "
                                "because your Keep and Efficient lists only add titles and never move one out. To move "
                                f"one back change its profile in {m.group(2)}."))
            continue
        m = _HELD_MOVES_RX.search(x)
        if m:
            vs = sorted((v.strip() for v in m.group(1).split("/") if v.strip()), key=lambda v: (v != "Keep", v))
            what = " or ".join(vs) or "Keep or Efficient"
            names, cut = None, False
            if gone:
                k = _int(gone.group(1))
                names, cut = repr_names(gone.group(2))
                why = (f"{plural(k, 'title')} on its style lists {'was' if k == 1 else 'were'} not found "
                       f"in the library (deleted or renamed): "
                       + (", ".join(names) + (" ..." if cut else "") if names is not None else gone.group(2).strip()))
            elif "no (or an empty)" in m.group(2):            # a plan written before 1.1.1 stopped saying this
                why = "this library has no list (or an empty one) for a style whose profile holds titles"
            else:
                why = m.group(2).strip()
            why = re.sub(r"\s*\.\.\.\Z", " and more", why)     # arrtool's cut list ("A, B ...") as words
            out.append(("held", note_text(f"Moves out of {what} are held back: {why}. Until that is fixed, no title "
                                          f"leaves {what} on this library.", names if gone else [], cut)))
            continue
        m = _NOT_DELETED_OFF_RX.match(x)
        if m:
            k = _int(m.group(1))
            out.append(("held", note_text(f"{plural(k, 'format')} this tool doesn't use {'was' if k == 1 else 'were'} "
                                          f"left in place, because deleting unused formats is off: "
                                          f"{_names_words(m.group(2))}.", repr_names(m.group(2))[0])))
            continue
        m = _NOT_DELETED_SHAPE_RX.match(x)
        if m:
            out.append(("held", note_text("Left in place, because its conditions aren't this tool's old format of that "
                                          f"name (one of yours?): {_names_words(m.group(1))}.",
                                          repr_names(m.group(1))[0])))
            continue
        m = _KEPT_RX.match(x)
        if m:
            out.append(("info", note_text(f"Kept scored, as you chose: {_names_words(m.group(1))}.",
                                          repr_names(m.group(1))[0])))
            continue
        if _NO_SCORES_RX.match(x):
            out.append(("warn", "No profile carries format scores, so the formats would be made but nothing would use "
                                "them. Name the profiles your titles use on Settings → Libraries."))
            continue
        m = _UPG_OFF_RX.match(x)
        if m:
            out.append(("warn", f"{m.group(1)} has Upgrades Allowed off, so its new scores never upgrade a file. Turn "
                                "it on in Radarr/Sonarr, or on Profiles."))
            continue
        if "is under the floor" in x and "not raised" in x:
            out.append(("held", sentence(plural_fix(x)).rstrip(".") + "."))
            continue
        warn = x.startswith("!!")
        t = sentence(plural_fix(x.lstrip("! ").strip())).rstrip(".") + "."
        out.append(("warn" if warn else "info", t))
    return out


_HELD_SHORT_RX = (
    (re.compile(r"Moves out of (.+?) are held back\b"), lambda m: f"moves out of {m.group(1)}"),
    (re.compile(r"(\d+) formats? this tool doesn't use (?:was|were) left in place"),
     lambda m: f"{plural(_int(m.group(1)), 'unused format')} not deleted"),
    (re.compile(r"Left in place, because its conditions"), lambda m: "a format of yours not deleted"),
    (re.compile(r".*\bis under the floor\b"), lambda m: "a size floor not raised"))


def held_short(t):
    """a held-back sentence from plan_note_items as a few words that name it: "moves out of Keep or Efficient" """
    t = str(t or "")
    for rx, words in _HELD_SHORT_RX:
        m = rx.match(t)
        if m:
            return words(m)
    first = re.split(r"[:.;]", t, maxsplit=1)[0].strip()
    return (first[:57] + "…") if len(first) > 58 else (first[:1].lower() + first[1:])


def plan_note_counts(items):
    """" · held back: moves out of Keep or Efficient · 1 warning" for a library's fold, from plan_note_items: what is
    held back is named, never only counted"""
    c = collections.Counter(k for k, _ in items)
    held = "; ".join(dict.fromkeys(held_short(t) for k, t in items if k == "held"))
    return "".join(f" · {w}" for w in ("held back: " + held if held else "",
                                       plural(c["warn"], "warning") if c["warn"] else "",
                                       plural(c["info"], "note") if c["info"] else "") if w)


_HELD_PARTS_RX = re.compile(r"(Moves out of .+? are held back): (.*?)\. (Until that is fixed, .*)\Z", re.S)


def _named_part_html(t, lead="", names=None, more=False):
    """"words: A, B, C" as the words on a line and the names one a line under them (three or more), else one line.
    names: the names exactly as arrtool listed them (NoteText), never split at commas; [] or a NoteText without
    names: one line (its names can't be told apart). Plain text: only a list of quoted names is one (1.1.10: a
    sentence was cut into bullets at its commas)"""
    head, sep, tail = str(t).partition(": ")
    if names is None and isinstance(t, NoteText):
        names, more = t.names, t.more
        if names is None:
            names = []
    elif names is None:
        got, more = repr_names(tail.strip().removesuffix(".").strip("[]")) if sep else (None, False)
        names = got or []
    if len(names) >= 3 and sep and len(head) <= 160:
        shown = names[:40]
        rest = len(names) - len(shown)
        return (f"<span class=ln>{lead}{_e(head)}:</span><ul class=fxlines>"
                + "".join(f"<li>{_e(x)}</li>" for x in shown)
                + (f"<li>and {rest} more</li>" if rest > 0 else "<li>and more</li>" if more else "") + "</ul>")
    return f"<span class=ln>{lead}{_e(t)}</span>"


def plan_note_html(t, lead=""):
    """one plan note in lines (1.0.10, 36): what is held back, why (its titles one a line), then until when; a note
    that names three or more things lists them, never one run-on sentence"""
    m = _HELD_PARTS_RX.match(str(t))
    if m:
        names = t.names if isinstance(t, NoteText) else None
        return (f"<span class=ln>{lead}{_e(m.group(1))}:</span>"
                + _named_part_html(sentence(m.group(2)) + ".", names=names if names is not None else [],
                                   more=getattr(t, "more", False))
                + f"<span class='ln mut'>{_e(m.group(3))}</span>")
    return _named_part_html(t, lead)


def plan_notes_html(items):
    """a library's notes as sentences, above its changes"""
    if not items:
        return ""
    word = {"held": "<b class=warn>Held back:</b> ", "warn": "<b class=warn>⚠</b> ", "info": ""}
    return "<ul class=plannotes>" + "".join(f"<li>{plan_note_html(t, '' if 'held back' in t else word[k])}</li>"
                                            for k, t in items) + "</ul>"


UNLIST_POST = "/changes/unlist"


def gone_titles_html(lib):
    """1.2.8 (M2-1): under a library's held-back moves: the deleted titles on its lists, and the one button that stages
    taking them off. "" when there is none, or the plan's answer was too short to tell"""
    rows = [r for r in lib.get("gone") or [] if isinstance(r, dict)]
    if not rows:
        return ""
    names = list(dict.fromkeys(gone_name(r) for r in rows))
    left = _int(lib.get("gone_of")) - len(rows)
    return ("<details><summary>" + plural(len(names), "listed title") + (" isn't" if len(names) == 1 else " aren't")
            + " in this library any more</summary><ul class=alist>" + "".join(f"<li>{_e(x)}</li>" for x in names) + "</ul></details>"
            + post_form(UNLIST_POST, {"instance": lib.get("instance") or "", "plan": lib.get("plan_at") or ""},
                        f"Take {'it' if len(names) == 1 else f'these {len(names)}'} off the lists", "small",
                        aria=f"Take {plural(len(names), 'title')} off the lists of {lib.get('instance')}")
            + "<p class=mut>Only stages it: the lists change when you Apply. Just rebuilt this library's app? Wait until all titles are back."
            + (f" {plural(left, 'other entry', 'other entries')} may be a renamed title, so "
               f"{'it stays' if left == 1 else 'they stay'} and moves are still held back." if left > 0 else "") + "</p>")


def held_moves_html(pd):
    """the top of Changes: each library whose moves out of Keep / Efficient are held back, what and why in words, then
    what to do, with where the lists are and the command line folded. Never a way around it: the plan holds them
    until the lists are fixed and it runs again"""
    rows = []
    for lib in (pd or {}).get("libraries") or []:
        if not isinstance(lib, dict):
            continue
        for k, t in plan_note_items(lib.get("notes")):
            if k == "held" and t.startswith("Moves out of"):
                rows.append(f"<li>{plan_note_html(t, '<b>' + _e(lib.get('instance')) + '</b>: ')}{gone_titles_html(lib)}</li>")
    if not rows:
        return ""
    return ("<div class=heldmoves id=held><h3>Held back until you fix it</h3><ul class=heldlist>"
            + "".join(rows) + "</ul><p><b>To fix it:</b> correct your style lists (take out a title that "
            "was deleted, or correct one that was renamed), then <a href='#plan'>run plan again</a>. "
            "<a href='/help#" + gloss_id("Keep this copy and Efficient") + "'>What Keep and Efficient do</a></p>"
            "<details class=hfold><summary>Where the lists are, and the command line</summary><p class=mut>The "
            "lists are kept in <code>overlay.json</code> in the config folder (<a href='/system/about'>About</a> "
            "shows where). A title that was deleted or renamed has no page here: take it out of "
            "<code>overlay.json</code> or correct it there by hand (or pin it with overlay-pin, below), then Run plan "
            f"again.</p><p class=mut><b>Command line:</b> {cli_code('overlay-pin')} shows each "
            "listed title with the id it would pin, so a renamed title is still found. With <code>--apply</code> it "
            "adds them to the lists. Then run plan again.</p></details></div>")


def plan_change_html(what, change):
    """one plan row's change, a part a line. A profile with many: its settings and six lines in all, the other scores fold"""
    parts = split_top_semis(list_text(change)) if str(what).startswith("Quality profile ") else []
    shown, rest = settings_first(parts, 6)                # told apart by the plan's own words: a setting never folds
    if len(rest) < 2:
        return semi_lines(score_field_words(change) if parts else change)
    return ("<br>".join(_e(score_field_words(x)) for x in shown) + f"<details><summary>and {len(rest)} more scores</summary>"
            + "<br>".join(_e(x) for x in rest) + "</details>")


def render_plan_rows(lib):
    """a library's plan as a table in words, with the plan's own text folded under it"""
    rows, fold = lib.get("rows") or [], ""
    notes = plan_notes_html(plan_note_items(lib.get("notes")))
    if lib.get("setup"):
        # 1.2.3 (FIRST-3): before the first full Apply the new formats are one closed line under the rows that change what
        # is there. Only plain new formats fold: every other row stays
        new = [a for a, b in rows if b == PLAN_NEW_FORMAT]
        rows = [(a, b) for a, b in rows if len(new) < 2 or b != PLAN_NEW_FORMAT]
        if len(new) > 1:
            fold = (f"<details class=plannew><summary>Adds {plural(len(new), 'format')}</summary><ul class=alist>"
                    + "".join(f"<li>{_e(a.removeprefix('Format '))}</li>" for a in new) + "</ul></details>")
    if not rows:
        table = notes + ("" if fold else "<p class=mut>No changes for this library.</p>")
    else:
        table = notes + ("<table class=chg><tr><th>What</th><th>Change</th></tr>" + "".join(
            # a change of several parts ("score …: 600 -> 800; Qualities: …"): one part a line
            f"<tr><td>{_e(a)}</td><td>{plan_change_html(a, b)}</td></tr>" for a, b in rows) + "</table>")
    return (table + fold + f"<details class=plantext><summary>The plan's own text</summary><p class=mut><span class=ln>The same changes as the command line prints them.</span><span class=ln>CF = custom format.</span><span class=ln>SIZE FLOOR = a quality's minimum size.</span><span class=ln>MOVE = titles moved to another profile.</span><span class=ln>note = something the plan left alone, and why.</span></p><pre>{_e(lib.get('text'))}</pre></details>")


# Changes counts profiles, Profiles counts settings: each page says which unit it counts (robustness review 5)
PLAN_PROFILES_UNIT = ("“Profiles changed” counts each profile once, however many of its settings and format scores "
                      "change. Profiles lists each setting.")
PLAN_COUNT_WORDS = {"created": ("format added", "formats added"), "adopted": ("format renamed", "formats renamed"),
                    "updated": ("format updated", "formats updated"), "deleted": ("format deleted", "formats deleted"),
                    "profiles": ("profile changed", "profiles changed"), "moves": ("title moved", "titles moved"),
                    "other": ("other change", "other changes")}


def plan_counts_words(summary):
    """one library's plan counts as words, only the ones that aren't 0: '1 format updated, 2 profiles changed'"""
    bits = []
    for k, _ in PLAN_SUMMARY_COLS:
        n = _int((summary or {}).get(k))
        if n:
            one, many = PLAN_COUNT_WORDS[k]
            bits.append(f"{n} {one if n == 1 else many}")
    return ", ".join(bits) or "no changes"


def plan_result_html(pl, counted="", pill="", busy=False):
    """step 2's last plan as a summary card (1.0.9 item 17), one fact a line: when and how it went (and its pill:
    current, applied, out of date), then each count of plan_total_words ("7 changes planned in 3 libraries", "1 format
    delete"), or, with no count, the line the plan printed. busy: a new plan runs, so this one is the previous one"""
    cls = "ok" if pl.get("rc") == 0 else "bad"
    said = [x for x in (str(counted).split("; ") if counted else
                        [summary_text(pl.get("changes") or pl.get("summary"))]) if str(x or "").strip()]
    # 1.1.2 live review (core-8, mobile-10): out of date is the plan's state now, never "ok" beside it: "Last plan
    # 17 h ago (now out of date)"; the stepper card at the top says why, with the one Run plan again
    stale = "out of date" in pill and pl.get("rc") == 0
    return (f"<div class='sc planres'><ul class=sc-facts><li>{'Previous plan' if busy else 'Last plan'} "
            f"{_when(pl.get('at'))}"
            + (" <span class=warn>(now out of date)</span>" if stale else
               f": <b class={cls}>{'ok' if pl.get('rc') == 0 else 'failed'}</b>" + (f" {pill}" if pill else ""))
            + "</li>" + "".join(f"<li>{_e(sc_line(x))}</li>" for x in said)
            + "</ul></div>")


def plan_lib_changes(lib):
    """does this library of the plan change anything (its counts, or its changes number when it has no counts)"""
    s = lib.get("summary") if isinstance(lib, dict) else None
    if isinstance(s, dict):
        return _int(lib.get("changes")) > 0 or plan_counts_words(s) != "no changes"
    return _int((lib or {}).get("changes")) > 0 if isinstance(lib, dict) else False


def render_plan_summary(pd, words=False):
    """the formats the plan leaves scored that it didn't build (double scoring); words: also one line per library with
    its counts in words (the Apply confirm, where a table is wider than the dialog)"""
    libs = [x for x in pd.get("libraries") or [] if isinstance(x.get("summary"), dict)]
    out = []
    if libs and words:
        out.append(apply_confirm_counts(libs))
    fo = [f for f in pd.get("foreign") or [] if isinstance(f, dict)]
    if fo and words:
        # the Apply confirm: Apply changes nothing about them but the ones set to stop scoring (in the counts above)
        left = [f for f in fo if not f.get("zeroed")]
        if left:
            out.append(f"<p class=mut>{plural(len(left), 'format')} you didn't build "
                       f"{'stays' if len(left) == 1 else 'stay'} as {'it is' if len(left) == 1 else 'they are'} "
                       "(you can decide them on Changes).</p>")
    elif fo:
        rows = "".join(f"<tr><td>{_e(f.get('instance'))}</td><td>{_e(f.get('name'))}"
                       f"{' <span class=mut>(kept scored)</span>' if f.get('kept') else ''}</td><td>" +
                       _e("; ".join(f"{p[0]} {p[1]:+d}" for p in f.get("profiles") or []
                                    if isinstance(p, list) and len(p) == 2 and isinstance(p[1], int))) + "</td></tr>"
                       for f in fo[:200])
        out.append(f"<details class=hfold><summary>{plural(len(fo), 'format')} you didn't build still "
                   f"{'carries' if len(fo) == 1 else 'carry'} a score (optional)</summary><p class=mut>Those points "
                   "add to the rank scores, so a release can be counted twice (a TRaSH or Recyclarr set left in "
                   "place does this). "
                   + (own_over_html(pd) + " " if own_over_html(pd) and not fmt_x265_left(pd) else
                      "Leaving them is safe: the plan keeps them as they are. " if not fmt_x265_left(pd) else
                      f"The plan keeps them as they are, but {_e(', '.join(x[1] for x in fmt_x265_left(pd)[:3]))} stops "
                      "x265 releases. ") + "Set them to 0 in "
                   "Radarr/Sonarr, turn the other sync tool off for this library, or press Keep it scored as it is on Changes "
                   "if you mean it.</p>"
                   "<table><tr><th>library</th><th>format</th><th>scores</th></tr>" + rows + "</table></details>")
    return "".join(out)


SIM_LANE_WORDS = {"x264": "x264 files that would upgrade to x265", "cf_score": "below their profile's upgrade until score",
                  "cutoff": "below the quality cutoff", "missing": "missing files"}


def lane_label(lane):
    """an estimate lane's words where they start a row or caption: a capital first letter ("Below their profile's
    target score"), x264 keeping its small x"""
    w = SIM_LANE_WORDS.get(lane, str(lane))
    return w if re.match(r"[a-z]\d", w) else w[:1].upper() + w[1:]


def size_words(gb):
    """a size in GB as words: TB from 1000 GB, whole GB from 10, one decimal below"""
    gb = abs(float(gb))
    return f"{gb / 1000:.1f} TB" if gb >= 1000 else f"{gb:.0f} GB" if gb >= 10 else f"{gb:.1f} GB"


EST_SAME_SHARE = 0.02       # an estimated change under 2% of the files' size (or under 1 GB) is "about the same size"


def size_shown(gb):
    """a size in GB rounded the way size_words writes it (whole GB from 10, one decimal below, TB to 0.1), as GB:
    a total of rows sums the numbers the rows show, so "28 + 106" is headlined 134, not 135 (review 7, 14)"""
    g = float(gb)
    a = abs(g)
    r = round(a / 1000, 1) * 1000 if a >= 1000 else float(round(a)) if a >= 10 else round(a, 1)
    return r if g >= 0 else -r


def est_saved_words(est, size_now=None):
    """an estimate's GB saved in words: "about 5.9 TB smaller", "about 189 GB larger", "about the same size" or
    "unknown" (never a negative number, never a doubled ~)"""
    if not isinstance(est, (int, float)) or isinstance(est, bool) or est != est or abs(est) == float("inf"):
        return "unknown"                       # not a number, or nan / inf: never "about nan GB larger"
    near = max(1.0, EST_SAME_SHARE * size_now) if isinstance(size_now, (int, float)) and size_now == size_now \
        and abs(size_now) != float("inf") else 1.0
    if abs(est) < near:
        return "about the same size"
    return f"about {size_words(est)} {'smaller' if est > 0 else 'larger'}"


def clean_estimate(est):
    """a kept estimate (state/day-one-estimate.json) in the shape the pages read: instances a dict of libraries, each
    with mix a list of dicts and lanes a dict of dicts, notes a list of text; anything of another shape is left out
    (a file edited by hand or by another version must not take Changes down)"""
    est = est if isinstance(est, dict) else {}
    out = {k: v for k, v in est.items() if k not in ("instances", "notes")}
    insts = est.get("instances") if isinstance(est.get("instances"), dict) else {}
    out["instances"] = {}
    for n, res in insts.items():
        if not isinstance(res, dict):
            continue
        res = dict(res)
        res["mix"] = [m for m in res.get("mix") if isinstance(m, dict)] if isinstance(res.get("mix"), list) else []
        res["lanes"] = {k: v for k, v in res["lanes"].items() if isinstance(v, dict)} \
            if isinstance(res.get("lanes"), dict) else {}
        out["instances"][str(n)] = res
    out["notes"] = [x for x in est["notes"] if isinstance(x, str)] if isinstance(est.get("notes"), list) else []
    return out


SIM_MIX_SHOWN = 6           # an estimate's ranks shown per library before "N more"
NO_RANK = "(no rank)"


def sim_mix_rows(mix):
    """an estimate's ranks in ladder order (best first: by the rank's score, kept by arrtool), "(no rank)" left out
    (said once under the tables). An estimate made before the score was kept stays in its own order."""
    rows = [m for m in mix or [] if isinstance(m, dict) and m.get("tier") != NO_RANK]
    if any(isinstance(m.get("score"), int) for m in rows):
        rows.sort(key=lambda m: arrtool.ladder_key(m.get("tier"), _int(m.get("files")),
                                                   {m.get("tier"): m.get("score")} if isinstance(m.get("score"), int)
                                                   else {}))
    return rows


def grouped_table(cols, groups, cls=""):
    """one table for row groups that share its columns: cols [(label, numeric)], groups [(subheading, [[cell html,
    ...]], html under the group or "")]. A subheading is a row of its own (a th across the table); a column empty in
    every row is left out; numbers right-aligned in their own column. Cards on a phone, like any table."""
    keep = [i for i in range(len(cols)) if any(str(r[i]).strip() for _, rows, _t in groups for r in rows)]
    w = len(keep)
    out = ["<table" + (f" class={cls}" if cls else "") + ">" + "<tr>" + "".join(
        f"<th{' class=num' if cols[i][1] else ''}>{_e(cols[i][0])}</th>" for i in keep) + "</tr>"]
    for head, rows, tail in groups:
        out.append(f"<tr class=tsub><th colspan={w}>{_e(head)}</th></tr>")
        out += ["<tr>" + "".join(f"<td{' class=num' if cols[i][1] else ''}>{r[i]}</td>" for i in keep) + "</tr>"
                for r in rows]
        if tail:
            out.append(f"<tr><td colspan={w}>{tail}</td></tr>")
    return "".join(out) + "</table>"


def estimate_beside_html(got, lanes):
    """under a library's estimate, what really happened there (from the upgrade report's stored counts): how often its
    searches for a better copy brought one, and the sizes before and after of the x264 files x265 really replaced
    (N7-2: it checks the estimate, it never prices it). Each says it is too early until there is enough. lanes: the
    estimate's own, for its share. "" with no report, or one from before 1.1.9"""
    if not isinstance(got, dict):
        return ""
    out, c = [], arrtool.found_counts(got.get("results"), ("x264", "cf_score"))
    if c:
        out.append(f"{_e(found_rate_words(c, 'a better copy', 'searches here'))}.")
    sw = got.get("x265_swaps") if isinstance(got.get("x265_swaps"), dict) else None
    if sw:
        n, days, need = _int(sw.get("files")), _int(sw.get("days")), arrtool.SWAP_PAIRS_MIN
        old, new = _num(sw.get("old_bytes")), _num(sw.get("new_bytes"))
        no = max(0, _int(sw.get("unsized")))
        did = (f"x265 replaced {plural(n + no, 'x264 file')} in the last {days} days"
               + (f" ({n:,} with both sizes known, {no:,} without)" if no else ""))
        if n < need or old <= 0:
            out.append(f"Too early to check the sizes: {did}, and it takes {need}" + (" with both sizes" if no else "") + ".")
        else:
            x = lanes.get("x264") if isinstance(lanes.get("x264"), dict) else {}
            est, size = x.get("est_saved_gb"), x.get("size_gb")
            size = x["est_size_gb"] if "est_size_gb" in x else size     # what the estimate covers (1.3.0)
            pct = lambda saved, of: f"{abs(saved) * 100 / of:.0f}% {'smaller' if saved >= 0 else 'larger'}"     # noqa: E731
            if no:
                did = (f"x265 replaced {plural(n + no, 'x264 file')} in the last {days} days. Both sizes are known for {n:,} of "
                       "them")
            out.append(f"{did}: {_e(size_words(old / 1e9))} before, {_e(size_words(new / 1e9))} after "
                       f"({pct(old - new, old)})."
                       + (f" The estimate below goes by {pct(est, size)}." if isinstance(est, (int, float)) and
                          _num(size) > 0 else ""))
    return ("<p class=mut><b>What really happened here</b></p><ul class='alist mut'>"
            + "".join(f"<li>{x}</li>" for x in out) + "</ul>") if out else ""


def render_simulate(sim, first=False, nothing=False, beside=None, conf=None, players=None):
    """the plan's day-one estimate (arrtool.day_one_estimate), folded: one fold per library with its ranks in ladder
    order (SIM_MIX_SHOWN, the rest under "N more") and what would upgrade. Every number is labeled an estimate; a lane
    the snapshot can't judge says unknown. first: kept for callers; the fold stays closed (the summary at the top
    says what matters). nothing: the plan changes nothing, so the numbers are what today's live scores do, not
    something this plan adds. beside: {library: what its searches and swaps really brought} (estimate_beside_html). conf: the sweep config, for the days (price_words). players: watch-audit's player_codecs"""
    if not sim:
        return ""
    out = ["<details class=estimate id=estimate><summary><b>Estimate</b>: " +
           ("what the upgrade search is looking for with today's scores, per library" if nothing else
            "what this plan would do to your library, per library") + "</summary>"]
    if sim.get("error"):
        out.append(f"<p class=warn>No estimate: {_e(sim['error'])}</p></details>")
        return "".join(out)
    if sim.get("pending"):
        out.append("<p class=mut>Not made yet: the estimate is made in the background after each plan and each "
                   "audit, never while this page loads. Run plan again to make it now.</p></details>")
        return "".join(out)
    out.append(f"<p class=mut>ESTIMATE, not a promise: scored offline from the files the last audit saw "
               f"({when_text(sim.get('files_at')) if sim.get('files_at') else 'never'}), with "
               + ("the scores that are live now (this plan changes none of them)" if nothing else
                  "this plan's scores and moves") + ". Sizes come from your own "
               "files: GB per hour at the same resolution. Real releases differ, and the upgrade search takes a few titles a day.</p>"
               + players_html(players, short=True))
    notes = [x for x in sim.get("notes") or [] if not sim_no_snapshot(x)]
    if any(sim_no_snapshot(x) for x in sim.get("notes") or []):
        out.append(no_estimate_html())
    if notes:
        out.append(f"<p class=mut>{plural(len(notes), 'note')} about this estimate: shown at the top, under "
                   "Look at these first.</p>")
    unknown, no_gb, ranked, noup, no_rank = set(), [], {}, {}, {}
    unmon = {}                               # 1.1.8: files that could upgrade, but the search never looks for them
    no_gb_why = []
    for n, res in (sim.get("instances") or {}).items():
        if not isinstance(res, dict):
            continue
        if isinstance(res.get("ranked_x265"), int):
            ranked[n] = res["ranked_x265"]
        if _int(res.get("noup_files")):
            noup[n] = _int(res.get("noup_files"))
        if _int(res.get("unmon_files")):
            unmon[n] = _int(res.get("unmon_files"))
        nr = sum(_int(m.get("files")) for m in res.get("mix") or [] if isinstance(m, dict) and m.get("tier") == NO_RANK)
        if nr:
            no_rank[n] = nr
        lanes = [(lane, ln or {}) for lane, ln in (res.get("lanes") or {}).items() if isinstance(ln or {}, dict)]
        x264 = dict(lanes).get("x264") or {}
        nx = _int(x264.get("files"))
        xw = f"{nx:,} x264 file{'' if nx == 1 else 's'} could upgrade"      # 1.3.0 (X10-2): most searches find nothing
        ew = est_saved_words(x264.get("est_saved_gb"), x264.get("size_gb"))
        ew = f"up to {ew}" if ew.endswith("smaller") else ew
        head = (f" · {xw}. {ew[:1].upper()}{ew[1:]} if {'it' if nx == 1 else 'each'} found a copy"
                if nx and ew != "unknown" else f" · {xw}" if nx else "")
        out.append(f"<details class=planlib><summary><b>{_e(n)}</b>{_e(head)}</summary>")
        got = (beside or {}).get(n)
        really, sw = estimate_beside_html(got, dict(lanes)), got.get("x265_swaps") if isinstance(got, dict) else None
        # 1.3.0 (M5-4): enough real swaps to show sizes: they come first, the estimate second
        lead = isinstance(sw, dict) and _int(sw.get("files")) >= arrtool.SWAP_PAIRS_MIN and _num(sw.get("old_bytes")) > 0
        if lead:
            out.append(really)
        out += [f"<p>{_e(w)}</p>" for w in price_words(dict(lanes), got, conf)]
        rows = sim_mix_rows(res.get("mix"))
        # 1.1.3 (CHG-2): points this estimate couldn't count (an estimate from before 1.1.3 counted none of them)
        if res.get("own_missing") or "own_missing" not in res and _int((dict(lanes).get("cf_score") or {}).get("files")):
            nm = [x[0] for x in res.get("own_missing") or [] if isinstance(x, list) and x]
            out.append("<p class=mut>Scored without " + (_e(own_missing_words(nm)) if nm else
                       "your formats that are only in Radarr/Sonarr") + ".</p>")
        gl = []
        if rows:
            def rk(m):
                mg = m.get("median_gb")
                return [_e(m.get("tier")), f"{_int(m.get('files')):,}",
                        f"{_e(mg)} GB median" if isinstance(mg, (int, float)) else "", ""]
            more = rows[SIM_MIX_SHOWN:]
            tail = (f"<details class='hmore flat'><summary>{len(more)} more rank{'s' if len(more) > 1 else ''}"
                    "</summary><ul class=alist>" + "".join(
                        f"<li>{_e(m.get('tier'))}: {plural(_int(m.get('files')), 'file')}"
                        + (f", {_e(m.get('median_gb'))} GB median" if isinstance(m.get("median_gb"), (int, float))
                           else "") + "</li>" for m in more) + "</ul></details>") if more else ""
            gl.append(("Ranks, best first", [rk(m) for m in rows[:SIM_MIX_SHOWN]], tail))
        if nr:
            out.append(f"<p class=mut>{NO_RANK}: {plural(nr, 'file')} (see below).</p>")
        unknown.update(SIM_LANE_WORDS.get(lane, lane) for lane, ln in lanes if ln.get("files") is None)
        known = [(lane, ln) for lane, ln in lanes if ln.get("files") is not None]
        if known:
            up = []
            for lane, ln in known:
                if ln.get("est_saved_gb") is None and _int(ln.get("files")):
                    if n not in no_gb:
                        no_gb.append(n)
                    no_gb_why.append((n, lane, _int(ln.get("files")), ln.get("target_files"), ranked.get(n)))
                size = ln.get("size_gb")
                none_ = not _int(ln.get("files"))            # nothing in this lane: no size, no estimate
                up.append([_e(lane_label(lane)), f"{_int(ln.get('files')):,}",
                           "-" if none_ else f"{_e(size_words(size))} now" if isinstance(size, (int, float)) else "",
                           "-" if none_ else _e(est_saved_words(ln.get("est_saved_gb"), size)
                                                + (f" for {_int(ln['est_files']):,} of them" if 0 < _int(ln.get("est_files"))
                                                   < _int(ln.get("files")) else ""))])
            gl.append(("Would upgrade", up, ""))
        if gl:
            # one table per library: the ranks and what would upgrade share its columns, so Files lines up
            out.append(grouped_table((("Name", False), ("Files", True), ("Size", True), ("Est. change", True)), gl,
                                     "simtab"))
        if not lead:
            out.append(really)
        out.append("</details>")
    if no_rank:
        # one library a line
        out.append(f"<p class=mut><b>{NO_RANK}</b>: files whose name has no release group, so no rank format matches "
                   "them:</p><ul class='alist mut'>" + "".join(f"<li>{_e(n)}: {plural(c, 'file')}</li>"
                                                            for n, c in no_rank.items())
                   + "</ul><p class=mut>The <a href='/naming'>Naming fix</a> helps: it renames them with their "
                   "group.</p>")
    if no_gb:
        # why a GB figure is "unknown", with each library's count of files to measure from; the README's rough
        # guide stays words here, never a number in the table
        k = arrtool.SIMULATE_MIN_SAMPLE
        rows_ = []
        # one kind of file for every library: named once, in the caption, not under each library
        one_lane = len({x[1] for x in no_gb_why[:6]}) == 1
        cap_ = (f"<caption>{_e(lane_label(no_gb_why[0][1]))}</caption>" if one_lane and no_gb_why else "")
        for n_, lane_, files_, target_, ranked_ in no_gb_why[:6]:
            tgt = target_ if isinstance(target_, int) else ranked_
            rows_.append(f"<tr><td>{_e(n_)}" + ("" if one_lane else
                                                  f"<div class=mut>{_e(lane_label(lane_))}</div>") + "</td>"
                         f"<td class=num>{files_:,}</td><td class=num>{f'{tgt:,}' if isinstance(tgt, int) else '–'}</td></tr>")
        # folded: why a number is missing is detail. One sentence, then each library's two counts (not a clause each)
        out.append(f"<details class=planlib><summary>Why unknown?</summary><p class=mut>An estimate needs at least {k} "
                   f"files on each side: files that would upgrade, and files already at the target to measure "
                   "from. Only files at the same resolution and with a known running time are compared (the audit notes the "
                   "time since 1.3.0). As a rough guide, a careful x265 encode of a 10 GB x264 film is often 4 to 6 GB (<a href='"
                   + REPO_URL + "#how-much-space' target=_blank rel=noopener>How much space? ↗</a>).</p>"
                   "<table class=simwhy>" + cap_ + "<tr><th>library</th><th class=num>to upgrade</th><th class=num>to measure from"
                   "</th></tr>" + "".join(rows_) + "</table></details>")
    if noup:
        # files on a profile with upgrades off that the plan doesn't turn on can't upgrade: not counted
        out.append("<p class=mut>Not counted: " + "; ".join(
            f"{_e(n)}: {plural(c, 'file')} on <a href='{_e(page_url('/profiles', lib=n))}#lib-{_e(n)}'>profiles with "
            "upgrades off</a>"
            for n, c in noup.items()) + " (the plan turns Upgrades Allowed on only for the profiles a library "
            "scores).</p>")
    if unmon:
        out.append("<p class=mut>Not counted, because they aren't monitored or are specials the upgrade search skips:</p><ul "
                   "class=mut>" + "".join(f"<li>{_e(n)}: {plural(c, 'file')}</li>" for n, c in unmon.items()) + "</ul>")
    if unknown:
        out.append(f"<p class=mut>Not estimated: {_e(', '.join(sorted(unknown)))} (the audit lists files, not titles "
                   "without one).</p>")
    out.append("</details>")
    return "".join(out)


# a Managed library whose name suggests concerts, music or sports: its files rarely have x265 releases to upgrade to
UNUSUAL_LIB_RX = re.compile(r"concert|music|sport|snow|skate|surf|(?<![a-z])ski|fitness|workout|standup|comedy", re.I)


def apply_lib_cells(lib, est):
    """one library's row in What Apply changes -> (formats, profiles, other, may upgrade, space), each a short text;
    "" for nothing (the table shows a dash). None when the plan changes nothing there."""
    sm = lib.get("summary") if isinstance(lib.get("summary"), dict) else {}
    if not _int(lib.get("changes")):
        return None
    made, took, upd, gone = _int(sm.get("created")), _int(sm.get("adopted")), _int(sm.get("updated")), \
        _int(sm.get("deleted"))
    fm = []
    if made or took:
        fm.append(", ".join([f"{made} new"] * bool(made) + [f"{took} renamed"] * bool(took)))
    if upd:
        fm.append(f"{upd} updated")
    if gone:
        fm.append(f"{gone} deleted (see below)")
    on = [str(x) for x in lib.get("upgrades_on") or []]
    # review 4 (A1): each cell names what it counts ("2 profiles"), so it reads apart from Profiles' settings
    pr = plural(_int(sm.get("profiles")), "profile") if _int(sm.get("profiles")) else ""
    if on:
        pr = "Upgrades Allowed turns on for " + ", ".join(on[:3]) + (
            f" and {len(on) - 3} more" if len(on) > 3 else "")
    ot = []
    if _int(sm.get("moves")):
        ot.append(f"{plural(_int(sm['moves']), 'title')} moved to another profile")
    if _int(sm.get("other")):
        said = [str(x) for x in lib.get("other_words") or []]
        ot.append(", ".join(said) if said else f"{_int(sm['other'])} (sizes, naming or settings)")
    lanes = (est or {}).get("lanes") if isinstance((est or {}).get("lanes"), dict) else {}
    x = lanes.get("x264") if isinstance(lanes.get("x264"), dict) else {}
    c = lanes.get("cf_score") if isinstance(lanes.get("cf_score"), dict) else {}
    up = ", ".join([f"{_int(x.get('files')):,} x264 files → x265"] * bool(_int(x.get("files")))
                   + [f"{_int(c.get('files')):,} files below their profile's upgrade until score"] * bool(_int(c.get("files"))))
    return ", ".join(fm), pr, ", ".join(ot), up, search_space_words([est])


def upgrade_cell_html(words):
    """what the search may upgrade, each kind on a line of its own (1.3.0: one line of both ran to four in its column)"""
    return "".join(f"<div>{_e(w)}</div>" for w in words.split(", "))


def space_cell_html(words):
    """search_space_words's sentence in a narrow table cell: the sum, then each side on a line of its own"""
    net, both, sides = words.partition(" in all: ")
    return _e(net + " in all:") + "".join(f"<div>{_e(s)}</div>" for s in sides.split(", ")) if both else _e(words)


def search_space_words(ests):
    """1.1.3 (CHG-4): the space the upgrade search may save or add in these libraries, both ways: x264 files that
    become x265 (mostly smaller) and files that move to a better release (mostly larger). "" when neither is known.
    Each side sums the numbers its rows show; when both count, the difference comes first"""
    gb, size, blind = {"x264": 0.0, "cf_score": 0.0}, {"x264": 0.0, "cf_score": 0.0}, False
    for est in ests:
        lanes = (est or {}).get("lanes") if isinstance((est or {}).get("lanes"), dict) else {}
        for k in gb:
            ln = lanes.get(k) if isinstance(lanes.get(k), dict) else {}
            if not _int(ln.get("files")):
                continue
            g, s = ln.get("est_saved_gb"), ln.get("size_gb")
            s = s if isinstance(s, (int, float)) and not isinstance(s, bool) else 0
            w = est_saved_words(g, s or None)
            blind = blind or (w == "unknown" and k == "cf_score")
            if w not in ("unknown", "about the same size"):
                gb[k] += size_shown(g)
            size[k] += s
    a, b = [est_saved_words(gb[k], size[k] or None) if gb[k] else "" for k in ("x264", "cf_score")]
    a, b = [w if w != "about the same size" else "" for w in (a, b)]
    if a and b:
        net = est_saved_words(gb["x264"] + gb["cf_score"], sum(size.values()) or None)
        return f"{net} in all: {a} from x264 files, {b} from better releases for the others"
    if a and blind:
        return f"{a} from x264 files (better releases for the others: size not known)"
    if a or b:
        return a or f"{b} from better releases"
    return "about the same size" if any(size.values()) and not blind else ""


def apply_unusual_note(n, est, done=()):
    """a note (not a block) under a Managed library whose name suggests concerts, music or sports. Only until its
    first full Apply (done: library-setup.json): then the owner has confirmed it is meant to be Managed (1.1.3,
    CHG-5). A renamed library is a new one, so the note is back"""
    if not UNUSUAL_LIB_RX.search(str(n)) or n in (done or ()):
        return ""
    x = ((est or {}).get("lanes") or {}).get("x264") if isinstance((est or {}).get("lanes"), dict) else None
    k = _int((x or {}).get("files"))
    return ("<div class=warn>⚠ Its name suggests concerts, music or sports"
            + (f": {k:,} x264 files would become upgrade candidates" if k else "")
            + ". Check this library should be Managed: "
            f"<a href='/settings?tab=libraries#lib-{_e(urllib.parse.quote(str(n), safe='-_.'))}'>Settings → "
            "Libraries</a>.</div>")


# what Keep and Stop do, in two sentences; where a choice goes and when it reaches the arr
# the two choices about a format of the owner's the plan would take over (one pair of names everywhere: the buttons,
# the prose, the recommended line and the formats map's links)
OWN_TAKE_OVER = "Let the tool take it over"
OWN_KEEP = "Keep mine separate"

# 1.1.2 (47): every button the rows show, in the buttons' own words (FMTKEEP_WORDS), "Decide later" and
# "Unstage" too (a decided row's Change… fold holds them)
FMTKEEP_EXPLAIN = (f"<b>{FMTKEEP_WORDS['keep'][0]}</b>: its points still add to or take away from this "
                   f"tool's rank scores in each profile that scores it. <b>{FMTKEEP_WORDS['zero'][0]}</b>: the plan "
                   "sets it to 0 in those profiles. The format itself stays in Radarr/Sonarr either way. "
                   f"<b>{FMTKEEP_WORDS['later'][0]}</b>: no choice yet. The plan leaves the format as it is. A row "
                   "you have decided shows its choice and <b>Change…</b>, which holds the other choices (and "
                   f"<b>Unstage</b> in place of {FMTKEEP_WORDS['later'][0]} while the choice is only staged). A "
                   "choice is staged here and saved in this tool's config. Nothing reaches Radarr or Sonarr until "
                   "you run plan again and Apply.")


def fmtkeep_state(cs):
    """{(library, format): choice} staged on Changes"""
    return {(e.get("instance"), e.get("key")): e.get("choice") for e in cs.get("edits") or []
            if isinstance(e, dict) and e.get("kind") == "fmtkeep"}


def fmtkeep_buttons(n, name, now, allowed, labels=None, first=None, arias=None):
    """the choice buttons a format row shows: every allowed choice but the one it has now, always in one order (Keep,
    Stop scoring, Decide later: the columns line up from row to row, G1 S10); first: the recommended choice, marked
    (a quiet pri button with "(recommended)" after its words; its aria label says recommended)"""
    lab = dict((c, w[0]) for c, w in FMTKEEP_WORDS.items())
    lab.update(labels or {})
    order = [c for c in FMTKEEP_WORDS if c in allowed and c != now]
    # the recommended one says "(recommended)" in its words (round 2: a tick reads as "already picked"; never color
    # alone); its aria label says "recommended". Review 3 (B4): it looks like its neighbor (29-review3-pages.css: a
    # green outline read as "already chosen" beside "0 of 7 decided"), green is for a staged choice
    # 1.1.2 (R09-4): the words of each button are fixed, so the buttons sit in fixed columns; "recommended" is a
    # small mark under the recommended one, outside the button
    return "".join(post_form(FMTKEEP_POST, {"instance": n, "name": name, "choice": c}, lab[c],
                             "small pri rowpri fkrec" if c == first else "small",
                             aria=(arias or {}).get(c) or f"{lab[c]}{' (recommended)' if c == first else ''}: "
                                                          f"{name} in {n}").replace(
        "</button></form>", "</button><span class=fkrecb>(recommended)</span></form>" if c == first else
        "</button></form>", 1) for c in order)


def int_text(v):
    """a whole number as the pages write it, with thousands separators (4,860; -1,200); anything else as it is"""
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}"
    return "" if v is None else str(v)


def fmt_scores_words(profiles, total=None):
    """a format's scores, short: "2,800 in all 3 profiles" when they are all the same, else each profile's -> (short,
    every profile's, for the hover). Review 7 (5): the formats map's form ("1080p: 2,150", "-500 in 2 of 4
    profiles"; total: the profiles the library scores, when the plan says), not a second one with plus signs"""
    ps = [(str(p[0]), p[1]) for p in profiles or [] if isinstance(p, list) and len(p) == 2
          and isinstance(p[1], int) and not isinstance(p[1], bool)]
    full = "; ".join(f"{n}: {fmt_n(v)}" for n, v in ps)
    if len(ps) > 1 and len({v for _, v in ps}) == 1:
        return same_score_words(fmt_n(ps[0][1]), len(ps), total), full
    if len(ps) == 1:
        # review 8 (8): one profile's score in the same form ("2,150 in 1 of 4 profiles (1080p)")
        return one_score_words(fmt_n(ps[0][1]), ps[0][0], total), full
    return full, full


def plan_profile_totals(pd):
    """{library: how many profiles its plan scores}, from each library's formats map (a plan from before 1.1.0 has
    none: no "of N" then)"""
    out = {}
    for lib in (pd or {}).get("libraries") or []:
        m = lib.get("map") if isinstance(lib, dict) else None
        if isinstance(m, dict) and isinstance(m.get("profiles"), list):
            out[str(lib.get("instance"))] = len(m["profiles"])
    return out


_fmt_conds, fmt_blocks_x265 = arrtool.fmt_conds, arrtool.fmt_blocks_x265


def fmt_x265_left(pd, staged=None):
    """the formats that stop x265 releases and have no choice yet -> [(library, name)]"""
    return [(n, str(f["name"])) for n, fs in fmt_by_library(pd).items() for f in fs
            if fmt_blocks_x265(f) and fmt_now(f, staged or {}, n) == "later"]


def own_over_words(pd):
    """1.1.3 (SAME-12): "together 3,830 points too many in films" while open ones pass a library's room (Profiles
    warns there: own_over, Service.own_rooms_over), else "" """
    o = (pd or {}).get("own_over") if isinstance(pd, dict) else None
    o = [(str(n), _int(v)) for n, v in sorted(o.items()) if _int(v) > 0] if isinstance(o, dict) else []
    return "together " + ", ".join(f"{plural(v, 'point')} too many in {n}" for n, v in o[:3]) + (
        f" and {plural(len(o) - 3, 'more library', 'more libraries')}" if len(o) > 3 else "") if o else ""


def own_over_html(pd, one=False):
    """the same as a sentence, with where Profiles says it; "" while they fit"""
    w = own_over_words(pd)
    if not w:
        return ""
    it = "it scores" if one else "they score"
    return (f"Leaving {'it' if one else 'them'} changes nothing, but {it} {_e(w)}, so a release {'it matches' if one else 'they match'} "
            "could rank above a better one. See <a href='/profiles'>Profiles</a>.")


def fmt_safe_words(pd, staged=None):
    """"leaving them is safe", or what isn't"""
    left = fmt_x265_left(pd, staged)
    if not left:
        over = own_over_words(pd)
        return over or "leaving them is safe"
    return f"decide {left[0][1]}: it stops x265" if len(left) == 1 else f"decide {len(left)}: they stop x265"


def fmt_recommend(f):
    """one format this tool didn't build -> (the recommended choice, keep | zero; why): arrtool's, so Profiles, doctor
    and verify advise the same (1.1.3, CHG-1)"""
    return arrtool.own_format_recommend(f)


def fmt_now(f, staged, n):
    """a format row's choice now: staged on Changes, else the plan's (kept, zeroed), else later"""
    name = str(f.get("name"))
    return staged.get((n, name)) or ("keep" if f.get("kept") else "zero" if f.get("zeroed") else "later")


def fmt_slug(n):
    """a library name as part of an anchor id"""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(n))[:60]


def fmt_by_library(pd):
    """the plan's formats this tool didn't build, per library, in the plan's order (at most 200 a library)"""
    by = collections.OrderedDict()
    for f in (pd or {}).get("foreign") or []:
        if isinstance(f, dict) and f.get("name"):
            by.setdefault(str(f.get("instance")), []).append(f)
    return collections.OrderedDict((n, fs[:200]) for n, fs in by.items())


def fmt_anchor(pd, n, name):
    """where a press on one format lands: its row on Changes (fmt-<library>-<i> for one this tool didn't build,
    own-<library>-<i> for one of the library's own), else the formats block"""
    for i, f in enumerate(fmt_by_library(pd).get(str(n)) or []):
        if str(f.get("name")) == str(name):
            return f"fmt-{fmt_slug(n)}-{i}"
    for lib in (pd or {}).get("libraries") or []:
        if isinstance(lib, dict) and str(lib.get("instance")) == str(n):
            own = [o for o in lib.get("own") or [] if isinstance(o, dict) and o.get("name")
                   and o.get("why") != "retired format"][:100]
            for i, o in enumerate(own):
                if str(o["name"]) == str(name):
                    return f"own-{fmt_slug(n)}-{i}"
    return "formats"


# a press's landing place on Changes: a format row, or the formats block
FMT_AT_RX = re.compile(r"^(?:(?:fmt|own)-[A-Za-z0-9_-]{1,60}-\d{1,3}|formats)\Z")

FMT_NOW_WORDS = {"keep": "keep it scored as it is", "zero": "stop scoring it", "later": "not decided: the plan leaves it"}


def fmt_bulk_button(n=None, count=0):
    """Use all N recommendations: stages each undecided format's recommended choice (for one library, or all); the
    server works them out again from the last plan, never from the form. The page shows one, for every library"""
    fields = {"all": "recommended"}
    if n is not None:
        fields["instance"] = n
    return post_form(FMTKEEP_POST, fields,
                     # secondary (H10): it only stages; Apply… stays the view's one filled green button
                     "Use the recommendation" if count == 1 else f"Use all {count} recommendations", "small",
                     aria=f"Use the recommendations for {count} undecided format{'s' if count != 1 else ''}"
                          + (f" in {n}" if n is not None else ""))


def fmt_undecided(pd, staged=None):
    """{library: [(format, recommended choice)]} for the formats with no choice yet"""
    staged = staged or {}
    out = collections.OrderedDict()
    for n, fs in fmt_by_library(pd).items():
        left = [(str(f["name"]), fmt_recommend(f)[0]) for f in fs if fmt_now(f, staged, n) == "later"]
        if left:
            out[n] = left
    return out


def fmt_row_sentence(why):
    """a recommendation's reason as the row's one sentence: "It pushes these releases down; …." """
    t = re.sub(r"; (\w)", lambda m: ". " + m.group(1).upper(), str(why or "").strip().rstrip("."))
    return (t[:1].upper() + t[1:] + ".") if t else ""


def fmt_holds_html(f, choice):
    """1.1.3 (CHG-1): what Stop scoring does to the files on disk, said before the button is pressed: how many it drops
    under the score where upgrades stop, or that this isn't known when stopping is the advice"""
    if not any(isinstance(p, list) and len(p) == 2 and isinstance(p[1], int) and p[1] > 0
               for p in f.get("profiles") or []) or not (_int(f.get("holds")) or choice == "zero"):
        return ""
    w = arrtool.own_stop_words(f)
    return f"<span class='mut fkrec'>{_e(w[:1].upper() + w[1:])}.</span>"


def fmtkeep_table(pd, staged=None, flash=None, plan_moved=False):
    """the formats this tool didn't build that still carry a score -> (one table, a row per format: its name and one
    sentence of what it does, its library, its score, and its buttons in one order, the recommended one marked; what it
    matches and why we recommend it in the row's Details fold; how many have no choice yet; how many in all).
    flash: (row id, html) shown right under that row. plan_moved: the plan was made before the staged choices (they
    show as staged, not as the plan's). Calm on purpose: leaving a format is safe, so no amber and no ⚠"""
    staged = staged or {}
    by = fmt_by_library(pd)
    totals = plan_profile_totals(pd)
    rows, open_all, total = [], 0, 0
    for n, fs in by.items():
        for i, f in enumerate(fs):
            name = str(f["name"])
            rid = f"fmt-{fmt_slug(n)}-{i}"
            short, full = fmt_scores_words(f.get("profiles"), totals.get(n))
            now = fmt_now(f, staged, n)
            rec, why = fmt_recommend(f)
            open_all += now == "later"
            conds = _fmt_conds(f)
            more = _int(f.get("more")) if "conds" in f else 0
            cl = (" · ".join(conds) + (f" · {more} more" if more > 0 else "")) if conds else \
                ("its conditions aren't in this plan: run plan again to see them" if "kind" not in f else "")
            rec_w = FMTKEEP_WORDS[rec][0]
            if (n, name) in staged:
                word = f"Staged: {FMT_NOW_WORDS[now]}" if now != "later" else "Staged: decide later"
            elif now == "zero":
                word = "The plan sets it to 0."
            elif now == "keep":
                word = "Kept scored as it is."
            else:
                word = ""
            if plan_moved and (n, name) in staged and now != "later":
                word += " (run plan again to see it)"
            if now == "later":
                acts = fmtkeep_buttons(n, name, now, ("keep", "zero"), first=rec)
            else:
                acts = ("<details class=fkchg><summary>Change…</summary><div class=acts>"
                        + fmtkeep_buttons(n, name, now, ("keep", "zero", "later"),
                                          labels={"later": "Unstage" if (n, name) in staged else "Decide later"},
                                          first=rec)
                        + "</div></details>")
            # 1.0.10 (36): each condition on its own line under "Matches:", never one " · " run
            matches = ([f"{c_} · {more} more" if more > 0 and i_ == len(conds) - 1 else c_
                        for i_, c_ in enumerate(conds)] if conds else [cl] if cl else [])
            det = ("<details class=fkdet><summary>Details</summary><div class=mut>"
                   + (("<span class=ln>Matches:</span><ul class=fxlines>"
                       + "".join(f"<li>{_e(x)}</li>" for x in matches) + "</ul>") if matches else "")
                   # the reason is the row's own line above: here only which button
                   # each profile's score on its own line when there are several (review 5: no "; " run)
                   + (("<span class=ln>Scores:</span><ul class=fxlines>"
                       + "".join(f"<li>{_e(x)}</li>" for x in full.split("; ")) + "</ul>") if "; " in full
                      else ln_html([f"Scores: {_e(full) or 'none'}"]))
                   + ln_html([f"We recommend <b>{_e(rec_w)}</b>."]) + "</div></details>")
            rows.append(f"<tr id='{_e(rid)}'><td><b>{_e(name)}</b>"
                        f"<span class=fkrec>{_e(fmt_row_sentence(why))}</span>"
                        + fmt_holds_html(f, rec if now == "later" else now)
                        + (f"<span class=fkstate>{_e(word)}</span>" if word else "") + det + "</td>"
                        f"<td>{_e(n)}</td><td class=mut title='{_e(full)}'>{_e(short)}</td>"
                        f"<td class='act fx'><div class=acts>{acts}</div></td></tr>")
            if flash and flash[0] == rid:
                rows.append(f"<tr class=tnote><td colspan=4>{flash[1]}</td></tr>")
        total += len(fs)
    if not rows:
        return "", 0, 0
    return ("<table class=fmttab><colgroup><col class=c-fn><col class=c-lib><col class=c-sc><col class=c-act>"
            "</colgroup><tr><th>Format</th><th>Library</th><th>Score</th><th class=act><span class=sr>Choices (the "
            "recommended one is marked)</span></th></tr>" + "".join(rows) + "</table>"), open_all, total


def apply_warnings(pd, notes, staged=None):
    """the list above Apply -> [html]: the formats table (fmtkeep_table), then the estimate's notes"""
    t = fmtkeep_table(pd, staged)[0]
    return ([t] if t else []) + [f"<li>Before you apply: {_e(x)}</li>" for x in notes or []]


FMT_OPTIONAL_HEAD = "Optional: your own formats (not made by Optimizearr)"


def fmt_block(pd, staged=None, flash=None, plan_moved=False, flash_top="", bulk=True):
    """the optional format choices (id=formats): one heading, one paragraph that says leaving them is safe, what the
    choices do (folded), how many are decided with the one Use all N recommendations, and the table. bulk=False: the
    block folds after step 3 and Use all N sits on the line under the answer instead (one on the page, S01-1).
    -> (html, undecided, total)"""
    staged = staged or {}
    rowflash = flash if flash and flash[0] != "formats" else None
    ftab, f_open, f_total = fmtkeep_table(pd, staged, rowflash, plan_moved)
    if not ftab:
        return "", 0, 0
    undecided = fmt_undecided(pd, staged)
    n_left = sum(len(v) for v in undecided.values())
    one = f_total == 1
    stops = fmt_x265_left(pd, staged)               # 1.1.3 (U4-02): leaving one of these isn't safe
    out = [f"<div class=fmtblock id=formats>{flash_top}<h3>{FMT_OPTIONAL_HEAD}</h3><ul class=fmtfacts>"
           f"<li>{plural(f_total, 'format')} in your profiles {'was' if one else 'were'} not made by Optimizearr and "
           f"still {'scores' if one else 'score'} releases.</li>"
           + (f"<li><b>Decide {_e(', '.join(x[1] for x in stops[:3]))}:</b> {'it stops' if len(stops) == 1 else 'they stop'} "
              "x265 releases, which this tool ranks first. The plan leaves it unless you press Stop scoring it. "
              + ("Leaving the others is safe.</li><li>" if not own_over_words(pd) else
                 f"All of them score {_e(own_over_words(pd))} (<a href='/profiles'>Profiles</a>).</li><li>") if stops and not one else
              "<li><b>Decide this one:</b> it stops x265 releases, which this tool ranks first. The plan leaves it unless "
              "you press Stop scoring it.</li><li>" if stops else
              f"<li>{own_over_html(pd, one)}</li><li>" if own_over_html(pd, one) else
              f"<li><b>Leaving {'it' if one else 'them'} is safe:</b> the "
              f"plan keeps {'it' if one else 'them'} as {'it is' if one else 'they are'}.</li><li>") + "One that ranks release "
           "groups or codecs counts a release twice beside this tool's ranks (a TRaSH or Recyclarr set left in place "
           "does this).</li></ul>",
           f"<details class=hfold><summary>What the choices do</summary><p class='mut fkexplain'>{FMTKEEP_EXPLAIN}"
           "</p></details>"]
    if flash and flash[0] == "formats":
        out.append(flash[1])
    decided = f_total - f_open
    if f_open:
        out.append(f"<div class=fkprog><p>{decided} of {f_total} decided</p>"
                   + (fmt_bulk_button(None, n_left) if n_left and bulk else "") + "</div>")
    elif plan_moved:
        # the step strip at the top holds the page's one primary Run plan again (1.1.2, F4-04)
        out.append(f"<div class=fkprog><p><b>All {f_total} decided. Run plan again to see what they change.</b></p>"
                   + post_form("/changes/plan", {}, "Run plan again", "small") + "</div>")
    out.append(ftab + "</div>")
    if not f_open and not plan_moved and not flash and not flash_top:
        # 1.1.2 (F4-04, F3-11): every format decided: one line, the rows behind Review (opened by a press on a row)
        kept = sum(1 for (_, _), c in (staged or {}).items() if c == "keep")
        body = "".join(out).replace("<div class=fmtblock id=formats>", "<div class=fmtfoldin>", 1)
        # 1.1.3 (RANKS-9): all of them kept: said, so nobody waits for a plan to change something
        same = not kept and all(fmt_now(f, staged, n) == "keep" for n, fs in fmt_by_library(pd).items() for f in fs)
        return (f"<div class='fmtblock fmtdone' id=formats><details class=fmtfold><summary>"
                f"{_e(fmt_own_count(f_total))}: all decided{', kept as they are' if same else ''}"
                + (f" <span class=mut>({kept} staged to keep scored)</span>" if kept else "")
                + " · <span class=fmtrev>Review</span></summary>" + body + "</details></div>"), f_open, f_total
    return "".join(out), f_open, f_total


def own_replaced_html(pd, staged=None, flash=None, plan_moved=False):
    """Formats in your library the ladder takes over: per library, folded, a row each: yours → the ladder's, how they
    differ (the plan's same / diff), what we recommend, and Keep mine separate (keep_formats: the plan then leaves
    yours as it is and builds the ladder's beside it, so both score)"""
    staged = staged or {}
    out = []
    # 1.1.3 (U4-03): the deletes that still score: this page never applies those
    scored_dels = {(str(d.get("instance")), str(d.get("name"))) for d in pd.get("deletes") or []
                   if isinstance(d, dict) and d.get("scored") and d.get("why") != "retired format"}
    held = [k for k in scored_dels if staged.get(k) != "keep"]
    for lib in pd.get("libraries") or []:
        own = [o for o in lib.get("own") or [] if isinstance(o, dict) and o.get("name") and o.get("why") != "retired format"] \
            if isinstance(lib, dict) else []
        if not own:
            continue
        n = str(lib.get("instance"))
        rows = []
        for i, o in enumerate(own[:100]):
            name = str(o["name"])
            rid = f"own-{fmt_slug(n)}-{i}"
            to = str(o.get("to") or "")
            same = o.get("same") if o.get("same") in ("case", "same", "differs") else None
            diff = [str(x) for x in o.get("diff") or [] if isinstance(x, str)][:3] \
                if isinstance(o.get("diff"), list) else []
            if o.get("how") == "renamed":
                what = f"Yours: <b>{_e(name)}</b> → becomes the tool's <b>{_e(to)}</b>"
                how = {"case": "Only the name's capital letters differ.",
                       "same": "Same conditions as the ladder's. Only the name changes.",
                       "differs": "Conditions differ. " + " ".join(x[:1].upper() + x[1:] + "." for x in diff)
                       if diff else "Conditions differ."
                       }.get(same, "Renamed to the tool's format: its conditions and scores become the tool's.")
            elif o.get("how") == "rewritten":
                what = f"Yours: <b>{_e(name)}</b> → rewritten"
                how = ("It has the name of one of this tool's formats. "
                       + ("Its conditions stay the same." if same in ("case", "same") else
                          "Its conditions become the tool's. " + " ".join(x[:1].upper() + x[1:] + "." for x in diff)))
            else:
                why = str(o.get("why") or "")
                m = re.match(r"superseded by '(.+)'\Z", why)
                by = str(o.get("by") or (m.group(1) if m else ""))
                what = f"Yours: <b>{_e(name)}</b> → deleted"
                how = (f"The tool's {by} replaces it." if by else
                       "This tool's rank formats do its job." if "superseded" in why else
                       f"Why: {why}." if why else "One of this tool's formats replaces it.")
            rec2 = ""
            if o.get("how") == "rewritten":
                # one name, one format: there is no Keep mine separate to offer (keep_formats doesn't hold it back)
                rows.append(f"<li id='{_e(rid)}'><span class=ownwhat><span>{what}</span>"
                            f"<span class='mut fkcond'>{_e(how)}</span><span class=fkrec>Nothing to press. To keep "
                            "yours, rename it in Radarr/Sonarr, then run plan again.</span></span></li>")
                continue
            if (n, name) in scored_dels:
                rec = (f"Decide this one: it still has a score, and this page never deletes a scored format. Press {OWN_KEEP}, "
                       "or apply with the command on the server.")
                rec2 = f"{OWN_KEEP} keeps yours as it is beside the tool's own, so a release that matches both is scored twice."
            elif same == "differs":
                rec = f"Recommended: {OWN_TAKE_OVER}, unless you changed yours on purpose."
                # review 7 (16): what the other choice does is a second fact: a gray line of its own
                rec2 = (f"{OWN_KEEP} keeps yours as it is and also adds the tool's own format beside it, so a release "
                        "that matches both is scored twice.")
            else:
                rec = f"Recommended: {OWN_TAKE_OVER} (nothing to press)."
            now = staged.get((n, name))
            aria = (f"{OWN_KEEP}: {name} stays; the tool's {to or 'format'} is added beside it; both score")
            if now == "keep":
                state = ("<span class=fkstaged>Staged: keep yours separate. The tool's format is added beside it, both "
                         "score" + (" (run plan again to see it)" if plan_moved else "") + ".</span>")
                btn = fmtkeep_buttons(n, name, "keep", ("later",), {"later": OWN_TAKE_OVER}, first="later",
                                      arias={"later": f"{OWN_TAKE_OVER} (recommended): {name} (unstage keeping it)"})
            else:
                state = ""
                btn = fmtkeep_buttons(n, name, now or "later", ("keep",), {"keep": OWN_KEEP},
                                      arias={"keep": aria})
            rows.append(f"<li id='{_e(rid)}'><span class=ownwhat><span>{what}</span>"
                        f"<span class='mut fkcond'>{_e(how)}</span><span class=fkrec>{_e(rec)}</span>"
                        + (f"<span class='mut fkcond'>{_e(rec2)}</span>" if rec2 else "") + f"{state}</span>"
                        f"<div class=acts>{btn}</div></li>")
            if flash and flash[0] == rid:
                rows.append(f"<li class=fknote>{flash[1]}</li>")
        # review 6: open. Apply takes over every format here that has no keep staged (there is no other choice to
        # stage), so each is undecided until then, and Setup's Optional fold stays open while unanswered the same
        # way (a staged keep or a press's note opened it before)
        out.append(f"<details class=ownfmt open><summary><b>{_e(n)}</b> · "
                   f"{plural(len(own), 'format')}</summary><ul class=fmtrows>{''.join(rows)}</ul></details>")
    if not out:
        return ""
    # round 4 (D4): the choices first, one fact a paragraph; why these formats are listed folds away
    return ("<h3 id=own-formats>Formats of yours this tool takes over</h3><p class=mut>The choices are <b>"
            + OWN_TAKE_OVER + "</b> and <b>" + OWN_KEEP + "</b>.</p><p class=mut><b>" + OWN_TAKE_OVER
            + "</b> is recommended, and it is what happens if you press nothing.</p>"
            + ("<p><b>Apply is held:</b> a format below still has a score and would be deleted. Its row has the two ways "
               "on.</p>" if held else "") + "<p class=mut><b>" + OWN_KEEP
            + "</b> leaves yours as it is and adds the tool's own format beside it, so both score.</p>"
            "<details class=hfold><summary>Why these formats are listed</summary><p class=mut>Your settings say so: the "
            "library's adopt list names the format, or \"Delete formats this tool didn't build\" is on.<br>The plan "
            "renames an adopted one to the tool's name and gives it the tool's conditions and scores, so you end up with "
            "one format, not two.<br>If the plan deletes one of yours, the tool's format takes its place.<br>Without either, "
            "this tool never renames, rewrites or deletes a format of yours."
            "</p></details>"
            + "".join(out))


def whose_unproven(pd):
    """the libraries the last plan planned nothing for, because nothing shows whose a format is (or the record is broken)"""
    return [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and x.get("unproven")]


def whose_waits_words(pd):
    """"radarr wasn't applied: it waits for your answer.", or "" when no library waits"""
    n = [str(x.get("instance")) for x in whose_unproven(pd)]
    return (f"{', '.join(n[:4])}{' and more' if len(n) > 4 else ''} {'was' if len(n) == 1 else 'were'}n't applied: "
            f"{'it waits' if len(n) == 1 else 'they wait'} for your answer.") if n else ""


def whose_unproven_html(pd, staged=None):
    """1.1.10: per library the plan stopped for, why, word for word as the plan says it, and the one button that answers"""
    out = []
    for lib in whose_unproven(pd):
        n = str(lib.get("instance"))
        names = [str(x) for x in lib["unproven"].get("names") or []]
        if lib["unproven"].get("profiles"):          # 1.2.8: a profile renamed or deleted in the app
            out.append(f"<section class=warn id='unproven-{_e(fmt_slug(n))}'><h2>{_e(n)} is waiting: a profile is gone</h2>"
                       f"<p>{_e(arrtool.unproven_words(n, lib, False))}.</p><p><a class=btn "
                       "href='/settings?tab=libraries'>Settings → Libraries</a></p></section>")
            continue
        said = names and all((staged or {}).get((n, x)) == "claim" for x in names)
        out.append(f"<section class=warn id='unproven-{_e(fmt_slug(n))}'><h2>{_e(n)} is waiting for your answer</h2>"
                   f"<p>{_e(arrtool.unproven_words(n, lib, False))}.</p>"
                   + ("<p><b>Staged: they are Optimizearr's.</b> Run plan again to go on.</p>" if said else
                      post_form(FMTKEEP_POST, {"instance": n, "all": "claim"}, FMTKEEP_WORDS["claim"][0], "small",
                                aria=f"{FMTKEEP_WORDS['claim'][0]}: {', '.join(names[:8])} in {n}") if names else "")
                   + "</section>")
    return "".join(out)


def whose_ask(lib, staged=None):
    """the names of one library the plan asks about (whose_formats' "ask") that no staged choice answers yet"""
    n = str(lib.get("instance"))
    return [str(x) for x in (lib.get("whose") or {}).get("ask") or [] if (n, str(x)) not in (staged or {})]


def whose_html(pd, staged=None):
    """1.1.10: whose formats these are, per library, from the plan's own facts (arrtool.whose_formats): the owner's that
    go to 0 beside ours, what stays, and what leaving Managed puts back. One closed fold; "" when no plan says any"""
    staged, out, n_zero, leave, n_ask = staged or {}, [], 0, 0, 0
    for lib in (pd or {}).get("libraries") or []:
        w = lib.get("whose") if isinstance(lib, dict) else None
        if not w or not (w.get("zero") or w.get("kept") or w.get("renamed") or w.get("own") or w.get("give") or
                         w.get("ask")):
            continue
        n, sec = str(lib.get("instance")), []
        if w.get("zero") or w.get("kept") or w.get("renamed"):
            sec.append(f"<li>{_int(w.get('ours'))} are Optimizearr's. {_int(w.get('yours'))} are yours and stay as they are.</li>")
        if w.get("again"):
            sec.append(f"<li><b>Scored again since the last Apply:</b> {_e(', '.join(w['again'][:12]))}. Another tool or "
                       "you did that.</li>")
        if w.get("renamed"):
            sec.append("<li>Optimizearr's own, under a new name with the same scores: "
                       + _e(", ".join(f"{a} → {b}" for a, b in w["renamed"][:12])) + ".</li>")
        if w.get("scored_4k"):
            sec.append(f"<li>{_e(', '.join(w['scored_4k'][:12]))}: Optimizearr's, but a 4K profile you didn't pick scores "
                       "it. It stays, and a new one is made beside it.</li>")
        if (w.get("zero") or w.get("kept")) and w.get("untouched"):
            sec.append(f"<li>Not touched: {_e(', '.join(w['untouched'][:12]))} keeps every score it has.</li>")
        ask = [str(x) for x in w.get("ask") or []]
        open_ = whose_ask(lib, staged)
        n_ask += len(open_)
        if open_:
            sec.append(f"<li><b>Are {_e(', '.join(ask))} Optimizearr's?</b> Earlier versions made formats with these names. "
                       "If neither you nor another tool made them, say so before you apply: "
                       + ("then their scores go to 0 with ours. Else they stay as they are." if lib.get("mode") == "addon"
                          else "then they are renamed. Else each gets a second one beside it. Scores are the same either way.")
                       + "<div class=acts>" + post_form(FMTKEEP_POST, {"instance": n, "all": "claim"}, FMTKEEP_WORDS["claim"][0], "small",
                                   aria=f"{FMTKEEP_WORDS['claim'][0]}: {', '.join(ask)} in {n}") + "</div></li>")
        rows = []
        for r in (w.get("zero") or []) + (w.get("kept") or []):
            name, keeps = str(r["name"]), r in (w.get("kept") or [])
            now = staged.get((n, name))
            n_zero += not keeps
            score = fmt_scores_words(r.get("scores"))[0]
            btn = "" if keeps else fmtkeep_buttons(n, name, now or "later", ("later",) if now else ("keep",),
                                                   {"later": "Unstage" if now == "claim" else "Set it to 0"})
            word = "Keeps its score, as you chose: it adds to ours." if keeps else \
                "Staged: keep it scored as it is" if now == "keep" else \
                "Staged: it is Optimizearr's. Run plan again to go on." if now == "claim" else ""
            rows.append(f"<tr><td><b>{_e(name)}</b><span class=fkrec>Same job as Optimizearr's {_e(r['ours'])}.</span>"
                        + (f"<span class=fkstate>{_e(word)}</span>" if word else "") + f"</td><td>{_e(score)}</td>"
                        f"<td>{'stays' if keeps or now == 'keep' else 'renamed' if now == 'claim' else '0'}</td>"
                        f"<td class='act fx'><div class=acts>{btn}</div></td></tr>")
        table = ("<p>These do the same job as one of Optimizearr's, so their points would count twice:</p><table class=fmttab>"
                 "<colgroup><col class=c-fn><col class=c-lib><col class=c-sc><col class=c-act></colgroup><tr>"
                 "<th>Yours</th><th>Score now</th><th>After Apply</th><th class=act><span class=sr>Choice</span></th></tr>" + "".join(rows)
                 + "</table>") if rows else ""
        if w.get("zero"):
            profs = sorted({str(p) for r in w["zero"] for p, _s in r["scores"]})
            table += (f"<p class=warn>{_e(arrtool.OTHER_TOOL_WORDS.format(profiles=', '.join(profs)))}.</p>"
                      "<p class=mut>Leaving Managed puts your scores back.</p>")
        if w.get("own") or w.get("give"):
            leave += 1
            left = [f"<li>{plural(len(v), 'score')} of Optimizearr's go to 0 in {_e(p)}. The formats stay: delete them in "
                    "the app if you like.</li>" for p, v in w.get("own") or []]
            as_ = "as before the pack" if w.get("pack_off") else "as before Managed" if lib.get("mode") == "addon" else \
                "as you chose"
            left += [f"<li>Back in {_e(p)}, {as_}: " + _e(", ".join(f"{a} {fmt_n(b)}" for a, b in v[:12]))
                     + (f" and {len(v) - 12} more" if len(v) > 12 else "") + ".</li>" for p, v in w.get("give") or []]
            left += [f"<li>Stay as they are in {_e(p)}: minimum score {_e(int_text(lo))}, until score {_e(int_text(hi))}, the "
                     "upgrade step and the merged qualities. To go all the way back: <a href='/backups'>Undo an apply</a> → "
                     "Restore.</li>" for p, lo, hi in w.get("stay") or []]
            if w.get("taken"):
                left.append("<li><b>Only a Restore brings these back:</b> " + _e(", ".join(
                    f"{a} (was {b})" for a, b in w["taken"][:8])) + ". They had another name before Optimizearr rewrote "
                    "them.</li>")
            head = "The pack is off" if w.get("pack_off") else "Leaving Managed" if lib.get("mode") == "addon" else \
                "Switched off" if w.get("own") else "Your scores back"
            table += (f"<h4>{head}</h4><ul class=wwords>"
                      + "".join(left) + "</ul>")
        out.append(f"<h3>{_e(n)}</h3>" + (f"<ul class=wwords>{''.join(sec)}</ul>" if sec else "") + table)
    if not out:
        return "<div id=whose></div>"
    bits = ["Whose formats"] + ([f"{plural(n_ask, 'format')} may be Optimizearr's: your answer"] if n_ask else []) + ([f"{plural(n_zero, 'format')} of yours {'goes' if n_zero == 1 else 'go'} to 0 beside ours"]
                                if n_zero else []) + (["your scores come back"] if leave else [])
    return (f"<section class=fmtsec id=whose><details class='hfold fmtall'{' open' if n_ask else ''}><summary>{_e(bits[0])}"
            + "".join(f"<span class=dsep> · </span><span>{_e(b)}</span>" for b in bits[1:])
            + f"</summary>{''.join(out)}</details></section>")


# ---- the estimate's "no snapshot yet" note (arrtool's words stay): a step to take, with the audit's Run now
def sim_no_snapshot(note):
    """arrtool simulate's note for a missing file list (it needs the Library audit first)"""
    return str(note).startswith("no snapshot yet")


def no_estimate_html(tag="div"):
    """the estimate's missing file list as a step: the Library audit's Run now, back to Changes"""
    return (f"<{tag} class='mut noest{' pline' if tag == 'div' else ''}'>No estimate yet: it needs the Library audit's file list. "
            + post_form("/jobs/run", {"job": "audit", "back": "/changes"}, "Run now", "small") + f"</{tag}>")


def plan_has_nothing(pd, pl):
    """a plan that writes nothing (every library has 0 changes) and copies no staged file: no Apply to press"""
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict)]
    return bool(libs) and not sum(_int(x.get("changes")) for x in libs) and not (pd or {}).get("deletes") and \
        not (pl or {}).get("promote") and not (pl or {}).get("convert")


NOTHING_TO_APPLY = "Everything is applied: Radarr and Sonarr match your settings."
# the same, while the plan holds some moves back (Held back until you fix it, under it): never "everything"
UNPROVEN_WAITS = "Nothing to apply yet: a library is waiting for your answer (below)."
NOTHING_ELSE_TO_APPLY = "Everything else is applied. Some changes are held back until you fix them (below)."


def answer_html(text, tone="", extra="", counts="", at=None):
    """the one answer at the top of Changes: a sentence for the page's state (tone ok, warn, run or plain), and under
    it at most one line (extra). counts: data_counts() of the numbers the sentence says. The sentence is escaped whole;
    at: the time that goes where it holds a chr(0) (plan_wait_words), as its own label with the exact time on hover"""
    tick = "<span class=anstick aria-hidden=true>✓</span>" if tone == "ok" else ""
    # with a label in it the sentence is one box: the heading is a flex row, and the label would be a column of its own
    said = f"<span>{_e(text).replace(chr(0), when_text(at))}</span>" if at else _e(text)
    return f"<h2 class='answer{' ' + tone if tone else ''}'{counts}>{tick}{said}</h2>{extra}"


FMT_OWN_WORDS = "of your own formats (not made by Optimizearr)"


def fmt_own_count(n):
    """1.1.2 (S10-13): "6 of your own formats (not made by Optimizearr)", never "formats you didn't build" """
    return f"{_int(n)} {FMT_OWN_WORDS}"


FMT_FOLD_HREF = "/changes?at=formats#formats"


def fmt_optional_line(n, total=None, pd=None, staged=None):
    """the one line under the answer while some format choices are open (S01-1, S10-13): how many, how many decided,
    that leaving them is safe, the one Use all N recommendations, and where the rows are (folded after step 3)"""
    if not n:
        return ""
    total = n if total is None else total
    left = sum(len(v) for v in fmt_undecided(pd, staged).values()) if pd else 0
    return (f"<div class=optline><p><a href='{FMT_FOLD_HREF}'>{_e(fmt_own_count(total))} to keep or stop scoring "
            f"↓</a> <span class=mut>· {total - n} decided · {_e(fmt_safe_words(pd, staged))}</span></p>"
            + (fmt_bulk_button(None, left) if left else "") + "</div>")


def formats_fold_html(fb, own, f_open, f_total, open_=False, safe="leaving them is safe"):
    """1.1.2 (S01-1, S06-03): the optional format choices and the formats of yours this tool takes over, one closed
    fold after step 3 (open on ?at=formats or a press on one of its rows). id=own-formats is always on the page, so
    Setup's link to it lands (S11-12)"""
    anchor = "" if "id=own-formats" in own else "<div id=own-formats></div>"
    if not own and (not fb or "fmtdone" in fb):
        return anchor + fb              # every choice made: fmt_block's own one line (F4-04), no fold around a fold
    n_own = own.count("<li id='own-")
    bits = ([f"{fmt_own_count(f_total)} to keep or stop scoring · {f_total - f_open} decided · {safe}"]
            if fb else []) + ([f"{plural(n_own, 'format')} of yours this tool takes over"] if own else [])
    first, *more = " · ".join(bits).split(" · ")
    words = _e(first) + "".join(f"<span class=dsep> · </span><span>{_e(b)}</span>" for b in more)
    return (f"<section class=fmtsec id=fmtsec>{anchor}<details class='hfold fmtall'{' open' if open_ else ''}>"
            f"<summary>{words}</summary>"
            f"{fb}{own}</details></section>")


UNSTAGE_DIGEST_RX = re.compile(r"^[0-9a-f]{12}\Z")
UNSTAGE_MOVED = "The staged list changed: reload and try again."


def edit_digest(e):
    """1.1.2 (overnight review 11): a short fingerprint of one staged change (12 hex of sha256 over its JSON, keys
    sorted). Unstage sends it with the list index, so a page made before the list changed (another tab, a press that
    rewrote the list) can't unstage a different change than the one it shows"""
    try:
        raw = json.dumps(e, sort_keys=True, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        raw = repr(e)
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:12]


def staged_digest(edits):
    """a short fingerprint of the whole staged list, sent by Discard's confirm: only what it listed is discarded"""
    return edit_digest(list(edits or ()))


def unstage_fields(i, e, **extra):
    """the fields of one change's Unstage form: its index and its digest (plus extra, e.g. the Ladder's back)"""
    return dict({"index": i, "digest": edit_digest(e)}, **extra)


def plan_total_words(pd):
    """step 2's count of the plan, the same way changes_ready_words and the Apply confirm count it: "7 changes planned
    in 3 libraries; 1 format delete". "" when the plan file lists no library"""
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict)]
    if not libs:
        return ""
    n = sum(_int(x.get("changes")) for x in libs)
    with_ = sum(1 for x in libs if _int(x.get("changes")))
    dels = len((pd or {}).get("deletes") or [])
    if not n:
        return f"{plural(dels, 'format delete')} planned" if dels else "nothing to change"
    return (f"{plural(n, 'change')} planned in {plural(with_, 'library', 'libraries')}"
            + (f"; {plural(dels, 'format delete')}" if dels else ""))


PART1_WORDS = ("It only adds the file marker, a format that scores nothing. The real plan comes next, and you read it "
               "before part 2.")


def plan_part1(pd):
    """1.2.3 (U1-1): every change of this plan is part 1 of 2 of a first Apply (hold_for_rollout's file marker)"""
    ros = [x.get("rollout") for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and _int(x.get("changes"))]
    return bool(ros) and all(isinstance(r, dict) and r.get("held") and r.get("stage") == "P0" and not r.get("update")
                             for r in ros)


def changes_ready_words(pd, pl, staged=0):
    """the answer when the plan has something to apply: "Apply will make 12 changes in 2 libraries: review them,
    then press Apply." staged: how many staged changes this (current) plan holds; the sidebar's gray number counts
    those, so the answer says which number is which (1.0.6 M15, E30): the first counts what Apply sends to the arrs,
    the second the changes you staged"""
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and _int(x.get("changes"))]
    n = sum(_int(x.get("changes")) for x in libs)
    if n:
        held = (f" This plan includes your {plural(_int(staged), 'staged change')}." if _int(staged) > 0 else "")
        return (f"Apply will make {plural(n, 'change')} in {plural(len(libs), 'library', 'libraries')}: review "
                f"{'it' if n == 1 else 'them'}, then press Apply.{held}")
    if (pd or {}).get("deletes"):
        return "Format deletes ready: read them, then Apply."
    return "Ready to apply: your staged settings are saved into place. Radarr and Sonarr don't change. Review, then Apply."


def unread_reason(err):
    """1.1.2 (R20-03, R20-15): why a library couldn't be read, short, for a sentence: "it refused its key", "it didn't
    answer", "it answered HTTP 500", else "it couldn't be read" (never a made-up cause)"""
    t = str(err or "")
    code = _ERR_HTTP_RX.search(t)
    if _ERR_KEY_RX.search(t):
        return "its key was refused"
    if code and code.group(1).startswith("5"):
        return f"it answered HTTP {code.group(1)}"
    if _ERR_DOWN_RX.search(t):
        return "it didn't answer"
    return "it couldn't be read"


_PLAN_UNREACHABLE_RX = re.compile(r"configured but not reachable:\s*(.+?)\s*\Z")
_PLAN_UNREAD_ITEM_RX = re.compile(r"([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}) \((.*?)\)(?:, |\Z)")


def plan_unread(lines):
    """the libraries a plan couldn't read, from its "note: configured but not reachable: radarr (timed out), sonarr
    (…)" line -> [(library, reason words)], [] when it names none"""
    for ln in reversed([str(x) for x in lines or []]):
        m = _PLAN_UNREACHABLE_RX.search(ln.strip())
        if m:
            return [(n, unread_reason(why)) for n, why in _PLAN_UNREAD_ITEM_RX.findall(m.group(1))][:12]
    return []


def names_words(items, last="and"):
    """["a", "b", "c"] -> "a, b and c" """
    items = [str(x) for x in items]
    return ", ".join(items[:-1]) + f" {last} " + items[-1] if len(items) > 1 else (items[0] if items else "")


def plan_failed_answer(pl):
    """1.1.2 (R20-03): a failed plan's answer, cause first: (sentence, extra html). The libraries it couldn't read in
    words, else its STOP line through stop_words (the words Status uses), with Apps and Settings → Keys"""
    lines = list(pl.get("log") or []) + [str(pl.get("summary") or "")]
    unread = plan_unread(lines)
    links = ("<p class=mut><a href='/apps'>Apps →</a> · <a href='/settings?tab=keys'>Settings → Keys →</a></p>")
    if unread:
        who = names_words([f"{n} ({why})" for n, why in unread], "or")
        return f"The plan couldn't read {who}. Fix those on Apps, then run plan again.", links
    if not any(re.search(r"\bSTOP:|\bBLOCKED:", str(x)) for x in lines):
        return "The last plan failed: read what it printed under 2. Plan, then run it again.", links
    said = split_said(stop_words("\n".join(lines), rc=pl.get("rc"), cmd="plan"))[0].strip()
    said = said if said.endswith((".", "!", "?")) else said + "."
    return f"The last plan stopped: {said_mid(said)} Fix that, then run plan again.", links


def changes_plan_wait(svc):
    """{"ahead": jobs queued before the plan, "running": the running job's name, "since": ISO} while Run plan waits
    in the queue, else {} (read under the service's lock; nothing is changed)"""
    try:
        with svc.lock:
            q, run, at = list(svc.queue), svc.running, getattr(svc, "running_at", None)
    except Exception:                                    # noqa: BLE001  only words
        return {}
    if "plan" not in q:
        return {}
    return {"ahead": q.index("plan"), "running": job_label(run)[0] if run else None,
            "since": iso(at) if run and at else None}


def plan_wait_words(wait):
    """1.1.2 (R20-02): Run plan queued, not running: how many jobs are ahead of it and which one runs now. wait:
    {"ahead": n, "running": label or None, "since": ISO or None} (the handler reads the queue). Plain text: a chr(0)
    stands where the time goes, and answer_html puts its label there once the sentence is escaped (1.2.12)"""
    wait = wait if isinstance(wait, dict) else {}
    n = _int(wait.get("ahead"))
    run = str(wait.get("running") or "")
    since = f" (it started {chr(0)})" if run and wait.get("since") else ""
    if not n and not run:
        return "Run plan is about to start: it only reads Radarr and Sonarr. " + RELOADS_WHEN_DONE[:1].upper() + \
            RELOADS_WHEN_DONE[1:] + "."
    ahead = (f"{plural(n, 'check')} {'is' if n == 1 else 'are'} ahead of it" if n else "")
    now = f"{run} is running now{since}" if run else ""
    return (f"Run plan is waiting: {ahead}{' and ' if ahead and now else ''}{now}. It starts when "
            f"{'they finish' if n > 1 or (n and run) else 'that finishes'}, only reads, and {RELOADS_WHEN_DONE}.")


def stale_after_update_words(pl, ap):
    """1.1.2 (F5-7, F3-03): the last Apply's line once an update made its plan out of date: "Applied 1 h ago, before
    the update to 1.1.2: run plan again …" ("" when that isn't the state)"""
    tm = str((pl or {}).get("tool_moved") or "")
    if not tm or not (ap or {}).get("at") or (ap or {}).get("rc") != 0:
        return ""
    # 1.1.2 (overnight review 6): "the update to 1.1.1" only when the version number changed; a rebuild with the same
    # number says the code changed
    if tm.startswith("Optimizearr was updated") and "→" in tm:
        what = f"the update to {arrtool.VERSION}"
    elif tm.startswith("Optimizearr"):
        what = "Optimizearr's code changed"
    else:
        what = "the rank data changed"
    # 1.1.2 live review (core-8): what to do is said once, at the top; this line says only when and before what
    return f"Applied {_when(ap['at'])}, before {_e(what)}."


_QUEUE_WAIT_RX = re.compile(r"strike (\d{1,4})/(\d{1,4}), (\d{1,6})/([\d.]{1,8}) h")


def queue_wait_words(w):
    """queue cleaning's wait ("strike 7/3, 3/6 h") in words: "7 strikes (limit 3), stuck 3 of the 6 h it needs",
    never a "7/3" that reads like a bug (1.1.2 live review, core-10). Other waits stay as they are"""
    def say(m):
        n, lim, h, need = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)
        lead = f"{plural(n, 'strike')} (limit {lim}{' reached' if n >= lim else ''})"
        if n >= lim and h == need:
            # a report from before the hours were rounded down ("6/6 h" at 5.6 h): it is waiting, so not there yet
            return f"{lead}, stuck almost the {need} h it needs"
        return f"{lead}, stuck {h} of the {need} h it needs"
    return _QUEUE_WAIT_RX.sub(say, str(w or "")) if w else w


def rel_wbr(name):
    """a release name, escaped, with a break chance after each dot, dash and underscore: it wraps there, never inside
    a word (1.1.2 live review, core-3)"""
    return re.sub(r"([._-])", r"\1<wbr>", _e(name))


def plan_applied_words(pd, ap):
    """1.1.2 (overnight review 5): step 2's count once this plan was applied: "Applied 6 h ago: 194 titles moved"
    (one library), "Applied 6 h ago: 12 changes in 3 libraries" (more), never "planned". Plain text (escaped where
    shown); "" when the plan file lists no library with a change"""
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and plan_lib_changes(x)]
    if not libs:
        return ""
    at = (ap or {}).get("at")
    # 1.1.2 live review (core-9): rounded as step 3's "Last Apply 17 h ago" (when_text), never 16 h beside it
    # live review core-8: one time source with every other age on the page (_when: local_dt, then rel_time)
    ago = (rel_time(local_dt(at), datetime.datetime.now()) if local_dt(at) else "") or when_plain(at)
    if len(libs) == 1:
        s = libs[0].get("summary")
        what = plan_counts_words(s) if isinstance(s, dict) else plural(_int(libs[0].get("changes")), "change")
        what += f" in {libs[0].get('instance')}"
    else:
        what = (f"{plural(sum(_int(x.get('changes')) for x in libs), 'change')} in "
                f"{plural(len(libs), 'library', 'libraries')}")
    return f"Applied {ago}: {what}"


def plan_of_discarded(edits, pl, tool_moved=None):
    """everything the plan was made for was unstaged or discarded since, and nothing else moved: the plan holds changes
    that no longer exist, so there is nothing to apply. The one reading of it for Changes' answer and the sidebar's
    badge (1.1.3, D-01: they said opposite things)"""
    return bool(not edits and (pl or {}).get("edits") and not pl.get("config_moved") and
                not (pl.get("tool_moved") if tool_moved is None else tool_moved))


def top_answer(cs, pl, pd, fresh, card):
    """the answer at the top of Changes when there is no plan to review there: (tone, sentence, extra html), or None
    when the Apply card says it (or nothing is known yet). 1.1.2 (R20-08): a failed last Apply is said under the
    sentence in every state, not only in step 3"""
    ap = cs.get("apply") or {}
    failed = apply_failed_html(ap, pl, cs) if not (ap.get("running") or ap.get("queued")) else ""
    if ap.get("running") or ap.get("queued"):
        return "run", apply_busy_words(ap), ""
    if pl.get("running"):
        return "run", f"Planning (only reads Radarr and Sonarr): {RELOADS_WHEN_DONE}.", failed
    if pl.get("queued"):
        return "run", plan_wait_words(cs.get("plan_wait")), (
            "<p class=mut><a href='/system/tasks#queue'>Tasks → Running and queued →</a></p>" + failed)
    if card:
        return None
    if fresh[0] == "none":
        return ("plain", "No plan yet: run plan to see what Optimizearr would change in Radarr and Sonarr (only "
                "reads).", failed)
    if fresh[0] == "failed":
        text, links = plan_failed_answer(pl)
        return "warn", text, failed + links
    if (pd or {}).get("error"):
        return "warn", "The last plan can't be shown: 2. Plan says why. Run plan again.", failed
    if fresh[0] == "applied" and apply_outcome(ap) == "waiting" or apply_part1(ap) and fresh[0] == "applied":
        return "plain", fresh[2], failed
    if fresh[0] == "applied" and whose_unproven(pd):
        return "warn", f"Applied, but {whose_waits_words(pd)}", failed
    if fresh[0] == "applied":
        return "warn", "The last Apply needs a look: 3. Apply says what happened.", failed
    if fresh[0] == "stale":
        if check_state(cs, pl):
            return "warn", fresh[2], failed
        if plan_of_discarded(cs.get("edits"), pl):
            # R16-2: everything staged was discarded: the plan held changes that no longer exist, so no plan of them
            return ("plain", "Nothing is staged: the last plan held changes you discarded, so it has nothing to "
                    "apply. Run plan only to check the live config.", failed)
        return "warn", f"{fresh[1]} {fresh[2]}".strip(), failed
    if plan_out_of_date(cs, pl):
        return ("warn", "Plan is out of date: the staged changes differ from this plan. Run plan again before you "
                "apply.", failed)
    if plan_has_nothing(pd, pl):
        if whose_unproven(pd):
            return "warn", UNPROVEN_WAITS, failed
        return ("plain" if failed else "ok"), NOTHING_TO_APPLY, failed
    return ("warn", "The last Apply needs a look first.", failed) if failed else None


APPLY_FACTS = ("<details class=applyfacts><summary>What Apply does and doesn't do</summary><ul class=alist>"
               "<li><b>Changes only what the plan lists, in Radarr and Sonarr:</b> custom formats and their scores, "
               "quality, delay and release profiles, size limits, naming and title moves. Each library is backed up "
               "first.</li>"
               "<li><b>No media file is deleted, moved or downloaded</b> when you press Apply.</li>"
               "<li><b>Afterwards</b> Radarr and Sonarr's own RSS grabs follow the new scores. The <a href='/search#sweep'>upgrade "
               "search</a> replaces files only if it is turned on, a few titles a day.</li>"
               "<li><b>Undo:</b> Restore… on <a href='/backups'>Undo an apply</a> puts back each library's formats, "
               "quality, delay and release profiles, size limits, naming and media management settings, and which "
               "profile each title was in. "
               "Files downloaded since stay.</li></ul></details>")


def render_apply_summary(cs, pd, pl, fresh, flash="", fmt_flash=None, plan_moved=False):
    """the top of Changes once a plan is there: one answer (a sentence for the state, and at most one line about the
    optional format choices), what is held back and how to fix it, What Apply changes (a row per library that
    changes; no table when none does), what to read before Apply, one bar with the Apply… button and what Apply does
    and doesn't do, then the optional format choices. fmt_flash: (anchor, html) a format press's result, shown at
    its row. plan_moved: format choices were staged after this plan (the summary stays, marked out of date)"""
    sim = cs.get("simulate") if isinstance(cs.get("simulate"), dict) else {}
    ests = sim.get("instances") if isinstance(sim.get("instances"), dict) else {}
    part1 = plan_part1(pd)
    if part1:
        ests = {}                       # what the search may upgrade comes with part 2: the marker changes no score
    libs = [x for x in pd.get("libraries") or [] if isinstance(x, dict)]
    rows, n_note, ups, still = [], 0, 0, []
    for lib in libs:
        n = str(lib.get("instance"))
        est = ests.get(n) if isinstance(ests.get(n), dict) else None
        cells = apply_lib_cells(lib, est)
        if cells is None:
            still.append(n)             # nothing changes there: not a row (named once, under the table)
            continue
        ups += bool(cells[3])
        rows.append(f"<tr><td><b>{_e(n)}</b></td>" + "".join(
            f"<td{' class=long' if i in (1, 2) and len(c) > 20 else ''}>{space_cell_html(c) if i == 4 else upgrade_cell_html(c) if i == 3 else _e(c)}</td>" if c else
            "<td class='mut nil'>–</td>" for i, c in enumerate(cells[:3] if part1 else cells)) + "</tr>")
        note = apply_unusual_note(n, est, cs.get("setup_done")) if lib.get("mode") == "tiered" else ""
        if note:
            n_note += 1
            rows.append(f"<tr class=tnote><td colspan={4 if part1 else 6}>{note}</td></tr>")
        hn = lib_health_note(n, cs.get("lib_health"))
        if hn:
            n_note += 1                 # R20-14, R20-15: read before Apply
            rows.append(f"<tr class=tnote><td colspan={4 if part1 else 6}><p class=warn>{hn}</p></td></tr>")
    notes = [x for x in sim.get("notes") or []
             if not (fresh[0] == "stale" and "made from another config" in str(x)) and not sim_no_snapshot(x)]
    fblock, f_open, f_total = fmt_block(pd, fmtkeep_state(cs), fmt_flash, plan_moved)
    held = held_moves_html(pd)
    dels = pd.get("deletes") or []
    dmo = plan_demotions(pd)
    n_warn = n_note + (1 if dels else 0) + (1 if dmo else 0) + len(notes)
    nothing = plan_has_nothing(pd, pl) and not plan_moved
    ap = cs.get("apply") or {}
    counts = ""
    if plan_moved:
        tone, text = "warn", ("Plan is out of date: you staged format choices after it. Decide the rest, then run "
                              "plan again. Apply waits for that plan.")
    elif ap.get("running") or ap.get("queued"):
        tone, text = "run", apply_busy_words(ap)
    elif fresh[0] == "stale":
        tone, text = "warn", f"{fresh[1]} {fresh[2]}".strip()
    elif nothing:
        pnote = changes_profiles_note(cs)
        tone, text = ("plain" if held or pnote else "ok"), (NOTHING_ELSE_TO_APPLY if held else NOTHING_TO_APPLY)
        if whose_unproven(pd):
            tone, text = "warn", UNPROVEN_WAITS
        flash = pnote + flash
    else:
        n_staged = 0 if plan_out_of_date(cs, pl) else \
            staged_count([e for e in cs.get("edits") or [] if isinstance(e, dict)])
        tone, text = "", ("Part 1 of 2. " if part1 else "Part 2 of 2. " if apply_part1(cs.get("apply")) else "") + \
            changes_ready_words(pd, pl, n_staged) + (f" {PART1_WORDS}" if part1 else "")
        ready = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and _int(x.get("changes"))]
        counts = data_counts(changes=sum(_int(x.get("changes")) for x in ready), libraries=len(ready),
                             staged=n_staged)
    # a last Apply that failed part way is said first, in red: Apply again would meet the same error
    failed = apply_failed_html(ap, pl, cs) if not (ap.get("running") or ap.get("queued")) else ""
    edge = "bad" if failed and tone in ("", "warn") else tone or "go"
    out = [f"<section class='applysum tone-{edge}' id=summary>"
           + answer_html(text, tone, failed + (fmt_optional_line(f_open, f_total, pd, fmtkeep_state(cs))
                                               if not plan_moved else ""), counts) + flash]
    if held:
        out.append(held)
    if plan_moved and fblock:
        out.append(fblock)              # the choices are what this state is about: first
    running = bool(ap.get("running") or ap.get("queued"))
    # 1.0.6 R2: a summary strip first, with Apply… right there when nothing above it needs reading first; the
    # per-library table under it, folded when it is long (open when a row carries a ⚠ note)
    strip = apply_strip_html(cs, pl, pd, ests, n_warn + (1 if held else 0)) \
        if rows and not nothing and not plan_moved and not running else ""
    if strip:
        out.append(strip)
    strip_at = len(out)                 # where the box of what Apply does goes when the strip holds Apply…
    if rows:
        table = ("<table class=applytab><colgroup><col class=c-lib><col class=c-fm><col class=c-pr><col class=c-ot>"
                 + ("" if part1 else "<col class=c-up><col class=c-sp>") + "</colgroup><tr><th>Library</th><th>Formats</th>"
                 "<th>Profiles</th><th>Other</th>" + ("" if part1 else "<th>The search may upgrade</th><th>Space</th>")
                 + "</tr>" + "".join(rows) + "</table>")
        n_rows = len(rows) - n_note
        if n_rows > APPLY_TABLE_OPEN_MAX:
            out.append(f"<details class='hfold applyfold'{' open' if n_note else ''}><summary>What Apply changes, "
                       f"library by library <span class=mut>({n_rows})</span></summary>{table}</details>")
        else:
            out.append("<h3 class=applyhead>What Apply changes</h3>" + table)
        if ups:
            out.append("<p class=mut>Apply changes formats, scores and settings only. The upgrades and the space "
                       "in this table are what the <a href='/search#sweep'>upgrade search</a> does later, a few titles a day"
                       + (" (it is on)" if cs.get("sweep_on") else " (it is off now)" if cs.get("sweep_on") is False
                          else "") + ". Radarr and Sonarr also replace files by themselves, with or without it.</p>")
        out.append(unstaged_change_note([str(x.get("instance")) for x in libs if _int(x.get("changes"))],
                                        [e for e in cs.get("edits") or [] if isinstance(e, dict)]
                                        if not plan_out_of_date(cs, pl) else None))
        health = cs.get("lib_health") if isinstance(cs.get("lib_health"), dict) else {}
        unread = [n for n in still if (health.get(n) or ("",))[0] == "unread"]
        still = [n for n in still if n not in unread]
        if unread:
            out.append("<div class=sc><div class=sc-block><p class=warn>Not read at the last Apps check:</p>"
                       + sc_chips([health[n][1] for n in unread]) + "</div></div>")
        if still:
            out.append(f"<div class=sc><div class=sc-block><p class=mut>Nothing changes in the other "
                       f"{plural(len(still), 'managed library', 'managed libraries')}:</p>{sc_chips(still)}</div></div>")
    if notes:
        out.append("<ul class=applywarn>" + "".join(f"<li>⚠ Before you apply: {_e(x)}</li>" for x in notes)
                   + "</ul>")
    if any(sim_no_snapshot(x) for x in sim.get("notes") or []) and not nothing:
        out.append(no_estimate_html())          # a step to take, not a ⚠
    if plan_moved:
        # 1.1.2 (S01-1, S06-03): otherwise the formats of yours fold after step 3 (formats_fold_html), so step 1 is
        # on the first screen
        out.append(own_replaced_html(pd, fmtkeep_state(cs), fmt_flash, plan_moved))
    if dels:
        out.append(render_format_deletes(dels))
    if dmo:
        out.append(render_demotions(dmo, first=plan_all_first(pd)))
    if ap.get("running") or ap.get("queued"):
        # Apply is working: the bar says so (no ⚠ count, no button), the steps are in step 3
        out.append("<div class=applygo>" + job_running_html(
            "Waiting for the upgrade search to pause…" if ap.get("waits_search") else "Apply is running…", APPLY_STEPS, ap.get("started"), not ap.get("running"),
            "<p><a href='#apply'>See step 3</a></p>") + "</div>")
    elif not nothing:
        look = (f"<p class=golook><b>{_e(plural(n_warn, 'thing'))} above {'is' if n_warn == 1 else 'are'} marked "
                f"⚠: read {'it' if n_warn == 1 else 'them'} first.</b></p>" if n_warn else "")
        n_ask = sum(len(whose_ask(x, fmtkeep_state(cs))) for x in (pd or {}).get("libraries") or [] if isinstance(x, dict))
        if n_ask:                        # the question is under step 3: said here, before the Apply it is about
            look += (f"<p class=golook><b>{plural(n_ask, 'format')} may be Optimizearr's.</b> "
                     "<a href='#whose'>Say so before you apply ↓</a></p>")
        form = ("<p>Apply waits for a plan that holds your format choices: decide the rest below, then "
                + post_form("/changes/plan", {}, "Run plan again", "small") + "</p>") if plan_moved else \
            render_apply_form(cs, pl)
        if "<button class=pri>Apply…</button>" in strip:
            # V1: the strip's Apply… is the view's one Apply up here: this box keeps only what Apply does (the
            # sentence), no second button and no second "a confirm page comes next"
            m_ = re.search(r"(<p>Apply the plan:</p><ol class=alist>.*?</ol>(?:<p>Apply refuses.*?</p>)?)", form, re.S)
            form = f"<div class=mut>{m_.group(1)}</div>" if m_ else ""
            # review 6: what Apply does sits right under the Apply… it is about, not after the takeover formats
            out.insert(strip_at, f"<div class='applygo near' id=applygo>{look}{form}{APPLY_FACTS}</div>")
        else:
            out.append(f"<div class=applygo id=applygo>{look}{form}{APPLY_FACTS}</div>")
    if rows:
        ro = [str(x) for x in cs.get("read_only") or []]
        # two facts, two lines (1.0.9)
        ro_line = (f"<p class=mut>{plural(len(ro), 'Read only library', 'Read only libraries')} "
                   f"{'is' if len(ro) == 1 else 'are'} left out: <a href='#readonly'>why ↓</a></p>" if ro else "")
        out.append("<p class=mut>Each library's changes, line by line, are in <a href='#plan'>the Plan step</a>, with the "
                   f"<a href='#estimate'>Estimate</a>.</p>{ro_line}")
    out.append("</section>")
    return "".join(out)


# What Apply changes: a table of up to this many libraries shows open; more fold under the summary strip (1.0.6 R2)
APPLY_TABLE_OPEN_MAX = 3


def apply_strip_html(cs, pl, pd, ests, n_warn):
    """the summary strip at the top of Changes (1.0.6 R2): how many changes in how many libraries, the space the
    upgrade search may save over time, and Apply… itself: the same form, plan field and confirm page as the bar under
    the table (render_apply_form). With anything to read first (a ⚠ line, format deletes, held moves) or no plain
    Apply (blocked, out of date, a plan from another config) the strip points down to it instead of a button."""
    libs = [x for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and _int(x.get("changes"))]
    n = sum(_int(x.get("changes")) for x in libs)
    if not n:
        return ""
    saved = search_space_words([(ests or {}).get(str(x.get("instance"))) for x in libs])
    these = "this library" if len(libs) == 1 else "these libraries"
    if saved in ("", "about the same size"):
        words = "Apply changes formats, scores and settings only. Nothing is downloaded or deleted."
    elif all(str(x.get("instance")) in (cs.get("setup_done") or ()) for x in libs):
        # 1.1.3 (CHG-4): libraries already set up: the search does this with or without this plan
        words = (f"Apply itself changes no file's size. The upgrade search, with or without this plan, may make {these} "
                 f"<b>{_e(saved)}</b>, over time, a few titles a day" + (
                     ", once it is on" if cs.get("sweep_on") is False else "") + ".")
    else:
        words = (f"Afterwards the upgrade search may make {these} <b>{_e(saved)}</b>, over time, a few titles a day.")
    form = render_apply_form(cs, pl)
    plain = ("<button class=pri>Apply…</button>" in form and not n_warn and not (pd or {}).get("deletes")
             and not plan_demotions(pd) and "name=ack" not in form)
    if plain:
        act = (f"<form method=post action='/changes/apply' class='applyform inline'>"
               f"<input type=hidden name=plan value='{_e(pl.get('at'))}'><button class=pri>Apply…</button></form>"
               "<span class='mut bhint'>a confirm page comes next</span>")
    elif "Apply…</button>" in form:
        # P4: pointing down only to an Apply… / Apply anyway… that is there
        act = "<a class=btn href='#applygo'>Read first, then Apply ↓</a>"
    elif "/changes/plan" in form:
        act = "<a class=btn href='#applygo'>Run plan again ↓</a>"       # an out-of-date plan: its way forward
    else:
        act = ""                                                          # Apply is off: the box below says why
    return f"<div class=applystrip><p>{words}</p><div class=stripgo>{act}</div></div>"


# 1.1.1 A1: the plan's FILES DEMOTED, as the page reads it from the plan file
DEMOTION_CAUSE_WORDS = {"format changed": "a format matches it differently", "group moved": "its group moved rank",
                        "score override": "a score override", "title moved": "the title moves to another profile",
                        "score changed": "a rank's score changed",
                        "until score raised": "the score where upgrades stop went up"}


def plan_demotions_of(plan):
    """the plan file's "demotions" for the page (only plain values), or a fail-closed stand-in: a plan that changes
    formats, scores or profiles but carries no demotion check needs the red confirm too (apply refuses it anyway)"""
    dm = plan.get("demotions") if isinstance(plan, dict) else None
    if not isinstance(dm, dict):
        insts = (plan or {}).get("instances") if isinstance(plan, dict) else None
        if any(arrtool.demotion_ops((v or {}).get("ops")) for v in (insts or {}).values() if isinstance(v, dict)):
            return {"needed": True, "checked": False, "total": 0, "digest": "", "instances": {},
                    "unchecked": [{"instance": "", "why": "this plan file has no demotion check: run plan again"}]}
        return None
    out = {"needed": dm.get("needed") is True, "checked": dm.get("checked") is True, "total": _int(dm.get("total")),
           "digest": str(dm.get("digest") or ""), "snapshot_at": str(dm.get("snapshot_at") or ""),
           "unchecked": [{"instance": str(u.get("instance") or ""), "why": str(u.get("why") or "")}
                         for u in dm.get("unchecked") or [] if isinstance(u, dict)], "instances": {}}
    for n, rows in dm["labels"].items() if isinstance(dm.get("labels"), dict) else ():
        got = [{"name": str(x.get("name") or ""), "score": _int(x.get("score")), "was": _int(x.get("was")), "until": _int(x.get("until")),
                "profiles": _strs(x.get("profiles"))}
               for x in rows if isinstance(x, dict)] if isinstance(rows, list) else []
        if got:
            out.setdefault("labels", {})[str(n)] = got
    for n, r in (dm.get("instances") or {}).items() if isinstance(dm.get("instances"), dict) else ():
        if isinstance(r, dict) and _int(r.get("first_line")):
            out.setdefault("first_line", {})[str(n)] = _int(r["first_line"])
        for key in ("opened", "opened_moved"):
            if isinstance(r, dict) and isinstance(r.get(key), dict):
                by = {str(p): _int(k) for p, k in r[key].items() if _int(k) > 0}
                if by:
                    out.setdefault(key, {})[str(n)] = by
        if isinstance(r, dict) and isinstance(r.get("effect"), dict):         # 1.1.9: what the plan does to every file
            e = r["effect"]
            out.setdefault("effect", {})[str(n)] = dict(
                {k: _int(e.get(k)) for k in arrtool.CHANGE_ROWS + ("again",)},
                left=_int(r.get("not_scored")), unread=_strs(e.get("unread")))
        if not isinstance(r, dict) or not _int(r.get("demoted")):
            continue
        causes = {}
        for c, v in (r.get("causes") or {}).items() if isinstance(r.get("causes"), dict) else ():
            if isinstance(v, dict):
                causes[str(c)] = {"count": _int(v.get("count")),
                                  "examples": [x for x in v.get("examples") or [] if isinstance(x, dict)][:10]}
        out["instances"][str(n)] = {"demoted": _int(r.get("demoted")), "files_checked": _int(r.get("files_checked")),
                                    "causes": causes,
                                    # 1.1.3 (CHG-3): how many of them the upgrade search's guards hold, by guard
                                    "held": {g: _int(k) for g, k in r["held"].items() if g in arrtool.DEMOTION_HELD_WORDS
                                             and _int(k) > 0} if isinstance(r.get("held"), dict) else {},
                                    "held_unread": _int(r.get("held_unread"))}
    return out


def plan_demotions(pd):
    """the plan's FILES DEMOTED when Apply needs the owner's red confirm for it (files demoted, or the check couldn't
    run), else None. pd: plan_details()"""
    dm = (pd or {}).get("demotions") if isinstance(pd, dict) else None
    return dm if isinstance(dm, dict) and dm.get("needed") else None


# 1.1.10: said beside the count of files a plan opens to upgrades. "The upgrade search is off" doesn't stop them
ARR_UPGRADES_TOO = ("Radarr and Sonarr do this by themselves when such a release shows up, also while the upgrade search here "
                    "is off.")


def first_line_html(pd):
    """a library's first Apply sets the score where upgrades stop: how many of its files stand under it, said once per
    library ("" for none). No tick: on a first Apply that is most of them, by design. 1.1.8 (the owner's decision of
    2026-12-24): the same for the files a profile holds that the plan turns Upgrades Allowed on for, and for those of the titles it
    moves out of a profile with that off. 1.2.10: first, each legacy label or own rank that is never replaced today and
    can be after Apply, by its name (arrtool.labels_unkept)"""
    dm = (pd or {}).get("demotions") if isinstance(pd, dict) else None
    out = "".join(
        f"<p class=warn data-unkept><b>{_e(n)}: {_e(x['name'])} is no longer kept in {quoted_names(x['profiles'])}.</b> Its {fmt_n(x['score'])} points are at or "
        f"over the line where upgrades stop today ({fmt_n(x['was'])}), so its files are never replaced. After Apply that line is "
        f"{fmt_n(x['until'])}, and better releases can replace them. To keep them, place it as never replaced on the "
        f"<a href='{_e(page_url(LADDER_PATH, lib=n))}'>Ladder</a>, then plan again.</p>"
        for n, rows in ((dm or {}).get("labels") or {}).items() for x in rows) + "".join(f"<p class=warn>{_e(n)}: {plural(k, 'file')} {'scores' if k == 1 else 'score'} under the line where "
                  "upgrades stop that this first Apply sets, so better releases can replace "
                  f"{'it' if k == 1 else 'them'}.</p>"
                  for n, k in ((dm or {}).get("first_line") or {}).items()) + "".join(
        f"<p class=warn>{_e(n)}: this Apply turns Upgrades Allowed on in {quoted_names(list(by))}. "
        f"{plural(sum(by.values()), 'file')} there {'scores' if sum(by.values()) == 1 else 'score'} under the line where "
        f"upgrades stop, so better releases can replace {'it' if sum(by.values()) == 1 else 'them'}.</p>"
        for n, by in ((dm or {}).get("opened") or {}).items()) + "".join(
        f"<p class=warn>{_e(n)}: this Apply moves titles from a profile with Upgrades Allowed off to "
        f"{quoted_names(list(by))}, where it is on. {plural(sum(by.values()), 'file')} of theirs "
        f"{'scores' if sum(by.values()) == 1 else 'score'} under the line where upgrades stop, so better releases can "
        f"replace {'it' if sum(by.values()) == 1 else 'them'}.</p>"
        for n, by in ((dm or {}).get("opened_moved") or {}).items())
    said = any(_int(e.get("start")) for e in ((dm or {}).get("effect") or {}).values())      # change_effect_html says it
    return out + (f"<p>{ARR_UPGRADES_TOO}</p>" if out and not said else "")


def change_effect_html(pd):
    """1.1.9: what Apply does to the files on disk, one line a library, from the plan's own count (arrtool.change_effect):
    how many better releases can replace from then on, how many no longer, and the rest that score higher or lower. ""
    for a plan without the count (an older one, or nothing that scores a file changes)"""
    dm = (pd or {}).get("demotions") if isinstance(pd, dict) else None
    eff = (dm or {}).get("effect") or {}
    lines = []
    for n, e in eff.items():
        said = []
        if e["start"]:
            said.append(f"better releases can replace {plural(e['start'], 'file')} they can't replace today")
        if e["stop"]:
            said.append(f"{plural(e['stop'], 'file')} can no longer be replaced by a better score")
        turn = [f"{fmt_n(e[k])} {'score' if e[k] != 1 else 'scores'} {k}" for k in ("higher", "lower") if e[k]]
        if turn:
            said.append(("of the others, " if said else "") + " and ".join(turn))
        more = e["again"]
        w = " ".join(x[0].upper() + x[1:] + "." for x in said) or "No file's score changes."
        if more > 0:
            w += (f" FILES DEMOTED also lists {plural(more, 'file')} not counted here: "
                  f"{'it' if more == 1 else 'they'} can be replaced today too, after Apply by more releases.")
        if e["unread"]:
            w += f" Not counted: the points of {names_words(e['unread'][:3])}" + (
                f" and {len(e['unread']) - 3} more" if len(e["unread"]) > 3 else "") + ", which the file list can't tell."
        if e["left"]:
            w += f" {plural(e['left'], 'file')} not counted: the profile isn't known."
        lines.append(f"<li{data_counts(**{k: e[k] for k in arrtool.CHANGE_ROWS if k != 'same'})}><b>{_e(n)}</b>: {_e(w)}</li>")
    return ("<p>After Apply, by each file's own profile and whole score, as the last audit saw the files:</p>"
            f"<ul class=alist data-effect>{''.join(lines)}</ul>"
            + (f"<p>{ARR_UPGRADES_TOO}</p>" if any(e["start"] for e in eff.values()) else "")) if lines else ""


def demotion_rank_words(name):
    """a rank format's name without its list of groups: "x265 Tier 6 (Tigole, DarQ, …)" -> "x265 Tier 6" (a score at
    its end stays: "LQ, blocked (-10,000)")"""
    return re.sub(r"\s*\((?!-?[\d,]+\)\Z)[^()]*\)\Z", "", str(name or "")) or "?"


def plan_all_first(pd):
    """1.2.3 (U1-5): each library whose files this plan demotes has never had a full Apply: nobody moved a rank there"""
    setup = {x.get("instance") for x in (pd or {}).get("libraries") or [] if isinstance(x, dict) and x.get("setup")}
    names = set((plan_demotions(pd) or {}).get("instances") or {})
    return bool(names) and names <= setup


def demotions_follow_html(dm):
    """1.1.3 (CHG-3): what may replace the demoted files, by who holds them: the upgrade search leaves a file its guards
    hold, Radarr's and Sonarr's own RSS has no such guard"""
    total, by = _int(dm.get("total")), collections.Counter()
    for r in (dm.get("instances") or {}).values():
        by.update(r.get("held") or {})
    held = sum(by.values())
    arr = "<p>Radarr's or Sonarr's own RSS has no such guard: it may still replace {} with releases the new scores rank higher.</p>"
    k_ = sum(_int(r.get("held_unread")) for r in (dm.get("instances") or {}).values())
    unread = (f"<p>Whether {'it was' if total == 1 else plural(k_, 'file') + (' of these was' if k_ == 1 else ' of these were')} "
              "picked by hand isn't known: the upgrade search leaves such a file alone. Run audit and the upgrade search's "
              "preview, then plan again, to know.</p>" if k_ else "")
    if not held:
        return "<p>The upgrade search and RSS may replace them with releases the new scores rank higher.</p>" + unread
    why = " and ".join(f"{plural(k, 'file')} {arrtool.DEMOTION_HELD_WORDS[g]}" for g, k in by.items())
    see = "<a href='/fix?area=held'>Held by the upgrade search's guards →</a>" + (
        " (a file held after Apply is listed there once the search has planned again)" if by.get("moved") else "")
    if held >= total:
        it = "it" if total == 1 else "them"
        own = [g for g in by if g in arrtool.SWEEP_HOLDS]     # the owner's choice for a library: an allow doesn't lift it
        tick = "untick the library under Settings → Schedule, on the upgrade search's row"
        how = f"allow it there: {see}" if not own else f"{tick}. {see}" if len(own) == len(by) else (
            f"allow it there: {see}. For files held for HDR or lossless sound, {tick}.")
        return (f"<p><b>The upgrade search leaves {it} alone:</b> {_e(why)}.</p>" + arr.format(it)
                + f"<p>To let the search replace {it}, {how}</p>")
    return (f"<p><b>The upgrade search leaves {plural(held, 'file')} of these alone:</b> {_e(why)}. {see}</p>"
            f"<p>It may replace the other {total - held:,}.</p>" + arr.format("any of them")) + unread


def demotion_example_words(x):
    """one example, short: "Heat (1995): 3,760 → 650" (the ranks and the profile are their own columns)"""
    se = x.get("season")
    return (f"{x.get('title') or '?'}" + (f" ({x['year']})" if x.get("year") else "")
            + (f" S{se}" if se not in (None, "") else "")
            + (f", {_int(x.get('files'))} files" if _int(x.get("files")) > 1 else "")
            + f": {_int(x.get('score_from')):,} → {_int(x.get('score_to')):,}")


def render_demotions(dm, short=False, first=False):
    """first: plan_all_first, so no advice about things the owner never did. the plan's FILES DEMOTED, before the Apply whose red confirm asks they were read: one row per example (a
    cause's count on its first). short: the confirm page's copy (one example per cause)"""
    total = _int(dm.get("total"))
    out = [f"<div class=bad id=demoted><p>⚠ <b>FILES DEMOTED: {plural(total, 'file')}</b>. Read every line before "
           "applying.</p>" if total else "<div class=bad id=demoted><p>⚠ <b>FILES DEMOTED: not checked</b>.</p>"]
    if total:
        up = any("until score raised" in (r.get("causes") or {}) for r in (dm.get("instances") or {}).values())
        out.append("<p>After Apply these files score lower" + (", or stand under a line where upgrades stop that went up"
                                                               if up else "") +
                   ", so more releases count as an upgrade for them.</p>"
                   + demotions_follow_html(dm) +
                   ("<p>This is the first full setup here: the ranks put these files lower than your app did. Want to keep "
                    "one? Don't apply yet: press <b>Stage: Keep this copy</b> on its title, then run plan again.</p>" if first else
                    "<p>Not what you want? Don't apply: keep the titles (Keep), change the score or undo the rank move, "
                    "then run plan again.</p>"))
    for u in dm.get("unchecked") or []:
        out.append(f"<p><b>Not checked{': ' + _e(u['instance']) if u.get('instance') else ''}</b>: "
                   f"{_e(u.get('why'))}.</p>")
    if dm.get("unchecked"):
        out.append("<p>Apply asks you to confirm anyway.</p>")
    rows = []
    for n, r in (dm.get("instances") or {}).items():
        for c in arrtool.DEMOTION_CAUSES:
            v = (r.get("causes") or {}).get(c)
            if not v:
                continue
            ex = (v.get("examples") or [])[:1 if short else 5] or [{}]
            for i, x in enumerate(ex):
                first = i == 0
                head = (f"<td>{_e(n)}</td><td>{_e(DEMOTION_CAUSE_WORDS.get(c, c))}</td><td>{_int(v.get('count'))}</td>"
                        if first else "<td></td><td></td><td></td>")
                tail = (f"<td>{_e(demotion_example_words(x))}</td><td>{_e(demotion_rank_words(x.get('from')))} → "
                        f"{_e(demotion_rank_words(x.get('to')))}</td><td>{_e(x.get('profile'))}, until "
                        f"{_int(x.get('until')):,}" + (f"<div class=mut>{_e(arrtool.DEMOTION_HELD_WORDS[x['held']])}</div>"
                                                       if x.get("held") in arrtool.DEMOTION_HELD_WORDS else "")
                        + "</td>" if x else "<td></td><td></td><td></td>")
                rows.append(f"<tr>{head}{tail}</tr>")
    if rows:
        out.append("<table><tr><th>library</th><th>why</th><th>files</th><th>for example</th><th>rank</th>"
                   "<th>profile</th></tr>" + "".join(rows) + "</table>")
    out.append("</div>")
    return "".join(out)


def render_format_deletes(dels):
    """the plan's FORMAT DELETES, every line, before the Apply that asks they were read"""
    out = [f"<div class=bad>⚠ <b>FORMAT DELETES: {len(dels)}</b>. Read every line before applying.<p>These formats "
           "are removed from Radarr/Sonarr because this tool's rank formats replace them. <b>Still scored</b> lists the profiles "
           "that lose their points. <a href='/backups'>Undo an apply</a> puts them back.</p>"
           "<table><tr><th>library</th><th>format</th><th>why</th><th>still scored</th></tr>"]
    for d in dels:
        sc = _strs(d.get("scored"))
        out.append(f"<tr><td>{_e(d.get('instance'))}</td><td>{'<b>!!</b> ' if sc else ''}"
                   f"{_e(d.get('name'))}</td><td>{_e(d.get('why'))}</td><td>{_e('; '.join(sc)) or '-'}"
                   f"</td></tr>")
    out.append("</table></div>")
    return "".join(out)


def staged_edit_links(e):
    """after a staged line: where to see what it does (What if for a move, the ladder for a score), and the codec
    caveat for a move to an x264 rank"""
    if not isinstance(e, dict):
        return ""
    if e.get("kind") == "move" and e.get("group") and e.get("tier") != arrtool.RANK_SHIPPED:
        wi = (f"<a class=small href='{_e(page_url('/what-if', group=str(e['group'])[:40], tier=e.get('tier') or '', lib=e.get('instance') or ''))}'>"
              "What if →</a>")
        if e.get("tier") in ("t1", "t2", "t3"):
            # the codec caveat as its own sentence on a line under the change, the link inside it
            return (f"<span class='mut blk'>An x264 rank scores only x264 releases. {wi} shows where its x265 files "
                    "land.</span>")
        return " " + wi
    if e.get("kind") in ("score", "place") and e.get("instance") and e.get("key"):
        # 1.1.2 (S12-O7, S04-R2-10, S06-08): the Ladder row, where that score is edited and unstaged (a rank's or a
        # legacy label's alike), never the read-only Ranks page
        return (f" <a class=small href='{_e(page_url(LADDER_PATH, lib=e['instance']))}#"
                f"{_e(ladder_row_id(e['key']))}'>Ladder →</a>")
    return ""


def changes_effrefuse_tr(r):
    """the amber line under a Keep / Efficient lists row staged for Efficient whose file Efficient refuses (the last
    audit): what it would score, and Stage Keep instead (the same staging as Stage: Keep this copy; it replaces the
    Efficient edit). Never blocks the staged change"""
    er = r.get("effrefuse") if isinstance(r.get("effrefuse"), dict) else None
    if not er or _int(er.get("item")) <= 0:
        return ""
    btn = post_form("/changes/overlay", {"instance": r.get("instance") or "", "item": _int(er["item"]),
                                         "title": str(r.get("title") or "")[:300],
                                         "year": "" if r.get("year") is None else r["year"], "variant": "Keep"},
                    "Stage Keep instead", "small")
    return (f"<tr class=tnote><td colspan=4><p class=warn>{_e(effrefuse_words(er))}</p><p class=mut>"
            f"{_e(EFFREFUSE_SAFER)}</p>{btn}</td></tr>")


def override_rows_html(ovs, edits, libs):
    """1.1.2 (R13-F6, R07-09, R05-25): each score override a row, saved and staged ("3,700 → 3,900 staged"), with
    Change… (Score override with the library and format picked) and Remove (the same /changes/score shape, value
    blank: a staged-only override is simply unstaged). Outside the form: forms never nest"""
    staged = {(e.get("instance"), e.get("key")): e.get("value") for e in edits or []
              if isinstance(e, dict) and e.get("kind") == "score"}
    rows = {}
    for n, o in (ovs or {}).items():
        for k, v in (o or {}).items() if isinstance(o, dict) else ():
            rows[(n, k)] = v
    for (n, k) in staged:
        rows.setdefault((n, k), None)
    rows = {nk: v for nk, v in rows.items() if nk[0] in (libs or {})}
    if not rows:
        return "<p class='mut ovnone'>No library has a score override yet.</p>"
    rank_keys = ladder_rank_keys()
    lis = []
    for (n, k), v in sorted(rows.items(), key=lambda kv: (str(kv[0][0]), score_key_word(kv[0][1]))):
        if (n, k) in staged:
            sv = staged[(n, k)]
            num = (_e(f"{fmt_n(v) if v is not None else 'default'} → "
                      f"{fmt_n(sv) if sv is not None else 'back to its default'}") + " <span class=mut>staged</span>")
        else:
            sv, num = v, _e(fmt_n(v))
        if k in rank_keys:
            # 1.1.2: a rank's or a legacy label's score changes on the Ladder only: its row there (blank it to remove)
            rm, chg = "", (f"<a class='btn small' href='{_e(page_url(LADDER_PATH, lib=n))}#{_e(ladder_row_id(k))}' "
                           f"aria-label='{_e(f'Change the score of {score_key_word(k)} in {n} on the Ladder')}'>"
                           "On the Ladder →</a>")
        else:
            rm = "" if (n, k) in staged and sv is None else post_form(
                "/changes/score", {"instance": n, "key": k, "value": ""}, "Remove", "small",
                aria=f"Remove the score override of {score_key_word(k)} in {n}")
            chg = (f"<a class='btn small' href='{_e(page_url('/changes', at='add', ovlib=n, ovkey=k))}#add' "
                   f"aria-label='{_e(f'Change the score of {score_key_word(k)} in {n}')}'>Change…</a>")
        lis.append(f"<li><span><b>{_e(n)}</b>: {_e(score_key_word(k))} = {num}</span><span class=ovacts>{chg}{rm}"
                   "</span></li>")
    return "<div class=ovrows><p class=mut>Your score overrides:</p><ul class=ovlist>" + "".join(lis) + "</ul></div>"


def staged_plan_words(state, away=False):
    """1.1.2 (F3-01): what happens after a stage press, by Service.queue_plan_staged's answer: the plan runs by itself
    (read only), one more follows a running one, or it waits for Apply. away: the press came from another page
    (Profiles, TRaSH, Trash), so the words point at Changes instead of saying it reloads"""
    if state == "superseded":
        return ("A plan is running now: one more follows it with this change (only reads). "
                + ("Then review and Apply… on Changes." if away else "Changes reloads when it is done."))
    if state == "apply":
        return "Apply is running: run plan once it is done."
    return ("Planning now (only reads Radarr and Sonarr): " + ("then review and Apply… on Changes." if away else
                                                              "Changes reloads when it is done, then Apply…"))


def plan_after_stage(svc, away=False):
    """1.1.2 (S06-04, S06-06): every stage route's one call after it staged: queue the read-only plan (debounced, never
    while an Apply runs) and say what happened, from queue_plan_staged's own answer -> (state, words)"""
    st = svc.queue_plan_staged()
    return st, staged_plan_words(st, away)


def changes_came_from(referer, host, path):
    """the page a staging button came from, when it is this host's `path` (the same-origin Referer): that path and
    its query (a result's msg, error and note left out; theme_back's checks), else None"""
    try:
        ref = urllib.parse.urlparse(str(referer or ""))
    except ValueError:
        return None
    if not ref.netloc or ref.netloc.lower() != str(host or "").lower() or ref.path != path:
        return None
    back = theme_back(ref.path, ref.query)
    return back if back.split("?")[0] == path else None


# the kinds Changes' own forms stage that a "nothing changes" check covers (R05-01)
STAGE_NOOP_KINDS = ("move", "score", "place", "decision", "overlay", "fmtkeep", "ack", "profile")


class NothingToStage(ValueError):
    """1.1.2 (R05-01): a change equal to the config as it is now: nothing was staged (a ValueError, so every caller
    that shows a refusal shows these words; Changes' own forms show them as a result, not an error)"""


class StagedEdits(list):
    """the staged list _stage returns, with a note about this change: a warning (a ladder gap), or "Unstaged: …" when
    it put something back to how it is now. A list, so every caller that reads the edits works as before"""
    note = ""
    nothing = False


def nothing_to_stage_words(e):
    """R05-01: the words for a change that changes nothing, by kind"""
    k = e.get("kind") if isinstance(e, dict) else None
    if k == "move":
        where = f" for {e['instance']}" if e.get("instance") else ""
        return f"Nothing to stage: {e.get('group')} is already in {tier_word(str(e.get('tier') or ''))}{where}."
    if k == "decision":
        return (f"Nothing to stage: {decision_word(e.get('key'))} is already "
                f"{'on' if e.get('enabled') else 'off'}.")
    if k == "score":
        return (f"Nothing to stage: {score_key_word(str(e.get('key') or ''))} in {e.get('instance')} is already "
                + (f"at {fmt_n(e.get('value'))}." if e.get("value") is not None else "at its default."))
    return f"Nothing to stage: the config already says {re.sub(r' [(](?:instances|overlay)[.]json[)]', '', describe_edit(e))}."


def gap_level_name(lv):
    """an x265 level's name as a sentence says it: "x265 Tier 5", not "x265 Tier 5 (TAoE, NAN0, SQS, Vialle) (+1)" """
    n = re.sub(r"\s*\(\+\d+\)\Z", "", str((lv or {}).get("name") or ""))
    return re.sub(r"\s*\([^()]*\)\Z", "", n) or n


def gap_words(levels, key, need, mu=None):
    """1.1.2 (R05-04, R07-03, R13-F5): the x265 rank `key` against its neighbors on the staged ladder (levels: arrtool's
    x265_levels, best first) in plain words: "x265 QxR at 3,600 would be only 400 above x265 Tier 5 (3,200). x265
    ranks stay at least 500 apart. Pick 3,700 or more." need: the gap the ranks keep (500); mu: the profile's upgrade
    step (a gap under it never upgrades). "" when both neighbors are far enough (or key is no x265 rank)"""
    levels = [lv for lv in levels or [] if isinstance(lv, dict)]
    i = next((j for j, lv in enumerate(levels) if key in (lv.get("keys") or ())), None)
    if i is None:
        return ""
    me = levels[i]
    mine = gap_level_name(me) if len(me.get("keys") or ()) == 1 else tier_word(key)
    out = []
    for j in (i + 1, i - 1):
        if not 0 <= j < len(levels):
            continue
        up, lo = (me, levels[j]) if j > i else (levels[j], me)
        gap = _int(up.get("lo")) - _int(lo.get("hi"))
        if gap >= need and not (isinstance(mu, int) and gap < mu):
            continue
        other = levels[j]
        at = me["lo"] if j > i else me["hi"]
        if j > i:          # the neighbor is below
            pick = _int(other.get("hi")) + max(need, mu or 0)
            out.append(f"{mine} at {at:,} would be only {gap:,} above {gap_level_name(other)} ({_int(other.get('hi')):,}).")
            how = f"Pick {pick:,} or more."
        else:
            pick = _int(other.get("lo")) - max(need, mu or 0)
            out.append(f"{mine} at {at:,} would be only {gap:,} below {gap_level_name(other)} ({_int(other.get('lo')):,}).")
            how = f"Pick {pick:,} or less."
        why = (f"x265 ranks stay at least {need:,} apart." if gap < need else
               f"Radarr/Sonarr upgrades only for at least {mu:,} more, so that step would never upgrade a file.")
        out += [why, how]
        break
    return " ".join(out)


STEP_PLAN_WORDS = {"current": "current", "applied": "applied", "stale": "out of date", "failed": "failed",
                   "none": "not run yet"}


def step_needs_plan(cs, pl, fresh, show_sum, moved):
    """the step to do now is Run plan: no plan, a failed or out-of-date one, or format choices staged after it (never
    while a plan or an Apply is running or waiting). 1.1.3 (B5): a plan that was just applied needs none, though the
    changes it held are staged no more; only an Apply with more to do (part 1 of 2, a library still waiting, a config
    rolled back since) does"""
    ap = cs.get("apply") or {}
    if pl.get("running") or pl.get("queued") or ap.get("running") or ap.get("queued"):
        return False
    if fresh == "applied":
        return apply_part1(ap) or apply_outcome(ap) == "waiting" or isinstance(ap.get("rolled_back"), dict)
    return bool(moved) or fresh in ("stale", "none", "failed") or (not show_sum and plan_out_of_date(cs, pl))


def changes_plan_state(cs):
    """1.1.3 (B5): the one reading of where the staged changes stand, for Changes and the Ladder's Staged box:
    {"fresh": plan_freshness's word, "moved": only format choices were staged since the plan, "show_sum": What Apply
    changes shows, "step": "applying", "planning", "plan" (Run plan is the next step), "apply" (a plan waits for
    Apply) or "" (nothing to do), "n": the changes Apply would make}"""
    pl, pd, ap = cs.get("plan") or {}, cs.get("plan_details") or {}, cs.get("apply") or {}
    fresh = plan_freshness(cs, pl)[0]
    busy = bool(pl.get("running") or pl.get("queued"))
    a_busy = bool(ap.get("running") or ap.get("queued"))
    libs = [x for x in pd.get("libraries") or [] if isinstance(x, dict)]
    # format choices staged after the plan (and nothing else): the summary stays, marked out of date, so the owner
    # decides every format in place and runs plan once. Not once that plan is applied: they are live, not staged
    moved = fresh != "applied" and plan_moved_by_formats(cs, pl) and not plan_other_config(cs)
    show_sum = bool(pl.get("at") and pl.get("rc") == 0 and not busy and fresh != "applied"
                    and (cs.get("apply_command") or moved) and not pd.get("error") and libs)
    step = ("applying" if a_busy else "planning" if busy else
            "plan" if step_needs_plan(cs, pl, fresh, show_sum, moved) else
            "apply" if show_sum and cs.get("apply_command") and not plan_has_nothing(pd, pl) else "")
    return {"fresh": fresh, "moved": moved, "show_sum": show_sum, "step": step,
            "n": sum(_int(x.get("changes")) for x in libs)}


def strip_read_first(cs, pl):
    """S06-07: what step 3 says to read before Apply that the strip counts: a failed last Apply, and each library
    the plan changes that the last Apps check couldn't read"""
    ap = cs.get("apply") or {}
    n = 1 if apply_failed_html(ap, pl, cs) else 0
    health = cs.get("lib_health") if isinstance(cs.get("lib_health"), dict) else {}
    for x in (cs.get("plan_details") or {}).get("libraries") or []:
        if isinstance(x, dict) and _int(x.get("changes")) and \
                (health.get(str(x.get("instance"))) or ("",))[0] == "unread":
            n += 1
    return n


def step_strip_html(cs, pl, fresh, n_staged, show_sum, moved, flash=""):
    """1.1.2 (F4-04, R11-03): the page's spine, right under the tabs: Staged n · Plan · Apply, the step to do now
    marked, and its one primary button (Run plan when a plan is needed; the Apply… of the summary right under it
    when one can be applied). Plain links and a form: it works without script"""
    ap = cs.get("apply") or {}
    nothing = plan_has_nothing(cs.get("plan_details"), pl)
    p_busy, a_busy = bool(pl.get("running") or pl.get("queued")), bool(ap.get("running") or ap.get("queued"))
    need = step_needs_plan(cs, pl, fresh, show_sum, moved)
    plan_w = ("planning…" if pl.get("running") else "waiting to start" if pl.get("queued") else
              "out of date" if moved else STEP_PLAN_WORDS.get(fresh, ""))
    ready = show_sum and not moved and bool(cs.get("apply_command")) and not nothing and not a_busy
    waits = bool(ap.get("waits_search"))
    apply_w = ("waits for the upgrade search" if waits else "applying…" if a_busy else ("a library waits for your answer" if whose_unproven(
        cs.get("plan_details")) else "applied") if fresh == "applied" else "ready: review, then Apply…" if ready
               else "nothing to apply" if fresh == "current" and nothing else "waits for a plan")
    # S06-07: a failed last Apply or a planned library the Apps check couldn't read is said in the strip, never a
    # plain green "ready" over them
    n_read = strip_read_first(cs, pl) if ready else 0
    if n_read:
        apply_w += f" · {n_read} to read first"
    cur = 3 if ready or a_busy else 2 if need or p_busy else 0
    items = [(1, "Staged", str(n_staged) if n_staged else "none", "#staged"), (2, "Plan", plan_w, "#plan"),
             (3, "Apply", apply_w, "#apply")]

    def cls(n):
        c = (["cur"] if n == cur else []) + (["warn"] if n == 3 and n_read else [])
        return (f" class='{' '.join(c)}'" if c else "") + (" aria-current=step" if n == cur else "")
    lis = "".join(f"<li{cls(n)}><a href='{h}'><b>{n}. {t}</b> "
                  f"<span class=mut>{_e(w)}</span></a></li>" for n, t, w, h in items)
    if a_busy:
        act = f"<span class=mut>{apply_busy_words(ap)}</span>"
    elif p_busy:
        act = (f"<span class=mut>Planning… ({RELOADS_WHEN_DONE}). It only reads Radarr and Sonarr.</span>"
               if pl.get("running") else "<span class=mut>Run plan is waiting its turn (see below).</span>")
    elif need:
        act = (post_form("/changes/plan", {}, "Run plan again" if pl.get("at") else "Run plan", "pri")
               + " <span class='mut bhint'>only reads Radarr/Sonarr</span>")
    else:
        act = ""
    # a div, not a nav: every nav gets the site menu's styles
    # flash: a Run plan press's result (?at=plan), said here at the top where it lands
    return (f"<div class=stepstrip><ol aria-label='Steps on this page'>{lis}</ol>"
            + (f"<div class=stepact>{act}</div>" if act else "")
            + (f"<div class=stepflash>{flash}</div>" if flash else "") + "</div>")


def set_aside_html(x):
    """1.3.1 (W8): Changes' note on a staged change that was cut off while it was saved (Service.staged_set_aside), or \"\". Before,
    only the log said it was left out"""
    if not isinstance(x, dict):
        return ""
    return (f"<section class=warn id=set-aside><p><b>A staged change was left out on {_e(when_plain(x.get('at')))}.</b> It was only half saved: "
            "the disk was full, or Optimizearr stopped in between. If you still want it, stage it again.</p>"
            f"<p class=mut>What was saved of it is in the state folder: <code>{_e(x.get('name'))}</code>.</p></section>")


def render_changes(cs, choices, msg="", pick=None, note="", at=None, nxt=None, ov_pick=None):
    """pick: a decision name to preselect in the Decision form (Setup's x264 step links here with it). msg: an error,
    note: a button's result; each is shown in the step it came from (at: staged, add or plan), where the browser
    lands, else at the top. nxt: Setup's next step (setup_next_step), named by the card after a good Apply.
    ov_pick: (library, score key) to preselect in the Score override form (Organize's "your own score…", 1.1.2),
    checked against the choices by the caller"""
    out = [set_aside_html(cs.get("set_aside"))]
    # a format press lands on its own row (or the formats block), with its flash right there
    fmt_at = at if isinstance(at, str) and FMT_AT_RX.match(at) and (msg or note) else None
    # the formats fold after step 3 opens for ?at=formats (the summary line's link) and for a press on its rows
    fmt_open = at == "formats" or bool(fmt_at)
    at = at if at in ("staged", "add", "plan", "summary") else "fmt" if fmt_at else None
    if (msg or note) and not at:
        out.append(flash_html(note, msg))

    def here(where):
        # at=plan (Run plan, Setup's Stage it): said in the step strip at the top, where the press lands (S02-R2-01)
        return flash_html(note, msg) if at == where and where != "plan" and (msg or note) else ""
    # the three steps as a stepper: done (✓, emerald), the one to do now, later ones dimmed; an out-of-date plan's
    # circle is amber, with Run plan again as the one primary button
    n_staged = staged_count(cs["edits"])
    pl0 = cs.get("plan") or {}
    fresh0 = plan_freshness(cs, pl0)[0]
    plan_ok = bool(pl0.get("at")) and pl0.get("rc") == 0 and fresh0 not in ("stale", "none") and \
        not (pl0.get("running") or pl0.get("queued"))
    # step 1 is never ticked: staging is not applying (a plain number once something is staged)
    st1 = "st-past" if n_staged or plan_ok else "st-now"
    st2 = ("st-run" if pl0.get("running") or pl0.get("queued") else
           "st-stale" if fresh0 == "stale" else "st-done" if plan_ok else "st-now" if n_staged or fresh0 == "failed" else "st-later")
    ap0 = cs.get("apply") or {}
    # step 3 is dimmed only while it is empty: a live out-of-date warning with its buttons, an Apply running, or the
    # last Apply's result stay at full strength (a dimmed warning reads as disabled)
    # a newer plan that finds nothing to apply after an Apply that passed its check: step 3 is done too
    ap_passed = bool(ap0.get("at")) and ap0.get("rc") == 0 and ap0.get("verify_rc") == 0 and \
        not apply_part1(ap0) and \
        not ap0.get("promote_error") and not (ap0.get("running") or ap0.get("queued")) and \
        not isinstance(ap0.get("rolled_back"), dict)
    st3 = (("st-done" if ap0.get("verify_rc") == 0 and not apply_part1(ap0) and not whose_unproven(
        cs.get("plan_details")) else "st-open") if fresh0 == "applied" else
           "st-done" if plan_ok and ap_passed and plan_has_nothing(cs.get("plan_details"), pl0) else
           "st-now" if plan_ok and cs.get("apply_command") else
           "st-open" if ap0.get("at") or ap0.get("running") or ap0.get("queued") or
           (fresh0 == "stale" and cs.get("apply_command")) else "st-later")

    def head(n, st, title, sum_=""):
        mark = "✓" if st == "st-done" else str(n)        # out of date keeps its number: the amber ring says it
        return (f"<h2><span class=stn aria-hidden=true>{mark}</span><span class=sr>{n}. </span>{title}"
                + ("<span class=sr> (done)</span>" if st == "st-done" else
                   "<span class=sr> (running)</span>" if st == "st-run" else
                   "<span class=sr> (out of date)</span>" if st == "st-stale" else "")
                + (f"<span class=stepsum>{sum_}</span>" if sum_ else "") + "</h2>")

    def opening(sid, n, st, title, sum_=None, extra=""):
        """a step's opening tags. sum_ (html): the step is finished or empty, so it folds to that one line (its
        heading and sum_), closed; None: open, as a step that needs the owner"""
        if sum_ is None:
            return f"<section id={sid} class='step {st}'>{extra}" + head(n, st, title)
        return (f"<section id={sid} class='fold step stepfold {st}'>{extra}<details><summary>"
                + head(n, st, title, sum_) + "</summary>")

    def line(st):
        return f"<div class='stepline{' done' if st == 'st-done' else ''}' aria-hidden=true></div>"
    # What Apply changes: once a plan can be applied (or re-planned), at the top, with the one Apply… button
    pd0 = cs.get("plan_details") or {}
    busy0 = bool(pl0.get("running") or pl0.get("queued"))
    ps = changes_plan_state(cs)
    moved, show_sum = ps["moved"], ps["show_sum"]
    fmt_flash = (fmt_at, flash_html(note, msg)) if fmt_at else None
    # any other good plan that can't be applied now (other staged changes since): the format choices still show
    fmt_alone = (not show_sum and pl0.get("at") and pl0.get("rc") == 0 and not busy0 and fresh0 != "applied"
                 and not pd0.get("error"))
    # after a good Apply its all-clear card takes that place: the result and Setup's next step come first
    libs0 = [str(x.get("instance")) for x in pd0.get("libraries") or []
             if isinstance(x, dict) and _int(x.get("changes"))]
    card = apply_card(ap0, nxt, libs0) if fresh0 == "applied" and not busy0 and not whose_unproven(pd0) else ""
    # 1.1.2 (S01-1, S06-03): the formats of yours (the optional choices and the ones this tool takes over) fold to one
    # line after step 3, so step 1 is on the first screen; only format choices staged after the plan (moved) keep
    # them open in the summary, first, since they are what that state is about
    fold_fmt = (show_sum and not moved) or bool(fmt_alone)
    f_moved = moved if show_sum else fmt_choices_moved(cs, pl0)
    fb, f_open, f_total = fmt_block(pd0, fmtkeep_state(cs), fmt_flash, f_moved, bulk=False) if fold_fmt else \
        ("", 0, 0)
    fmt_fold = formats_fold_html(fb, own_replaced_html(pd0, fmtkeep_state(cs), fmt_flash, f_moved) if fold_fmt else "",
                                 f_open, f_total, fmt_open, fmt_safe_words(pd0, fmtkeep_state(cs)))
    ans = None if show_sum else top_answer(cs, pl0, pd0, plan_freshness(cs, pl0), card)
    # 1.1.2 (F4-04, R11-03): the three steps as one strip right under the tabs, with the step to do now's one primary
    # button (the summary's Apply… sits right under it when a plan can be applied)
    out.append(step_strip_html(cs, pl0, fresh0, n_staged, show_sum, moved,
                               flash_html(note, msg) if at == "plan" and (msg or note) else ""))
    if show_sum or fmt_alone or fresh0 == "applied" and not busy0:      # one that waits wasn't applied with the others
        out.append(whose_unproven_html(pd0, fmtkeep_state(cs)))
    if show_sum:
        out.append(render_apply_summary(cs, pd0, pl0, plan_freshness(cs, pl0), here("summary"), fmt_flash, moved))
    elif (fb and f_open) or ans:
        # one answer for the state (out of date, no plan yet, failed, running…), then the one line about any optional
        # format choices (their rows fold after step 3); what to press is in the step the answer names
        tone, text, extra = ans or ("warn", "Plan is out of date: What Apply changes waits for a new one.", "")
        # G1 S4: Profiles lists settings that differ while the plan found nothing: said here, not a plain all-clear
        pnote = changes_profiles_note(cs) if text == NOTHING_TO_APPLY else ""
        tone = "plain" if pnote else tone
        out.append(f"<section class='applysum tone-{'bad' if 'applyfail' in extra and tone != 'run' else tone}' "
                   "id=summary>" + answer_html(text, tone, extra + (fmt_optional_line(f_open, f_total, pd0,
                                                                                       fmtkeep_state(cs)) if fb else ""),
                                               at=(cs.get("plan_wait") or {}).get("since"))
                   + pnote + here("summary") + "</section>")
    elif card:
        out.append(f"<div class=applied id=summary>{here('summary')}{card}</div>")
    elif at == "summary" and (msg or note):
        out.append(flash_html(note, msg))
    if fmt_flash and fmt_flash[1] not in "".join(out) + fmt_fold:
        out.append(fmt_flash[1])            # its row is gone (a re-plan since): the result still shows, at the top
    # 1.1.2 (62): the checks and the Estimate still running after the last Apply or plan, named, at the top
    if not busy0 and not (ap0.get("running") or ap0.get("queued")):
        apa, pla = local_dt(ap0.get("at")), local_dt(pl0.get("at"))
        out.append(after_activity_html(cs.get("after"), "the Apply" if apa and (not pla or apa >= pla) else
                                       "the plan"))
    # 1. what is staged
    # from Setup with ?decision=X (a known decision: pick is checked by the caller): one card, one Stage it; the other
    # forms fold under "Other changes you can stage", closed
    focus = pick if pick in (choices.get("decisions") or ()) else None
    first_use = not cs["edits"] and not (cs.get("apply") or {}).get("at")
    plan_btn1 = first_use and cs["plan"].get("rc") != 0 and not (cs["plan"].get("running") or cs["plan"].get("queued"))
    # nothing staged, no Setup card, no result to show and no Run plan here: the step is one line, closed
    fold1 = not cs["edits"] and not focus and not plan_btn1 and not here("staged") and not here("add")
    out.append(opening("staged", 1, st1, f"Staged change{'s' if n_staged != 1 else ''}"
                                         f"{f' <span class=mut>({n_staged})</span>' if n_staged else ''}",
                       "Nothing staged · Add a change" if fold1 else None) + here("staged"))
    if focus:
        out.append(f"<div class=focuscard id=decision-card><h3>From Setup: turn on {_e(decision_word(focus))}</h3>"
                   f"<p>{_e(DECISION_WORDS.get(focus, ('', ''))[1])}</p>"
                   "<form method=post action='/changes/decision'>"
                   f"<input type=hidden name='key' value='{_e(focus)}'><input type=hidden name='enabled' value='on'>"
                   "<input type=hidden name='then' value='plan'><button class=pri "
                   f"aria-label='Stage it: turn on {_e(decision_word(focus))}'>Stage it</button></form>"
                   "<p class=mut>Then Run plan, then Apply… (steps 2 and 3).</p></div>")
    if cs["edits"]:
        # 1.1.2 (R05-12): format choices under their own small heading; the file name tail left out
        rows_, fk_ = [], []
        for i, es in staged_rows(cs["edits"]):
            e, d = es[0], cs["describe"][i] if len(es) == 1 else describe_row(es)
            if isinstance(e, dict) and e.get("kind") == "move" and str(d).startswith("move "):
                # a move reads as a sentence: "Move PixelForge to x264 Tier 2." (the caveat under it is one too)
                d = "M" + str(d)[1:] + ("." if "blk'>" in staged_edit_links(e) else "")
            d = re.sub(r" \((?:instances|overlay)\.json\)\Z", "", str(d))
            on = "".join(import_part_note(k, cs["import_on"]) for k in cs.get("import_on") or ()
                         if e.get("kind") == "import" and k in (e.get("blocks") or {}))
            does = (cs.get("import_lines") or {}).get(e.get("key"), "") if isinstance(e, dict) else ""
            li = (f"<li><span>{_e(d)}{staged_edit_links(e)}{on}{does}</span>"
                  f"{post_form('/changes/remove', unstage_fields(i, e), 'Unstage', 'small')}</li>")
            (fk_ if isinstance(e, dict) and e.get("kind") == "fmtkeep" else rows_).append(li)
        out.append("<ul class=staged>" + "".join(rows_) + "</ul>" if rows_ else "")
        if fk_:
            out.append("<p class='mut stagedsub'>Format choices (your own formats, not made by Optimizearr):</p>"
                       "<ul class=staged>"
                       + "".join(fk_) + "</ul>")
        out.append(f"<p class=mut>Saved here only: nothing reaches Radarr or Sonarr until Apply… (<a href='/help#"
                   f"{gloss_id('Staged changes (kept in /config/pending)')}'>staged changes</a>).</p>"
                   "<details class=hfold><summary>Which files hold them</summary><p class=mut>Kept in "
                   f"<code>/config/pending/</code>: <code>{_e(', '.join(cs['files']))}</code></p></details>")
        od = cs.get("overlay_diff") or []
        if od:
            out.append("<h3>Style lists</h3><table><tr><th>title</th><th>library</th>"
                       "<th>now</th><th>staged</th></tr>" + "".join(
                           f"<tr><td>{_e(r['title'])}{' (' + _e(r['year']) + ')' if r.get('year') else ''}</td>"
                           f"<td>{_e(r['instance'])}</td><td>{_e(r['from'] or 'no list')}</td>"
                           f"<td><b>{_e(r['to'] or 'no list')}</b></td></tr>" + changes_effrefuse_tr(r) for r in od) +
                       "</table><p class=mut>The plan moves these titles to their style's copy of the profile. "
                       + ("A title taken off a list only leaves that list. " if any(e.get("kind") == "unlist" for e in cs["edits"]) else "")
                       + "Nothing "
                       "changes until you press Apply… under <a href='#summary'>What Apply changes</a>. Unstage a line "
                       "above to take it back.</p>")
        out.append(post_form("/changes/discard", {}, "Discard staged changes…", ""))   # V3: neutral (amber confirm)
    else:
        out.append("<p class='mut emptyl'>Nothing staged. Add a change below, or move a rank or a group on the <a href='/ladder'>Ladder</a>. "
                   "Running plan without a staged change checks the live config.</p>")
    # before the first Apply the plan is the next step: lead with it. The forms stay folded while nothing is staged
    # (a step folded to one line shows them as they are: opening it is the press that asked for them)
    fold = (not cs["edits"] or bool(focus)) and not fold1
    if plan_btn1:
        # 1.1.2 (F4-04): Run plan itself is the step strip's one primary button at the top; here only what it does
        stopped = _ERR_UNSET_RX.search(str(cs["plan"].get("summary") or ""))
        out.append("<p class='mut pline'>" + (
            "The last plan stopped on a missing key: once it is saved on <a href='/settings?tab=keys'>Settings → "
            "Keys</a>, run it again (Run plan, at the top)." if stopped else
            "Run plan (at the top) shows what Optimizearr would set up in each managed library. It only reads.")
            + "</p>")
    # forms: adding a change is part of step 1 (staging), inside its card, so the steps read 1 → 2 → 3
    libs = choices.get("libraries") or {}
    out.append("<div id=add class=addc>" + (f"<details class=hfold{' open' if here('add') and not focus else ''}><summary>"
                                            + ("Other changes you can stage" if focus else "Add a change")
                                            + "</summary>" if fold else
                                            "<h3>Add a change</h3>") + here("add") +
               "<p class=mut>Each row stages one kind of change on its own. Use only the one you need.</p>" +
               # 1.1.2 (the owner's decision of 2026-12-21): a group's rank is staged on the Ladder only
               f"<p class='frow mvlad'><b>Move a group</b> <a href='{_e(ladder_move_href())}'>on the Ladder →</a> "
               "<span class=hint>Gives a release group a new rank, in every library or one. The Ladder is the one "
               "place a rank change is staged. Tip: check it on <a href='/what-if'>What if</a> first.</span></p>")
    if libs:
        ov_lib, ov_key = ov_pick if isinstance(ov_pick, tuple) and len(ov_pick) == 2 else (None, None)
        lib_opts = "".join(f"<option{' selected' if n == ov_lib else ''}>{_e(n)}</option>" for n in libs)
        # 1.1.2 (the owner's decision of 2026-12-21): a rank's or a legacy label's score is set on the Ladder only
        rank_keys = ladder_rank_keys()
        keys = sorted({k for v in libs.values() for k in v} - rank_keys)
        ov_key = None if ov_key in rank_keys else ov_key
        # 1.1.2 (52): each format's score in the library now (a place or an override), not only the default. With
        # one library its own; with several, a score they share, else "varies by library"
        cur = choices.get("current") or {}
        cur_libs = [cur.get(n) or {} for n in libs]
        now = {}
        for k in {k for c in cur_libs for k in c}:
            vals = {c.get(k, (None, None))[0] for c in cur_libs}
            now[k] = (cur_libs[0][k] if len(vals) == 1 else (None, "varies by library"))
        key_opts = ("<option value=''" + ("" if ov_key else " selected") + " disabled>pick a format…</option>"
                    + score_key_options(keys, now, ov_key))
        ovs = choices.get("overrides") or {}
        out.append("<form class=frow method=post action='/changes/score'><b>Score override</b><span class=ctl>"
                   f"<select name=instance aria-label=library>{lib_opts}</select><select name=key required "
                   f"aria-label=format>{key_opts}</select><span class=mut>=</span><input name=value "
                   "placeholder='score' aria-label=score class=w140" + (" autofocus" if ov_key else "")
                   + "></span><button aria-label='Stage the score override'>Stage score"
                   "</button><span class=hint>Sets one format's score in one library. Leave it blank to remove your "
                   "override.</span><span class=hint>Ranks and <span title='LEGACY264, LEGACY265, LEGACY264HQ, "
                   "LEGACY264LO: the label a file with no release group gets'>legacy labels</span> are set on the "
                   f"<a href='{LADDER_PATH}'>Ladder</a>."
                   "</span></form>")
        out.append(override_rows_html(ovs, cs.get("edits"), libs))
    if choices.get("decisions"):
        on = choices.get("decision_on") or {}

        def now_words(k):
            return "" if k not in on else (" (now on)" if on[k] else " (now off)")
        # nothing picked at first, as the rank picker: a blank choice the browser won't send. A decision Setup or
        # a link names starts picked, its switch on the other side of what it is now
        dec_opts = ("" if pick else "<option value='' selected disabled>pick a decision…</option>") + "".join(
            f"<option value='{_e(k)}'{' selected' if k == pick else ''}>{_e(decision_word(k))}{now_words(k)}</option>"
            for k in choices["decisions"])
        want = (not on.get(pick)) if pick else None
        sw = ("" if pick else "<option value='' selected disabled>on or off…</option>") + "".join(
            f"<option value={v}{' selected' if want is not None and want == (v == 'on') else ''}>{v}</option>"
            for v in ("on", "off"))
        out.append("<form class=frow id=decision method=post action='/changes/decision'><b>Decision</b><span class=ctl>"
                   f"<select name=key required aria-label=decision>{dec_opts}</select><select name=enabled required "
                   f"aria-label='on or off'>{sw}</select></span><button aria-label='Stage the decision'>Stage decision</button>"
                   "<span class=hint>Turns one of the tool's optional decisions on or off. Each says what it is "
                   "now.</span></form>"
                   + decision_help(choices["decisions"]))
    out.append(("</details>" if fold else "") + "</div>" + ("</details>" if fold1 else "") + "</section>")
    out.append(conversion_html(cs.get("conversion")))
    # 2. plan
    pl = cs["plan"]
    # <!--nofold-->: the step folds its own parts, so it keeps the same plain heading as steps 1 and 3
    fresh = plan_freshness(cs, pl)
    busy = bool(pl.get("running") or pl.get("queued"))
    ap_busy = bool((cs.get("apply") or {}).get("running") or (cs.get("apply") or {}).get("queued"))
    nothing0 = plan_has_nothing(cs.get("plan_details"), pl)
    # a good plan with nothing to change, or one already applied: the step is one line, closed
    fold2 = (plan_ok and not moved and not here("plan") and not ap_busy and fresh[0] in ("current", "applied")
             and (nothing0 or fresh[0] == "applied"))
    sum2 = (f"run {_when(pl['at'])}, " + ("nothing to change" if nothing0 else "applied")) if fold2 else None
    out.append(line("st-done" if st1 == "st-past" else st1) + opening("plan", 2, st2, "Plan", sum2, "<!--nofold-->")
               + here("plan"))
    if busy:
        out.append(job_running_html("Planning… (only reads Radarr and Sonarr)", PLAN_STEPS, pl.get("started"),
                                not pl.get("running")))
    elif ap_busy:
        out.append("<p class=mut>Run plan waits for Apply to finish.</p>")
    else:
        # 1.1.2 (R13-F13, F4-04): "Run plan again" once a plan exists; secondary (the strip at the top holds the one
        # primary). An out-of-date plan says why on this one line, with its button
        btn = post_form("/changes/plan", {}, "Run plan again" if pl.get("at") else "Run plan", "") + \
            " <span class='mut bhint'>reads Radarr/Sonarr, saves only a plan file</span>"
        # 1.1.2 live review (core-8): out of date, the stepper card at the top says why ("Plan is out of date: …")
        # once, with the page's one Run plan again; here only the last plan's line says "(now out of date)"
        if not (fresh[0] == "stale" and not moved):
            out.append(btn)
        if pl.get("only") and pl.get("rc") == 0:
            # 1.1.2 (S06-01): when that was, never an undated "last full plan"
            full = (f"the full plan of {when_text(pl['full_plan_at'])}" if local_dt(pl.get("full_plan_at")) else
                    "the last full plan")
            out.append(f"<p class=mut>This plan read only {_e(names_words(_strs(pl['only'])))}: your staged changes "
                       f"touch no other library, and the others matched your config at {full}.</p>")
    # 1.1.2 live review (core-8): a plan that was applied and is out of date now is kept for reference, its
    # libraries, estimate and printed lines folded shut under its one line, so it never reads as work still to do
    ref_fold = bool(pl.get("at")) and not busy and fresh[0] == "stale" and plan_applied(cs, pl)
    if pl.get("at"):
        # while a new plan runs, the last one stays readable but folded, dimmed and named as the previous one
        out.append(f"<details class='old prevplan'><summary class=mut>From the previous plan ({when_text(pl['at'])})"
                   "</summary>" if busy else "")
        # out of date: a pill here; the one line that says so, with its Run plan again, is in step 3
        pill = {"current": "<span class='pill p-ok'>current</span>", "applied": "<span class='pill p-ok'>applied</span>",
                "stale": "<span class='pill p-warn'>out of date</span>"}.get(fresh[0], "") if not busy else ""
        pd = cs.get("plan_details") or {}
        # the count from the plan file, as the answer at the top and the Apply confirm count it (not the printed line)
        # 1.1.2 (overnight review 5): a plan already applied says so, never "N changes planned"
        counted = ((plan_applied(cs, pl) and plan_applied_words(pd, cs.get("apply"))) or plan_total_words(pd)) \
            if pl.get("rc") == 0 else ""
        out.append(plan_result_html(pl, counted, pill, busy))
        if ref_fold:
            out.append("<details class='old prevplan refplan'><summary class=mut>The applied plan, for reference: each "
                       "library's changes and what it printed</summary>")
        if pd.get("error"):
            out.append(f"<p class=bad>{_e(pd['error'])}</p>")
        out.append("" if ref_fold else change_effect_html(pd) + first_line_html(pd))
        # the formats this tool didn't build are chosen at the top: here one line while some are undecided
        # the formats of yours are one line in the summary and a fold after step 3: no second pointer here (S06-03)
        out.append("" if show_sum or fold_fmt else render_plan_summary(pd))
        if not show_sum:
            # with no summary at the top (a plan that can't be applied here), its deletes stay here
            dels = pd.get("deletes") or []
            if dels:
                out.append(render_format_deletes(dels))
            if plan_demotions(pd):
                out.append(render_demotions(plan_demotions(pd), first=plan_all_first(pd)))
        plibs = [x for x in pd.get("libraries") or [] if isinstance(x, dict)]
        # B17: the libraries that change first; 1.1.2 (R13-F14): open when only a few change, and the ones with no
        # change (and no note of the plan's) one line of names, not a fold each
        changed = [x for x in plibs if plan_lib_changes(x)]
        quiet = [x for x in plibs if not plan_lib_changes(x) and not plan_note_items(x.get("notes"))]
        still = [x for x in plibs if not plan_lib_changes(x) and x not in quiet]
        open_ = len(changed) <= APPLY_TABLE_OPEN_MAX
        if plibs:
            out.append("<p class=mut>" + ("Each library's changes, line by line." if open_ and changed else
                                          "Each library's changes, folded: open one to read them.")
                       + (" " + PLAN_PROFILES_UNIT if any(_int((x.get("summary") or {}).get("profiles"))
                                                           for x in plibs if isinstance(x.get("summary"), dict))
                          else "") + "</p>")

        def lib_fold(lib, opened=False):
            counts = plan_counts_words(lib.get("summary")) if isinstance(lib.get("summary"), dict) else \
                plural(lib.get("changes"), "change")
            # "no changes · 1 thing held back": a note the plan made is never hidden under "no changes"
            return (f"<details class=planlib{' open' if opened else ''}><summary>"
                    f"<b>{_e(lib.get('instance'))}</b> · {_e(counts)}"
                    f"{_e(plan_note_counts(plan_note_items(lib.get('notes'))))}</summary>{render_plan_rows(lib)}"
                    "</details>")
        out += [lib_fold(x, open_) for x in changed]
        out += [lib_fold(x) for x in still]
        if quiet:
            out.append(f"<div class='sc planquiet'><div class=sc-block><p class=mut>No change in "
                       f"{plural(len(quiet), 'library', 'libraries')}:</p>"
                       + sc_chips([str(x.get("instance")) for x in quiet]) + "</div></div>")
        out.append(render_simulate(cs.get("simulate"), cs.get("first_apply"),
                                   plan_has_nothing(cs.get("plan_details"), pl), cs.get("estimate_beside"),
                                   cs.get("sweep_conf"), cs.get("players")))
        out.append(f"<details class=planlib{' open' if pl.get('rc') != 0 else ''}><summary>What the plan printed, line by line (last 60)</summary>"
                   f"<p class=mut>Lines that say 'apply with: python3 …' are for the command line. Here the Apply… button does that.</p><pre class=plantext>{_e(chr(10).join(pl.get('log') or []))}</pre></details>")
        out.append("</details>" if busy or ref_fold else "")
    ro = [str(x) for x in cs.get("read_only") or []]
    if ro:
        out.append(f"<details class='planlib rofold'><summary>{plural(len(ro), 'Read only library', 'Read only libraries')}"
                   f" left out</summary>{readonly_note_html(ro)}</details>")
    out.append(("</details>" if fold2 else "") + "</section>")
    # 3. apply
    ap3 = cs.get("apply") or {}
    # finished (applied and checked, nothing new to apply) or empty (no plan yet): one line, closed. A failed Apply,
    # an Apply to press, an out-of-date plan or a config check to run stays open
    fold3 = (not busy and not ap_busy and not moved and fresh[0] != "stale"
             and not (nothing0 and cs.get("verify_needed"))
             and ((plan_ok and nothing0 and (not ap3.get("at") or ap_passed))
                  or (fresh[0] == "applied" and ap_passed) or st3 == "st-later"))
    if not fold3:
        sum3 = None
    elif ap_passed:
        sum3 = (f"applied {_when(ap3['at'])} and checked · Undo: <a href='/backups'>Undo an apply</a>")
    elif st3 == "st-later":
        sum3 = "waits for a plan"
    else:
        sum3 = "nothing to apply"
    out.append(line(st2) + opening("apply", 3, st3, "Apply", sum3))
    # an update since the Apply: step 3 keeps the plain line, not the all-clear card (plan_freshness says why)
    out.append(render_apply_state(cs.get("apply") or {}, nxt, bool(card) or bool(pl0.get("tool_moved")), libs0,
                                  updated=(stale_after_update_words(pl0, cs.get("apply") or {})
                                           or check_after_apply_words(cs)) if fresh[0] == "stale" else ""))
    if busy:
        out.append("<p class=mut>Apply waits for the plan that's running now.</p>")
    elif fresh[0] == "applied":
        # right after a successful Apply: the result says applied and what the config check said; nothing to apply
        out.append(f"<p class=mut>{_e(fresh[2])}</p>")
    elif cs["apply_command"]:
        nothing = plan_has_nothing(cs.get("plan_details"), pl)
        if fresh[0] == "stale" and (nothing or show_sum):
            out.append(f"<p class=mut>{PLAN_AGAIN_AT_TOP}</p>")      # (else the Apply form's own line says it)
        if nothing and cs.get("verify_needed"):
            out.append("<p>" + config_check_cell({"verify": cs.get("verify_job") or {}}, "/changes") + "</p>")
        elif show_sum and nothing:
            # What Apply changes at the top says it once; with no Apply result here, a pointer to it
            if not (cs.get("apply") or {}).get("at"):
                out.append("<p class=mut>Nothing to apply for this plan: <a href='#summary'>↑ the answer at the top"
                           "</a></p>")
        elif show_sum and not ap_busy and not cs.get("apply_block"):
            # the same Apply… as at the top (What Apply changes, with what to read before it), so the last step ends
            # on its button (not while Apply is off there: its box says why)
            out.append(render_apply_form(cs, pl, short=True))
        else:
            for note in (cs.get("simulate") or {}).get("notes") or []:
                if fresh[0] == "stale" and "made from another config" in str(note):
                    continue                # the line above says it
                out.append(no_estimate_html() if sim_no_snapshot(note) else
                           f"<p class=warn>Before you apply: {_e(note)}</p>")
            out.append(f"<p class=ok><b>{_e(NOTHING_TO_APPLY)}</b></p>" if nothing and not whose_unproven(
                cs.get("plan_details")) else "" if nothing else render_apply_form(cs, pl))
        # opened only when the page can't apply for a reason of the page's own (login, deletes to read), never for
        # an out-of-date plan: then the command would be the old plan's
        if not nothing and not ap_busy and cs.get("command_behind"):
            # 1.3.0 (S9-1): it would copy the plan's files over what changed since
            out.append("<p class=mut>The command for the server waits for a new plan too: a settings file changed after "
                       "this one, and the command would put the old one back.</p>")
        elif not nothing and not ap_busy:
            out.append("<details" + (" open" if cs.get("apply_block") and fresh[0] != "stale" else "")
                       + "><summary>Or run it on the server</summary>")
            if cs["sweep_running"]:
                out.append("<p class=warn>The upgrade search is running: press <i>Stop upgrade search</i> on the "
                           "<a href='/search#sweep'>Upgrade search</a> page "
                           "and wait for it to stop before you run this.</p>")
            if (pl or {}).get("confirm_deletes"):
                out.append("<p class=bad>This plan deletes formats that still carry a score. Read every <b>!!</b> line in "
                           "the FORMAT DELETES block of the plan output above first. The command includes "
                           "--confirm-deletes.</p>")
            if plan_demotions(cs.get("plan_details")):
                out.append("<p class=bad>This plan demotes files on disk into upgrade targets, or couldn't check them. "
                           "Read the FILES DEMOTED list first. The command includes --confirm-demotions.</p>")
            out.append("<p>Run this on the server (Unraid: the terminal, or over ssh). It applies the plan with backups and "
                       "a check of what it changed" + (", copies the staged files into place" if pl.get("promote") else "") +
                       (", moves the old tiers copy to state/config-backups" if pl.get("convert") else "") +
                       ", then runs the config check. Apply refuses if anything changed since the plan.</p>")
            if (cs.get("plan_details") or {}).get("deletes"):
                # the command shows only once the deletes are acknowledged (CSS only: the page runs no scripts)
                out.append("<style>#ackdel:not(:checked)~.gate{display:none}</style><input type=checkbox id=ackdel>"
                           f"<label for=ackdel> I read the {plural(len(cs['plan_details']['deletes']), 'format delete')} above"
                           "</label><div class=gate>" + cmd_block(cs["apply_command"]) + "</div>")
            else:
                out.append(cmd_block(cs["apply_command"]))
            out.append("</details>")
    elif moved:
        out.append("<p class='warn fresh'><b>Apply waits for a new plan:</b> format choices were staged after "
                   f"this one. Finish them under <a href='#formats'>{_e(FMT_OPTIONAL_HEAD)}</a>, then run plan again.</p>")
    elif fresh[0] == "stale" and not busy:
        out.append(f"<p class=mut>{PLAN_AGAIN_AT_TOP}</p>")
    else:
        out.append("<p class=mut>Run a plan first. The Apply button and the exact command appear here when it "
                   "succeeds.</p>")
    out.append(("</details>" if fold3 else "") + "</section>")
    out.append(whose_html(pd0, fmtkeep_state(cs)) if show_sum or fmt_alone else "<div id=whose></div>")
    out.append(fmt_fold)                    # the formats of yours: one closed line, under the steps (S01-1, F4-04)
    # which release-group ranks are in use is the Rank ladder's: here only a line when the old copy differs
    if cs.get("tiers_diff"):
        out.append(f"<p class=mut>Your old tiers copy differs from this tool's ranks in "
                   f"{plural(len(cs['tiers_diff']), 'group')}: <a href='/ladder?tab=groups#ranks-in-use'>Ranks in use →</a></p>")
    ap = cs.get("apply") or {}
    # 1.1.2 (S02-R2-04): the jobs this page shows running or waiting, for the page script: once the pulse lists none
    # of them, it loads the page again (a job that ended while this page was drawn never moves the pulse's state)
    busy = " ".join(j for j, x in (("plan", pl), ("apply", ap)) if x.get("running") or x.get("queued"))
    if busy:
        out.append(f"<div hidden data-busy='{_e(busy)}'></div>")
    # a plan takes seconds: look again every 5 s while it runs, as while Apply runs. Never on ?at=add, where the
    # Add a change form is what the owner came for: a refresh would drop what they typed (S06-05)
    return page("Changes", "".join(out), refresh=REFRESH_EVERY if at != "add" and (
        ap.get("running") or ap.get("queued") or pl.get("running") or pl.get("queued") or cs.get("after")) else False)


def explain_switch(sandbox=False):
    """the two ways to explain a name, as a tab row: ask the arr, or the sandbox (no arr)"""
    return ("<div class='qf sub' role=navigation aria-label='How to explain'>"
            f"<a href='/explain'{'' if sandbox else ' aria-current=page'}>Ask Radarr/Sonarr</a>"
            f"<a href='/explain?sandbox=1'{' aria-current=page' if sandbox else ''}>Sandbox (no app)</a></div>")


def explain_rank(e):
    """the rank an Explain answer names, '' for none: arrtool says '' (an older answer, or the offline scoring, says
    "(no rank)")"""
    t = str((e or {}).get("tier") or "") if isinstance(e, dict) else ""
    return "" if t in ("(no rank)", "(no tier)") else t


def explain_verdict(r):
    """one library's answer in one line, in big type: the score, and the rank it means (or that none matched). A
    library this tool doesn't score (no expected answer) gets the score only"""
    live = r.get("live") or {}
    sc = live.get("score")
    what = ""
    if isinstance(r.get("expected"), dict):
        tier = explain_rank(r["expected"])
        what = " · " + (f"<b>{_e(tier)}</b>" if tier else "no rank matched: Radarr/Sonarr treats it as unranked")
    if arrtool.explain_unscored(r):         # the full reason is said once, above the libraries (explain_unscored_note)
        e = r.get("expected") if isinstance(r.get("expected"), dict) else None
        if e is not None and isinstance(e.get("score"), int) and not isinstance(e.get("score"), bool):
            # live review (library-15): the arr's 0 means only "not a title in this library": the headline is the
            # score this tool expects, the 0 a quiet note
            return (f"<p class=verdict>Expected score <b class=vscore>{_e(signed(e['score']))}</b>{what} "
                    f"<span class=mut>({_e(explain_app_word([r]))} says 0: the title isn't in this library)</span></p>")
        what += f" <span class=mut>(not in this library, so {_e(explain_app_word([r]))} says 0)</span>"
    return (f"<p class=verdict>Scores <b class=vscore>{_e(signed(sc) if isinstance(sc, int) else sc)}</b>"
            f"{what}</p>")


# 1.F52: the arr scores a name only for a title in its library ({app}: the app's name)
EXPLAIN_UNSCORED = ("A name gets a score in {app} only for a title that is in the library. This name isn't tied to one of "
                    "the titles in {libs}, so {it} 0 although the formats match. Explain a release of a title you "
                    "have to see its real score.")


EXPLAIN_FILE_ONLY = ("By quality, score, propers, whether the title is monitored, what a pack holds and the language of a Radarr "
                     "profile.</p><p class=mut>Size can add or take points, so it "
                     "can make an upgrade or stop one: the answer says when it could. Size limits, delays, release profiles, the "
                     "queue and the blocklist aren't checked and can still stop it.")


def explain_file_line(r, again=""):
    """1.2.5 (F9-7): "would this release replace my file?" for the library that holds the title ('' where nothing was read).
    again: the address that reads it again; an answer kept from a while ago says when its file was read"""
    f = r.get("file") if isinstance(r.get("file"), dict) else {}
    if not f.get("words"):
        return ""
    at = f.get("read_at")
    old = int((time.time() - at) // 60) if isinstance(at, int) and not isinstance(at, bool) else 0
    # 1.2.10: the file is at a score this tool sets (explain_title): the way to it
    stop = " " + stop_score_link(r["instance"]) if f.get("stop") and r.get("instance") else ""
    return (f"<p class=yourfile><b>{_e(f['words'])}</b>{stop}</p><p class=mut>{EXPLAIN_FILE_ONLY}" + (
        f" Your file was read {old} min ago" + (f" (<a href='{_e(again)}'>read it again</a>)" if again else "") + "."
        if old > 0 else "") + "</p>")


def explain_app_word(rows):
    """the app the Explain rows come from, by name ("Radarr", "Radarr and Sonarr"); "Radarr/Sonarr" when unsaid"""
    apps = sorted({APP_NAMES.get(r.get("app"), "") for r in rows if isinstance(r, dict)} - {""})
    return " and ".join(apps) if apps else "Radarr/Sonarr"


def explain_unscored_note(rows):
    """1.F52 said once for every library that scores the name 0 only because no title holds it ('' for none)"""
    hit = [r for r in rows or [] if isinstance(r, dict) and isinstance(r.get("live"), dict)
           and arrtool.explain_unscored(r)]
    if not hit:
        return ""
    libs = [str(r.get("instance") or "") for r in hit]
    one = len(libs) == 1
    return ("<p class=mut id=unscored>" + _e(EXPLAIN_UNSCORED.format(
        app=explain_app_word(hit), libs=libs[0] if one else f"{len(libs)} libraries ({', '.join(libs[:4])}"
        f"{' …' if len(libs) > 4 else ''})", it="it says" if one else "they say")) + "</p>")


# a release name as an example in an empty field (Explain, the sandbox); two lines for the several-at-once boxes
EXAMPLE_RELEASE = "Dune.2021.1080p.BluRay.x265-SEV"
EXAMPLE_RELEASES = EXAMPLE_RELEASE + "&#10;Arrival.2016.2160p.WEB-DL.DDP5.1.H.265-FLUX"


EXPLAIN_NAME_ONLY = ("Scores the name only. Formats that need the file (size, container, a group only the file name "
                     "carries…) are added at import, so a file's score can differ.")


def explain_kept_words(e):
    """1.1.2 (R06-3): what the owner's own kept formats add, so the two totals agree: "Radarr/Sonarr adds +300 from
    your own formats: 1080". "" when none"""
    kept = e.get("kept") if isinstance(e, dict) and isinstance(e.get("kept"), dict) else {}
    kept = {str(k): v for k, v in kept.items() if isinstance(v, int) and not isinstance(v, bool) and v}
    if not kept:
        return ""
    tot = sum(kept.values())
    names = ", ".join(k if len(kept) == 1 else f"{k} ({v:+,})" for k, v in sorted(kept.items()))
    return f"Radarr/Sonarr adds {tot:+,} from your own formats: {names}"


def explain_staged_move(staged, group, instance):
    """1.1.2 (R06-7): the staged rank move for this parsed group (for every library, or this one), or None"""
    g = str(group or "").lower()
    for e in reversed(list(staged or [])):
        if isinstance(e, dict) and e.get("kind") == "move" and str(e.get("group") or "").lower() == g and g and \
                e.get("instance") in (None, instance):
            return e
    return None


# live review (library-16): the Library pages an Explain link is followed from, and the words of the way back
EXPLAIN_BACK_PAGES = {"/upgrades": "Upgrades", "/mismatches": "Mis-scored files", "/storage": "Storage",
                      "/wanted": "Wanted", "/trends": "Trends", "/search": "Upgrade search", "/title": "the title"}


# recheck (library-16): the pages whose Explain links also say where they were opened from (&from=KEY, a fixed key,
# never an address), so the way back holds with no Referer (a new tab, a copied link, a reload)
EXPLAIN_FROM = {"upgrades": "/upgrades", "mismatches": "/mismatches"}


def explain_back(referer, host, frm=None):
    """the Library page an Explain was opened from (the same-origin Referer, its query checked as theme_back checks a
    back; else &from=, one of EXPLAIN_FROM's keys), as (address, words), or None"""
    try:
        path = urllib.parse.urlparse(str(referer or "")).path
    except ValueError:
        path = ""
    back = changes_came_from(referer, host, path) if path in EXPLAIN_BACK_PAGES else None
    if back:
        return (back, EXPLAIN_BACK_PAGES[path])
    if isinstance(frm, str) and frm in EXPLAIN_FROM:
        return (EXPLAIN_FROM[frm], EXPLAIN_BACK_PAGES[EXPLAIN_FROM[frm]])
    return None


def explain_links_from(body, key):
    """a Library page's body with every Explain link carrying &from=key (server-written links only: key is fixed)"""
    if key not in EXPLAIN_FROM:
        return body
    return (body.replace("href='/explain?", f"href='/explain?from={key}&amp;")
            .replace("href='/explain'", f"href='/explain?from={key}'"))


def explain_from_field(back):
    """the Explain forms' hidden &from= field, so explaining another name keeps the way back ("" for none)"""
    if not (isinstance(back, tuple) and len(back) == 2):
        return ""
    k = next((k for k, u in EXPLAIN_FROM.items() if str(back[0]).split("?")[0] == u), None)
    return f"<input type=hidden name=from value='{k}'>" if k else ""


def explain_back_html(back):
    """"← Back to Upgrades" above an Explain result opened from a Library page ("" for none)"""
    if not (isinstance(back, tuple) and len(back) == 2 and str(back[0]).startswith("/")):
        return ""
    return f"<p class=backl><a href='{_e(back[0])}'>← Back to {_e(back[1])}</a></p>"


def render_explain(res, title, instance, libs, err="", batch=None, titles="", offline=False, fallback=False,
                   dev=False, app=None, staged=None, back=None):
    """fallback: Radarr/Sonarr could not be asked (err says why); batch is this tool's own scoring of the name;
    dev: the contributors' fixtures fold (?dev=1); app: only that app's libraries were asked (a release from Find).
    staged: the staged changes (a staged move of the parsed group is said instead of the What if offer)"""
    opts = "<option value=''>all libraries</option>" + "".join(
        f"<option{' selected' if n == instance else ''}>{_e(n)}</option>" for n in libs)
    fromf = explain_from_field(back)
    out = [explain_back_html(back) + explain_switch(), f"<section><form method=get action='/explain' class=lfl>{fromf}<label>Release name <input name=title size=60 maxlength=300 "
           f"value='{_e(title)}' required placeholder='{EXAMPLE_RELEASE}'></label><label>Library <select name=instance>{opts}</select></label>"
           "<button>Explain</button></form><p class=mut>Asks Radarr/Sonarr how it reads the name (only reads) "
           "and compares it with what this tool's formats expect. To try titles or a regex of your own without asking "
           "an app, use the <a href='/explain?sandbox=1'>sandbox</a>.</p></section>"]
    several = (f"<section><h2>Several at once</h2><form method=get action='/explain'>{fromf}<label>Release names, one per line "
               f"(up to 50)<br><textarea name=titles rows=6 cols=70 maxlength=16000 placeholder='{EXAMPLE_RELEASES}'>"
               f"{_e(titles)}</textarea></label>"
               f"<label>Library <select name=instance>{opts}</select></label><label><input type=checkbox name=offline "
               f"value=1{' checked' if offline else ''}> this tool's formats only (no Radarr/Sonarr call, quick)</label><button>Explain all</button>"
               "</form></section>")
    if batch and titles:
        out.insert(1, several)          # a batch's answer goes under the batch form
        several = ""
    else:                               # folded, after the answer: the single name is what most people came for
        several = ("<details class=hfold id=several><summary>Several at once</summary>"
                   + several.replace("<section><h2>Several at once</h2>", "<section>", 1) + "</details>")
    if app in ("radarr", "sonarr") and title and not titles:
        kind, who = ("a movie", "Radarr") if app == "radarr" else ("an episode or season", "Sonarr")
        out.append(f"<p class=mut>This looks like {kind} release, so only the {who} libraries explain it. "
                   f"<a href='{_e(page_url('/explain', title=title[:300]))}'>Explain it in every library</a></p>")
    if err and fallback:
        out.append(f"<section class=warn><p><b>Radarr/Sonarr could not be asked</b> ({_e(err)}). Below is this "
                   "tool's own scoring of the name, from the rank data and the config: what Radarr/Sonarr should say once "
                   "it answers. Radarr/Sonarr's own parse can differ. <a href='"
                   + _e(page_url("/explain", title=title, instance=instance)) + "'>try again</a>.</p></section>")
    elif err:
        out.append(f"<section class=bad id=msg role=alert tabindex=-1>{error_fix_html(err, lib=instance)}</section>")
    if batch:
        out.append("<section><table><tr><th>release</th><th>library</th><th>expected</th><th>Radarr/Sonarr</th></tr>")
        for one in batch.get("results") or []:
            for r in one.get("instances") or []:
                e = r.get("expected") or {}
                live = r.get("live") if isinstance(r.get("live"), dict) else None
                bad = bool(r.get("mismatch"))
                kw = explain_kept_words(e)
                out.append(f"<tr><td>{wrap_name(one['title'])}</td><td>{_e(r['instance'])}</td>"
                           f"<td>{_e((explain_rank(e) or 'no rank') if e else '')} {_e(int_text(e.get('score', '')))}"
                           + (f"<div class=mut>{_e(kw)}</div>" if kw else "") + "</td><td"
                           f"{' class=bad' if bad else ''}>" +
                           (_e(f"{int_text(live.get('score', ''))} {', '.join(_strs(live.get('formats'))[:4])}") if live else "<span class=mut>"
                            "not asked</span>") + (f"<div>differs: {_e(', '.join(r['mismatch']))}</div>" if bad else "")
                           + "</td></tr>")
        out.append(f"</table><p class=mut>{EXPLAIN_NAME_ONLY}</p></section>")
    if title and not err and not batch and res is not None and not (res or {}).get("instances"):
        out.append("<section class=warn id=msg role=status><p><b>No library answered for this name.</b> Pick one library "
                   "in the list and try again, or check on <a href='/apps'>Apps</a> that Radarr and Sonarr are "
                   "reachable.</p></section>")
    rows = (res or {}).get("instances") or []
    # 1.2.5 (F9-7): with the title found in a library, the libraries without it are folded under the answer; when you named
    # the library, or no library has the title, nothing is
    away = [r for r in rows if isinstance(r.get("live"), dict) and not r["live"].get("matched_title")]
    away = [] if instance or len(away) == len(rows) else away
    here = [r for r in rows if not any(r is a for a in away)]
    out.append(explain_unscored_note(here))
    again = page_url("/explain", title=title, fresh="1", **({"instance": instance} if instance else {"app": app} if app else {}))
    for r in here + away:
        if away and r is away[0]:
            out.append(f"<details class=hfold id=elsewhere><summary>{len(away)} other librar{'y' if len(away) == 1 else 'ies'}: "
                       f"the title isn't there</summary>{explain_unscored_note(away)}")
        # a row without "live" is this tool's own scoring only (the offline shape): say the arr wasn't asked
        live = r.get("live") if isinstance(r.get("live"), dict) else None
        pills = " ".join(format_pill(f) for f in _strs((live or {}).get("formats"))) or \
            "<span class=mut>(none)</span>"
        said = (f"<td class=num>{_e(int_text((live or {}).get('score', '')))}</td><td>{pills}</td>" if live else
                "<td class=num></td><td><span class=mut>not asked</span></td>")
        out.append(f"<section><h2>{_e(r.get('instance', ''))}</h2>{explain_file_line(r, again)}{explain_verdict(r) if live else ''}<p>Parsed "
                   f"group: <b>{_e(r.get('parsed_group') or '(none)')}</b></p><table><tr><th><span class=sr>Select</span></th><th class=num>"
                   f"score</th><th>formats</th></tr><tr><td>Radarr/Sonarr says</td>{said}</tr>")
        if isinstance(r.get("expected"), dict):
            e = r["expected"]
            sc = e.get("scores") if isinstance(e.get("scores"), dict) else {f: "" for f in _strs(e.get("formats"))}
            # 1.0.6 L5: the rank by name only when no format pill below already says it
            rk = explain_rank(e)
            rk_html = "" if rk and rk in sc else _e(rk or "no rank")
            out.append(f"<tr><td>Optimizearr expects</td><td class=num>{_e(int_text(e.get('score', '')))}</td>"
                       f"<td>{rk_html}<div>" + (" ".join(
                           # library-15: a format's points are quiet words beside it, never a pill like a format
                           f"<span class=nw>{format_pill(k)}"
                           f"{(' <span class=mut>' + _e(signed(v)) + '</span>') if isinstance(v, int) else ''}</span>"
                           for k, v in sc.items()) or "<span class=mut>(none)</span>") + "</div></td></tr>")
        out.append("</table>")
        kw = explain_kept_words(r.get("expected"))
        if kw:
            out.append(f"<p class=mut>{_e(kw)}.</p>")
        g = str(r.get("parsed_group") or "")
        mv = explain_staged_move(staged, g, r.get("instance"))
        if mv:
            out.append(f"<p>Staged: {_e(g)} to {_e(tier_word(str(mv.get('tier') or '')))} "
                       "(<a href='/changes#staged'>Changes →</a>). The scores above are before that Apply.</p>")
        elif isinstance(r.get("expected"), dict) and not explain_rank(r["expected"]) and \
                re.match(r"^[A-Za-z0-9._+-]{1,40}\Z", g):
            out.append(f"<p>{_e(g)} isn't on the ladder: <a href='{_e(page_url('/what-if', group=g))}'>place it in "
                       "What if →</a></p>")
        if r.get("mismatch"):
            out.append(f"<p class=bad>Differs: {_e(', '.join(r['mismatch']))}. The live formats aren't what the "
                       "tier data and config describe: plan the changes. <a class='btn small' href='/changes'>"
                       "Changes to apply →</a></p>")
        out.append("</section>")
    if away:
        out.append("</details>")
    if (res or {}).get("instances"):
        out.append(f"<p class=mut>{EXPLAIN_NAME_ONLY}</p>")
    if title and not titles and ((res or {}).get("instances") or (batch and fallback)):
        # a name came with the link (a title's history, Find): the answer first (the arr's, or this tool's own
        # scoring when the arr can't be asked), the form to try another under it
        out.append(out.pop(1))
    out.append(several)
    if batch and not fallback and dev:
        out.append("<section><details><summary>For contributors: these names as test fixtures</summary><p class=mut>"
                   "Check each \"must\" by hand before pasting into tests/fixtures.json: they record what this tool "
                   "matches today, right or wrong.</p>" + cmd_block(json.dumps(batch.get("fixtures") or {}, indent=1)) +
                   "</details></section>")
    return page("Explain a release", "".join(out))


def sandbox_form(titles="", regex="", instance=None, libs=(), arr=False):
    opts = "<option value=''>all libraries</option>" + "".join(
        f"<option{' selected' if n == instance else ''}>{_e(n)}</option>" for n in libs)
    return ("<section id=sandbox><h2>Sandbox: test titles against this tool's formats</h2><form method=get "
            "action='/explain'><input type=hidden name=sandbox value=1><label>Release names, one per line (up to "
            f"{SANDBOX_MAX_TITLES})<br><textarea name=titles rows=6 cols=70 maxlength=16000 required "
            f"placeholder='{EXAMPLE_RELEASES}'>{_e(titles)}"
            f"</textarea></label><label>Your own regex (optional, up to {REGEX_MAX} characters, case-insensitive)<br>"
            f"<input name=regex size=70 maxlength={REGEX_MAX} value='{_e(regex)}' placeholder='e.g. \\bSEV\\b'></label>"
            f"<label>Library <select name=instance>{opts}</select></label><label><input type=checkbox name=arr value=1"
            f"{' checked' if arr else ''}> also check with Radarr/Sonarr (their own parser, it only reads)</label>"
            "<button>Test</button></form><p class=mut>Uses this tool's ranks and formats with your config, as the "
            "plan would build them; no app is asked unless you tick the box. Your regex runs in Python with a "
            f"{REGEX_TIMEOUT}-second limit; Radarr and Sonarr use .NET regexes, which agree on almost every pattern "
            "these formats use.</p></section>")


def _marked(title, span):
    if not span:
        return _e(title)
    a, b = span
    return f"{_e(title[:a])}<mark>{_e(title[a:b])}</mark>{_e(title[b:])}"


def render_sandbox(res, titles, regex, instance, libs, arr=False, err="", batch=None):
    out = [explain_switch(True), sandbox_form(titles, regex, instance, libs, arr)]
    if err:
        out.append(f"<section class=bad id=msg role=alert tabindex=-1>{flash_err_html(err)}</section>")
    if res:
        rx = res.get("regex")
        if rx:
            out.append("<section><h2>Your regex</h2>")
            if rx.get("error"):
                out.append(f"<p class=bad>{_e(rx['error'])}</p>")
            else:
                m = rx.get("matches") or {}
                hit = sum(1 for v in m.values() if v)
                out.append(f"<p>Matches {hit} of {len(m)}.</p><table><tr><th>release</th><th>match</th></tr>" +
                           "".join(f"<tr><td>{_marked(t, v)}</td><td class='{'ok' if v else 'mut'}'>"
                                   f"{'yes' if v else 'no'}</td></tr>" for t, v in m.items()) + "</table>")
            out.append("</section>")
        out.append("<section><h2>This tool's formats</h2>")
        if not res.get("libraries"):
            out.append("<p class=mut>No Managed or Language guards only library in the config: nothing to score against.</p>")
        else:
            out.append("<table class=sbx><tr><th>release</th><th>library</th><th class=tier>rank</th><th>formats</th>"
                       "<th>score per profile</th></tr>")
            for r in res.get("rows") or []:
                fm = ", ".join(f"{f['name']} {f['score']:+,d}" for f in r["formats"]) or "(none)"
                sc = "<br>".join(f"{_e(x['variant'])}: <b>{x['score']}</b>" +
                                 (" <span class='pill p-bad' title='below the profile minimum'>rejected: below the profile's minimum "
                                  "score</span>"
                                  if x["rejected"] else "")
                                 for x in r["scores"])
                out.append(f"<tr><td>{_e(r['title'])}</td><td>{_e(r['instance'])}</td><td>{_e(r['tier'])}</td>"
                           f"<td class=mut>{_e(fm)}</td><td>{sc}</td></tr>")
            out.append("</table>")
        out.append("</section>")
    if batch:
        out.append("<section><h2>Radarr/Sonarr's own parser</h2><table><tr><th>release</th><th>library</th>"
                   "<th>expected</th><th>Radarr/Sonarr</th></tr>")
        for one in batch.get("results") or []:
            for r in one.get("instances") or []:
                e = r.get("expected") or {}
                live = r.get("live") if isinstance(r.get("live"), dict) else None
                bad = bool(r.get("mismatch"))
                out.append(f"<tr><td>{_e(one.get('title'))}</td><td>{_e(r.get('instance'))}</td>"
                           f"<td>{_e(e.get('tier', ''))} {_e(e.get('score', ''))}</td><td{' class=bad' if bad else ''}>"
                           + (_e(f"{live.get('score', '')} {', '.join(_strs(live.get('formats'))[:6])}") if live else
                              "<span class=mut>not asked</span>")
                           + (f"<div>differs: {_e(', '.join(_strs(r.get('mismatch'))))}</div>" if bad else "")
                           + "</td></tr>")
        out.append("</table></section>")
    return page("Explain: sandbox", "".join(out))


def import_tally_words(t):
    """where the rest of an area's rows went, from Service.fix_area_tally's counts: "3 hidden, 1 filed as fine" """
    t = t or {}
    return ", ".join(f"{_int(t.get(k))} {w}" for k, w in (("grouped", "counted in a group row"), ("hidden", "hidden"),
                                                         ("filed", "filed as fine"),
                                                         ("resolved", "resolved since the scan"),
                                                         ("staged", "staged"), ("notes", "notes"))
                     if _int(t.get(k)))


def render_import_check(ic, lib=None, tally=None):
    """Mismatches: how many files look broken per library, and where to fix them (To fix has each file with Delete
    file and search…, Rescan and Hide). A file whose only note is its audio language isn't broken: To fix → Audio
    language. tally: To fix's own counts of those two areas (Service.fix_area_tally): the link then says the number
    To fix and Status show, and the report's file count beside it says what it counts (B1: "85 files" here and 10
    on To fix, with nothing saying why, read as two wrong numbers)"""
    ic = clean_report("import-check", ic) if ic else None
    if not ic:
        return "<section class=mut>Broken file check: no report yet. It runs on a schedule (Tasks has Run now).</section>"
    if lib and lib not in ic["instances"]:
        return ""                        # one library shown: never another library's count under it
    if lib:
        ic = dict(ic, instances={lib: ic["instances"][lib]})
    per, lang_n = [], 0
    for n, r in ic["instances"].items():
        k = 0
        for x in r["rows"]:
            if any(not LANG_RX.search(p_) for p_ in _strs(x.get("problems"))):
                k += 1
            else:
                lang_n += 1
        per.append(f"<li><b>{_e(n)}</b>: {k} of {plural(r.get('checked'), 'file')}"
                   + (f" <span class=mut>({_int(r.get('no_mediainfo'))} not analyzed yet)</span>"
                      if r.get("no_mediainfo") else "") + "</li>")
    total = sum(1 for r in ic["instances"].values() for x in r["rows"]
                if any(not LANG_RX.search(p_) for p_ in _strs(x.get("problems"))))
    del per                              # each library's count is on To fix, with the files
    if not total and not lang_n:
        return ""
    if isinstance(tally, dict) and tally:
        # one line per list: the number To fix shows (its link), then what the report's file count counts
        def line(area, label, files, noun):
            t = tally.get(area) or {}
            if not files and not _int(t.get("rows")):
                return ""
            rest = import_tally_words(t)
            todo, rows = _int(t.get("todo")), _int(t.get("rows"))
            # review 4 (D4): the number To fix shows, once, on the link's line; the report's file count and To fix's
            # rows only when they differ from it (each says where the other files went)
            out = (f"<li><a href='{_e(page_url('/fix', area=area, lib=lib))}'>{_e(label)}</a>: "
                   f"<b>{todo:,}</b> to look at")
            if _int(files) == todo == rows and not rest:
                return out + f" <span class=mut>({_e(noun)})</span></li>"
            # 1.0.10 (36): the count, what the report lists and how To fix counts it: a line each
            what = (f"that {'looks' if _int(files) == 1 else 'look'} broken ({noun})" if area == "import" else
                    f"with {noun}")
            return (out + f".<span class='ln mut'>The import check's last report lists {plural(files, 'file')} "
                    f"{_e(what)}.</span>"
                    + (f"<span class='ln mut'>To fix has them as {plural(rows, 'row')}"
                       # G1 S3: the parts add up to the rows: the ones to look at first, then where the rest went
                       + f": {todo:,} to look at" + (f", {_e(rest)}" if rest else "") + ".</span>"
                       if rows != todo or rest else "")
                    + ("<span class='ln mut'>A season whose episodes are all short is one group row.</span>"
                       if area == "import" and _int(t.get("grouped")) else "") + "</li>")
        body = (line("import", FIX_AREAS["import"], total, "runtime, audio, bitrate or resolution")
                + line("language", FIX_AREAS["language"], lang_n, "only an audio-language note"))
        # review 4 (D4): the card says what it is: these files are To fix's, not mis-scored ones
        return (f"<section id=broken><h2>Also on To fix</h2><ul class=alist>{body}</ul></section>" if body else "")
    # not a naming problem: one line, and To fix has every file with its buttons
    return ("<section id=broken class=mut><p>"
            + (f"{plural(total, 'file')} {'looks' if total == 1 else 'look'} broken (runtime, audio, bitrate or resolution): <a "
               f"href='{_e(page_url('/fix', area='import', lib=lib))}'>To fix →</a>" if total else "")
            + (" · " if total and lang_n else "")
            # the links keep the library filter the counts use
            + (f"{plural(lang_n, 'file')} with only an audio-language note: <a "
               f"href='{_e(page_url('/fix', area='language', lib=lib))}'>To fix → Audio language</a>"
               if lang_n else "") + "</p></section>")


MISMATCH_SORTS = {"file": lambda x: (str(x.get("title") or "").lower(), str(x.get("season") or "")),
                  # by group, then title (and season) inside each group
                  "group": lambda x: (str(x.get("group") or "").lower(), str(x.get("title") or "").lower(),
                                      str(x.get("season") or "")),
                  "tier": lambda x: str(x.get("tier") or "")}
def name_has_group_codec(x):
    """a mis-scored row whose name already carries the x265 codec and its release group: renaming it changes nothing
    the arr scores, so it gets no Rename… (a page choice only; the rename gate is the same)"""
    return arrtool.name_says_codec_group(x.get("name"), x.get("group"))


def rename_key(n, x, libs):
    """(library, item, season or None) when a mis-scored file's title may be renamed from the page, else None. Not on
    a protected library without "rename": true; a series one season at a time"""
    lb = (libs or {}).get(n)
    if not lb or lb.get("app") not in ("radarr", "sonarr") or _int(x.get("item")) <= 0 or \
            (lb.get("mode") == "protect" and not lb.get("rename")) or name_has_group_codec(x):
        return None
    season = x.get("season") if lb["app"] == "sonarr" and isinstance(x.get("season"), int) else None
    if lb["app"] == "sonarr" and season is None:
        return None
    return (n, _int(x["item"]), season)


def rename_btn(n, x, libs, seen, checked=False, fid="brename", parts=False, back="/mismatches"):
    """Rename… for a mis-scored file's title (a series: its season), once per title on the page; asks first with the
    arr's own rename preview. With it, a tick box for "Rename selected…" (fid: its section's form). parts: the
    (tick box, button) pair, for a table with the tick box in its own column"""
    k = rename_key(n, x, libs)
    if not k or k in seen:
        return ("", "") if parts else ""
    seen.add(k)
    season = k[2]
    cb = (f"<input type=checkbox form={_e(fid)} name=sel value='{_e(rename_pick(k))}' class=bsel "
          f"aria-label='Select {_e(str(x.get('title') or '')[:120])} for Rename selected' title='Select for Rename selected…'{' checked' if checked else ''}>")
    btn = act_form({"do": "rename", "instance": n, "item": str(k[1]),
                    "season": "" if season is None else str(season), "title": str(x.get("title") or "")[:200],
                    "label": "Rename…"}, back, "small")
    return (cb, btn) if parts else cb + btn


BULK_RENAME_POST = "/mismatches/rename-bulk"
BULK_RENAME_MAX = arrtool.BULK_ACT_MAX["rename"]     # titles one "Rename selected…" may rename (each is the single Rename, previewed first)
BULK_RENAME_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100})\|([1-9]\d{0,8})\|(\d{0,4})(?:\|(\d{1,9}(?:,\d{1,9})*)(?:\|([0-9a-f]{16}))?)?\Z")


def rename_pick(k, files=None, key=""):
    """a bulk rename pick as one form value: library|item|season[|file ids[|fingerprint of their new names]]"""
    return f"{k[0]}|{k[1]}|{'' if k[2] is None else k[2]}" + (f"|{','.join(str(i) for i in files)}" if files else "") \
        + (f"|{key}" if files and key else "")


def parse_rename_pick(v):
    """library|item|season[|file ids[|fingerprint]] -> (library, item, season or "", file ids or "", fingerprint if any), or
    ValueError"""
    m = BULK_RENAME_RX.match(v or "")
    if not m:
        raise ValueError("sel: a title the page listed")
    return (m.group(1), m.group(2), m.group(3), m.group(4) or "") + ((m.group(5),) if m.group(5) else ())


# Rename selected… pressed with nothing ticked (the button shows grayed until a title is ticked)
# G6-msg: a hint, not a failure: shown as the blue note (section.note), never the red error box
BULK_RENAME_NONE = "Tick at least one title, then press Rename selected."


def bulk_rename_form(sel_url, select_all, fid="brename", section=None, n=None):
    """Rename selected… for one Mismatches section (section: its library, for Select all in this section). n: the
    titles with a tick box in the section: "Select all (n)" when one press takes them all, no select link at all
    when there are none"""
    if section is not None:
        base, sep = sel_url, "&" if "?" in sel_url else "?"
        frag = f"#s-{section_form_id('mm', section)}"
        # Rename selected… takes BULK_RENAME_MAX titles: the link ticks that many, never more than one press takes
        what = (f"Select all ({n:,})" if n is not None and n <= BULK_RENAME_MAX else
                f"Select the first {BULK_RENAME_MAX}")
        sel = ("" if n is not None and n <= 0 else f"<a href='{_e(base + frag)}'>Clear the ticks</a>" if select_all
               else f"<a href='{_e(base + sep + urllib.parse.urlencode({'select_all': section}) + frag)}'>{what}</a>")
    else:
        sel = select_all_links(sel_url, select_all)
    # the cap sits with its button (one unit that never wraps apart); while nothing is ticked the button shows
    # grayed with "tick titles to rename" (CSS: no script on the page)
    return (f"<form id={_e(fid)} class='bulk inline{' stick' if section is not None else ''}' method=post "
            f"action='{BULK_RENAME_POST}'><span class=mut>{'Selected in this section' if section is not None else 'Ticked titles'}:"
            f"</span> <span class=nw><button{'' if PAGE_AUTH_FN() else ' disabled'} title='The next page shows every "
            f"file&#39;s old and new name and asks first'>Rename selected…</button> <span class='mut cap'>up to "
            f"{BULK_RENAME_MAX} titles{' ·' if sel else ''}</span>"
            + ("<span class='mut nohint'>tick titles to rename</span>" if section is not None else "")
            # bulk-bar-placement: Select all (n) stays on the button's line (inside the nowrap span) in a section
            + (f" <span class=mut>{sel}</span>" if sel and section is not None else "") + "</span>"
            + (f" <span class=mut>{sel}</span>" if sel and section is None else "") + "</form>")


def bulk_rename_confirm_text(done, refused, naming_todo=(), unchecked=()):
    """Rename selected…: per title, the arr's own rename preview (old → new); the titles left out and why. unchecked: the
    libraries whose pilot isn't checked (rename_risk_html)"""
    nf = sum(len(fs) for _, _, fs in done)
    out = [f"<h2>Rename {plural(nf, 'file')} of {plural(len(done), 'title')}?</h2><p>The new names come from each "
           "app's own rename preview. Only these files change. Each title is renamed separately and logged in the "
           "Activity log.</p>"]
    todo = sorted({k[0] for k, _, _ in done} & set(naming_todo or ()))
    if todo:
        out.append(f"<p class=warn>The naming format of {_e(', '.join(todo))} doesn't carry the codec and the release "
                   "group yet, so the new names may leave them out. Set it first: <a href='/naming'>Naming fix</a>, "
                   "step 2.</p>")
    out.append(rename_warn_html([x for _, _, fs in done for x in fs]) + rename_risk_html(unchecked))
    # one fold per title (the first open), so ten titles of a season each don't make a wall before the button
    for i, ((n, _, season), title, fs) in enumerate(done):
        what = _e(title) + (f" season {_e(season)}" if season not in (None, "") else "")
        out.append(f"<details class=rnfold{' open' if i == 0 else ''}><summary><b>{what}</b> <span class=mut>{_e(n)} · "
                   f"{plural(len(fs), 'file')}</span></summary><table><tr><th>now</th><th>after</th></tr>" +
                   "".join(f"<tr><td class='mut rnow'>{wrap_name(x.get('old'))}</td><td>{wrap_name(x.get('new'))}</td></tr>"
                           for x in fs)
                   + "</table></details>")
    if refused:
        out.append("<p class=mut>Left out:</p><ul class=alist>" + "".join(f"<li>{_e(r)}</li>"
                                                                       for r in refused[:BULK_RENAME_MAX]) + "</ul>")
    return confirm_text("".join(out), does=RENAME_DOES, keeps=RENAME_KEEPS, undo=RENAME_UNDO)


MISMATCH_EXPORT_COLS = (("library", "library"), ("cause", "cause"), ("cause_text", "cause_text"),
                        ("title", "title"), ("season", "season"), ("file", "name"), ("group", "group"),
                        ("tier", "tier"))
FIX_EXPORT_COLS = (("tab", "tab"), ("area", "area"), ("library", "library"), ("what", "what"), ("detail", "detail"),
                   ("fix", "fix"), ("command", "cmd"), ("path", "path"), ("ignored", "ignored"), ("id", "id"))


def mismatch_export_rows(mm):
    """the filtered mismatch report as flat rows, one per file"""
    out = []
    for n, r in ((mm or {}).get("instances") or {}).items():
        for x in r.get("rows") or []:
            out.append(dict(x, library=n, cause_text=arrtool.MISMATCH_CAUSES.get(x.get("cause"), x.get("cause"))))
    return out


def fix_export_rows(items, tab=None, area=None):
    """To fix items as flat rows: one tab (New: the rows new since the last scan, from every tab), one area, or all"""
    out = []
    for it in items or []:
        t = FIX_TAB_OF.get(it.get("area"), "suggestions")
        if area and it.get("area") != area:
            continue
        if tab == FIX_NEW_TAB and (not it.get("new") or it.get("resolved") or fix_row_fact(it)):
            continue
        if tab and tab != FIX_NEW_TAB and t != tab:
            continue
        out.append(dict(it, tab=t, ignored=bool(it.get("ignored"))))
    return out


def mismatch_now_should(x):
    """a mis-scored row's "Scores as now → should": the x264 formats it matches (or no tier) and its score, then the
    tier its group belongs to"""
    fm = [str(f) for f in x.get("x264_formats") if isinstance(f, str)][:3] \
        if isinstance(x.get("x264_formats"), list) else []
    sc = x.get("score")
    sc = sc if isinstance(sc, int) and not isinstance(sc, bool) else None
    if fm:
        now = ", ".join(fm) + (f" ({signed(sc)})" if sc is not None else "")
    else:
        now = "no rank format matched" + (f" (score {sc:,} from other formats)" if sc else " (score 0)" if sc == 0
                                          else "")
    # the audit stores the rank's key ("sev"); the page says the rank's short name ("x265 Tier 5"), its groups on hover
    t = str(x.get("tier") or "")
    should = tier_word(t) if t in (tiers_data().get("x265_tiers") or {}) else t
    short = re.sub(r"\s*\([^()]*\)\Z", "", should) or should
    hint = f" title='{_e(should)}'" if short != should else ""
    # mismatches-head: a rank's name ("x265 SEV") never splits over two lines on a phone
    return (f"<span class=mut>{_e(now)}</span> → <b class=nw{hint}>{_e(short)}</b>" if should else _e(now))


# the causes a rename fixes (no_tier_match is not one: its names already carry the codec and the group)
MISMATCH_NAMING_CAUSES = ("scores_as_x264", "name_lacks_group")


# Mis-scored files' tables: the same column widths in every cause's table (File 50%, Group 10%, Scores 30%, action
# 10%), with the tick-box column first where a row has one
MM_COLS = ("<colgroup class=mmcols><col class=mm-sel><col class=mm-file><col class=mm-grp><col class=mm-sc><col class=mm-act>"
           "</colgroup>")
MM_COLS_NOSEL = "<colgroup class=mmcols><col class=mm-file><col class=mm-grp><col class=mm-sc><col class=mm-act></colgroup>"


# one lead-in for the one repair-names command, whichever causes a library has
# review 6 (F2 12): one fact a line ("\0" splits the lines where the fold shows it)
MISMATCH_REPAIR_WORDS = ("Preview a scene-name repair.\0It gives each listed file a scene name that scores as its "
                         "rank.\0Add --apply to change them:")


def no_release_name_words(app_, rows, can_rename=True):
    """Mis-scored files, "No stored release name": the plain next step. A name that lacks the codec or the group gets
    Rename… on its row; one that has both can't be fixed by a rename: replace it from its title page, or leave it (it
    plays fine). The scene-name repair stays in the Command line fold below"""
    gc, nr = no_rank_split(rows)
    fix = ("open the title and use Replace file… on its file" if app_ == "Radarr" else
           # G1-sonarr-wording: a series' title page has Replace file… on each episode file too
           "open the title and use Replace file… in the season's files list (or Search season)" if app_ == "Sonarr"
           else
           "open the title and replace the file")
    # one fact a line (layout check): what a rename does, what to do. Review 6 (F2 3): what it is ("No stored
    # release name ... scored from the file name only") is the group's gray line above: not said twice
    lines = []
    if gc >= nr == 1:
        # review 8 (9): a group of one file says it in the singular
        lines += ["The name already carries the codec and the group: a rename changes nothing.",
                  f"To fix it, {fix}. Or leave it: it still plays fine."]
    elif gc >= nr:
        lines += ["The names already carry the codec and the group: a rename changes nothing.",
                  f"To fix one, {fix}. Or leave them: they still play fine."]
    else:
        lines += (["Where the name lacks the codec or the group, Rename… on the row adds them."] if can_rename else [])
        lines += ([f"Where the name already has both, {fix}. Or leave them: they still play fine."] if gc else [])
    return ("".join(f"<p>{x}</p>" for x in lines)
            + "<p>The scene-name repair gives each file a release name instead: under Command line below.</p>")


MM_SHOWN = 25       # rows a library's card lists until Show all (S01-6: 250 KB of rows); the CSV keeps every row


def render_mismatches(mm, commands, ic=None, bar="", q=None, libs=None, note="", err="", applied_at=None, full=None,
                      tally=None, holds=None, first=None):
    """first: the libraries before their first full Apply (Service.first_day). q: the page's GET parameters (filters kept; sort/dir sort each cause's table; open: the library a sort was
    clicked in, the only one it opens). applied_at: the last Apply from the page that went through (an audit
    from before it scored the files against the old formats, so its all-clear says so). full: the report before the
    page's filters (the lead's totals and "Not checked" come from it)"""
    q = q or {}
    srt = q.get("sort") if q.get("sort") in MISMATCH_SORTS else None
    d = "desc" if q.get("dir") == "desc" else "asc"
    if not mm:
        return page("Mismatches", empty_state("No mis-scored files report yet", "Files whose score in Radarr/Sonarr "
                                              "doesn't match what this tool expects, and likely re-encodes.", "audit",
                                              "/mismatches") + render_import_check(ic, q.get("lib"), tally))
    ma, aa = local_dt(mm.get("at")), local_dt(applied_at)
    before = ma is not None and aa is not None and ma < aa
    if before:
        # Check again first: an audit from before the Apply scored the files against the old formats
        try:
            aj = JOB_INFO_FN("audit") or {}
        except Exception:
            aj = {}
        btn = run_now_cell("audit", aj, "/mismatches", "Check again", "")      # a read: secondary (§9.2)
        busy_ = job_busy_line("audit", aj) if not btn and (aj.get("running") or aj.get("queued")) else ""
        # say "Check again runs the audit now" only when that button is there and ready (not in its wait)
        ready = bool(btn) and "disabled" not in btn
        how = ("Check again runs the audit now. The nightly run does it too." if ready else
               "The audit can be run from here again when the button's wait ends. The nightly run does it too."
               if btn else "" if busy_ else "The nightly audit will redo it.")
        # A10: the sentence first, the button on its own row under it
        stale = (f"<section class=warn><p>This list is from before the last Apply "
                 f"({when_text(applied_at)}): the files were scored against the old formats. {how}</p>"
                 + (f"<div class=btnrow>{btn or busy_}</div>" if btn or busy_ else "") + "</section>")
    else:
        stale = ""
    filt = q if any(q.get(k) for k in ("q", "lib", "kind")) else None
    n_listed = mismatch_counts(mm)["files"]
    whole_ = full if isinstance(full, dict) and isinstance(full.get("instances"), dict) else mm
    if not filt and not mismatch_counts(whole_)["files"] and not any(
            isinstance(r, dict) and r.get("reencode") for r in (whole_.get("instances") or {}).values()):
        bar = ""          # B28: nothing to filter: the all-clear without a filter bar under it
    out = [flash_html(note, err), stale, mismatches_lead(mm, libs, filt, full=full, before=before, at=mm.get("at"),
                                                          first=first),
           stale_report_html("audit", mm.get("at")), not_read_note(mm, q.get("lib")), bar,
           # an empty list has nothing to download
           export_links("/mismatches/export", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind")) if n_listed else ""]
    sel_url = page_url("/mismatches", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"),
                       sort=q.get("sort") if srt else "", dir=q.get("dir") if srt else "",
                       open=q.get("open") if srt else "")
    many = len(mm["instances"]) > 1
    # a short list opens every library: nothing to unfold to see the few files (unless one library was picked)
    few = not (srt or q.get("lib") or q.get("open")) and sum(
        len(r["rows"]) for r in mm["instances"].values() if isinstance(r, dict) and isinstance(r.get("rows"), list)) < 20
    clean, rename_said = [], False
    for n, r in mm["instances"].items():
        seen = set()
        # a row or re-encode entry of the wrong type (another version, a hand edit) is left out, not a 500
        r = dict(r, rows=[x for x in r["rows"] if isinstance(x, dict) and isinstance(x.get("cause"), str)],
                 reencode=[x for x in r.get("reencode") if isinstance(x, dict) and "title" in x]
                 if isinstance(r.get("reencode"), list) else [])
        c = r.get("counts") if isinstance(r.get("counts"), dict) else {}
        # every cause a row has, even one the counts leave out (a row is never dropped silently)
        for x in r["rows"]:
            c = c if x["cause"] in c else dict(c, **{x["cause"]: 0})
        total = sum(_int(v) for v in c.values())
        if not total and not r["rows"] and not r.get("reencode"):
            clean.append(n)
            continue
        fid = section_form_id("mm", n)
        sa = q.get("select_all") in ("1", n)
        app_ = APP_NAMES.get(str(((libs or {}).get(n) or {}).get("app") or r.get("app") or ""), "Radarr/Sonarr")
        mine = q.get("open") == n

        def href(k, nd, n=n, fid=fid):
            return page_url("/mismatches", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"), sort=k, dir=nd,
                            open=n) + f"#s-{fid}"
        # one fold per library: closed when there are several, open when it is the only one, the one sorted or ticked
        opn = not many or few or (bool(srt) and mine) or sa or q.get("lib") == n
        rs = _int(r.get("reencode_suspects", 0))
        # 1.1.2 (S01-6): the first MM_SHOWN rows of the library, cause by cause, then Show all (?all=<library>)
        left = None if q.get("all") in ("1", n) else MM_SHOWN
        all_href = page_url("/mismatches", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"), sort=q.get("sort"),
                            dir=q.get("dir"), open=n, all=n) + f"#s-{fid}"
        out.append(f"<section class=fold id='s-{_e(fid)}'><details{' open' if opn else ''}><summary><h2>{_e(n)} "
                   f"<span class=mut>({total:,})</span></h2></summary><p>{plural(total, 'mis-scored file')}"
                   + (f"<br>{plural(rs, 're-encode suspect')}" if rs else "") + "</p>")
        cmds = []
        # G13: each cause's table is filled in after the loop, so every table in the card gets the tick-box column
        # when any has one (the columns line up); the bulk bar follows the last cause with tick boxes
        tables, last_tick = [], None
        for i, (cause, k) in enumerate(sorted(c.items(), key=lambda kv: -_int(kv[1]))):
            rows = [x for x in r["rows"] if x["cause"] == cause]
            k = max(_int(k), len(rows))
            if srt:
                rows = sorted(rows, key=MISMATCH_SORTS[srt], reverse=d == "desc")
            # the largest cause opens with its library: one click to the rows, not two
            # the cause as the filter menu names it; the longer reason under it
            # V10: each cause group is a block of its own (a rule above the second and later ones)
            out.append(f"<details class=mmcause{' open' if i == 0 or (srt and mine) else ''}><summary><b>{k:,}</b> · "
                       f"{_e(filter_word(cause))}</summary><p class=mut>"
                       f"{_e(MISMATCH_CAUSE_UNDER.get(cause) or sentence_case(arrtool.MISMATCH_CAUSES.get(cause, cause)) + '.')}</p>")
            if cause in MISMATCH_NAMING_CAUSES:
                # 1.0.6 §9.3: the whole sentence under the first naming cause on the page; the later ones a short
                # line that points to it
                # review 6 (F2 13): what to do is white body text in every group, what it means the gray line
                # review 8 (9): "this one" for a group of one file
                these = "this one" if k == 1 else "these"
                out.append(f"<p>Renaming fixes {these} too (Rename… on a row, or the <a href='/naming'>Naming "
                           "fix</a>).</p>" if rename_said else
                           f"<p><span class=ln>Renaming fixes {these}.</span><span class=ln>Rename… on a row shows the "
                           "new names and asks first.</span><span class=ln>The <a href='/naming'>Naming fix</a> sets "
                           "the naming format, then renames one pilot title, then the rest in batches.</span>"
                           "<span class=ln>It covers the libraries listed on Naming fix, step 1.</span></p>")
                rename_said = True
            elif cause == "no_release_name":
                out.append(no_release_name_words(app_, rows, bool(libs and n in libs and rename_ok(libs, n))))
            elif cause == "no_tier_match":
                gc, nr = no_rank_split(rows)
                # one fact a line (layout check): what matched, what a rename does, the next step
                if gc >= nr:
                    heads = ["No rank format matched these names when the audit ran.",
                             "They already carry the codec and the release group, so renaming won't change that."]
                elif gc:
                    heads = ["No rank format matched these names when the audit ran.",
                             f"{gc:,} of them already carry the codec and the release group: renaming won't help those.",
                             "The rest lack the codec in the name: Rename… on the row adds it."]
                else:
                    heads = ["No rank format matched these names when the audit ran.",
                             "They carry the release group but not the codec: Rename… on the row adds it."]
                # G1: always one next step. An audit from before the last Apply: Check again first (the banner's
                # button); a row still here after that has a group ranked only for another source or resolution
                if n in (first or ()):           # 1.2.3: before its first full Apply the ranks aren't there to match
                    heads = [f"{plural(gc, 'file')} {'waits' if gc == 1 else 'wait'} for your first Apply: it adds the ranks "
                             "these names match. Read the plan on <a href='/changes'>Changes</a>."] if gc else []
                    if gc < nr:
                        heads.append(("The others" if gc else "They") + " lack the codec in the name: Rename… on the row "
                                     "adds it.")
                elif before:
                    heads += ["Press Check again above.",
                              "A row still here after that has a group ranked only for another source or resolution: "
                              "Explain on the row shows which."]
                else:
                    heads += ["A group ranked only for another source or resolution matches no rank here: Explain on the "
                              "row shows which.",
                              "If the group should have a rank, place it on the <a href='/ladder?tab=groups'>Ladder</a>."]
                out.append("".join(f"<p>{x}</p>" for x in heads))
            trs, ticks = [], False
            cap = ROW_CAP if left is None else min(ROW_CAP, left)
            if left is not None:
                left -= min(len(rows), cap)
            for x in rows[:cap]:
                what = str(x.get("title") or "(no title)") + season_suffix(x.get("season"))
                # after the confirm (or a refusal) the page comes back with its filter and this library open
                # Select the first 10: ticks only as many titles as one Rename selected… takes
                btn = rename_btn(n, x, libs, seen, sa and len(seen) < BULK_RENAME_MAX, fid, parts=True,
                                 back=page_url("/mismatches", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"),
                                               sort=q.get("sort"), dir=q.get("dir"), open=n) + f"#s-{fid}")
                act = btn[1]
                tl = title_link(what, n, x.get("item"), libs)
                if not act and cause == "no_release_name" and tl.startswith("<a "):
                    # no Rename… (the name already has the codec and the group): the title page is the next step
                    act = (f"<a class='btn small' href='{_e(title_href(n, x.get('item')))}' aria-label='Open "
                           f"{_e(what[:120])}'>Open the title →</a>")
                if cause == "no_tier_match" and x.get("name"):
                    # G1: read only, as on Upgrades rows: how this name scores and which rank it misses
                    act = (act + " " if act else "") + queue_explain_words({"release": x.get("name"), "instance": n})
                ticks = ticks or bool(btn[0])
                trs.append(("<tr>", f"<td class=sel>{btn[0]}</td>", f"<td>{tl}<div class=mut>{_e(x.get('name'))}</div>"
                            f"</td><td>{group_html(x.get('group'), '')}</td><td>{mismatch_now_should(x)}</td>"
                            f"<td class=act>{act}</td></tr>"))
            # one set of column widths for every cause's table (they line up in a library's card); the tick-box
            # column in every table of the card when any row in it has a tick box (filled in after the loop)
            tables.append((len(out), trs, href, k > min(len(rows), cap)))
            out.append("")
            if k > min(len(rows), cap):
                out.append((f"<p class=mut>The first {min(len(rows), cap):,} of {k:,}: " if cap else
                            f"<p class=mut>{k:,} more: ")
                           + (f"<a href='{_e(all_href)}'>Show all</a>, filter by title above, or download the CSV.</p>"
                              if cap < ROW_CAP else "filter by title above, or download the CSV.</p>"))
            for label, cmd in commands(n, cause, rows):
                # one command once, its captions together
                hit = next((i_ for i_, (_, c_) in enumerate(cmds) if c_ == cmd), None)
                if hit is None:
                    cmds.append((label, cmd))
                elif label not in cmds[hit][0]:
                    cmds[hit] = (f"{cmds[hit][0]} {label}", cmd)
            out.append("</details>")
            if ticks:
                last_tick = len(out)
                out.append("")
        # M19: a section with one title to rename has its own Rename… on the row: no tick boxes, no Rename
        # selected… bar (a bulk bar for one row only repeats the row's button)
        anyt = last_tick is not None and len(seen) >= 2
        for at_, trs_, href_, part_ in tables:
            if not trs_:
                continue                # a cause past the first MM_SHOWN rows: its line says Show all
            # data-part: rows are missing here, so a heading's sort is the server's (quick-table.mjs)
            out[at_] = (f"{'<div data-part>' if part_ else ''}<table>{MM_COLS if anyt else MM_COLS_NOSEL}<tr>"
                        + ("<th class=sel><span class=sr>Select</span></th>" if anyt else "") +
                        "".join(sort_th(h, h, srt, d, href_) for h in ("file", "group")) +
                        "<th>scores as now → should</th><th class=act><span class=sr>Actions</span></th></tr>"
                        + "".join(a + (b if anyt else "") + c_ for a, b, c_ in trs_) + "</table>"
                        + ("</div>" if part_ else ""))
        if seen and anyt:
            # bulk-bar-placement: right under the last rows with tick boxes, before any cause fold without them
            out[last_tick] = bulk_rename_form(sel_url, sa, fid, n, len(seen))
        if r.get("reencode"):
            out.append("<details><summary><b>re-encode suspects</b> · HEVC on disk, but the name it is scored by says "
                       "x264, so it scores as x264</summary><p class=mut>Usually a copy re-encoded in place. It can also be "
                       "a fake or a poor early copy: open the title and look at its size. Replace file… is on its title "
                       "page.</p><table><tr><th>file</th><th>now</th><th>group</th></tr>")
            for x in r["reencode"][:100]:
                tl = title_link(x["title"], n, x.get("item"), libs) if x.get("item") else _e(x["title"])
                out.append(f"<tr><td>{tl}<div class=mut>{_e(x['name'])}</div></td><td>{reencode_now(n, x, holds)}</td>"
                           f"<td>{group_html(x['group'])}</td></tr>")
            out.append("</table></details>")
        if len(seen) >= 2 and not anyt:
            out.append(bulk_rename_form(sel_url, sa, fid, n, len(seen)))
        if cmds:
            out.append("<details class=cmdfold><summary>Command line</summary>" + "".join(
                "<p>" + "".join(f"<span class=ln>{_e(x)}</span>" for x in label.split("\0") if x) + "</p>"
                + cmd_block(cmd) for label, cmd in cmds) + "</details>")
        out.append("</details></section>")
    if filt and (filt.get("q") or filt.get("kind") or filt.get("lib")):
        pass                    # rows filtered (or one library: the lead already says it): no second all-clear
    elif clean and before:
        out.append(f"<p class=mut>No mis-scored files before the last Apply in {_e(', '.join(clean))}.</p>"
                   if len(clean) <= 3 else
                   f"<p class=mut>No mis-scored files before the last Apply in these:</p>{sc_chips(clean, cap=40)}")
    elif clean:
        out.append(f"<p class=ok>No mis-scored files in {_e(', '.join(clean))} ✓</p>" if len(clean) <= 3 else
                   f"<p class=ok>No mis-scored files in these ✓</p>{sc_chips(clean, cap=40)}")
    out.append(render_import_check(ic, q.get("lib"), tally))
    body = "".join(out)
    # Rename… and Rename selected… come back to this list as filtered
    mback = page_url("/mismatches", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"))
    if mback != "/mismatches" and MISMATCH_FILTER_BACK_RX.match(mback):
        body = body.replace("name=back value='/mismatches'>", f"name=back value='{_e(mback)}'>").replace(
            f"action='{BULK_RENAME_POST}'>", f"action='{BULK_RENAME_POST}'><input type=hidden name=back "
                                             f"value='{_e(mback)}'>")
    return page("Mismatches", explain_links_from(body, "mismatches"))


def reencode_now(n, x, holds=None):
    """1.1.3 (PROB-13): what is true of one re-encode suspect: its score and size as the audit saw them, and whether the
    upgrade search holds it (holds: Service.search_holds). A report from before 1.1.3 says neither score nor size"""
    out = []
    if _score_int(x.get("score")) is not None:
        out.append(f"<b class=nw>scores {signed_score(x['score'])}</b>")
    if isinstance(x.get("size"), (int, float)) and not isinstance(x.get("size"), bool) and x["size"] > 0:
        out.append(f"<span class=nw>{x['size'] / 1e9:.1f} GB</span>")
    sn = x.get("season")
    h = (holds or {}).get(f"{n}:{_int(x.get('item'))}:{'' if sn in (None, '') else sn}")
    if h:
        out.append(f"<span class=mut>Held by the upgrade search{' (the whole season)' if sn not in (None, '') else ''}: "
                   f"{_e(arrtool.SWEEP_GUARD_WORDS.get(h[0][0], h[0][0]))}</span>")
    return "<br>".join(out) or "<span class=mut>not in this report</span>"


def queue_explain(r):
    """the Explain link for a queued release (how its name scores), named after its release for a screen reader"""
    rel = str(r.get("release") or "")
    if not rel:
        return ""
    btn = icon_btn_html('Explain', 'explain', 'how this release name scores', what=rel)
    return f"<a href='{_e(page_url('/explain', title=rel[:300], instance=str(r.get('instance') or '')))}' {btn}</a>"


def queue_explain_words(r):
    """a title page's queue row's Explain: the word as a plain link at every width, as its Files table and its
    history have it (M20: a read-only look is a link, not a button; the Queue page keeps the compact icon)"""
    rel = str(r.get("release") or "")
    if not rel:
        return ""
    return (f"<a class=xpl href='{_e(page_url('/explain', title=rel[:300], instance=str(r.get('instance') or '')))}'"
            f" aria-label='Explain {_e(rel[:200])}' title='how this release name scores'>Explain</a>")


def queue_normal_cells(r):
    """a healthy download's percent done, size and time left, from what the queue read said"""
    size, left = r.get("size"), r.get("left")
    size = size if isinstance(size, (int, float)) and not isinstance(size, bool) and size > 0 else 0
    left = left if isinstance(left, (int, float)) and not isinstance(left, bool) and 0 <= left <= size else None
    pct = f"{100 * (size - left) / size:.0f}%" if size and left is not None else ""
    eta = arrtool.parse_timeleft(str(r.get("timeleft") or ""))
    eta = "" if eta is None else f"{eta * 60:.0f} min" if eta < 1 else f"{eta:.1f} h" if eta < 48 else f"{eta / 24:.0f} d"
    return pct, _gb2(size) if size else "", eta


def queue_normal_words(r):
    """a healthy download on its title's page: "7% of 14 GB, about 5.0 h left" (what is known of it)"""
    pct, size, eta = queue_normal_cells(r)
    return ", ".join(x for x in (f"{pct} of {size}" if pct else size, f"about {eta} left" if eta else "") if x)


def render_queue_normal(rows, libs, q=None, open_=False, marks=None, flash="", sid="q-normal", ctx=None):
    """Queue: the downloads queue-clean found nothing wrong with, in the list's columns; open_: unfolded. 1.2.8: each has the
    Remove… of the other rows, for a wrong pick. marks: what the page did since the report. sid: "q-normal", "q-idle" (queued or
    paused) or "q-new" (added after the check before the report's)"""
    q, ctx = q or {}, dict(ctx or {"now": local_dt(time.time())}, new=sid == "q-new")
    rows = [r for r in rows if (not q.get("lib") or r.get("instance") == q["lib"])
            and (not q.get("q") or _match(q["q"], r.get("title"), r.get("release")))]
    if not rows:
        return ""
    trs = []
    for r in rows[:200]:
        pct, size, eta = queue_normal_cells(r)
        done = _e(pct.rstrip("%"))
        bar = f"<span class=pbar style='--p:{done}' aria-hidden=true></span>" if pct else ""
        mark, rid = queue_mark(r, marks), row_id("qn", r.get("instance"), r.get("downloadId") or r.get("release"))
        now = queue_now_words(dict(r, qb=dict(r["qb"] if isinstance(r.get("qb"), dict) else {}, progress=None)))
        how = " · ".join(x for x in (pct, size, f"about {eta} left" if eta else "") if x)
        trs.append(f"<tr id='{rid}'><td>{title_link(r.get('title') or '?', r.get('instance'), queue_item(r), libs)}"
                   f"<div class=mut>{rel_wbr(shown_release(r.get('release')))}</div></td><td class=qlib>{_e(r.get('instance') or '')}"
                   f"<div>{proto_pill(r.get('protocol'))}</div></td><td data-stk>{_e(now)}{f'<div class=mut>{_e(how)}</div>' if how else ''}{bar}</td>"
                   f"<td>" + (f"<span class='pill p-run'>{_e(mark)}</span>" if mark else f"<span class=mut>{_e(queue_next_words(r, ctx))}.</span>")
                   + "</td><td class='act fx'><div class=acts>" + queue_act_cell(r, libs, marks, rid, q, sid[2:]) + "</div></td></tr>")
    title, said = {"q-new": ("Just added", "Added shortly before the last check."),
                   "q-idle": ("Not downloading now", "Queued or paused in the download client, and nothing wrong found. Queue cleaning leaves them alone.")}.get(
        sid, ("Downloading normally", "Nothing wrong found with these at the last check. Queue cleaning leaves them alone. "
              "Picked the wrong release? Remove… asks first."))
    return fold_section(sid, title, flash + f"<p class=mut>{said}</p>" + fold_rows(("queue", sid), QUEUE_HEAD, trs) + more_rows(len(rows), 200),
                        count=len(rows), open_=open_)


# the Queue's groups are separate tables: one set of column widths keeps Library, Why and State in line
QUEUE_COLS = ("<colgroup class=qcols><col class=qc-dl><col class=qc-lib><col class=qc-why><col class=qc-st>"
              "<col class=qc-act></colgroup>")
QUEUE_HEAD = (QUEUE_COLS + "<tr><th>download</th><th>library</th><th>now</th><th>next</th><th class=act><span class=sr>Actions</span>"
              "</th></tr>")
QUEUE_LEFT_COLS = "<colgroup class=qcols><col class=qc-ldl><col class=qc-lnow><col class=qc-lnx></colgroup>"


def queue_where_words(k, x):
    """where a client-list row sits, said as what it is: "category bravo" (qBittorrent's category), else the library
    (a queue only) or the tracker's kind (live review core-11)"""
    if k == "arr_only":
        return str(x.get("instance") or "")
    if x.get("kind"):
        return str(x["kind"])
    where = f"category {x['category']}" if x.get("category") else ""
    if x.get("left_kind") and x.get("folder"):       # one to import by hand: which library, and where it is
        return " · ".join(w for w in (str(x.get("library") or ""), str(x["folder"])) if w)
    return where


def qb_only_group(x):
    """1.2.6: which list a torrent only qBittorrent has stands in: "done" (finished, not imported), "unread", "fake", "left"
    (taken off by this tool, still unfinished) or "" (nobody knows)"""
    if not qb_left_words(x):
        return ""
    if x.get("left_kind") == "nofile" or x["took_off"].get("category") in ("malware", "fake") and x.get("video") is not True:
        return "fake"                 # 1.3.0: not one that still downloads a video
    return {"finished": "done", "unread": "unread"}.get(x.get("left_kind"), "left")


def qb_left_words(x):
    """1.1.3 (OPS-4): how a torrent only qBittorrent has left the queue, when this tool did it: "Queue cleaning took it
    off the queue today 13:53 and left it in qBittorrent: …". "" when it didn't, or the report is from before it said"""
    t = x.get("took_off") if isinstance(x.get("took_off"), dict) else None
    d = local_dt(t.get("at")) if t else None
    if not d:
        return ""
    by_page = t.get("by") == "page"
    # 1.3.0: a torrent with a real video isn't under Fakes, so its row says what it was taken off for
    bad = f" as {t['category']}" if x.get("video") is True and t.get("category") in ("malware", "fake") else ""
    what = str(t.get("detail") or "").removeprefix("blocked file(s) in the torrent: ") if bad else ""
    head = (f"{'Remove… on this page' if by_page else 'Queue cleaning'} took it off the queue{bad}"
            f"{f' because of {what}' if what else ''} "
            f"{short_when(d, local_dt(time.time()))}")
    where = str(x.get("client") or "the download client")[:60]        # 1.3.0 (M7-4): a report from before names none
    if not t.get("left"):
        return head + f" and asked for the torrent to go too, but {where} still has it"
    why = keep_in_client_words(t.get("why"))
    return (head + f" and left it in {where}"
            + (f": {why}" if why else "" if by_page else ", as your Queue cleaning rules say") + left_after_words(t)
            + (f". {arr_word(t.get('instance'))} won't import it by itself" if bad else ""))


def sentence_lines(words, cls):
    """1.3.0: each sentence of a table cell's words as a line of its own, so none is a wall of text in a narrow column"""
    return "".join(f"<div class='{cls}'>{_e(s)}</div>" for s in re.split(r"(?<=[a-z0-9)%]\.) (?=[A-Z])", str(words)) if s)


def left_after_words(t):
    """1.3.0: what queue cleaning's removal that left a torrent in its client did besides ("" when the record doesn't say)"""
    if not isinstance(t.get("blocked"), bool):
        return ""
    return ". " + ("It was blocklisted" if t["blocked"] else "It isn't blocklisted") + (
        " and searched again" if t.get("searched") else ", and no new search started")


QB_ONLY_DONE = ("Finished, but never imported: Optimizearr took these off an app's queue while they were stuck, so "
                "Radarr/Sonarr doesn't look at them any more. Check first that you still want it, because your library may "
                "have a copy by now. Then import it in that app: Wanted → Manual Import, and pick the folder")
QB_ONLY_FAKE = ("Fakes: taken off the queue as a fake or malware, or finished with no file on disk. Remove them in "
                "the download client")
QB_ONLY_UNREAD = ("Finished in the download client, but the app's history couldn't be read, so it isn't known whether they were "
                  "imported. The next check says")
QB_ONLY_LEFT = ("Optimizearr took these off an app's queue and they are still in the download client, unfinished. "
                "Radarr/Sonarr no longer waits for them. Remove one there if you don't want it")
QB_ONLY_LOST = ("Unfinished, in an app category, but in no app queue, and Optimizearr has no record of taking them off: something "
                "else did, or Radarr/Sonarr lost track. When one finishes, import it from the title's page, or remove "
                "it in the download client")
QB_ONLY_OLD = ("Unfinished, in an app category, but in no app queue. This check is from before Optimizearr noted what took "
               "each one off, so the next one says. Remove one in the download client if you don't want it")


def availability_text(v):
    """qBittorrent's availability (copies of the torrent the swarm holds, a float like 49.98699951171875) as the
    client shows it: two decimals"""
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return str(v)


def shown_release(name):
    """1.3.0: a release or torrent name to show. Some indexers send one with HTML in it ("Don&#039;t"): decoded once, for
    the page alone (never to match, score or journal), and escaped again where it is shown"""
    return html.unescape(str(name or ""))


def queue_rel_html(release):
    """a queued release's name under its title: one line on a wide screen, cut with … and the whole name on hover
    (it wraps on a phone, where the row is a card)"""
    rel = shown_release(release)
    return f"<div class='mut rel' title='{_e(rel)}'>{wrap_name(rel)}</div>" if rel else "<div class=mut></div>"


# qBittorrent's own state names as plain words on the Queue (an unknown one is shown as it is)
# (stalledDL means no data is coming in, not that there are no seeders: the seed count beside it says how many)
QB_STATE_WORDS = {"stalledDL": "stalled: nothing is coming in", "metaDL": "fetching its metadata",
                  "forcedMetaDL": "fetching its metadata", "downloading": "downloading",
                  "forcedDL": "downloading (forced)", "queuedDL": "queued to download", "pausedDL": "paused",
                  "stoppedDL": "stopped", "checkingDL": "checking its files", "checkingResumeData": "checking its files",
                  "allocating": "making room on the disk", "moving": "moving its files", "missingFiles": "files missing",
                  "error": "in error", "uploading": "seeding", "forcedUP": "seeding (forced)",
                  "stalledUP": "seeding, no one downloading", "queuedUP": "queued to seed", "pausedUP": "finished, paused",
                  "stoppedUP": "finished, stopped", "checkingUP": "checking its files",
                  "unknown": "its client doesn't know its state"}


KEEP_SHARED_RX = re.compile(r"^(.{1,160}?), so (?:a |what it shares )?(?:hardlinked )?(?:cross-seed|library link|"
                            r"second library using this torrent)?\s*can't be ruled out\Z")


def keep_in_client_words(why):
    """live review mobile-16: why a torrent stays in the client, plain first ("can't check whether another torrent
    shares its files"), its exact cause kept in brackets; any other reason as it is"""
    why = str(why or "")
    m = KEEP_SHARED_RX.match(why)
    if m and "ruled out" in why:
        return f"can't check whether another torrent shares its files ({m.group(1)})"
    return why


def qb_state_words(state):
    """qBittorrent's state name ("stalledDL") as the Queue page says it ("stalled: nothing is coming in")"""
    st = str(state or "")
    return QB_STATE_WORDS.get(st, st)


def qb_seeds_words(n):
    """a Queue row's seed count after qBittorrent's state: "no seeders" for 0 (or not reported), else 3 seeds"""
    n = _int(n)
    return plural(n, "seed") if n > 0 else "no seeders"


# why a Usenet Needs you row has no Import…: said once in the group's lead line, not on every row
QUEUE_USENET_NOIMPORT = ("A Usenet download has no Import… here: this tool can't tell whether Radarr or Sonarr "
                         "deletes finished Usenet downloads (its Remove Completed setting), so import those in "
                         "Radarr/Sonarr (Activity → Queue → Manual Import)")
def queue_keep_words(r, app=""):
    """the remove confirms' line for a Needs you row: the download is probably fine, and what keeps it instead"""
    if r.get("category") != "needs_you":
        return ""
    who = APP_NAMES.get(str(app or ""), "Radarr/Sonarr")
    keep = ("Import… on its row keeps it" if r.get("protocol") == "torrent" or r.get("remove_completed_off") is True
            # before removing: the queue's own Manual Import; after it, the Undo line's Wanted → Manual Import
            else f"import it in {who} first (Activity → Queue → Manual Import), while it is still on the queue")
    return f"This download is probably fine: {keep}."


def queue_noimport_note(r, libs):
    """a Needs you row with no Import… button: why, in one line for the Why cell (not squeezed into the buttons'
    column), and where to import it instead. "" when the row has Import…"""
    lib_ = (libs or {}).get(str(r.get("instance") or ""), {})
    if "edition" in r:
        return arrtool.LIDARR_EDITION_STEPS                  # shown with Import this edition… too: the same by hand
    app = queue_app(r, libs)
    if r.get("protocol") == "usenet" and app != "Lidarr":
        if str(lib_.get("ui") or "").startswith(("http://", "https://")):
            return ""       # the group's lead line says why and where; Open in <app> ↗ on the row goes there
        # one short line; the reason is the group's lead line (QUEUE_USENET_NOIMPORT) and this line's hover
        return (f"<span title='{_e(QUEUE_USENET_NOIMPORT)}'>Import it in {_e(app)}: Activity → Queue → Manual "
                "Import.</span>")
    return f"Import it in {_e(app)}: Activity → Queue → Manual Import."


def queue_import_withheld(r):
    """Import… was withheld from a Usenet Needs you row because the arr's Remove Completed isn't known to be off: the
    import-as command would do the same unsafe import, so it isn't offered either"""
    return r.get("protocol") == "usenet" and r.get("remove_completed_off") is not True


def episode_name(r):
    """a queued download's name with its episode: "Kettle and Crane S02E01" ("… S02" for a season pack)"""
    e, sn = file_episodes(r.get("release")), queue_season(r)
    span = _wanted_ep_span([dict(season=e[0], episode=k) for k in e[1]])[3:] if e else ""
    return queue_name(r) + (f" {span}" if span else f" S{sn:02d}" if sn is not None else "")


def queue_title_cell(r, libs, name=""):
    """a queue row's name (linked to its title page when known) and its release under it. 1.1.2 (overnight review
    17): a download Radarr/Sonarr couldn't match is named by its release, said once"""
    if str(r.get("title") or "").strip() not in ("", "?"):
        return title_link(name or queue_name(r), r.get("instance"), queue_item(r), libs) + queue_rel_html(r.get("release"))
    # unmatched: the release name in the title's place, wrapping only between its parts, then a quiet line saying so
    return (f"<span class=unmatched>{wrap_name(shown_release(queue_name(r)))}</span>"
            f"<div class=mut>{_e(queue_app(r, libs))} couldn't match it to a title</div>")


def queue_recheck_act(r, clients, marks=None):
    """1.3.0 (M1-3): Recheck… of a torrent its client stopped with an error or with files missing, where that client's
    buttons are on (clients: Service.recheck_clients), or None. The same button, confirm and gate as To fix's"""
    qb, h = r.get("qb") if isinstance(r.get("qb"), dict) else {}, str(r.get("downloadId") or "").lower()
    cid = (clients or {}).get(qb.get("client") or arrtool.client_label("qbit"))
    if not cid or qb.get("state") not in ("error", "missingFiles") or not arrtool._QB_HASH.match(h) or r.get("removed") or \
            queue_mark(r, marks):
        return None
    return dict({"do": "qbit-recheck", "target": h, "label": "Recheck…", "aria": f"Recheck {queue_said_name(r)}…"},
                **torrent_act_client([{"client": cid}], len(clients) > 1))


def queue_act_cell(r, libs, marks, rid, q=None, group=None):
    """a queue row's buttons: at most two plus Explain; a torrent's Remove and blocklist… and Force import… go under
    More when the row also has Import…, Grab now or Remove… (the row stays on one line). q: the page's filters; with
    them, the way back keeps them and opens the row's own group (open=), so the result is said in that group
    (render_queue) where the owner lands. group: that group's name for a row without a category"""
    acts = queue_acts(r, libs, marks)
    cat = str(r.get("category") or "")
    back = row_back(queue_back_base(dict(q, open=cat if QUEUE_OPEN_RX.match(cat) else
                                         group or ("normal" if queue_healthy(r) else None))) if q is not None
                    else "/queue", rid)
    main, extra = acts, []
    if r.get("category") == "needs_you" and (acts or queue_untitled(r, marks)):
        # a download waiting for a person: Import… is the one button; removing it is under More. Without Import…, why
        imp = [a for a in acts if a.get("do") in ("import", "lidarr-edition")]
        main, extra = imp, [a for a in acts if a not in imp]
        out = "".join(act_form(a, back, "pri") for a in main)
        if not imp:
            lib_ = (libs or {}).get(str(r.get("instance") or ""), {})
            app = queue_app(r, libs)
            ui = str(lib_.get("ui") or "")
            # the arr's own queue first, where Manual Import is (the address is the Apps check's, never a request's)
            # why there is no Import… is said in the Why cell (queue_noimport_note), not here
            out = (f"<a class=btn href='{_e(ui.rstrip('/') + '/activity/queue')}' target=_blank "
                   f"rel='noopener noreferrer' title='Import it there: Activity → Queue → Manual Import (opens in a "
                   f"new tab)'>Open in {_e(app)} ↗</a>"
                   if ui.startswith(("http://", "https://")) else "") + out
        if extra:
            out += row_menu(f"q|{rid}", queue_said_name(r), [[act_form(a, back) for a in extra]])
        return out + queue_explain(r)
    # review 3 (B2): a Remove… beside Remove and blocklist… (a Fake row) puts the blocklist one under More too, so
    # the row's buttons and Explain stay on one line and the Why column gets the room
    if len(acts) > 2 or (len(acts) == 2 and any(a.get("blocklist") for a in acts)
                         and not all(a.get("blocklist") for a in acts)):
        main = [a for a in acts if not a.get("blocklist") and a.get("do") != "force-import"]
        extra = [a for a in acts if a.get("blocklist") or a.get("do") == "force-import"]
    if len(main) > 1:
        # live review core-10: one action leads each row (Grab now, else Remove…); the others are under More with
        # the blocklist one, so a row never shows Remove… and Remove from the queue, keep the torrent… side by side
        main, extra = main[:1], main[1:] + extra
    out = "".join(act_form(a, back, "pri" if a.get("pri") else "") for a in main)
    if extra:
        out += row_menu(f"q|{rid}", queue_said_name(r), [[act_form(a, back) for a in extra]])
    return out + queue_explain(r)


QUEUE_ROW_PAUSED = "removals paused"
QUEUE_PILL_MAX = 25             # a state of more letters than this may not fit the State column on one line


def queue_state_html(state, r, mark=None):
    """a queue row's state as a pill: red when it is (or would be) removed or failed, amber while held or counting
    strikes, gray when kept; the words stay as they are"""
    if r.get("error"):
        cls = "p-bad"
    elif mark or r.get("removed"):
        cls = "p-run"
    elif r.get("act"):
        # R4-4: paused is no fault and nothing goes now: amber, as the box above the list
        cls = "p-find" if str(state).startswith(QUEUE_ROW_PAUSED) else "p-bad"
    elif r.get("held") or r.get("strikes") or str(state).lower().startswith("strike"):
        cls = "p-find"                  # a plain wait (unpacking, a delay profile) is gray: nothing needs you
    elif r.get("category") == "needs_you":
        cls = "p-warn"                  # waiting for you: amber, as its chip above (amber means needs you)
    else:
        cls = "p-mut"
    head, _, rest = str(state).partition("; ")
    # the pill holds the state's words on one line; a count in brackets ("(12 min of 24 h)") follows it
    head, br, paren = head.partition(" (")
    tail = f"<div class=mut>({_e(paren)}</div>" if br else ""
    nxt = ""
    if r.get("error"):        # a failed removal: what to do next (the arr's own queue is the other place to remove it)
        nxt = (f"<div class=mut>Press Remove… again, or remove it in {_e(APP_NAMES.get(str(r.get('app') or ''), 'Radarr/Sonarr'))}"
               " → Activity → Queue.</div>")
    # R4-2: a long state wraps in its column, never under the row's buttons
    wrap = " pw" if len(head) > QUEUE_PILL_MAX else ""
    return f"<span class='pill {cls}{wrap}'>{_e(head)}</span>" + tail + (f"<div class=mut>{_e(rest)}</div>" if rest else "") + nxt


_PACK_SEASON_RX = re.compile(r"(?i)(?<![a-z0-9])S(\d{1,4})(?![a-z0-9])(-S?\d{1,2}(?![a-z0-9]))?")


def queue_season(r):
    """the season a queued episode or season pack is of, from its release name, or None"""
    rel = str(r.get("release") or "")
    se = file_episodes(rel)
    if se:
        return se[0]
    pack = _PACK_SEASON_RX.findall(rel)
    return int(pack[0][0]) if len(pack) == 1 and not pack[0][1] else None      # "S01-S03": more than one season


def queue_state_kind(r, mark=None):
    """what a queue row's state is, for grouping: rows of two kinds never share a row"""
    return (f"mark:{mark}" if mark else "removed" if r.get("removed") else "error" if r.get("error") else
            "act" if r.get("act") else "held" if r.get("held") else "wait" if r.get("waiting") else "still")


def queue_season_key(x):
    """a queue row's (library, series, season, state), or None: a movie, or a download whose season isn't known"""
    r, sn = x["r"], queue_season(x["r"])
    ok = sn is not None and _int(r.get("seriesId")) > 0
    return (str(r.get("instance") or ""), _int(r["seriesId"]), sn, queue_state_kind(r, x["mark"])) if ok else None


_STRIKE_OF_RX = re.compile(r"\. Strike \d+ of \d+")       # as queue_next_words says it


def queue_row_html(x, sub=False):
    """one download of the Queue as its table row, or (sub) as a line of its season's fold: the same id and buttons"""
    r = x["r"]
    state = queue_state_html("; ".join(s for s in (x["state"], x["tail"]) if s), r, x["mark"]) if x["state"] else \
        _e(sentence(x["tail"]))
    kept, strike = x["kept"], _STRIKE_OF_RX.search(x["kept"])
    if strike:                              # counting strikes is a warning: its pill is amber, and not said twice
        kept = kept.replace(strike.group(0), "", 1)
        state = f"<span class='pill p-find'>{_e(strike.group(0)[2:].lower())}</span>" + (f"<div>{state}</div>" if state else "")
    state += sentence_lines(kept, "qnext") if kept else ""
    if sub:
        return (f"<li id='{x['rid']}' class='wsub qsub'><div>{x['title']}</div><div>{x['why']}</div>"
                f"<div{' class=bad' if r.get('error') else ''}>{state}</div>"
                f"<div class='wgc act'><div class=acts>{x['acts']}</div></div></li>")
    return (f"<tr id='{x['rid']}'><td>{x['title']}</td>"
            f"<td class=qlib>{_e(r.get('instance') or '')}<div>{proto_pill(r.get('protocol'))}</div></td>"
            # V14: Why reads label over value on a phone on every row, short or long
            f"<td data-stk>{x['why']}</td><td{' class=bad' if r.get('error') else ''}>{state}</td>"
            f"<td class='act fx'><div class=acts>{x['acts']}</div></td></tr>")


def queue_outcome_html(x):
    """[what queue cleaning's removals of the last days brought, one paragraph] for About queue cleaning, or []"""
    x = x if isinstance(x, dict) else {}
    n, asked, brought, unknown = (_int(x.get(k)) for k in ("removed", "searched", "brought", "unknown"))
    if n <= 0:
        return []
    said = f"In the last {plural(_int(x.get('days')), 'day')} queue cleaning removed {plural(n, 'download')}. "
    if not asked:
        said += "None of them started a new search."
    else:
        said += (f"For {asked:,} of them Radarr or Sonarr was asked to search again: {brought:,} "
                 f"{'has' if brought == 1 else 'have'} a new file since")
        said += f", and {unknown:,} can't be told." if unknown else "."
    return [f"<p class=mut id=q-outcome>{_e(said)} A new search starts only when the release is blocklisted, so never for "
            "a Usenet download or a torrent that stays in the client (unless Remove Failed is known to be "
            "off for that download client in Radarr or Sonarr).</p>"]


def queue_season_count(rs):
    """(what a season's queue rows are counted as, their episodes " · S02E01–E06"): "episode" only when each is one
    episode and no two the same (S2-4: six downloads of one episode are six downloads), else "download" """
    eps = [file_episodes(r.get("release")) for r in rs]
    if not all(eps):
        return "download", ""
    each = [(e[0], k) for e in eps for k in e[1]]
    return ("episode" if len(set(each)) == len(each) == len(rs) else "download",
            _wanted_ep_span([dict(season=s, episode=k) for s, k in each]))


def queue_season_rows(xs, libs, on, at=None, paused=False, most=0):
    """1.1.5: one season's downloads in one state (xs as render_queue holds them) as one row: how many, why, the state
    in one line and where the torrents stay, once. Each download's own row and buttons are in the fold under it. The
    row has no Remove…: a removal is pressed on the download it removes. paused: queue cleaning removes nothing now.
    most: the most removals in a run"""
    r, n = xs[0]["r"], len(xs)
    lib, item, sn, kind = queue_season_key(xs[0])
    what, span = queue_season_count([x["r"] for x in xs])
    whys = list(dict.fromkeys(x["why"] for x in xs))
    why = whys[0] if len(whys) == 1 else (
        "".join(f"<div>{w}</div>" for w in dict.fromkeys(x["whys"] for x in xs)) if len({x["whys"] for x in xs}) < 3 else
        "Different reasons: each download says its own")
    lead = next((x["r"] for x in xs if x["r"].get("strikes")), r)       # the pill takes the strongest row's color
    states = {x["state"] or x["kept"].rstrip(".") for x in xs}
    keeps = list(dict.fromkeys(x["keptw"] for x in xs))
    once, usenet = len(keeps) == 1, all(x["r"].get("protocol") == "usenet" for x in xs)
    # PIC-22: only the queue record goes when each torrent is kept in its client, or it is Usenet (never deleted there):
    # "removed" is said for the rest alone
    leaves = "Sonarr" if once and keeps[0] or usenet else ""
    # 1.1.6 (S2-2): no time while removals are paused (the box above the list says why)
    only = all(x["r"].get("report_only") for x in xs)
    words = ("" if kind != "wait" else REMOVALS_PAUSED if paused and not only else
             strikes_left_words([x["r"] for x in xs], on, at, leaves, most))
    words = words or (states.pop() if len(states) == 1 else
                      {"error": "could not remove: each says why", "held": "held: each says why",
                       "wait": "waiting: each says how long"}.get(kind, "each says its state"))
    stay = sum(1 for x in xs if x["keptw"])
    # ("still in …" is the word once they are off the queue)
    kept = (re.sub(r"\Akept in ", "The torrents stay in ", keeps[0]) if once else
            f"{stay} of {n} kept in the download client: each says why")
    if only and kind in ("wait", "still"):
        kept = ""                             # nothing leaves the queue there, so nothing "stays" either
    elif usenet and kind == "wait":
        kept = "Their files stay in the download client"
    reason = keeps[0].partition(": ")[2] if once else ""        # said once, on the season's own row
    xs = [dict(x, title=queue_title_cell(x["r"], libs, episode_name(x["r"])), kept=x["kept"].replace(f": {reason}", "", 1) if reason else x["kept"])
          for x in xs]
    protos = "".join(proto_pill(p) for p in dict.fromkeys(x["r"].get("protocol") for x in xs))
    rid = row_id("qs", lib, item, sn, r.get("category"), kind)
    return (f"<tr id='{rid}' class='grp qgrp'><td>{title_link(f'{queue_name(r)} S{sn:02d}', lib, item, libs)}"
            f"<div class=mut>{plural(n, what)}{_e(span)}</div></td><td class=qlib>{_e(lib)}<div>{protos}</div></td>"
            f"<td data-stk>{why}</td><td data-label=Next data-stk colspan=2{' class=bad' if kind == 'error' else ''}>"
            f"{queue_state_html('; '.join(s for s in (words, kept) if s), lead, xs[0]['mark'])}</td></tr>"
            + season_fold([queue_row_html(x, True) for x in xs], 5, what,
                          "Remove… is on each one" if all("Remove" in x["acts"] for x in xs) else ""))


def queue_left_html(rows, hold=None):
    """1.3.0: Queue's Left behind: the torrents only a download client has, in the list's columns, by what they are"""
    out = []
    by_ = {g: [x for x in rows if qb_only_group(x) == g] for g in ("done", "unread", "fake", "left", "")}
    for g, what in (("done", QB_ONLY_DONE), ("unread", QB_ONLY_UNREAD), ("fake", QB_ONLY_FAKE), ("left", QB_ONLY_LEFT),
                    ("", QB_ONLY_LOST if all("took_off" in x for x in by_[""]) else QB_ONLY_OLD)):
        trs = []
        for x in by_[g][:100]:
            how = qb_left_words(x)
            trs.append(f"<tr><td>{rel_wbr(shown_release(x.get('name') or x.get('title')))}<div class='mut qwhere'>"
                       f"{_e(queue_where_words('qb_only', x))}</div></td>"
                       f"<td data-stk>{_e(queue_now_words({'qb': x}) or qb_state_words(x.get('state')))}"
                       + (sentence_lines(how + ".", "mut qwhere") if how else "") + "</td>"
                       f"<td data-stk>{_e(queue_left_next(x, hold)) if g != '' else 'Remove it in the download client if you do not want it'}.</td></tr>")
        if trs:
            out.append(f"<p class=mut>{_e(what)}.</p>" + fold_rows(
                ("queue", f"qb_{g or 'lost'}"), QUEUE_LEFT_COLS + "<tr><th>download</th><th>now</th><th>next</th></tr>", trs)
                + more_rows(len(by_[g]), 100))
    return fold_section("q-qb_only", "Left behind in the download client", "".join(out), count=len(rows))


QUEUE_GONE_MARKS = ("removed", "taken off")          # queue_mark's words for a row the page took off the queue


def queue_gone(r, marks=None):
    """is this row's download off the queue already (that check removed it, or this page did since)? Its row stays
    listed until the next check, but it is no longer counted as stalled, slow and so on (APPS-5)"""
    return r.get("removed") is True or queue_mark(r, marks).startswith(QUEUE_GONE_MARKS)


def queue_at_words(at, now=None):
    """when a check ran, after a verb: "at 13:53" today, else "yesterday 13:53" or "Dec 9 13:53" ("" unknown)"""
    d = local_dt(at)
    if not d:
        return ""
    now = local_dt(now) if now is not None else local_dt(time.time())
    return f" at {d:%H:%M}" if d.date() == now.date() else f" {short_when(d, now)}"


def queue_gone_words(rows, marks, at):
    """"8 were removed at 13:53." and "1 was taken off from this page since." for the rows queue_gone finds, or "" """
    gone = [r for r in rows if queue_gone(r, marks)]
    ran = sum(1 for r in gone if r.get("removed") is True)
    page_ = len(gone) - ran
    return " ".join(([f"{ran:,} {'was' if ran == 1 else 'were'} removed{queue_at_words(at)}."] if ran else [])
                    + ([f"{page_:,} {'was' if page_ == 1 else 'were'} taken off from this page since."] if page_ else []))


def queue_summary_html(rep, by, hold, paused, acts, filt=None, marks=None):
    """Queue's plain answer: how many downloads, how many in each group that needs a look (needs you first), the rest
    fine, and what queue cleaning does with them (reports, or removes). filt: the page's filters when one is on (an
    empty list then says nothing matches, never that the queue is empty). What was removed already (queue_gone) is said
    apart, never counted as stalled"""
    normal, delayed, idle, left = (len(rep.get(k) or []) for k in ("normal", "delayed", "idle", "qb_only"))
    gone = queue_gone_words([r for rs in by.values() for r in rs], marks, rep.get("at"))
    by = {c: [r for r in rs if not queue_gone(r, marks)] for c, rs in by.items()}
    parts = [(f"{len(rs)} need you" if len(rs) != 1 else "1 needs you") if c == "needs_you" else
             plural(len(rs), "torrent") + " in error" if c == "client_error" else f"{len(rs)} {queue_head(c).lower()}" for c, rs in by.items() if rs]
    if delayed:
        parts.append(f"{delayed} waiting on a delay profile")
    if idle:
        parts.append(f"{idle} not downloading now")
    total = sum(len(rs) for rs in by.values()) + normal + delayed + idle
    if not total and filt and not gone:
        none = nothing_matches(filt.get("q"), clear_url("/queue"), f" in {filt['lib']}" if filt.get("lib") else "")
        # a grab loop or one of the client's own torrents matches: no download in the queue does, and they are below
        below = any(rep.get(k) for k in ("grab_loops", "qb_only", "arr_only", "tracker_errors", "blocked_n"))
        return none.replace("Nothing matches", "No download in the queue matches", 1).replace(
            ". <a ", ". What does is listed below. <a ", 1) if below else none
    if not total and gone:
        return (f"<p class=pans><b{data_counts(downloads=0, delayed=0, normal=0, needs_you=0)}>Nothing "
                f"{'that matches ' if filt else ''}is left in the queue.</b> {_e(gone)}</p>")
    if not total:
        return queue_empty_card(rep.get("at"), loops=len(rep.get("grab_loops") or []))
    if not parts:
        lead = f"{plural(total, 'download')}, all downloading normally."
    else:
        lead = (f"{plural(total, 'download')}: {', '.join(parts)}"
                + (f", {normal} downloading normally" if normal else "") + ".")
    if _int(rep.get("not_listed")) > 0 and not filt:
        lead += f" {plural(_int(rep['not_listed']), 'more download')} with nothing wrong found {'is' if rep['not_listed'] == 1 else 'are'} not listed here."
    if left:
        lead += f" {left} more {'is' if left == 1 else 'are'} left behind in the download client."
    mode = ("Queue cleaning removes the flagged ones." if hold is None else
            "Queue cleaning is paused (why is below)." if paused else
            "Queue cleaning only reports: it removes nothing.")
    nxt = " Start with <a href='#q-needs_you'>Needs you</a>." if by.get("needs_you") else ""
    counts = data_counts(downloads=total, delayed=delayed, normal=normal,
                         **{c: len(rs) for c, rs in by.items() if rs or c == "needs_you"})
    return f"<p class=pans><b{counts}>{_e(lead)}</b> {_e(gone + ' ') if gone else ''}{mode}{nxt}</p>"


def queue_empty_card(at, loops=0):
    """an empty queue: one card, said once ("Nothing is downloading. Checked 4 min ago; problems show here."). loops:
    the grab loops the report still lists below the card (a title grabbed again and again), linked from it"""
    more = (f" <a href='#q-grab-loops'>{plural(loops, 'grab loop')} {'is' if loops == 1 else 'are'} listed below."
            "</a>" if loops else "")
    return all_clear("Nothing is downloading.", f"Checked {when_text(at) if at else 'just now'}. Problems show "
                     f"here.{more}", attrs=" id=q-empty")


def queue_head(cat):
    """a Queue group's heading"""
    return "Waiting to unpack" if cat == "unpacking" else "Torrent in error" if cat == "client_error" else str(cat).replace("_", " ").capitalize()


def delay_words(r):
    """a delayed download's state in words: held by the delay profile, and until when if the arr said"""
    st = str(r.get("status") or "")
    if st and st.lower() != "delay":
        return st
    until = local_dt(r.get("estimatedCompletionTime") or r.get("until"))
    return "held by the delay profile" + (f"; released {when_plain(iso(until))}" if until else "")


# queue_bulk_off's reason while no queue_clean block is saved (compared as a whole, never by a part of its words)
QUEUE_RULES_UNSAVED = ("its rules aren't saved yet: saving any one rule on Settings → Rules → Queue cleaning rules "
                       "turns it on")


def bulk_off_link(why):
    """the place that turns Remove the flagged downloads… on, after the reason it is off (queue_bulk_off's words)"""
    w = str(why or "")
    if "password" in w:
        return " · <a href='/settings?tab=login'>Set a page password</a>"
    if w == QUEUE_RULES_UNSAVED:
        return f" · <a href='{PRIVATE_TRACKERS_HREF}'>Queue cleaning rules</a>"
    return ""


def queue_trackers_banner(text):
    """the Queue page's private-trackers question while it is open (Service.private_trackers_note), else """""
    return (f"<section class=warn id=trackers><p>{_e(text)}</p><p><a class='btn small' href='"
            f"{PRIVATE_TRACKERS_HREF}'>List private trackers →</a> <a href='/setup'>or answer on Setup</a></p></section>"
            if text else "")


def not_upgrade_whys(rep):
    """the Queue page's "Why" lines for held "not an upgrade" downloads: [(library, reason)], one per library with
    a held one (its own reason from the report's not_upgrade_held), or [("", reason)] when every held library has
    the same reason or an older report has the one reason only. [] when nothing is held for it"""
    rows = [r for r in rep.get("rows") or [] if isinstance(r, dict)]
    per = rep.get("not_upgrade_held")
    if isinstance(per, dict):
        out = []
        for n, w in sorted(per.items(), key=lambda kv: str(kv[0])):
            if isinstance(w, str) and w and any(r.get("instance") == n and r.get("category") == "not_upgrade" and
                                                r.get("held") == w for r in rows):
                out.append((str(n), w))
        if len({w for _, w in out}) == 1:
            return [("", out[0][1])]          # one reason for every held library (verify, a crash): said once
        return out[:20]
    nu = rep.get("not_upgrade_hold")
    if isinstance(nu, str) and nu and any(r.get("held") for r in rows):
        return [("", nu)]
    return []


def queue_run_counts(rows):
    """what a queue check did, from its report's rows: {"removed", "failed", "waiting"} (A7)"""
    rows = [r for r in rows or [] if isinstance(r, dict)]
    return {"removed": sum(1 for r in rows if r.get("removed") is True),
            "failed": sum(1 for r in rows if r.get("error") and not r.get("removed")),
            "waiting": sum(1 for r in rows if r.get("waiting"))}


def queue_kept(rep):
    """1.2.6: {library: when its rows were read} for the libraries that didn't answer the last look (Check now)"""
    k = rep.get("kept") if isinstance(rep, dict) else None
    return {str(n): at for n, at in k.items() if local_dt(at)} if isinstance(k, dict) else {}


def queue_kept_html(rep):
    """which libraries' rows are older than the check they stand under, "" when none"""
    return "<br>".join(f"{_e(n)} didn't answer the last check. Its downloads here are from {when_text(at)}."
                       for n, at in sorted(queue_kept(rep).items()))


def queue_look_html(rep, back="/queue", when=True):
    """"Checked 12 min ago · Check now", and what a press does. when: False where the page says the time itself. All but
    the time is in the form, so a viewer sees only that"""
    return ("<div class='mut qlook'>" + (f"Checked {when_text(rep.get('at'))}" if when else "")
            + f"<form class=inline method=post action='{QUEUE_LOOK_POST}'>{' · ' if when else ''}"
              f"<input type=hidden name=back value='{_e(back)}'><button class=small>Check now</button> "
              "Only looks. Nothing is removed.</form></div>")


def queue_run_words(applied, n, look=False):
    """"That run removed none. 23 are waiting." from queue_run_counts: a run that was allowed to remove may well have
    removed nothing. look: Check now, which only reads"""
    if look:
        return "That check only looked: it removed nothing and gave no strike."
    if not applied:
        return "That run removed nothing."
    out = "That run removed " + (plural(n["removed"], "download") if n["removed"] else "none") + "."
    if n["failed"]:
        out += f" {n['failed']:,} couldn't be removed."
    if n["waiting"]:
        out += f" {n['waiting']:,} {'is' if n['waiting'] == 1 else 'are'} waiting."
    return out


QUEUE_OFF_WORDS = "Queue cleaning removes nothing now. Each group says what happens to it when removals are on."


# ---- 1.3.0: the Queue page is one list. Each download says what it does now, and what comes next with a time
QUEUE_GROUPS = (("needs", "Needs you"), ("stuck", "Stuck"), ("left", "Left behind"), ("downloading", "Downloading"),
                ("new", "Just added"))
QUEUE_GOING_ON = ("will_resolve", "unpacking", "early")      # nothing is stuck there: they stand under Downloading


QUEUE_REPORT_BAD = ("The last queue check can't be read", "Its report is damaged, so what is in the queue isn't known here. Queue "
                    "cleaning doesn't go by this file: its next run reads every queue again and makes a new one.")


def queue_group(cat):
    """the group of the Queue page's list that a category of the report stands in"""
    return "needs" if cat == "needs_you" else "downloading" if cat in QUEUE_GOING_ON else "stuck"


def queue_just_added(r, at, every=None):
    """a download that came in after the queue check before the report's own (at): nothing is known of it yet"""
    a, d = local_dt(r.get("added")), local_dt(at)
    return bool(a and d and (d - a).total_seconds() < 3600 * (every or 0.5))


def queue_due(r, nxt, every=None, at=None):
    """when queue cleaning takes this download off, by its job's own schedule: the first run with all its strikes and its
    hours. None: it can't be told. nxt: the job's next run. every: the hours between two"""
    if not nxt:
        return None
    more = 0 if r.get("act") else max(0, _int(r.get("strikes_need")) - _int(r.get("strikes")) - 1)
    first = local_dt(r.get("first_seen"))
    left = 0.0 if r.get("act") or not first or not isinstance(r.get("hours_need"), (int, float)) else \
        (first - nxt).total_seconds() / 3600 + r["hours_need"]
    if not every:
        return nxt if not more and left <= 0 else None
    hours = every * max(more, int(-(-left // every)) if left > 0 else 0)
    return nxt + datetime.timedelta(hours=hours) if hours < 24 * 3650 else None


def queue_about(d, now):
    """"about 17:44" today, else "about Jan 1" ("" when it isn't known)"""
    return "" if not d else f"about {d:%H:%M}" if d.date() == now.date() else f"about {d:%b} {d.day}"


def queue_now_words(r):
    """what the download does now, in its client's own words: "Stalled: nothing is coming in, 35%, no seeders" """
    qb = r.get("qb") if isinstance(r.get("qb"), dict) else {}
    if not qb.get("state"):
        return sentence({"downloading": "downloading", "queued": "queued", "paused": "paused", "warning": "the client reports a warning",
                         "failed": "failed", "downloadclientunavailable": "its download client doesn't answer"}.get(
            str(r.get("status") or ""), "state not known"))
    p = qb.get("progress")
    pct = f"{int(p * 100)}%" if isinstance(p, (int, float)) and not isinstance(p, bool) and 0 <= p <= 1 else ""
    seeds = qb_seeds_words(qb.get("num_seeds")) if qb.get("num_seeds") is not None else ""
    return sentence(", ".join(x for x in (qb_state_words(qb["state"]), pct, seeds) if x)) + (
        f" ({qb['client'][:60]})" if isinstance(qb.get("client"), str) else "")


# what saves a download that still waits, after its time
QUEUE_IF = {"stalled": " if nothing comes in", "metadata_stuck": " if nothing comes in", "slow": " if it is still slow"}


def queue_next_words(r, ctx):
    """what comes next for one download of the report, in one sentence with its time. ctx: {"hold": why queue cleaning removes
    nothing (None: it does), "nxt", "every", "at", "now", "sets", "app"}"""
    cat, sets, arr = str(r.get("category") or ""), ctx.get("sets") or {}, queue_app(r, ctx.get("libs"))
    ends = r["ends"] if isinstance(r.get("ends"), dict) and "client" in r["ends"] else None
    qb = r.get("qb") if isinstance(r.get("qb"), dict) else {}
    client = str(qb.get("client") or r.get("client") or "the download client")[:60]
    if not cat:
        nxt = queue_about(ctx.get("nxt"), ctx["now"])
        return f"Looked at in the next check{f', {nxt}' if nxt else ''}" if ctx.get("new") else "Nothing to do"
    if r.get("removed") is True:
        return f"Removed{queue_at_words(ctx.get('at'))}" + _queue_after(ends, r, client)
    if cat == "needs_you":
        return "Waits for you"
    if cat == "client_error":
        return f"Stays until you fix it in {client}"
    if r.get("report_only") or cat == "will_resolve" or cat == "early":
        return (f"Stays: {str(r['held'])[:200]}" if r.get("held") else
                "Stays in a Read only library: queue cleaning only reports here") if r.get("report_only") else \
            f"{arr} imports it once the title is known" if cat == "will_resolve" else "Stays: check the release yourself"
    if cat == "unpacking":
        return "Stays while it unpacks"
    hold = ctx.get("hold")
    paused = str(hold or "").startswith("removals paused")
    off = "" if hold is None else ". Removals are off"
    give = local_dt(r.get("give_up_at"))
    if r.get("stays") and (r.get("act") or r.get("waiting") or r.get("held")):
        return f"Stays in the queue until it finishes: its torrent has to stay in {client} ({queue_stays_words(r, sets)})"
    if paused and give and r.get("held"):
        return REMOVALS_PAUSED
    if give and r.get("held"):
        pct = str(r["held"]).split(",")[0]
        lim = f"{sets['never_above_percent']:g}%" if isinstance(sets.get("never_above_percent"), (int, float)) else "own"
        return (f"{'Removed' if hold is None else 'Would be removed'} {queue_about(give, ctx['now'])} if nothing comes in: "
                f"{pct}, over your {lim} limit{off}")
    if r.get("held"):
        return f"Stays for now: {re.sub(r'^ignored: ', 'ignored by ', str(r['held'])[:300])}"
    if not r.get("act") and not r.get("waiting"):
        return "Stays: removing this kind is off"
    if paused:
        return REMOVALS_PAUSED                       # 1.1.6 (S2-2): nothing is promised then, no time either
    if r.get("idle_need"):
        when = f"after {plural(_int(r['idle_need']), 'day')} without activity"
    else:
        when = queue_about(queue_due(r, ctx.get("nxt"), ctx.get("every"), ctx.get("at")), ctx["now"]) if hold is None else ""
        when = when or ("at the next check" if r.get("act") else strike_when(r, None, ctx.get("at")))
    gone = ends["client"] if ends else not (r.get("keep_in_client") or r.get("protocol") == "usenet" or queue_stays_words(r, sets))
    lead = ("Removed" if hold is None else "Would be removed") if gone else \
        ("Leaves" if hold is None else "Would leave") + f" {arr}'s queue"
    n, need = _int(r.get("strikes")), _int(r.get("strikes_need"))
    count = f". Strike {n} of {need}" if need and n < need and not r.get("act") else ""
    return (f"{lead} {when}" + (QUEUE_IF.get(cat, " if nothing changes") if r.get("waiting") else "")
            + _queue_after(ends, r, client, gone, sets) + count + off)


def _queue_after(ends, r, client, gone=None, sets=None):
    """what a removal does besides, as the end of its sentence"""
    if gone is None:
        gone = ends["client"] if ends else not r.get("keep_in_client")
    usenet = r.get("protocol") == "usenet"
    stay = "" if gone else f". Its files stay in {client}" if usenet else f" but stays in {client}" + (
        f": {queue_stays_words(r, sets)}" if queue_stays_words(r, sets) else "")
    if not ends:
        return stay
    after = "Blocklisted and searched again" if ends.get("search") else \
        "Blocklisted, not searched again" if ends.get("block") else "Not blocklisted, not searched again"
    return f"{stay}. {after}" + (f" ({r['no_research']})" if r.get("no_research") else "")


def queue_left_next(x, hold=None):
    """what comes next for a torrent only the client has: x["left"] is there while queue cleaning cleans those up itself"""
    where, left = str(x.get("client") or "the download client")[:60], x.get("left") if isinstance(x.get("left"), dict) else None
    arr = arr_word((x.get("took_off") or {}).get("instance")) if isinstance(x.get("took_off"), dict) else "Radarr/Sonarr"
    if left and left.get("removed"):
        return "Removed with its data. " + ("Blocklisted and searched again" if left.get("blocked") else
                                            f"Not blocklisted: {left.get('not_blocked') or 'not known why'}")
    if left and left.get("error"):
        return f"Could not be removed: {left['error']}"
    if left and left.get("act"):
        return "Removed at the next check, with its data" if hold is None else "Would be removed, with its data. Removals are off"
    if left and left.get("waiting"):
        n, need = _int(left.get("strikes")), _int(left.get("strikes_need"))
        return f"Queue cleaning removes it if it stays stalled ({queue_wait_words(left['waiting']) if n >= need else f'strike {n} of {need}'})"
    held = f". Queue cleaning leaves it there: {left['held']}" if left and left.get("held") else ""
    if x.get("left_kind") == "finished":
        return f"{arr} won't import it by itself: import it there, or remove it in {where}"
    return f"{arr} no longer waits for it. Remove it in {where} if you don't want it{held}"


def render_queue(rep, hold, cmd, bar="", import_cmd=None, libs=None, note="", err="", q=None, marks=None,
                 blocked=None, setup="", bulk_off="off", trackers="", extra="", cap=None, recheck=None, sched=None, bad=False):
    """hold: None when the service removes downloads, else why it doesn't (queue_apply_hold). import_cmd(instance,
    download id) -> the import-as check for a needs-you row, or None. q: the page's GET parameters (filters kept;
    sort=download|library&dir= sorts the rows within each category). setup: the download-client blocks to paste
    when none is in the config (the arrs' queues still show; the client checks need one). extra: the weekly reports'
    sections at the end (blocklist by reason, removals you might regret), already html. cap: qBittorrent's upload cap
    in KiB/s while it may be why torrents stall (Service.upload_cap_open). recheck: {a torrent client's name: its id} where
    its buttons are on (Service.recheck_clients): a torrent in error there gets Recheck…. sched: when queue cleaning runs next
    and the hours between two runs (Service.queue_check_times). 1.3.0: one list in five groups (QUEUE_GROUPS), show= one of them.
    bad: the last check's report is there but can't be read"""
    q = q or {}
    show = q.get("show") if q.get("show") in dict(QUEUE_GROUPS) else ""
    srt = q.get("sort") if q.get("sort") in QUEUE_SORTS else None
    d = "desc" if q.get("dir") == "desc" else "asc"

    def group_href(i, k, nd):
        """a group's fold (?open=) at its place, the filters kept: its chip, and its own headings (1.2.10)"""
        return page_url("/queue", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"), proto=q.get("proto"), sort=k,
                        dir=nd, open=i[2:]) + f"#{i}"
    rep = clean_report("queue", rep) if rep else None
    if not rep and bad:
        return page("Queue", queue_trackers_banner(trackers) + empty_state(*QUEUE_REPORT_BAD, "queue-clean", "/queue", setup) + extra)
    if not rep:
        return page("Queue", queue_trackers_banner(trackers) + empty_state(
            "No queue check yet", "Downloads that are stuck, failed or waiting for a manual import, and titles that "
            "keep grabbing the same release.", "queue-clean", "/queue", setup) + extra)
    acts = [r for r in rep["rows"] if r.get("act") and not queue_gone(r, marks)]
    applied = rep.get("applied") is True
    # the note says what the rows below show: a check that did read a client (since taken out of the config) still
    # shows that client's details until the next check
    read_client = bool((rep.get("qbit") or {}).get("configured")) or any(
        isinstance(r.get("qb"), dict) and r["qb"] for r in rep["rows"])
    no_client = ("No download client is set up here now. The rows below are from a check that still read one. The "
                 "next check only reads Radarr/Sonarr's queues, so stalled torrents, cross-seeds and SABnzbd's own "
                 "state won't show." if read_client else
                 "No download client is set up here. The queue and each download's state come from Radarr/Sonarr, "
                 "but stalled torrents, cross-seeds and SABnzbd's own state can't be read.")
    paused = bool(hold and hold.startswith("removals paused"))
    sched_a = f"<a class=nw href='{schedule_href('queue-clean')}'>Settings → Schedule</a>"
    first_line = no_client.split(". ")[0] + "."
    about = []                           # what queue cleaning does with them: one fold under the answer
    out = ([f"<p class=mut>{_e(first_line)} <a href='#q-setup'>Set one up ↓</a></p>"] if setup else []) + [
        stale_report_html("queue-clean", rep.get("at")), ""]
    about.append(
        f"<p class=mut>Checked {when_text(rep.get('at'))}. " +
           queue_run_words(applied, rep.get("run_counts") or queue_run_counts(rep["rows"]), rep.get("look") is True) +
           (f" Next runs: removals are on ({sched_a})." if hold is None else
            " Next runs: removals are paused (why is below)." if paused else
            # the answer above already says it only reports: here only where removals turn on
            f" Removals turn on under {sched_a}." if str(hold).startswith("report only") else
            f" Next runs: {_e(hold)} ({sched_a}).") + "</p>")
    answer_at = len(out) - 1
    out.append(bar)
    # 1.1.2 (overnight review 10): a row's button comes back with its group open (open=, queue_act_cell) and Remove…
    # lands on that group (queue_remove_landing): its result is said there, at the top of the group, not at the top
    # of the page out of view. Anything else (no group, or the group is empty now) says it here as before
    flash_cat = str(q.get("open") or "") if (note or err) and any(
        str(r.get("category") or "?") == str(q.get("open") or "") for r in rep["rows"]) else ""
    nxt, every = sched or (None, None)
    new = [r for r in rep.get("normal") or [] if queue_just_added(r, rep.get("at"), every)]
    fine = [r for r in rep.get("normal") or [] if r not in new]
    idle, delayed_, left_ = (rep.get(k) or [] for k in ("idle", "delayed", "qb_only"))
    if (note or err) and {"normal": fine, "idle": idle, "new": new}.get(str(q.get("open") or "")):
        flash_cat = q["open"]
    if (note or err) and not flash_cat:
        out.append(flash_html(note, err))
    if paused:
        # the way out, right here: the check to run, or the config backups when the config can't be read
        if "no passing config check" in hold:
            way = post_form("/jobs/run", {"job": "verify", "back": "/queue"}, "Check config now", "small pri")
        elif UPDATE_WAITING_RX.search(hold) or is_lossless_hold(hold):      # 1.1.6: this version's own changes; 1.2.7: a move
            way = (("" if PLAN_READY_FN() else post_form("/changes/plan", {}, "Run plan", "small pri") + " ")
                   + "<a class='btn small' href='/changes'>Changes to apply →</a>")
        elif hold == CHECK_STALE_HOLD:
            way = post_form("/jobs/run", {"job": "verify", "back": "/queue"}, "Check config now", "small pri")
        elif "last config check failed" in hold:
            way = "<a class='btn small' href='/system/logs?job=verify&amp;level=error'>Config check log →</a>"
        else:
            way = "<a class='btn small' href='/settings?tab=general#config-backups'>Config backups →</a>"
        amber = hold == CHECK_STALE_HOLD or UPDATE_WAITING_RX.search(hold) or is_lossless_hold(hold)     # a wait: nothing failed
        out.append(f"<section class={'warn' if amber else 'bad'}><p>{_e(paused_sentence(hold))}</p><p>{way}</p></section>")
    notes = []                           # (bad|warn, html): the page's notices, one line each in one box
    usenet_only = q.get("proto") == "usenet"
    if queue_kept(rep):
        notes.append(("warn", queue_kept_html(rep)))
    if trackers and not usenet_only:        # private trackers are about torrents: not on the Usenet-only view
        # the sentence, then its two ways on a row of their own (a phone never splits "or answer on Setup")
        notes.append(("warn", f"<b>Private trackers?</b> List them so their torrents keep seeding.<div class=btnrow>"
                              f"<a class='btn small' href='{PRIVATE_TRACKERS_HREF}'>List private trackers →</a> "
                              "<a href='/setup' class=nw>or answer on Setup</a></div><details class=hfold><summary>Why</summary><p class=mut>"
                              f"{_e(trackers)}</p></details>"))
    nu_why = not_upgrade_whys(rep)
    if nu_why:
        # code review 2 (new 1): why it holds (the last check for edits found some or didn't finish, or verify
        # hasn't passed on this config), not a rule the owner chose. Per library since 2026-12-19: one Why line
        # each, for the libraries whose "not an upgrade" downloads are held
        whys = "".join(f"Why{f' ({_e(n)})' if n else ''}: {_e(sentence(w).rstrip('.'))}.<br>" for n, w in nu_why)
        notes.append(("warn", "\"Not an upgrade\" downloads are held, not removed.<br>" + whys +
                              "Malware, fake, stalled and failed downloads are unaffected."))
    apply_on = hold is None
    qb = rep.get("qbit") or {}
    qctx = {"libs": libs, "hold": hold, "nxt": nxt, "every": every, "at": rep.get("at"), "now": local_dt(time.time()),
            "sets": rep.get("settings") if isinstance(rep.get("settings"), dict) else {}}
    if qb.get("configured") and not qb.get("ok"):
        why_ = plain_error(qb.get("why"))
        fix_ = error_words(qb.get("why"), "qbit").fix
        fix_ = f"<span class=fixline>{fix_}</span>" if fix_ else ""
        notes.append(("bad", f"qBittorrent was not read ({_e(why_)}): stall strikes are frozen and every torrent is "
                             f"kept in the client this run.{fix_} <a class='btn small' "
                             "href='/settings?tab=integrations&amp;open=qbit#int-qbit'>Test qBittorrent</a>"))
    elif qb.get("connection_status") in ("firewalled", "disconnected"):
        notes.append(("warn", f"qBittorrent is {_e(qb['connection_status'])}: stall strikes are frozen until it "
                              "connects. The next queue check unfreezes them by itself. Check the VPN and the forwarded "
                              "port. <a href='/apps#clients'>Apps → Download clients</a> shows its connection."))
    calm = ""
    n_stall = sum(1 for r in rep["rows"] if r.get("category") in ("stalled", "low_availability")
                  and str(r.get("protocol") or "torrent").lower() == "torrent" and not queue_gone(r, marks))
    if cap and n_stall:
        # LOOK-7: a note, as Apps has it, right above the torrents it is about
        calm = (f"<section class=note id=q-upcap><p><b>qBittorrent's upload is capped at {_int(cap):,} KiB/s.</b> That can be why torrents "
                              "stall: other peers send little to one that barely uploads. It may be on purpose.</p>"
                              "<div class=btnrow><a class='btn small' href='/apps#clients'>How to raise it →</a> "
                              + post_form("/fix/ignore", {"id": f"{UPLOAD_CAP_ID}{_int(cap)}", "days": "forever",
                                                          "back": "/queue"}, "It's on purpose", "small") + "</div></section>")
    # 1.2.1: the one cause that keeps every torrent, and its way out, once and not on every row
    for said, todo in sorted({untold_client_help(r.get("keep_in_client")) for r in rep["rows"]} - {("", "")}):
        inside, shut = said.startswith("It is in"), said.startswith(("A file or folder", "The files of another", "Other torrents' files"))
        share = "It may use the same files. " if said.startswith(("The files of another", "The file list of another")) else \
            "They may use the same files. " if said.startswith("Other torrents") else "Another torrent there may use the same files. "
        notes.append(("warn", f"<b>{'A torrent stays' if inside else 'Torrents stay'} in {'its' if inside else 'their'} client.</b> "
                              f"{_e(said)}. {'' if inside else share}{_e(todo)} "
                              + (f"<a class='btn small' href='{FOLDERS_HREF}'>Folders →</a>" if inside or shut else
                                 "<a class='btn small' href='/settings?tab=integrations'>Integrations →</a>")))
    if _int(rep.get("later")):
        # after the page's own removal no run takes the rest: its button is back once a check flags them again
        left = "not reached.</b> Press Check now, then remove the rest." if rep.get("by_hand") is True else "left for the next run.</b>"
        notes.append(("warn", f"<b>{plural(_int(rep['later']), 'removal')} {left} Before each of these, the "
                              "torrent folders are checked again, and a run stops after 5 minutes of that."))
    for x in _lst(rep.get("safety_stop")):
        notes.append(("bad", f"Safety stop, nothing removed: {_e(x)}. Check why so many downloads look bad (an "
                             "indexer or download client problem?) before raising the most removals per run in the "
                             f"<a href='{PRIVATE_TRACKERS_HREF}'>Queue cleaning rules</a>."))
    if notes:
        worst = "bad" if any(k == "bad" for k, _ in notes) else "warn"
        out.append(f"<section class='{worst} notices' id=trackers><ul>" + "".join(
            f"<li class=n-{k}><span class=sr>{'Problem' if k == 'bad' else 'Note'}: </span>{h}</li>"
            for k, h in notes) + "</ul></section>")
    cmd_tail = ""
    if not apply_on and acts and not bulk_off:
        # the button takes every flagged download, not only the ones a filter shows: its count is of them all
        n_acts = max(len(acts), _int(rep.get("flagged"))) if queue_filter_on(q) else len(acts)
        label = ("Remove the " + plural(n_acts, "flagged download") + "…" if n_acts <= QUEUE_BULK_MAX else
                 f"Remove the first {QUEUE_BULK_MAX} of {n_acts} flagged downloads…")
        btn = post_form(QUEUE_BULK_POST, {}, label, "danger")
        if rep.get("safety_stop"):
            btn = ("<details class=hfold><summary>The last check hit the safety stop: look at why first</summary>"
                   "<p class=mut>So many flagged downloads at once usually means an indexer or the download client is "
                   "the problem, not the downloads.</p>" + btn + "</details>")
        out.append("<section class=warn id=remove-flagged><p><b>" + plural(n_acts, "download") + " would be removed."
                   "</b>" + (" (All of them, not only the ones the filter shows.)" if n_acts > len(acts) else "") + " The button checks the queue again and lists each download before anything goes (at most "
                   f"{QUEUE_BULK_MAX} at a time).</p>" + btn + "</section>")
    elif not apply_on and acts:
        # one sentence per thing, and the command line after the rows (it is the last resort, not the first)
        # said once, in the About fold under the page's answer (the answer counts what would go)
        about.append("<p class=mut>" + plural(len(acts), "download") + " would be removed if removals were on.<br>"
                     "Until then, remove one with its own Remove… below.</p>")
        why = bulk_off if isinstance(bulk_off, str) and bulk_off != "off" else ""
        if why:
            # why there is no bulk button: the place named once, as a link, no config key as words
            about.append("<p class=mut>" + (
                # 1.F65: the defaults work, but bulk Remove needs one rule saved
                "To remove every flagged download in one press, save the <a href='" + PRIVATE_TRACKERS_HREF +
                "'>Queue cleaning rules</a> once (the defaults are fine): a Remove the flagged downloads… button "
                "then appears here." if why == QUEUE_RULES_UNSAVED else
                f"No Remove the flagged downloads… button: {_e(why)}{bulk_off_link(why)}.") + "</p>")
        cmd_tail = ("<details><summary>Command line</summary><p class=mut>On the server: it checks the queue again "
                    "first, so a download waiting on its last strike, or a new one, can go too. Run it without "
                    "<code>--apply</code> first to see the list as of now, and not while the service's own run is "
                    "going.</p>" + cmd_block(cmd) + "</details>")
    if rep["rows"]:
        # what a removal does to each kind, in the About fold; the protocol filter keeps only its own sentence
        use_ = ("Usenet downloads are only taken off the queue: their files stay in the download client and they are "
                "never blocklisted (a blocklisted download counts as failed, and Radarr/Sonarr's Remove Failed would delete "
                "it).")
        tor_ = ("Torrents are removed from the client with their files, unless another torrent shares those files (a "
                "cross-seed), their tracker is private or on your "
                f"<a href='{PRIVATE_TRACKERS_HREF}'>private trackers list</a>, they still owe seeding, or one of these "
                "can't be checked. A download's row says when its torrent stays.")
        about.append("<p class=mut>" + (use_ if usenet_only else tor_ if q.get("proto") == "torrent" else
                                                use_ + " " + tor_) + "</p>")
    about += queue_outcome_html(rep.get("removals"))
    by = queue_category_order(arrtool.QUEUE_CATEGORIES)
    for r in rep["rows"]:
        by.setdefault(str(r.get("category") or "?"), []).append(r)
    filt = q if queue_filter_on(q) else None
    bl_good = sum(len(v.get("stalled_good_tier") or []) for v in ((blocked or {}).get("instances") or {}).values()
                  if isinstance(v, dict))
    out[answer_at] = queue_summary_html(dict(rep, blocked_n=bl_good), by, hold, paused, acts, filt, marks) + (
        "<details class='hfold qabout'><summary>About queue cleaning</summary>" + "".join(about) + "</details>")
    out.insert(answer_at + 1, queue_look_html(rep, queue_back_base(q)))
    on = (rep.get("settings") if isinstance(rep.get("settings"), dict) else {}).get("categories")
    on = on if isinstance(on, dict) else {}
    left_n = {c: sum(1 for r in rs if not queue_gone(r, marks)) for c, rs in by.items()}      # APPS-5
    n_in = {g: sum(n for c, n in left_n.items() if queue_group(c) == g) for g, _ in QUEUE_GROUPS}
    n_in["left"] += len(left_)
    n_in["downloading"] += len(fine) + len(idle)
    n_in["new"] += len(new) + len(delayed_)
    lists = {g: [] for g, _ in QUEUE_GROUPS}         # each group's sections, in the list's order at the end
    for sid, rs, g in (("q-normal", fine, "downloading"), ("q-idle", idle, "downloading"), ("q-new", new, "new")):
        lists[g].append(render_queue_normal(rs, libs, q, open_=True, marks=marks, sid=sid, ctx=qctx,
                                            flash=flash_html(note, err) if flash_cat == sid[2:] else ""))
    jumps = [(i, t, len(rep.get(k) or []), False) for i, t, k in (
        # review 6 (F1-6): a grab loop is a title grabbed again and again, not a download in the queue now: its chip
        # says titles, so the chips never seem to add up to more downloads than the headline counts
        ("q-grab-loops", "Titles in a grab loop", "grab_loops"),
        # live review mobile-8: the client's own lists below have their chip too, so every section has its count up top
        ("q-tracker_errors", "Tracker errors", "tracker_errors"), ("q-arr_only", "In a queue only", "arr_only")) if rep.get(k)]
    # A15: the Blocklist report (folded, information only) has its chip too
    bl_n = sum(_int(v.get("count")) for v in (blocked.get("instances") or {}).values() if isinstance(v, dict)) \
        if isinstance(blocked, dict) and isinstance(blocked.get("instances"), dict) else 0
    if bl_n and "q-blrep" in (extra or ""):
        jumps.append(("q-blrep", "Blocklist", bl_n, False))
    if sum(1 for n in n_in.values() if n) > 1 or show:
        def pick(g):
            return page_url("/queue", q=q.get("q"), lib=q.get("lib"), kind=q.get("kind"), proto=q.get("proto"), sort=srt,
                            dir=d if srt else None, show=g)
        out.append("<div class=qjump role=navigation aria-label='Show'>" + "".join(
            f"<a href='{_e(pick(g))}' class='{'hot' if g in ('needs', 'stuck') and n else ''}{' cur' if (g or '') == show else ''}'"
            f"{' aria-current=true' if (g or '') == show else ''}>{_e(t)} <b>{n:,}</b></a>"
            for g, t, n in [(None, "All", sum(n_in.values()))] + [(g, t, n_in[g]) for g, t in QUEUE_GROUPS]) + "</div>")
    if jumps and not show:
        # a chip opens its report's fold below the list (?open=), the filters kept
        out.append("<div class=qjump role=navigation aria-label='Reports below the list'><span class=mut>Below the list:</span> " + "".join(
            f"<a href='{_e(group_href(i, srt, d if srt else None))}' class='{'hot' if hot else ''}'>{_e(t)} <b>{n}</b></a>" for i, t, n, hot in jumps)
            + "</div>")
    if not apply_on and any(rs and on.get(c) and not all(r.get("report_only") for r in rs) for c, rs in by.items()):
        out.append(f"<p class=mut>{QUEUE_OFF_WORDS}</p>")
    for cat, rows in by.items():
        if not rows or show and queue_group(cat) != show:
            continue
        sect = lists[queue_group(cat)]
        if calm and cat in ("stalled", "low_availability"):
            sect.append(calm)
            calm = ""
        bl, search, strikes, what = arrtool.QUEUE_CATEGORIES.get(cat, (False, False, False, "from another "
                                                                         "version of the tool"))
        bl = bl and arrtool.queue_blocklists(cat, rep.get("settings") if isinstance(rep.get("settings"), dict) else {})
        # what already says "never removed" / "no strikes": how only adds what to do
        how = ("Import… here, or decide in {0} (Activity → Queue)" if any(
            a.get("do") == "import" for r in rows for a in queue_acts(r, libs, marks)) else
            "Import by hand in {0}: Activity → Queue → Manual Import").format(" or ".join(sorted(
                {queue_app(r, libs) for r in rows}))) if cat == "needs_you" else \
            "Radarr/Sonarr imports it once the title is known" if cat == "will_resolve" else \
            "Check the release in {0}. Remove it there if it is a fake".format(" or ".join(a.capitalize() for a in sorted(
                {str((libs or {}).get(r.get("instance"), {}).get("app") or "") for r in rows} & {"radarr", "sonarr"})
                or ["radarr", "sonarr"])) if cat == "early" else \
            ("Open the torrent client to see what is wrong (usually a full disk or a folder it may not change) and fix that. Then "
             + ("press Recheck… here, or resume the torrent there" if any(queue_recheck_act(r, recheck, marks) for r in rows) else
                "resume or recheck the torrent there")) if cat == "client_error" else \
            REPORT_ONLY_WORDS.partition(": ")[2] + ". These downloads are in a Read only library, so none is removed" \
            if all(r.get("report_only") for r in rows) else \
            ("Until then queue cleaning never removes it. After a wait (24 hours by default, in the queue rules) it "
             "is checked like any other download. Remove… on a row is yours to press: Radarr/Sonarr then won't import it "
             "by itself") if cat == "unpacking" else \
            ("Removing this kind is off in the queue rules (Settings → Rules → Queue cleaning rules)"
             if not on.get(cat) else
             # review 5 (C8): a strike, what happens at the end and when it happens: three lines, no brackets.
             # Review 6 (F2 11): the condition first, never "it is removed" under a headline that says nothing is
             ("A strike is each check that still finds it wrong.\0" if strikes else "") +
             # 1.3.0 (F3-6): that nothing goes now is said once, above the groups (QUEUE_OFF_WORDS)
             ("Once its strikes run out, it is removed" if strikes else "It is removed") +
             # Radarr/Sonarr search again only for a download they blocklist
             (", blocklisted (torrents only)" if bl else ", not blocklisted, and no new search starts" if search else
              ", not blocklisted") + (" and searched again" if bl and search else "") +
             # a private, cross-seeded or still seeding torrent only leaves the queue (its row's "kept in …")
             (", unless its row says it is kept in the download client" if bl else "") + "."
             + ("\0In a Read only library queue cleaning only reports" if any(r.get("report_only") for r in rows) else ""))
        if srt:
            rows = sorted(rows, key=QUEUE_SORTS[srt], reverse=d == "desc")
        else:
            rows = sorted(rows, key=lambda r: queue_gone(r, marks))      # what is still there first (stable)
        head = queue_head(cat)
        # round 4 (D1, D3): the meaning's "; " clauses are sentences of their own, and Radarr/Sonarr, not "the arr"
        what_s = ". ".join(sentence(w) for w in re.sub(r"\bthe arr\b", "Radarr/Sonarr", what).split("; "))
        how_lines = [x for x in str(how).split("\0") if x]
        how_html = "".join(f"<span class=ln>{_e(sentence(x.rstrip('.')))}.</span>" for x in how_lines)
        intro = f"<p class=mut><span class=ln>{_e(what_s)}.</span>{how_html}</p>".replace(
            "→ Queue cleaning rules)", f"→ <a href='{PRIVATE_TRACKERS_HREF}'>Queue cleaning rules</a>)")
        gone_w = queue_gone_words(rows, marks, rep.get("at"))
        if gone_w:
            intro += f"<p class='mut qgone'>{_e(gone_w)} Rows already off the queue stay listed until the next check.</p>"
        if cat == "needs_you" and any(
                queue_import_withheld(r) and queue_app(r, libs) != "Lidarr" for r in rows):
            # review 3 (C21): why a Usenet download has no Import… is folded under the lead, not a seven-line block
            intro += ("<details class='hmore qusnet'><summary>Why a Usenet download has no Import…</summary>"
                      f"<p class=mut>{_e(sentence(QUEUE_USENET_NOIMPORT))}.</p></details>")
        def href(k, nd, i=f"q-{cat}"):
            return group_href(i, k, nd)
        thead = (QUEUE_COLS + "<tr>" + sort_th("download", "download", srt, d, href) +
                 sort_th("library", "library", srt, d, href)
                 + "<th>now</th><th>next</th><th class=act><span class=sr>Actions</span></th></tr>")
        xs = []
        for r in rows[:200]:
            mark = queue_mark(r, marks)
            stays = queue_stays_words(r, rep.get("settings"))
            # 2026-12-21: a removal that left the torrent in the client says so: "removed" alone read as gone from it
            state = mark if mark else ("removed from the queue only" if stays else "removed") if r.get("removed") else \
                f"could not remove: {r['error']}" if r.get("error") else \
                (QUEUE_ROW_PAUSED if paused else "will be removed" if applied or apply_on else "would be removed") if r.get("act") else ""
            # 1.3.0: what comes next, in one sentence with its time
            nxt_w = "" if mark or r.get("error") else queue_next_words(r, qctx)
            kept_w = ""
            if stays and not r.get("report_only"):        # a season's own line says it once for them all
                where = (r.get("qb") or {}).get("client") if isinstance(r.get("qb"), dict) else None
                where = where if isinstance(where, str) and where else r.get("client") \
                    if isinstance(r.get("client"), str) and r.get("client") else "the download client"
                kept_w = f"{'still' if r.get('removed') else 'kept'} in {where[:60]}: {stays}"
            tail = []
            if r.get("not_blocklisted") and not (isinstance(r.get("ends"), dict) and nxt_w):
                tail.append("not blocklisted" + ("" if r.get("keep_in_client") else " (kept in the client)"))
            notes = [str(r[k]) for k in ("junk_files", "score_gap", "unpack_waited") if r.get(k)]
            qbs = r.get("qb") if isinstance(r.get("qb"), dict) else {}
            now_w = queue_now_words(r) if qbs.get("state") else ""
            if qbs.get("state") and (qbs.get("availability") is not None or qbs.get("private")):
                notes.append(", ".join(([f"availability {availability_text(qbs['availability'])}"]       # not every client says it
                                        if qbs.get("availability") is not None else []) + (["private"] if qbs.get("private") else [])))
            # 1.0.9: each note its own small line under the why, never run on after the arr's words with " · "
            notes_html = "".join(f"<div class='mut qnote'>{_e(x)}</div>" for x in notes) + strike_restart_html(r)
            # the command line only where the row has no Import… button doing the same job, and never where Import…
            # was withheld as unsafe (a Usenet download whose arr may delete it after import)
            r_acts = queue_acts(r, libs, marks)
            again = queue_recheck_act(r, recheck, marks)
            no_title = queue_untitled(r, marks)
            no_imp = cat == "needs_you" and (bool(r_acts) or no_title) and \
                not any(a.get("do") == "import" for a in r_acts)
            ia = import_cmd(r.get("instance"), r.get("downloadId")) if import_cmd and cat == "needs_you" and \
                not no_title and not any(a.get("do") == "import" for a in r_acts) and not queue_import_withheld(r) else None
            ia_html = (f"<details><summary>Command line</summary><p class=mut>Imports it as the title Radarr/Sonarr "
                       f"matched, only when the match is the only problem. It shows the plan first, then add --apply.</p>"
                       f"<pre>{_e(ia)}</pre></details>") if ia else ""
            nimp = queue_noimport_note(r, libs) if no_imp or "edition" in r else ""
            if nimp:
                ia_html = f"<p class='mut qnoimp'>{nimp}</p>" + ia_html
            # a Needs you row: the plain why first (as To fix says it), the arr's own words kept under it
            plain_ = queue_reason_words(r.get("detail"), r.get("instance"), r.get("size"), any(
                a.get("do") == "import" for a in r_acts), queue_app(r, libs)) if cat == "needs_you" else ""
            said = str(r.get("detail") or "")
            sz = _QR_SIZE.search(said)
            if plain_ and sz and re.sub(r"\s", " ", sz.group(1)) in re.sub(r"\s", " ", plain_):
                # the plain words already give the size: the arr's own text without the appended "(the file is …)"
                said = re.sub(r"\s{2,}", " ", _QR_SIZE.sub("", said)).strip()
            # 1.0.6 L5: the Why cell starts with a capital, as every other row's (x265 keeps its small x)
            why_html = (f"{_e(plain_)}<div class='mut qsaid'>{_e(queue_app(r, libs))} says: "
                        f"{_e(said)}</div>" if plain_ and said else _e(why_case(r.get("detail") or "")))
            rid = queue_row_id(r)
            why_html = (f"<b class=qnow>{_e(now_w)}</b><div>{why_html}</div>" if now_w else why_html)
            xs.append({"r": r, "rid": rid, "mark": mark, "title": queue_title_cell(r, libs), "whys": why_html,
                       "why": why_html + notes_html + ia_html, "state": str(state), "kept": f"{nxt_w}." if nxt_w else "", "keptw": kept_w,
                       "tail": "; ".join(tail), "acts": (act_form(again, row_back(queue_back_base(dict(
                           q, open=cat if QUEUE_OPEN_RX.match(cat) else None)), rid)) if again else "") + queue_act_cell(r, libs, marks, rid, q)})
        trs = [queue_season_rows(g, libs, bool(applied or apply_on), rep.get("at"), paused,
                                 _int((rep.get("settings") or {}).get("max_removals"))) if len(g) > 1 else
               queue_row_html(g[0]) for g in season_groups(xs, queue_season_key)]
        # 1.3.0: one list, so every group is open (a long one still shows its first rows)
        sect.append(fold_section(f"q-{cat}", _e(head), (flash_html(note, err) if cat == flash_cat else "")
                                + intro + fold_rows(
            ("queue", cat), thead, trs)
            + more_rows(len(rows), 200, "Sort the table to bring others to the top."), count=left_n[cat]))
    if not rep["rows"] and not filt and (rep.get("normal") or rep.get("delayed") or rep.get("idle")):
        # (an empty queue is said once, by the answer's card above)
        moving = len(rep.get("normal") or [])
        out.append(all_clear("The queue is clean.", "Nothing stuck, stalled or suspicious"
                             + (f". {moving:,} downloading normally." if moving else ".")))
    if rep.get("delayed") and show in ("", "new"):
        intro = ("<p class=mut>Held back so a better release can turn up first. Grab now sends one to the download "
                 "client at once (as Radarr/Sonarr's own Grab now on the queue).<br>Queue cleaning never touches these.</p>")
        trs = []
        for r in rep["delayed"][:200]:
            mark = queue_mark(r, marks)
            rid = row_id("qd", r.get("instance"), r.get("downloadId") or r.get("title"))
            trs.append(f"<tr id='{rid}'><td>{queue_title_cell(r, libs)}</td>"
                       f"<td class=qlib>{_e(r.get('instance') or '')}<div>{proto_pill(r.get('protocol'))}</div></td><td>Not sent to the client yet</td>"
                       f"<td>{queue_state_html(mark or delay_words(r), r, mark)}</td><td class='act fx'><div class=acts>"
                       + queue_act_cell(r, libs, marks, rid) + "</div></td></tr>")
        lists["new"].append(fold_section("q-delayed", "Waiting on a delay profile", intro + fold_rows(
            ("queue", "delayed"), QUEUE_HEAD, trs)
            + more_rows(len(rep["delayed"]), 200), count=len(rep["delayed"])))
    if left_ and show in ("", "left"):
        lists["left"].append(queue_left_html(left_, hold))
    out += [x for g, _ in QUEUE_GROUPS if show in ("", g) for x in lists[g] if x]
    if show:                                   # the reports below the list belong to the whole of it
        if not n_in[show]:
            out.append(f"<p class=mut>Nothing here now. <a href='{_e(clear_url('/queue'))}'>Show all</a></p>")
        rep, extra, blocked = dict(rep, grab_loops=[], tracker_errors=[], arr_only=[]), "", None
    bl = []
    for n, v in ((blocked or {}).get("instances") or {}).items():
        for x in v.get("stalled_good_tier") or []:
            bl.append(dict(x, instance=n))
    if bl:
        trs, n_btn = [], 0
        for x in bl[:100]:
            n = str(x.get("instance") or "")
            btn = ""
            # 1.1.2 (S07-06): Unblock… comes back to its own row, the Queue as it was filtered and sorted
            bid = row_id("q-blk", n, _int(x.get("id")))
            if n in (libs or {}) and libs[n].get("app") in ("radarr", "sonarr") and _int(x.get("item")) > 0 and \
                    _int(x.get("id")) > 0:
                btn = act_form({"do": "unblock", "instance": n, "item": str(_int(x["item"])), "blk": str(_int(x["id"])),
                                "title": str(x.get("title") or x.get("release") or "")[:200], "label": "Unblock…"},
                               row_back(queue_back_base(q), bid))
                n_btn += 1
            else:
                # G1 S7: no title or entry id to send (an older report, a library not set up here): the arr's own page
                btn = "<span class=mut>in Radarr/Sonarr (Activity → Blocklist)</span>"
            trs.append(f"<tr id={bid}><td>{title_link(x.get('title') or '', n, x.get('item'), libs)}"
                       f"{queue_rel_html(x.get('release'))}</td><td>{_e(n)}</td><td>rank {_e(x.get('tier'))}, {'slow' if x.get('why') == 'slow' else 'stalled'}</td>"
                       f"<td>{_e(str(x.get('date') or '')[:10])}</td>"
                       f"<td class='act fx'><div class=acts>{btn}</div></td></tr>")
        # the sentence names Unblock… only where a row has it
        intro = (f"<p class=mut>From the last Blocklist report ({when_text((blocked or {}).get('at'))}): upper-rank releases "
                 "queue-clean removed only because the torrent stalled or was slow. "
                 + ("Unblock… shows the entry and asks. It can search again too.</p>" if n_btn else
                    "Unblock them in Radarr/Sonarr (Activity → Blocklist) if you want them tried again.</p>"))
        out.append(fold_section("q-blocklisted", "Good releases blocklisted as stalled or slow", intro + fold_rows(
            ("queue", "bl"), QUEUE_COLS + "<tr><th>release</th><th>library</th><th>why</th><th>blocklisted</th>"
                             "<th class=act><span class=sr>Actions</span></th></tr>", trs)
            + more_rows(len(bl), 100), count=len(bl)))
    if rep["grab_loops"]:
        mx = _int((rep.get("settings") if isinstance(rep.get("settings"), dict) else {}).get("grab_loop_max")) or 3
        trs, any_act = [], False
        hints_ = collections.Counter(str(x.get("hint")) for x in rep["grab_loops"][:100] if x.get("hint"))
        common = next((h for h, c in hints_.most_common(1) if c >= 2), "")
        common_html = ""
        for x in rep["grab_loops"][:100]:
            n = str(x.get("instance") or "")
            item = str(x.get("key") or "").split(":")[0]
            last_ = x.get("last") if isinstance(x.get("last"), dict) else {}
            why = "<br>".join(f"{_e(w)} ×{_int(c)}" + (f" <span class=mut>(last {_when(last_[w])})</span>"
                                                       if last_.get(w) else "") for w, c in x.get("why") or [])
            said = "".join(f"<div class=mut>{_e(x.get('app_name') or 'Radarr/Sonarr')} said: {_e(m)}</div>"
                           for m in x.get("said") or [])
            # 1.0.9: the next step is a Recommendation line (rec_line); when another tool may have taken the grabs
            # out (marked failed through the API, or gone with no failure recorded) it links Apps → Recommendations
            whys = [str(w[0]) for w in x.get("why") or [] if isinstance(w, (list, tuple)) and w]
            outside = any("by another tool or by hand" in w or w.startswith("left the queue with no import")
                          for w in whys) or "queue cleaner" in str(x.get("hint") or "")
            hint = rec_line(x.get("hint"), REC_APPS_HREF if outside else None) if x.get("hint") else ""
            if common and str(x.get("hint")) == common:
                common_html = common_html or hint.replace("<b>Recommendation:</b>",
                                                          "<b>Recommendation</b> (for the rows below):", 1)
                hint = ""
            # live review mobile-9: one release per list item, apart and marked, its name breaking at its dots (a
            # wrapped name read as two releases, and the stacked links were 4 px apart)
            rels = "".join(f"<li><a href='{_e(page_url('/explain', title=str(r)[:300], instance=n))}' "
                           f"title='how this release name scores'>{rel_wbr(str(r)[:160])}</a></li>"
                           for r in _strs(x.get("releases"))[:3])
            rels = f"<ul class=glrels>{rels}</ul>" if rels else ""
            acts = ""
            if n in (libs or {}) and (libs[n] or {}).get("app") == "radarr" and re.match(r"^[1-9]\d{0,8}\Z", item):
                acts = act_form({"do": "releases", "instance": n, "item": item, "title": str(x.get("title") or "")[:200],
                                 "label": "Interactive Search"}, "/queue#q-grab-loops")
            elif n in (libs or {}) and (libs[n] or {}).get("app") == "sonarr" and re.match(r"^[1-9]\d{0,8}\Z", item):
                # 1.3.0 (M7-3): the row's key holds the episodes' ids. One: its own search; several: their season's
                eps_ = re.findall(r"\d+", str(x.get("key") or "").partition(":")[2])
                sn_ = re.match(r"S(\d{1,4})", str(x.get("episodes") or ""))
                if len(eps_) == 1 and re.match(r"^[1-9]\d{0,8}\Z", eps_[0]):
                    acts = act_form({"do": "episode-releases", "instance": n, "item": item, "episode": eps_[0],
                                     "title": str(x.get("title") or "")[:200], "label": "Interactive Search"}, "/queue#q-grab-loops")
                else:
                    acts = (f"<a href='{_e(title_href(n, item) + (f'&season={int(sn_[1])}#season-{int(sn_[1])}' if sn_ else '#seasons'))}'>"
                            "Search it on its title page →</a>")
            any_act = any_act or bool(acts)
            # 1.1.2 (R22-05): the Actions cell only when some row has one (filled in below)
            ep = f"{_e(x['episodes'])} · " if x.get("episodes") else ""
            trs.append((f"<tr><td>{title_link(x.get('title'), n, item, libs)}<div class=mut>{ep}{_e(n)} · "
                        f"{plural(_int(x.get('grabs')), 'grab')}, {_int(x.get('imported'))} imported</div></td>"
                        f"<td>{why or '<span class=mut>unknown</span>'}{said}{hint}</td><td class='mut glrel'>{rels}</td>",
                        "<td class='act fx'><div class=acts>"
                        + (acts or "<span class=mut>search it in Radarr/Sonarr</span>")
                        + "</div></td>"))
        trs = [a_ + (b_ if any_act else "") + "</tr>" for a_, b_ in trs]
        # the column widths on the header cells (fold_rows may put the header in a tbody, where no colgroup goes)
        loop_head = ("<tr class=glhead><th class=gl-t>title</th><th class=gl-w>why</th><th class=gl-r>latest "
                     "releases</th>" + ("<th class='act gl-a'>Actions</th>" if any_act else "") + "</tr>")
        # live re-check core-13: one name for the section and its chip; the Recommendation the rows share is said
        # once above the table (common_hint), a row keeps only one of its own
        out.append(fold_section("q-grab-loops", "Titles in a grab loop", help_list(
            [Html("<b>Why</b> says what took each grab out of the queue, and what Radarr/Sonarr said while it waited."),
             f"After {mx} failed grabs (Queue cleaning rules), a removal no longer searches again.",
             "A title imported since (a season pack too) is left out.",
             # 1.1.2 live review (core-13): the list lives on To fix now, not on Upgrades
             Html(f"Titles that import and then keep being replaced are on <a href='/fix?area=loops'>To fix → "
                  f"{_e(LOOPS_NAME)}</a>.")],
            lead=f"Titles grabbed {mx} or more times in the last {_int((rep.get('settings') if isinstance(rep.get('settings'), dict) else {}).get('grab_loop_days')) or 7} "
                 "days without an import. These are not downloads in "
                 "the queue now, so the count at the top leaves them out.") + common_html + fold_rows(
            ("queue", "loops"), loop_head, trs) + more_rows(len(rep["grab_loops"]), 100), count=len(rep["grab_loops"])))
    for k, title, what in (("tracker_errors", "Tracker errors", "Every tracker of the torrent reports an error. If it "
                                                                "says unregistered, the tracker deleted it: remove it "
                                                                "in the download client and search again"),
                           ("arr_only", "In a queue only", "In an app queue, but the download client doesn't have it: remove "
                                                           "it from Radarr/Sonarr's queue (Remove… on its row above, or "
                                                           "Activity → Queue in Radarr/Sonarr)")):
        if rep.get(k):
            # live review mobile-16: qBittorrent's state in words ("metaDL" is "fetching its metadata")
            # live review core-11: one column, the name taking the width, where it is and what the client says on
            # one quiet line under it (a 190 px name column wrapped names to 5 lines beside 700 px of "metaDL")
            trs = [f"<tr><td>{rel_wbr(shown_release(x.get('name') or x.get('title')))}<div class='mut qwhere'>"
                   + " · ".join(_e(w) for w in (queue_where_words(k, x), x.get("message") or
                                                qb_state_words(x.get("state")) or x.get("downloadId")) if w)
                   + "</div></td></tr>" for x in rep[k][:100]]
            body_ = (f"<p class=mut>{_e(what)}. Nothing here is changed from this page.</p>"
                     + fold_rows(("queue", k), "<tr><th>download</th></tr>", trs) + more_rows(len(rep[k]), 100))
            out.append(fold_section(f"q-{k}", _e(title), body_, count=len(rep[k]), open_=q.get("open") == k))
    if setup:
        out.append(fold_section("q-setup", "Set up a download client", f"<p class=mut>{_e(no_client)}</p>{setup}",
                                open_=False))
    out.append(extra)
    out.append(cmd_tail)
    body = "".join(out)
    # a row button comes back to this list as filtered (its search, library, category and protocol kept)
    qbase = queue_back_base(q)
    if qbase != "/queue":
        body = body.replace("name=back value='/queue#", f"name=back value='{_e(qbase)}#")
    return page("Queue", body)




# ---------------------------------------------------------------- the Undo list (the owner's decision 13 of 2026-12-21)
# One page, newest first, of every undo the app offers: an Apply's and a Restore's Restore… (one library each), Undo
# this run… of a job's or a button's run journal, the Apps fix buttons' Undo… (Changed from this page), To fix's Undo…
# of a torrent client change and Move back… of a quarantine move, and the config backups' Roll back…. Each row says
# what it undoes and when, and its button is the existing one: it opens that undo's own confirm page, the same gate,
# cap, journal and checks as where it lives. Nothing here is a new write. A run with no undo says "No undo" plainly.
UNDO_LIST_PATH = "/undo"
UNDO_LIST_MAX = 300                # rows listed (newest first); the rest are counted
UNDO_JSTAMP_RX = re.compile(r"-(\d{8})(?:-(\d{6}))?\.jsonl\Z")
UNDO_BATCH_RX = re.compile(r"^[a-z]{2}(\d{14})")      # a To fix batch id: two letters, then its time


def undo_stamp_iso(name):
    """a journal's file name -> its time as ISO ("" when it has none)"""
    m = UNDO_JSTAMP_RX.search(str(name or ""))
    if not m:
        return ""
    d, t = m.group(1), m.group(2) or "000000"
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}T{t[:2]}:{t[2:4]}:{t[4:6]}"


def undo_batch_iso(b):
    m = UNDO_BATCH_RX.match(str(b or ""))
    if not m:
        return ""
    s = m.group(1)
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}T{s[8:10]}:{s[10:12]}:{s[12:14]}"


UNDO_APPLY_PICK_PATH = "/undo/apply"   # a GET (reads only): pick one library of an Apply; its form is Restore…'s own


def undo_apply_buttons(name, libs, protected=(), label="Undo this Apply", back=""):
    """an Apply's (or a Restore's) undo: Restore… of the backup it took first (the Restore gate's own form: its first
    press shows the dry run on its danger confirm). One library: that form. More (live review core-19, the owner's
    approval of 2026-12-21): one "Undo this Apply…" link to UNDO_APPLY_PICK_PATH, where the owner picks the library;
    the pick posts the same Restore… form, one library a run, as before. "" when the backup has no name"""
    if not BACKUP_DIR_RX.match(str(name or "")):
        return ""
    libs = [str(x) for x in libs or [] if arrtool.INSTANCE_NAME_RX.match(str(x))]
    if not libs:
        return ""
    if len(libs) == 1 or all(n in protected for n in libs):
        return restore_button(name, libs[0], protected, label=f"{label}…", back=back)
    return (f"<a class='btn sm undopick' href='{_e(page_url(UNDO_APPLY_PICK_PATH, backup=name))}'>{_e(label)}…</a> "
            f"<span class=mut>({len(libs)} libraries: you pick one)</span>")


def later_applies(backups, name, libs):
    """1.2.3 (F4-4): the Applies and Restores after the one that took this backup that changed one of these libraries,
    as (ISO time, is it an Apply's), oldest first: putting the backup back takes their changes there back too"""
    at, out = _stamp_iso(name), []
    for x in backups or []:
        got = undo_backup_libs(x) if isinstance(x, dict) else None
        if got and _stamp_iso(str(x.get("name"))) > at and set(got[0]) & set(libs) and x["detail"].get("changes") != 0:
            out.append((_stamp_iso(str(x["name"])), got[1]))
    return sorted(out)


def later_applies_words(later, where):
    """"Also takes back the 2 later Applies in radarr (Dec 20 21:05, Dec 21 03:00)."; "" when there is none"""
    if not later:
        return ""
    word = "Apply" if all(a for _t, a in later) else "Restore" if not any(a for _t, a in later) else "Apply or Restore"
    many = {"Apply": "Applies", "Restore": "Restores"}.get(word, "Applies and Restores")
    days = ", ".join(f"{_e(day_text(d))} {d:%H:%M}" for d in (local_dt(t) for t, _a in later[-5:]) if d)
    return (f"Also takes back {'the later ' + word if len(later) == 1 else f'the {len(later)} later {many}'} in "
            f"{_e(where)} ({'' if len(later) <= 5 else 'the last 5: '}{days}).")


def undo_backup_libs(x):
    """a pre-apply or pre-restore backup (Service.activity_backups' row) -> (its libraries the run changed, else every
    library it holds; is it an Apply's). None for any other backup or one with no run detail"""
    m = BACKUP_DIR_RX.match(str((x or {}).get("name") or ""))
    det = x.get("detail") if isinstance(x.get("detail"), dict) else None
    if not m or m.group("label") not in ("pre-apply", "pre-restore") or not det:
        return None
    held = [str(i) for i in x.get("instances") or []]
    names = [str(n) for n in det.get("libraries") or []]
    return [n for n in held if not names or n in names] or held, m.group("label") == "pre-apply"


def render_undo_apply_pick(backups, name, protected=()):
    """/undo/apply?backup=NAME: one Apply's (or Restore's) libraries, to pick the one to put back. Reads only; its form
    is Restore…'s own (backup, instance: no confirmed, no understood), so the next page is that library's dry run on
    Restore's danger confirm, with its tick box, cap (one library a run) and checks unchanged. -> (code, html)"""
    name = str(name or "")[:80]
    x = next((b for b in backups or [] if isinstance(b, dict) and b.get("name") == name), None) \
        if BACKUP_DIR_RX.match(name) else None
    got = undo_backup_libs(x) if x else None
    if not got:
        return 404, page("Undo", "<section class=empty><h2>That backup isn't listed</h2><p>It may have been "
                                 "removed, or it isn't one an Apply or a Restore took first. Nothing was changed. "
                                 f"<a href='{UNDO_LIST_PATH}'>Back to Undo</a></p></section>", h1="Undo this Apply")
    libs, apply_ = got
    libs = [n for n in libs if arrtool.INSTANCE_NAME_RX.match(n)]
    word = "Apply" if apply_ else "Restore"
    open_ = [n for n in libs if n not in protected]
    shut = [n for n in libs if n in protected]
    radios = "".join(f"<label class=upick><input type=radio name=instance value='{_e(n)}' required"
                     + (" checked" if len(open_) == 1 else "") + f"> {_e(n)}" + (f" <span class=mut>{w}</span>" if w else "") + "</label>"
                     for n in open_ for w in [later_applies_words(later_applies(backups, name, [n]), n)])
    body = [help_list([Html(f"This {word} changed {plural(len(libs), 'library', 'libraries')}. Each one is "
                            "put back on its own, from the backup taken just before it."),
                       Html("The next page shows the dry run for the library you pick: what goes back. Nothing "
                            "changes until you tick its box and press its red button there."),
                       Html("For another library, come back here and pick it.")])]
    sec = ["<section id=undo-pick><h2>Which library?</h2>"]
    if open_:
        sec.append(f"<form method=post action='{RESTORE_POST}'><input type=hidden name=backup value='{_e(name)}'>"
                   f"<input type=hidden name=back value='{UNDO_LIST_PATH}'><fieldset class=upicks><legend class=sr>Library</legend>{radios}</fieldset>"
                   "<p><button>Show what goes back…</button></p></form>")
    if shut:
        sec.append(f"<p class=mut>Read only, not put back from the page: {_e(', '.join(shut))}.</p>")
    sec.append(f"<p class=mut>Backup: <code>{_e(name)}</code> · <a href='/backups?show="
               f"{_e(urllib.parse.quote(name))}#b-{_e(urllib.parse.quote(name))}'>compare it on Backups →</a></p>"
               "</section>")
    return 200, page("Undo", "".join(body) + "".join(sec), h1=f"Undo this {word}",
                     doc_title=f"Undo this {word} · Undo")


# live review core-19: a run kind's words on the Undo list, under its name (what that run did, in plain words)
UNDO_RUN_HINTS = {
    "replace-label": "Files given a low score so the upgrade search replaces them (To fix → Let the upgrade search "
                     "replace…). Undo gives them their old label back.",
    "replace-real": "Files with a real release group given a low score so the upgrade search replaces them (To fix → "
                    "Let the upgrade search replace…). Undo gives them their old release group back.",
    "sweep": "Searches for better copies, and any release it grabbed.",
}


def search_undo_offer(path, qrep, now_ts=None):
    """an upgrade-search run's row on Undo: (offer the button, why not). Offered only when the last queue check (the
    queue report's "queued": every queued download by title and when it was added) holds a download of a title this
    run searched, added after that search and within the time arrtool ties a grab to it; a queue report that doesn't
    hold the run's library (an older report, a cut-off queue) can't tell, so the button shows and its dry run
    decides. Reads only local files: the journal and the queue report"""
    run = arrtool.search_run_summary(path) if path else None
    if not run or run.get("start") is None:
        return False, "its journal can't be read"
    now_ts = time.time() if now_ts is None else now_ts
    found = [s for s in run["searches"] if s.get("kind") in ("search", "grab")]
    if not found:
        return False, "it searched nothing (only refreshes, or nothing was sent)"
    if run["end"] < now_ts - arrtool.SEARCH_UNDO_MAX_DAYS * 86400:
        return False, (f"it is more than {arrtool.SEARCH_UNDO_MAX_DAYS} days old: what it started has long finished "
                       "or been replaced")
    q = qrep if isinstance(qrep, dict) else {}
    queued = q.get("queued") if isinstance(q.get("queued"), list) else None
    libs = set(q.get("queued_libs") or []) if isinstance(q.get("queued_libs"), list) else set()
    checked = arrtool._local_iso_ts(q.get("at")) if q.get("at") else None
    if queued is None or checked is None or checked < run["end"] or {s["instance"] for s in found} - libs:
        return True, ""                       # the last queue check can't tell: the dry run decides
    for x in queued:
        if not isinstance(x, dict) or x.get("instance") not in libs:
            continue
        added = arrtool.parse_utc(x.get("added")) if x.get("added") else None
        for s_ in found:
            if s_["instance"] != x["instance"] or not arrtool.search_hits(
                    s_, "sonarr" if x.get("seriesId") is not None else "radarr", x.get("movieId"), x.get("seriesId"),
                    x.get("season"), [e for e in x.get("episodes") or [] if isinstance(e, int)]):
                continue
            if added is None or s_["at"] - arrtool.SEARCH_UNDO_SKEW_SEC <= added <= s_["at"] + (
                    arrtool.SEARCH_UNDO_GRAB_SEC if s_["kind"] == "grab" else arrtool.SEARCH_UNDO_CAUSE_MIN * 60):
                return True, ""
    return False, "nothing it started is still downloading (as the queue was last checked)"


SEARCH_UNDO_GROUPS = (("files", "Removed with their files from the download client"),
                      ("kept", "Off the queue, the torrent stays in the download client"),
                      ("usenet", "Usenet: only off the queue, its files stay in the download client"))


def _search_undo_left(p):
    """the downloads the dry run leaves alone, each with why, grouped (finished ones first)"""
    parts = []
    for key, head in (("finished", "Finished, or not certain to be unfinished: left alone (Remove… on Queue takes it out)"),
                      ("imported", "Already imported: not touched"), ("gone", "Not in the queue any more"),
                      ("protected", "Read only library: not touched"),
                      ("untied", "Not tied to this run with certainty: left out"),
                      ("unread", "Couldn't be checked: nothing removed there")):
        rows = [x for x in p.get(key) or [] if isinstance(x, dict)][:50]
        if rows:
            parts.append(f"<h3>{_e(head)} · {len(rows)}</h3><ul class=mut>" + "".join(
                f"<li>{_e(x.get('instance'))}{': ' if x.get('instance') else ''}{_e(x.get('release'))}"
                + (f" <span class=mut>({_e(x.get('why'))})</span>" if x.get("why") else "") + "</li>"
                for x in rows) + "</ul>")
    return "".join(parts)


def render_search_undo_confirm(p):
    """Undo → Undo this search run…: each download that run started that is still in the queue (from arrtool's dry
    run), what its removal does to its files, the ones left alone and why, the cap and the undo (none). Red, with the
    one tick box; nothing else is ticked. The ids go back with the confirm, and arrtool checks each again"""
    rows = [x for x in p.get("remove") or [] if isinstance(x, dict)][:SEARCH_UNDO_MAX]
    name = str(p.get("journal") or "")
    left = _search_undo_left(p)
    when = journal_words(name)
    lost = _int(p.get("unlisted"))           # 1.2.8 (removes-1): said, never left out without a word
    if lost:
        left = (f"<p class=warn>{plural(lost, 'download')} of this run {'is' if lost == 1 else 'are'} still downloading, but "
                f"{'its id' if lost == 1 else 'their ids'} can't be used here, so {'it stays' if lost == 1 else 'they stay'}. "
                "Remove… on Queue takes a download out.</p>") + left
    if not rows:
        body = ("<h2>Nothing to take out of the queue</h2><p>" + ("" if lost else "None of the downloads this upgrade search run "
                f"({_e(when)}) started is still downloading, or none could be tied to it with certainty. ") + "Nothing was "
                "changed.</p>" + left)
        return render_confirm("Undo this search run", body, SEARCH_UNDO_PATH, {}, None, UNDO_LIST_PATH,
                              detail=f"<p>Run: <code>{_e(name)}</code></p>")
    groups = collections.OrderedDict((k, []) for k, _ in SEARCH_UNDO_GROUPS)
    for x in rows:
        g = "usenet" if x.get("protocol") != "torrent" else "files" if x.get("from_client") else "kept"
        files = {"files": "deleted with the torrent", "usenet": "kept"}.get(g) or \
            f"kept ({x.get('kept') or 'it stays in the client'})"
        groups[g].append(f"<tr><td><b>{_e(x.get('title'))}</b><div class='mut rel' title='{_e(x.get('release'))}'>"
                         f"{_e(x.get('release'))}</div></td><td>{_e(x.get('instance'))}</td>"
                         f"<td>{_e(x.get('client'))}</td><td>{_e(files)}</td></tr>")
    trs = []
    for g, head in SEARCH_UNDO_GROUPS:
        if groups[g]:
            trs.append(f"<h3>{_e(head)} · {len(groups[g])}</h3><table><tr><th>download</th><th>library</th>"
                       "<th>client</th><th>files</th></tr>" + "".join(groups[g]) + "</table>")
    n = len(rows)
    body = (f"<h2>Take these {plural(n, 'download')} out of the queue?</h2>"
            f"<p>{_e(when)} searched {plural(_int(p.get('searched')), 'title')}. Radarr/Sonarr's grab history ties "
            "each download below to one of those searches, and each is still downloading.</p>"
            "<p>Each is checked again right before its removal: one that finished or changed is skipped.</p>"
            + "".join(trs)
            + (f"<p class=warn>{_int(p['more'])} more are tied to this run: they are not on this list and stay for "
               f"now (at most {SEARCH_UNDO_MAX} per confirm). Press the button again afterwards.</p>"
               if _int(p.get("more")) else "") + left)
    inputs = "".join(f"<input type=hidden name=id value='{_e(x['id'])}'>" for x in rows) + \
        f"<input type=hidden name=n value='{n}'>"
    return render_confirm(
        "Undo this search run", body, SEARCH_UNDO_PATH, {"journal": name}, f"Remove {plural(n, 'download')}",
        UNDO_LIST_PATH, danger=True, check=SEARCH_UNDO_UNDERSTOOD, inputs=inputs,
        does="Each download listed leaves Radarr/Sonarr's queue now. A torrent leaves the client with its files "
             "unless the list says they are kept. A Usenet download only leaves the queue.",
        keeps="Usenet files, imported downloads, anything not tied to this run, and the blocklist: no release is "
              "blocklisted.",
        risk="Deleted torrent files are gone, and the searches themselves can't be taken back.",
        undo="none. Radarr/Sonarr searches for these titles again only if you ask it to (Search now) or at its own "
             "next search.",
        detail=f"<p>Run: <code>{_e(name)}</code>. Each removal is recorded in the Activity log (Upgrade search undo) "
               "first.</p>")


def config_note_words(note):
    """a config backup's note ("Before a save: Schedule, 1 change") as the Undo list says it: "Schedule settings saved
    (1 change)", "Settings changed by an Apply: Libraries (1 change)", "Settings rolled back (…)" """
    note = str(note or "")
    said = re.sub(r"^Before (?:a save|a roll back|an Apply)(?::\s*|\Z)", "", note)
    m = re.match(r"^(.+), (\d[\d,]* changes?)\Z", said)
    areas, n = (m.group(1), m.group(2)) if m else (said, "")
    head = ("Settings rolled back" if note.startswith("Before a roll back") else
            "Settings changed by an Apply" if note.startswith("Before an Apply") else "Settings saved")
    if areas == "no setting changed":
        return f"{head} (no setting changed)"
    if head == "Settings saved" and areas and "," not in areas and " and " not in areas:
        return f"{areas} settings saved" + (f" ({n})" if n else "")
    return head + (f": {areas}" if areas else "") + (f" ({n})" if n else "")


def undo_list_rows(svc, back=UNDO_LIST_PATH):
    """every undo the app offers, newest first: [{"at", "kind", "what", "undo" (html: the existing button or link, or
    "No undo: …"), "has" (bool: a button)}]. Reads only"""
    out = []
    cfg = svc.cfg or {}
    prot = {n for n, c in (cfg.get("instances") or {}).items() if isinstance(c, dict) and c.get("mode") == "protect"}
    # 1. Applies and Restores: Restore… of the backup each took first, a library at a time
    try:
        backups = svc.activity_backups()
    except Exception:                     # noqa: BLE001  an odd backup folder loses this part, never the page
        backups = []
    for x in backups:
        name = str(x.get("name") or "")
        got = undo_backup_libs(x)
        if not got:
            continue
        det = x["detail"]
        libs, apply_ = got
        names = [str(n) for n in det.get("libraries") or []]
        where = ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")
        what = (f"{'Apply' if apply_ else 'Restore'}: {plural(_int(det.get('changes')), 'change')}"
                + (f" in {where}" if where else ""))
        btn = undo_apply_buttons(name, libs, prot, "Undo this Apply" if apply_ else "Undo this Restore", back)
        open_ = [n for n in libs if n not in prot]
        also = later_applies_words(later_applies(backups, name, open_), open_[0] if len(open_) == 1 else "the library you pick")
        out.append({"at": _stamp_iso(name), "kind": "Apply" if apply_ else "Restore", "what": what,
                    "undo": (btn + f" <a class=nw href='/backups?show={_e(urllib.parse.quote(name))}#b-"
                             f"{_e(urllib.parse.quote(name))}'>its backup →</a>"
                             + (f" <span class='ln mut'>{also}</span>" if also else "")) if btn else
                    "<span class=mut>No undo: its backup holds no library.</span>", "has": bool(btn)})
    # 2. the jobs' and buttons' run journals (the page buttons' day files are the rows below, by press)
    try:
        jrows, files = journal_rows(svc.state_dir, 1000)
    except Exception:                     # noqa: BLE001
        jrows, files = [], []
    try:
        qrep = svc.report("queue")
    except Exception:                     # noqa: BLE001  no queue check: an upgrade search row's dry run decides
        qrep = None
    # a run's time is its last write, as the Activity log shows it (a long upgrade search finishes hours after its
    # file is named); the file name's time when no row has one
    last = {}
    for r in jrows:
        j, a = str(r.get("journal") or ""), str(r.get("at") or "")
        if a and local_dt(a) and a > last.get(j, ""):
            last[j] = a
    for f in files:
        name = str(f.get("journal") or "")
        if name.startswith("actions-"):
            continue
        btn = undo_button(name, back=back, path=f.get("path"))
        cmd = journal_undo(name, f.get("path"))
        sweep_run = bool(SWEEP_RUN_JOURNAL_RX.match(name))
        if sweep_run:
            # 1.1.2 (the owner's approval of 2026-12-21): Undo this search run… while a download it started is still
            # in the queue; its press opens the dry run on a red confirm (SEARCH_UNDO_PATH, a GET)
            offer, why_no = search_undo_offer(f.get("path"), qrep)
            btn = (f"<form class=inline method=get action='{SEARCH_UNDO_PATH}'><input type=hidden name=journal "
                   f"value='{_e(name)}'><button class='small danger'"
                   + ("" if PAGE_AUTH_FN() else f" disabled title='{_e(NOPASS_TIP_UNDO)}'")
                   + ">Undo this search run…</button></form>") if offer else ""
        if btn.startswith("<form"):
            cell, has = btn, True
        elif btn:
            cell, has = btn, False                 # "Nothing left to undo: …"
        elif cmd:
            cell, has = ("<span class=mut>Its undo runs on the server, a dry run first:</span>"
                         + undo_cmd(svc.cli_line(cmd), "add --apply to do it", HISTORY_CMD_FOLD)), False
        elif sweep_run:
            cell, has = (f"<span class=mut>No undo: {_e(why_no)}. A search can't be taken back.</span>"), False
        else:
            # 1.1.2 live review (core-19): "No undo: a download removed …", never "No undo: None: …"
            why_ = re.sub(r"^(?i:none)[:.]?\s*", "", journal_undo_words(name))
            cell, has = f"<span class=mut>No undo: {_e(why_)}</span>", False
        km = re.match(r"^([a-z0-9-]+?)-\d{8}", name)
        hint = UNDO_RUN_HINTS.get(km.group(1) if km else "")
        out.append({"at": last.get(name) or undo_stamp_iso(name), "kind": "Run", "what": journal_html(name)
                    + f" <span class=mut>({'at least ' * bool(f.get('more'))}{plural(_int(f.get('writes', f.get('rows'))), 'change')})</span>"
                    + (f"<span class='ln mut uhint'>{_e(hint)}</span>" if hint else ""),
                    "undo": cell, "has": has, "html": True})
    # 3. Apps → Changed from this page: each fix button's write with its Undo… (Stop checking's config backup too)
    try:
        recent = svc.fix_recent()
    except Exception:                     # noqa: BLE001
        recent = []
    for r in recent or []:
        if not isinstance(r, dict):
            continue
        has = isinstance(r.get("undo"), dict)
        out.append({"at": str(r.get("at") or ""), "kind": "Apps fix", "what": _fix_recent_what(r),
                    "undo": _fix_recent_cell(r, back) if has else
                    f"<span class=mut>No undo: {_e(r.get('why') or 'change it back in the app')}</span>",
                    "has": has, "html": True})
    # 4. To fix: a torrent client change from the page (Undo…) and a quarantine move (Move back…)
    try:
        items = svc.fix_items()
    except Exception:                     # noqa: BLE001
        items = []
    for i in items:
        for a in i.get("acts") or []:
            if not isinstance(a, dict) or a.get("do") not in ("qbit-undo", "quarantine-undo"):
                continue
            q = a["do"] == "quarantine-undo"
            out.append({"at": undo_batch_iso(a.get("target")), "kind": "Quarantine" if q else "Torrents",
                        "what": _e(f"{i.get('what') or ''}: {i.get('detail') or ''}".strip(": ")),
                        "undo": act_form(a, back, "small"), "has": True, "html": True})
    # 5. the config: each backup a Settings save kept, with Roll back… (it puts back the config before that save)
    staged = bool(svc.pending_edits())
    try:
        cb = svc.config_backup_rows()
    except Exception:                     # noqa: BLE001
        cb = []
    for r in cb:
        btn = ("<button disabled title='Off while Changes holds staged edits'>Roll back…</button>" if staged else
               post_form(ROLLBACK_POST, {"backup": r["name"], "back": back}, "Roll back…", "small"))
        out.append({"at": str(r.get("at") or ""), "kind": "Config save",
                    # core-19: "Schedule settings saved (1 change)", never "Settings save: Before a save: …"
                    "what": _e(config_note_words(r.get("summary"))),
                    "undo": btn + " <span class=mut>puts back the config from before this save (later saves "
                                  "go too)</span>", "has": not staged, "html": True})
    out.sort(key=lambda r: str(r.get("at") or ""), reverse=True)
    return out


# live review core-19: the Undo list's Type filter (a GET; reads only): its key, its words, which rows it keeps
UNDO_TYPES = (("button", "With a button", lambda r: r.get("has")),
              ("apply", "Applies and restores", lambda r: r.get("kind") in ("Apply", "Restore")),
              ("run", "Job runs", lambda r: r.get("kind") == "Run"),
              ("fix", "Apps fixes", lambda r: r.get("kind") == "Apps fix"),
              ("files", "Torrents and quarantine", lambda r: r.get("kind") in ("Torrents", "Quarantine")),
              ("config", "Config saves", lambda r: r.get("kind") == "Config save"))
UNDO_TYPE_RX = re.compile(r"^(?:button|apply|run|fix|files|config)\Z")


def undo_type_bar(rows, cur):
    """the Type filter's pills: All and each type that has rows, with its count; the one shown marked"""
    pills = [("", "All", len(rows))] + [(k, w, sum(1 for r in rows if f(r))) for k, w, f in UNDO_TYPES]
    return ("<div class='qf sub undotype' role=navigation aria-label='Type'><span class=mut>Type:</span>"
            + "".join(f"<a href='{_e(page_url(UNDO_LIST_PATH, type=k or None))}'"
                      + (" aria-current=page" if k == cur else "") + f">{_e(w)} <b>{n:,}</b></a>"
                      for k, w, n in pills if n or k == cur) + "</div>")


def render_undo_list(rows, now=None, kind=""):
    """/undo: every undo in one list, newest first; each row its existing button (its own confirm page) or "No
    undo" said plainly. kind: the Type filter's key (UNDO_TYPES; anything else shows all)"""
    rows = [r for r in rows or [] if isinstance(r, dict)]
    kind = kind if isinstance(kind, str) and UNDO_TYPE_RX.match(kind) else ""
    bar = undo_type_bar(rows, kind) if rows else ""
    if kind:
        keep = next(f for k, _, f in UNDO_TYPES if k == kind)
        rows = [r for r in rows if keep(r)]
    out = [help_list([Html("Each button is the one on the undo's own page, with its own confirm page. Nothing "
                           "changes from this list itself."),
                      Html("Page buttons such as Search now, Grab and Remove… have no undo: each one's confirm page "
                           "says so. <a href='/activity'>The Activity log</a> lists everything this tool did.")])]
    out.append(bar)
    if not rows and kind:
        out.append(f"<section class=empty><h2>None of this type</h2><p><a href='{UNDO_LIST_PATH}'>Show every "
                   "undo</a></p></section>")
        return page("Undo", "".join(out))
    if not rows:
        out.append("<section class=empty><h2>Nothing to undo</h2><p>No Apply with a backup, no run, no fix button "
                   "and no config save to put back yet.</p></section>")
        return page("Undo", "".join(out))
    shown = rows[:UNDO_LIST_MAX]
    trs = []
    for r in shown:
        at = str(r.get("at") or "")
        when = when_text(at, now, zone=True) if local_dt(at) else "<span class=mut>-</span>"
        what = r["what"] if r.get("html") else _e(r["what"])
        trs.append(f"<tr class='{'uhas' if r.get('has') else 'unone'}'><td class=nw>{when}</td>"
                   f"<td>{_e(r.get('kind'))}</td><td>{what}</td><td>{r['undo']}</td></tr>")
    out.append("<section id=undo-list><table><tr><th>when</th><th>type</th><th>what happened</th><th>undo</th></tr>"
               + "".join(trs) + "</table>"
               + (f"<p class=mut>{plural(len(rows) - len(shown), 'older row')} not listed.</p>"
                  if len(rows) > len(shown) else "") + "</section>")
    return page("Undo", "".join(out))
