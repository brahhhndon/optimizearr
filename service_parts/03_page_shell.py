# ================================================================= status page
# its stylesheet, CSS, is ui/css/*.css: load_css (after NAV, below) reads it


# bidi controls (embeddings, overrides, isolates, marks): a release name from an indexer could carry U+202E and show
# "…1080p.‮vkm.exe" as "…1080p.exe.mkv". On the page each shows as a visible marker, never acts.
BIDI_MARKS = {c: f"\u27e8U+{c:04X}\u27e9" for c in (0x200E, 0x200F, 0x061C, *range(0x202A, 0x202F),
                                                    *range(0x2066, 0x206A))}
# 1.1.6 (C5-1): a byte of a file name that isn't UTF-8 (Python keeps it as a lone surrogate, which no page can send):
# shown as a visible marker too
LONE_MARKS = {c: f"\u27e8{c - 0xDC00:02X}\u27e9" if 0xDC80 <= c <= 0xDCFF else f"\u27e8U+{c:04X}\u27e9"
              for c in range(0xD800, 0xE000)}
SHOWN_MARKS = {**BIDI_MARKS, **LONE_MARKS}


def _e(x):
    # (G1 B2) a list of reasons reads as one sentence ("a; b"), never as a Python list on the page
    if isinstance(x, (list, tuple)):
        x = "; ".join(str(i) for i in x if i not in (None, ""))
    # an address shows without a login typed into it, so saving its card in Settings takes the login out
    return html.escape(arrtool.without_url_logins("" if x is None else str(x)).translate(SHOWN_MARKS))


def split_top_semis(text):
    """arrtool's "a; b; c" facts as a list ["a", "b", "c"]: split on "; " outside brackets only, so one fact's own
    words in brackets stay with it ("12 titles (audio is fre; wanted English)" is one part, its "; " read ", ").
    A "(" with no ")" after it (a text cut at N characters) is no bracket, so the joins after it still split.
    Empty parts (a leading or trailing "; ") are dropped. The one rule for semi_lines, _semi_sentences and
    job_result_html (code review 2, items 4-5); display only, the saved summary keeps its "; " """
    t = str(text or "")
    # the brackets that close: a "(" whose ")" never comes does not count
    inside, stack = [0] * (len(t) + 1), []
    for i, c in enumerate(t):
        if c == "(":
            stack.append(i)
        elif c == ")" and stack:
            inside[stack.pop()] += 1
            inside[i + 1] -= 1
    depth, parts, cur, i = 0, [], [], 0
    while i < len(t):
        depth += inside[i]
        if t.startswith("; ", i):
            if depth:
                cur.append(", ")
            else:
                parts.append("".join(cur))
                cur = []
            i += 2
            continue
        cur.append(t[i])
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


# a library's or an app's own name keeps its case at the start of a sentence: one followed by a colon
# ("binhex-radarr: 48 …"), an app's ("sonarr kept 5") or a dashed library name ("radarr-4k")
_KEEP_CASE_RX = re.compile(r"[A-Za-z0-9_.-]+:|(?:radarr|sonarr|lidarr|readarr|whisparr)\b|[a-z]+[-_][\w-]+\b")


def sentence_case_part(p):
    """a fact's first letter a capital when it starts with a word ("2 stalls" and "radarr-4k: …" stay as they are)"""
    return p[0].upper() + p[1:] if re.match(r"[a-z]{2,}\b|[a-z] ", p) and not _KEEP_CASE_RX.match(p) else p


def semi_lines(x):
    """text a report joins with "; " (the short facts of one item, kept as one field for search, export and the
    parsers), shown one fact a line: each part escaped, the parts joined with <br> (review 5: no "; " walls). Inside
    brackets a "; " is one fact's own words ("(audio is fre; wanted English)"): it reads ", " there, on one line.
    The split is on the raw text (split_top_semis), so an escaped character's ";" ("-&gt; 800") is never a join"""
    return "<br>".join(_e(p) for p in split_top_semis(list_text(x)))


def data_counts(**counts):
    """the counts a sentence says, as data-count-* attributes on its element (" data-count-needs-you='3'"): what
    tools/numbers_table.py reads to compare the same count across pages, so it never parses the words. Underscores
    in a name become dashes; a value that is not a whole number is left out"""
    out = []
    for k, v in counts.items():
        # code review 2 (6): an int (never a bool) or a digit string only; int() would make 2.7 a 2 and True a 1
        if isinstance(v, str) and re.fullmatch(r"\s*\d+\s*", v):
            n = int(v)
        elif isinstance(v, int) and not isinstance(v, bool):
            n = v
        else:
            continue
        out.append(f" data-count-{_e(str(k).replace('_', '-'))}='{_e(n)}'")
    return "".join(out)


def list_text(v):
    """a value as plain text, a list of them joined with "; " (never a Python list's brackets and quotes)"""
    if isinstance(v, (list, tuple)):
        return "; ".join(str(i) for i in v if i not in (None, ""))
    return str(v or "")


def why_sentence(v):
    """a reason, or a list of them, each its own sentence: "Why: The video was encoded with x265. TAoE is an x265
    encoder." ("" when there is none)"""
    if isinstance(v, (list, tuple)):
        v = ". ".join((lambda s: s[:1].upper() + s[1:])(str(i).strip().rstrip("."))
                      for i in v if str(i or "").strip())
    v = str(v or "").strip().rstrip(".")
    return f"Why: {v[:1].upper() + v[1:]}." if v else ""


class Html(str):
    """a fragment the caller has already built safely (every value in it through _e): the help helpers keep it as is,
    and escape anything else"""


# a link to one job on Settings → Schedule: open= unfolds the group that holds its row (the tab checks it against
# the jobs, SCHEDULE_OPEN_RX) and the fragment scrolls to it; a name that isn't a job gets the tab alone.
# schedule_url is the raw address (for a value escaped where it is written); schedule_href is it escaped for HTML
SCHEDULE_OPEN_RX = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")


def schedule_job_known(job):
    return isinstance(job, str) and bool(SCHEDULE_OPEN_RX.match(job)) and (job == "sweep" or job in JOB_ORDER)


def schedule_url(job):
    if not schedule_job_known(job):
        return "/settings?tab=schedule"
    return f"/settings?tab=schedule&open={job}#job-{job}"


def schedule_href(job):
    return _e(schedule_url(job))


def _help_h(x):
    return x if isinstance(x, Html) else _e(x)


def help_line(text):
    """a one-line hint beside or under a form field: plain text is escaped, an Html fragment kept"""
    return f"<span class=fhelp>{_help_h(text)}</span>" if text else ""


FIELD_HELP_SHORT = 100     # characters: a field's help up to this stays inline under it; a longer one folds behind "?"
_TAG_RX = re.compile(r"<[^>]{0,500}>")


def field_help(text, block=False):
    """a field's help (1.0.7): short, inline under the field as help_line; long, a "?" beside the field that opens
    the same words in place (a <details>, no JavaScript). block: for a tick box's row or a table cell (a <div>, not a
    <span> inside the field's label)"""
    if not text:
        return ""
    plain = html.unescape(_TAG_RX.sub("", str(text))) if isinstance(text, Html) else str(text)
    if len(plain) <= FIELD_HELP_SHORT:
        return f"<div class=fhelp>{_help_h(text)}</div>" if block else help_line(text)
    # the summary's words for a screen reader are "help" (a label holding it adds them to the field's name)
    return (f"<details class='fq{' fqb' if block else ''}'><summary title='What this means'><span aria-hidden=true>?"
            f"</span><span class=sr>help</span></summary><span class=fhelp>{_help_h(text)}</span></details>")


def help_list(points, more=None, lead=None):
    """help text that stays readable: an optional lead sentence, then one point per line (the main point first), and
    the long tail folded under More. points, more: lists of plain text (escaped) or Html; lead: the same"""
    pts = [p for p in points or () if p]
    tail = [p for p in more or () if p]
    out = f"<p class=help>{_help_h(lead)}</p>" if lead else ""
    if pts:
        out += "<ul class=help>" + "".join(f"<li>{_help_h(p)}</li>" for p in pts) + "</ul>"
    if tail:
        out += ("<details class=hmore><summary>More about this</summary><ul class=help>" +
                "".join(f"<li>{_help_h(p)}</li>" for p in tail) + "</ul></details>")
    return out


# a job's run that only listed what it would do: "report only" (Help's word; "dry run" is said only beside a command),
# linked to its Help entry
REPORT_ONLY_PILL = "<a class='pill p-mut' href='/help#report-only'>report only</a>"


def guard_pill(state):
    """a safety check's state as a pill: ok green, wait amber, error red, n/a gray (a word in a pill, never color
    alone)"""
    # "says wait": this check is why the upgrade search waits now; "couldn't check": the reading failed (the row's
    # detail says why), not that the check said no
    word = {"ok": "OK", "wait": "says wait", "n/a": "not used here", "error": "couldn't check"}.get(state,
                                                                                               str(state or "?"))
    pc = {"ok": "p-ok", "wait": "p-find", "error": "p-bad"}.get(state, "p-mut")
    return f"<span class='pill {pc}'>{_e(word)}</span>"


def _cls(state):
    return {"ok": "ok", "wait": "warn", "n/a": "mut", "running": "ok", "waiting": "warn", "error": "bad",
            "stopping": "warn", "paused": "warn"}.get(state, "")


OVERLAY_VARIANTS = ("Keep", "Efficient")
OVERLAY_ID = {"sonarr": "tvdbId", "radarr": "tmdbId"}
PENDING_FILES = ("rank-moves.json", "instances.json", "overlay.json")
CONVERT_OTHER_MAX = 100          # the old copy's differences no single move makes, listed in the convert edit


def _same_json(a, b):
    """equal as JSON, whatever the key order"""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


PROFILE_KEYS = ("quality_profiles", "delay_profiles", "release_profiles", "quality_sizes")
PROFILE_LABEL = {"quality_profiles": "quality profile", "quality_sizes": "quality size",
                 "delay_profiles": "delay profile",
                 "release_profiles": "release profile", "thresholds": "score thresholds"}
# 1.1.2 (owner decision 3, 2026-12-21): a library's score thresholds (instances.json `thresholds`: the minimum, the
# upgrade-until score and the upgrade step every profile it scores gets) are staged from Profiles (and the Ladder) as a
# profile edit of their own section; not in PROFILE_KEYS (the quality, delay and release comparison never lists them)
THRESHOLD_SECTION = "thresholds"
# (the arr's and the config's key, the form's field, the page's words), in the order the page shows them
THRESHOLD_FIELDS = (("minFormatScore", "min_score", "Min score"),
                    ("cutoffFormatScore", "until_score", "Upgrade until score"),
                    ("minUpgradeFormatScore", "min_upgrade", "Min upgrade step"))
THRESHOLD_KEYS = tuple(k for k, _f, _w in THRESHOLD_FIELDS)
THRESHOLD_LABEL = {k: w for k, _f, w in THRESHOLD_FIELDS}
# the range the page takes: any score a format can reach (an override is -20000 to 20000, plus every bonus) for the
# minimum and the until score; the step at least 1, as Radarr and Sonarr require
THRESHOLD_RANGE = {"minFormatScore": (-100000, 100000), "cutoffFormatScore": (-100000, 100000),
                   "minUpgradeFormatScore": (1, 100000)}


def _profile_merged(old, val):
    """1.1.2 (R08-1): a staged profile value laid over the entry the config (or an earlier staged edit) has, key by
    key: a field the edit leaves out keeps its value ("blank fields are left as they are"). Only Stop managing (value
    None) takes the entry out"""
    if not isinstance(old, dict) or not isinstance(val, dict):
        return val
    out = collections.OrderedDict(old)
    out.update(val)
    return out


def _profile_same(sec, x, match):
    """is entry x of a list section (delay or release profiles) the one an edit names? A delay profile by its tags
    (lowercased, sorted), a release profile by its name"""
    if not isinstance(x, dict):
        return False
    if sec == "delay_profiles":
        return sorted(str(t).strip().lower() for t in x.get("tags") or []) == \
            sorted(str(t).strip().lower() for t in match or [])
    return x.get("name") == match


def profile_entry(ic, sec, match):
    """the entry one library config has for a profile edit's section and match (a copy), or None"""
    ic = ic if isinstance(ic, dict) else {}
    if sec == THRESHOLD_SECTION:
        th = ic.get("thresholds")
        got = {k: th[k] for k in THRESHOLD_KEYS if k in th} if isinstance(th, dict) else None
        return copy.deepcopy(got) if got else None
    if sec in ("quality_profiles", "quality_sizes"):
        got = (ic.get(sec) or {}).get(match) if isinstance(ic.get(sec), dict) else None
    else:
        got = next((x for x in ic.get(sec) or [] if _profile_same(sec, x, match)), None) \
            if isinstance(ic.get(sec), list) else None
    return copy.deepcopy(got) if isinstance(got, dict) else None


def materialize_profile(ic, e):
    """one staged profile edit applied to one instance's config (in place). value None takes the entry out of the
    config: the tool stops managing it, and the arr's own profile stays as it is. Any other value is laid over the
    entry the config has, key by key (_profile_merged): a field the edit doesn't name stays"""
    sec, val = e["section"], e.get("value")
    if sec == THRESHOLD_SECTION:
        # the library's own thresholds: value None puts all three back to the defaults (the tier data's, or its
        # pack's); any other key the block holds (a _comment) stays
        th = collections.OrderedDict(ic["thresholds"]) if isinstance(ic.get("thresholds"), dict) \
            else collections.OrderedDict()
        for k in THRESHOLD_KEYS:
            if val is None:
                th.pop(k, None)
            elif k in val:
                th[k] = val[k]
        if th:                                   # a block left with only your _comment keeps it
            ic["thresholds"] = th
        else:
            ic.pop("thresholds", None)
        return
    if sec in ("quality_profiles", "quality_sizes"):           # both keyed by name: a profile, or a quality
        qp = ic.get(sec) if isinstance(ic.get(sec), dict) else collections.OrderedDict()
        if val is None:
            qp.pop(e["match"], None)
        else:
            qp[e["match"]] = _profile_merged(qp.get(e["match"]), val)
        if [k for k in qp if not str(k).startswith("_")]:
            ic[sec] = qp
        else:
            ic.pop(sec, None)
        return
    lst = list(ic.get(sec) or []) if isinstance(ic.get(sec), list) else []

    def same(x):
        if not isinstance(x, dict):
            return False
        if sec == "delay_profiles":
            return sorted(str(t).lower() for t in x.get("tags") or []) == list(e["match"])
        return x.get("name") == e["match"]
    at = next((i for i, x in enumerate(lst) if same(x)), None)
    if val is None:
        if at is not None:
            del lst[at]
    elif at is None:
        lst.append(val)
    else:
        lst[at] = _profile_merged(lst[at], val)
    if lst:
        ic[sec] = lst
    else:
        ic.pop(sec, None)


def tier_ladder_rows(model, lib):
    """every tier one tiered library uses, highest score first, with its release groups and the score of its format
    in each variant profile: arrtool's own Builder (build, variant_scores, group_lists), offline"""
    b = arrtool.Builder(model, lib)
    R = b.build()
    S = R["scores"]
    vs = {v: b.variant_scores(R, v)[0] for v in model.d.get("variants", {})}
    cfg = b.cfg
    rows = []

    def add(key, kind, cf, groups):
        if cf not in S:
            return
        sc = {"Standard": S[cf]}
        for v, over in vs.items():
            sc[v] = over.get(cf, S[cf])
        rows.append({"tier": key, "kind": kind, "cf": cf, "groups": list(dict.fromkeys(groups)), "scores": sc})
    for t in b.ladder():
        td = b.tier_def(t)
        names = list((cfg.get("tier_names") or {}).get(t, td.get("names") or [])) + \
            list((cfg.get("extra_names") or {}).get(t, []))
        if t == "trusted265":
            names += b.trusted265_groups()
        add(t, "x265", R["tier_cf"].get(t), names)
    lists = b.group_lists()
    for t in ("t1", "t2", "t3"):
        add(t, "x264", model.d["x264_tier_cf"][t], lists[t])
    add("lq", "blocked", "LQ groups (block)", b.d.get("lq_groups") or [])          # the library's own data: its rank moves
    add("lq_soft", "last resort", "LQ groups (last resort)", b.d.get("lq_soft") or [])
    rows.sort(key=lambda r: -r["scores"]["Standard"])
    return rows


