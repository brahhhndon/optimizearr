#!/usr/bin/env python3
"""The numbers table: the same count, as every page that shows it says it, side by side, so a review sees at once
when two pages disagree ("Downloads that need you 4" on Status, "3 need you" on Queue).

    python3 tools/numbers_table.py                 # the normal demo and the big one (make.py --unraid --big)
    python3 tools/numbers_table.py --demo big      # one of them
    python3 tools/numbers_table.py --json -        # the rows as JSON too

It builds the demos in this process (docs/screenshots/make.py, served on a free 127.0.0.1 port, with no process and
no outside connection allowed: tests/_bigdemo.py), reads each page once and takes every count from a stable marker in
its HTML: an id, a class, a link's href, or a data-count-* attribute the page puts on a sentence that says a number
(data_counts() in service_parts/03_page_shell.py), never from the words.

Each metric has its readings, one per place a page shows it. The first reading a demo shows is the reference; a
reading that differs is either explained (an EXCEPTION below: some differences are by design, each with its reason and
a check that the difference is the designed one) or a DISAGREEMENT. It exits 1 on any disagreement.
tests/test_numbers_table.py runs it on both demos."""
import argparse, html as _html, json, os, re, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PAGES = ("/", "/fix", "/queue", "/changes", "/profiles", "/ladder", "/mismatches", "/trends", "/wanted",
         "/setup", "/wizard", "/indexers", "/system/tasks", "/settings?tab=schedule", "/apps", "/fix?tab=suggestions",
         "/fix?tab=storage")
# 1.1.2 (batch E): Profiles draws one library a page (?lib=); this pseudo-page is every library's page from its
# Libraries chips, joined, so a reading of "every library's section" still reads them all
PROFILES_EVERY = "/profiles?lib=*"
DEMOS = {"normal": dict(state=None, unraid=False, big=False), "big": dict(state=None),
         # review 8 (2): the review shots' empty state (tools/review_shots.py: --empty --state applied)
         "empty": dict(state="applied", unraid=False, big=False, empty=True)}


# --- reading a count from a page's HTML (stable markers only) --------------------------------------------------------
def _n(s):
    return int(str(s).replace(",", ""))


def data_count(html, marker, key):
    """the data-count-KEY of the first tag whose text matches marker (a regex over the opening tag), or None"""
    for m in re.finditer(r"<[a-z0-9]+\b[^>]*>", html):
        tag = m.group(0)
        if re.search(marker, tag):
            v = re.search(r"\bdata-count-" + re.escape(key) + r"='(\d+)'", tag)
            if v:
                return int(v.group(1))
    return None


def section_count(html, sec_id):
    """the (N) in the heading of <section id=sec_id>, or None"""
    m = re.search(r"<section\b[^>]*\bid='?" + re.escape(sec_id) + r"'?[\s>]", html)
    if not m:
        return None
    h2 = re.search(r"<h2>(.*?)</h2>", html[m.end():m.end() + 1500], re.S)
    h = re.search(r"<span class=mut>\(([\d,]+)\)</span>", h2.group(1)) if h2 else None
    return _n(h.group(1)) if h else None


def section_titles(html, sec_id):
    """the titles (a.tl) listed in <section id=sec_id>, as a sorted list (None when there is no such section)"""
    m = re.search(r"<section\b[^>]*\bid='?" + re.escape(sec_id) + r"'?[\s>].*?</section>", html, re.S)
    return sorted(re.findall(r"<a class=tl[^>]*>([^<]+)<", m.group(0))) if m else None


def todo_count(html, area):
    """Status' To do row for a To fix area: the count beside its link"""
    # 1.1.2 (batch H): library pages keep ?lib=, so the link may carry &lib= (empty: every library)
    m = re.search(r"<a href='/fix\?area=" + re.escape(area) + r"(?:&amp;lib=[^']*)?'>[^<]*</a> <b class=tn>([\d,]+)</b>",
                  html)
    return _n(m.group(1)) if m else None


def fix_chip(html, area):
    """To fix's section index: the count on the area's chip"""
    m = re.search(r"at=" + re.escape(area) + r"#" + re.escape(area) + r"'>[^<]*<b class=c>([\d,]+)</b>", html)
    return _n(m.group(1)) if m else None


def nav_badge(html, href, absent=0):
    """the side menu's number on the link to href (absent: what no number means)"""
    m = re.search(r"<a href='" + re.escape(href) + r"'>[^<]*<span class='n [^']*'[^>]*>(?:<span[^>]*></span>)?"
                  r"(?:<span aria-hidden=true>)?([\d,]+)", html)
    return _n(m.group(1)) if m else absent


def nav_setup(html, part):
    """the side menu's Setup pill "9/10": part 0 the steps done, 1 the steps counted"""
    m = re.search(r"<a href='/setup'>Setup <span class='n [^']*'[^>]*><span class=ring[^>]*></span>(\d+)/(\d+)", html)
    return int(m.group(1 + part)) if m else None


def rows_in(html, start_rx, end="</table>", row_rx=r"<tr role=row>"):
    """how many rows match row_rx between start_rx and the next end"""
    m = re.search(start_rx, html)
    if not m:
        return None
    body = html[m.end():html.find(end, m.end())]
    return len(re.findall(row_rx, body))


def cells_sum(html, label, table_rx):
    """the sum of the first number in every cell data-label=label of the table table_rx starts"""
    m = re.search(table_rx, html)
    if not m:
        return None
    body = html[m.end():html.find("</table>", m.end())]
    vals = re.findall(r"<td role=cell data-label='" + re.escape(label) + r"'[^>]*><div class=v>([\d,]+)", body)
    return sum(_n(v) for v in vals) if vals else None


def plain_names(html):
    """the page without the <bdi class=libn> a hyphened library name is kept whole in"""
    return re.sub(r"<bdi class=libn>([^<]*)</bdi>", r"\1", html or "")


def lib_cell(html, lib, label):
    """Changes' What Apply changes table: the first number in library lib's cell data-label=label (0 for –)"""
    m = re.search(r"<table class='cards applytab'.*?</table>", html, re.S)
    if not m:
        return None
    for row in re.findall(r"<tr role=row>(.*?)</tr>", m.group(0), re.S):
        if re.search(r"data-label='Library'[^>]*><div class=v><b>" + re.escape(lib) + r"</b>", row):
            c = re.search(r"data-label='" + re.escape(label) + r"'[^>]*><div class=v>([\d,]*)", row)
            return _n(c.group(1)) if c and c.group(1) else 0
    return None


def indexer_priorities(html):
    """{indexer: {"row": the priority its health row's button sets or names, "suggested": the scorecard's
    suggestion}}"""
    out = {}
    for row in re.findall(r"<tr role=row id=r-ix-\d+>(.*?)</tr>", html, re.S):
        name = re.search(r"data-label='Indexer'><div class=v>([^<]+)<", row)
        btn = re.search(r"value='indexer-priority'>.*?<button[^>]*>Set priority to (\d+)", row, re.S)
        # review 5 (A1): a row whose indexer the suggestions set names that number instead of a button
        named = re.search(r"<div class='mut ixsug'>Suggested priority: (\d+)\.", row)
        if name and (btn or named):
            out.setdefault(name.group(1), {})["row"] = int((btn or named).group(1))
    for row in re.findall(r"<tr role=row>(.*?)</tr>", html, re.S):
        name = re.search(r"data-label='Indexer'><div class=v>([^<]+)<", row)
        sug = re.search(r"<b class=sugp>→ (\d+)</b>", row)
        if name and sug:
            out.setdefault(name.group(1), {})["suggested"] = int(sug.group(1))
    return out


def suggest_button(html):
    m = re.search(r">Set the suggested priorities \((\d+)\)…</button>", html)
    return int(m.group(1)) if m else None


def left_out(html):
    """the suggestions Set the suggested priorities… leaves out, as the note beside it counts them"""
    m = re.search(r"<div class='mut ixleft' data-count-left=(\d+)>", html)
    return int(m.group(1)) if m else 0


def wanted_missing_rows(html):
    """Wanted's every-library Missing list: its rows, a season's heading row (class=grp) apart"""
    # folded or not: a section folds by its heading only past FOLD_SECTION_ROWS table rows (auto_fold)
    m = re.search(r"<section(?: class='fold')? id=missing>.*?</section>", html, re.S)
    # 1.1.2 (batch B): a long show's episodes past the first five are list items in its Show N more episodes fold
    return len(re.findall(r"<(?:tr role=row|li) id='r-w-[^']*'(?! class=grp)", m.group(0))) if m else None


def staged_heading(html):
    """Changes' step 1 heading: (N), or 0 when it says Nothing staged"""
    n = section_count(html, "staged")
    if n is None and re.search(r"<section id=staged[^>]*><details><summary><h2>(?:(?!</h2>).)*"
                               r"<span class=stepsum>Nothing staged", html, re.S):
        return 0
    return n


def staged_rows(html):
    m = re.search(r"<ul class=staged>(.*?)</ul>", html, re.S)
    return len(re.findall(r"<li>", m.group(1))) if m else (0 if staged_heading(html) == 0 else None)


def setup_done_pills(html):
    """Setup's step rows marked done (open or in the Done fold)"""
    m = re.search(r"<main\b.*?</main>", html, re.S)
    return len(re.findall(r"<td role=cell data-label='State'><div class=v><span class='pill p-ok'>done</span>",
                          m.group(0))) if m else None


def setup_done_fold(html):
    m = re.search(r"<summary><h2>Done \((\d+)\)", html)
    return int(m.group(1)) if m else None


def audit_read_only(html):
    m = re.search(r"<section id=audit.*?</section>", html, re.S)
    return len(re.findall(r"\(Read only: not checked\)", m.group(0))) if m else None


def profiles_libs(html):
    """{library: settings the next Apply changes} from Profiles' library sections"""
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"<section id='lib-([\w.-]+)' class=fold data-count-settings='(\d+)'", html)}


def apps_tile_indexers(html):
    """Status' Apps tile: the indexers to look at its line names ("…, 2 indexers to look at"), 0 when it names none"""
    m = re.search(r"<a class='tile[^>]*data-count-look=[^>]*>(.*?)</a>", html, re.S)
    if not m:
        return None
    n = re.search(r"([\d,]+)\sindexers?\sto\slook\sat", m.group(1))       # the tile keeps no-break spaces
    return _n(n.group(1)) if n else 0


def apps_summary_indexers(html):
    """Apps' summary line: its link to Indexers ("2 indexers to look at"), 0 when it has none"""
    m = re.search(r"<p data-count-look=[^>]*>(.*?)</p>", html, re.S)
    if not m:
        return None
    n = re.search(r"href='/indexers#health'>([\d,]+) indexers? to look at<", m.group(1))
    return _n(n.group(1)) if n else 0


def profiles_fold_count(html):
    """Profiles' What changes (N) fold ("What differed (N)", "What differed when they were read (N)")"""
    m = re.search(r"<details class='hfold pchg'><summary>What (?:changes|differed|differed when they were read) "
                  r"\(([\d,]+)\)</summary>", html)
    return _n(m.group(1)) if m else None


def profiles_chips(html):
    """the libraries Profiles' Libraries chips link to (each its own page, ?lib=)"""
    m = re.search(r"<div class=chips role=navigation aria-label='Libraries'>(.*?)</div>", html, re.S)
    return [_html.unescape(x) for x in re.findall(r"href='/profiles\?lib=([^'#&]+)", m.group(1))] if m else []


def profiles_entries(html):
    """{library: the profiles (quality, delay, release) whose settings the next Apply changes} from Profiles' library
    sections (review 6, F1-1: one profile may have several settings that change; Changes counts profiles)"""
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"<section id='lib-([\w.-]+)' class=fold data-count-settings='\d+' data-count-entries='(\d+)'",
                        html)}


def ladder_library(html):
    """the library the Ladder shows: its library chip marked as the current page"""
    m = re.search(r"<a class='lchip on'[^>]*aria-current=page>([^<]+)<", html)
    return _html.unescape(m.group(1)) if m else None


def ladder_after(html):
    """{profile: the Upgrade until score once the next Apply ran} from the Ladder's cutoff lines: its "after Apply"
    line where it has one, else the line it has today"""
    out, after = {}, {}
    for m in re.finditer(r"<tr\b[^>]*\bclass='lcut(?: ghost)?'[^>]*>", html):
        tag = m.group(0)
        v = re.search(r"\bdata-count-after='(\d+)'", tag) or re.search(r"\bdata-cut=(\d+)", tag)
        ps = re.search(r"\bdata-profiles='([^']*)'", tag)
        if v and ps:
            for p in ps.group(1).split(" | "):
                if p:
                    (after if "ghost" in tag else out)[_html.unescape(p)] = int(v.group(1))
    out.update(after)
    return out


def profiles_until_after(html, lib):
    """{profile: the Upgrade until score once the next Apply ran} from Profiles' quality profile table for library
    lib: the score Apply sets (its data-count-after), else the one the profile has and keeps"""
    m = re.search(r"<section id='lib-" + re.escape(lib) + r"'.*?</section>", html, re.S)
    if not m:
        return {}
    out = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", m.group(0), re.S):
        name = re.search(r"data-label='Profile'[^>]*><div class=v><span class=t>([^<]+)</span>", row)
        cell = re.search(r"data-label='Upgrade until score' class=num(?: data-count-after='(\d+)')?><div class=v>"
                         r"(-?[\d,]+)", row)
        if name and cell:
            out[_html.unescape(name.group(1))] = int(cell.group(1)) if cell.group(1) else _n(cell.group(2))
    return out


def schedule_on(html):
    """Settings → Schedule: the jobs on, its groups' counts summed (Needs an app first counts none: they wait), less
    the upgrade search when it is ticked (Tasks and Status show it in its own card, never among the jobs)"""
    vals = [int(v) for v in re.findall(r"<span class='mut scnt' data-count-on='(\d+)'", html)]
    if not vals:
        return None
    sweep = re.search(r"<input type=checkbox class=sw name='en_sweep' checked", html)
    return sum(vals) - (1 if sweep else 0)


def update_button(html):
    """the Run new and out of date checks button's (N): Status' update bar, the empty To fix and Tasks' Run all row
    (its form's job=run-all-update), or None"""
    m = re.search(r"name='job' value='run-all-update'>(?:(?!</form>).)*?<button[^>]*>[^<]*\((\d+)\)</button>", html,
                  re.S)
    return int(m.group(1)) if m else None


def changes_libs(html):
    m = re.search(r"<table class='cards applytab'.*?</table>", html, re.S)
    if not m:
        return []
    return re.findall(r"data-label='Library'[^>]*><div class=v><b>([^<]+)</b>", m.group(0))


# --- the metrics ---------------------------------------------------------------------------------------------------
class R:
    """one reading: where a page shows the count, and how to take it from the page's HTML"""

    def __init__(self, where, page, fn, aux=False):
        # aux: a count shown for context (an exception's check reads it), not the metric itself: never compared
        self.where, self.page, self.fn, self.aux = where, page, fn, aux


def _sum(*xs):
    return None if any(x is None for x in xs) else sum(xs)


def metrics(pages):
    """[(metric, [R...], {where: (reason, check(values) -> bool)})] for one demo's pages"""
    g = pages.get
    out = [
        ("Downloads that need you", [
            R("To fix: section heading", "/fix", lambda h: section_count(h, "queue")),
            R("To fix: section chip", "/fix", lambda h: fix_chip(h, "queue")),
            R("Queue: headline", "/queue", lambda h: data_count(h, r"<b data-count-downloads", "needs-you")),
            R("Queue: Needs you group", "/queue", lambda h: section_count(h, "q-needs_you")),
            R("Queue: Fake group", "/queue", lambda h: section_count(h, "q-fake") or 0, aux=True),
        ], {
            # review 5, A3: To fix's group lists the fake download too; Queue lists it apart, under Fake. Explained
            # only while To fix's rows are exactly Queue's Needs you and Fake rows, title for title
            **{w: ("To fix's group also lists the download Queue files under Fake (Queue counts it apart)",
                   lambda v: v["To fix: section heading"] == _sum(v.get("Queue: Needs you group"), v.get("Queue: Fake group"))
                   and section_titles(g("/fix") or "", "queue") == sorted(
                       (section_titles(g("/queue") or "", "q-needs_you") or [])
                       + (section_titles(g("/queue") or "", "q-fake") or [])))
               for w in ("Queue: headline", "Queue: Needs you group")},
        }),
        ("Staged changes", [
            R("side menu: Changes badge", "/", lambda h: nav_badge(h, "/changes")),
            R("Changes: step 1 heading", "/changes", staged_heading),
            R("Changes: step 1 rows", "/changes", staged_rows),
            R("Changes: headline", "/changes", lambda h: data_count(h, r"class='answer", "staged")),
            # 1.1.2: Organize is retired (it redirects to the Ladder); the Ladder's Staged list says the count now
            R("Ladder: Staged list", "/ladder", lambda h: data_count(h, r"<aside class=lstagedp", "staged")),
            R("Setup: wizard line", "/setup", lambda h: data_count(h, r"st-staged", "staged")),
            R("Setup wizard: note", "/wizard", lambda h: data_count(h, r"<p data-count-staged", "staged")),
        ], {}),
        ("Libraries Apply changes", [
            R("Changes: headline", "/changes", lambda h: data_count(h, r"class='answer", "libraries")),
            R("Changes: table rows", "/changes",
              lambda h: rows_in(h, r"<table class='cards applytab'", row_rx=r"<tr role=row><td")),
        ], {}),
        ("Profile settings the next Apply changes", [
            R("Profiles: headline", "/profiles",
              lambda h: data_count(h, r"class=pans|id=profiles-before-apply", "settings")),
            # 1.1.2 (batch E): read before the last Apply, Profiles' line has no count; its fold's heading has
            R("Profiles: What changes fold", "/profiles", profiles_fold_count),
            R("Profiles: library sections, summed", PROFILES_EVERY, lambda h: sum(profiles_libs(h).values()) or None),
        ], {}),
        ("Libraries whose profile settings change", [
            R("Profiles: headline", "/profiles",
              lambda h: data_count(h, r"class=pans|id=profiles-before-apply", "libraries")),
            R("Profiles: library sections", PROFILES_EVERY,
              lambda h: len([1 for v in profiles_libs(h).values() if v]) or None),
            R("Changes: table rows with Profiles or Other", "/changes",
              lambda h: len([x for x in changes_libs(h) if lib_cell(h, x, "Profiles") or lib_cell(h, x, "Other")])
              if changes_libs(h) else 0),
        ], {
            "Changes: table rows with Profiles or Other": (
                "Profiles' read is older than the plan's: Changes says so in its #profiles-vs-plan note",
                lambda v: "id=profiles-vs-plan" in (g("/changes") or "")),
        }),
        ("Mis-scored files (files)", [
            R("To fix: section line", "/fix", lambda h: data_count(h, r"<p class=mut data-count-files", "files")),
            R("Mis-scored files: headline", "/mismatches", lambda h: data_count(h, r"class=pans", "files")),
            R("Trends: Mis-scored tile", "/trends", lambda h: data_count(h, r"class=wtiles", "misscored")),
            R("Trends: Library audit", "/trends", lambda h: data_count(h, r"<section id=audit", "misscored")),
            R("Trends: table, summed", "/trends",
              lambda h: cells_sum(h, "Mis-scored", r"<table class=cards data-oa=trends")),
        ], {}),
        ("Mis-scored files (groups: To fix rows)", [
            R("To fix: section heading", "/fix", lambda h: section_count(h, "misscored")),
            R("To fix: section chip", "/fix", lambda h: fix_chip(h, "misscored")),
            R("To fix: section line", "/fix", lambda h: data_count(h, r"<p class=mut data-count-files", "groups")),
            R("Mis-scored files: headline", "/mismatches", lambda h: data_count(h, r"class=pans", "groups")),
        ], {}),
        # 1.1.2 (owner, 2026-12-21, decision 6): "to decide" counts each list once; Status' verdict and To fix's
        # Suggestions tab say one number
        ("To decide (lists)", [
            R("Status: verdict", "/", lambda h: data_count(h, r"<p class=verdict", "decide")),
            R("To fix: Suggestions' to decide line", "/fix?tab=suggestions",
              lambda h: data_count(h, r"<p class='mut fxdec'", "decide")),
            R("To fix: Storage's to decide line", "/fix?tab=storage",
              lambda h: data_count(h, r"<p class='mut fxdec'", "decide")),
        ], {}),
        ("Libraries, every one", [
            R("Trends: Libraries tile (scored + Read only)", "/trends",
              lambda h: _sum(data_count(h, r"class=wtiles", "libraries"), data_count(h, r"class=wtiles", "read-only"))),
            R("Trends: Library audit (listed + folded)", "/trends",
              lambda h: data_count(h, r"<section id=audit", "libraries")),
        ], {}),
        ("Libraries scored (not Read only)", [
            R("Trends: Libraries tile", "/trends", lambda h: data_count(h, r"class=wtiles", "libraries")),
            R("Trends: table rows", "/trends", lambda h: rows_in(h, r"<table class=cards data-oa=trends",
                                                               row_rx=r"<tr role=row id='lib-")),
        ], {}),
        ("Libraries Read only", [
            R("Trends: Libraries tile", "/trends", lambda h: data_count(h, r"class=wtiles", "read-only")),
            R("Trends: Library audit", "/trends", audit_read_only),
        ], {}),
        ("Below your quality (below cutoff)", [
            R("Wanted: headline", "/wanted", lambda h: data_count(h, r"class=pans", "cutoff")),
            # live review (library): Wanted's one name for the list is Below cutoff
            R("Wanted: Below cutoff tab", "/wanted",
              lambda h: (lambda m: _n(m.group(1)) if m else None)(
                  re.search(r"tab=cutoff'>Below cutoff<span class=sr> </span><span class=c>([\d,]+)", h))),
            R("Trends: Below your quality tile", "/trends", lambda h: data_count(h, r"class=wtiles", "cutoff")),
            R("Trends: table, summed", "/trends",
              lambda h: cells_sum(h, "Below your quality", r"<table class=cards data-oa=trends")),
        ], {}),
        ("Setup steps done", [
            R("Setup: gauge", "/setup", lambda h: data_count(h, r"class=setg", "done")),
            R("Setup: rows marked done", "/setup", setup_done_pills),
            R("Setup: Done fold heading", "/setup", setup_done_fold),
            R("side menu: Setup pill", "/", lambda h: nav_setup(h, 0)),
            R("Status: next step line", "/",
              lambda h: data_count(h, r"class=nw data-count-done", "done") if data_count(h, r"class=nw data-count-done", "done")
              is not None else data_count(h, r"class='warn setup1'", "done")),
        ], {}),
        ("Setup steps counted", [
            R("Setup: gauge", "/setup", lambda h: data_count(h, r"class=setg", "steps")),
            R("side menu: Setup pill", "/", lambda h: nav_setup(h, 1)),
            R("Status: next step line", "/",
              lambda h: data_count(h, r"class=nw data-count-done", "steps") if data_count(h, r"class=nw data-count-done", "steps")
              is not None else data_count(h, r"class='warn setup1'", "steps")),
        ], {}),
        # review 6 (F1-7): Apps' things to look at and the flagged indexers, as Status' tile, Apps and the side
        # menu's Apps and Indexers badges (its System group adds them up) count them
        ("Apps: things to look at (the apps' own)", [
            R("Status: Apps tile", "/", lambda h: data_count(h, r"<a class='tile[^>]*>?", "look")),
            R("Apps: summary line", "/apps", lambda h: data_count(h, r"<p data-count-look", "look")),
            # 1.1.2 (batch G): Apps counts the apps' own things; the indexers to look at are Indexers' count
            R("side menu: Apps badge", "/", lambda h: nav_badge(h, "/apps#look")),
        ], {}),
        ("Indexers to look at", [
            R("Status: Apps tile's line", "/", apps_tile_indexers),
            R("Apps: summary's Indexers link", "/apps", apps_summary_indexers),
            R("side menu: Indexers badge", "/", lambda h: nav_badge(h, "/indexers")),
        ], {}),
        # review 6 (F1-5): the jobs on, as Status, Tasks and Settings → Schedule count them
        ("Jobs on (the upgrade search apart)", [
            R("Status: Tasks tile", "/", lambda h: data_count(h, r"<a class='tile[^>]*href='/system/tasks", "on")),
            R("Tasks: N jobs on", "/system/tasks", lambda h: data_count(h, r"<p class=mut data-count-on", "on")),
            R("Schedule: groups' on, summed, less the upgrade search", "/settings?tab=schedule", schedule_on),
        ], {}),
        ("Suggested indexer priority changes", [
            R("Indexers: Set the suggested priorities (N)", "/indexers", suggest_button),
            # live review (ab8e4fbe): a left-out suggestion is a gray "→ N (left out)" (sugoff), still in the table
            R("Indexers: suggestions in the table", "/indexers",
              lambda h: len(re.findall(r"<b class=sugp>|<span class='mut sugoff'", h))
              if suggest_button(h) is not None else None),
        ], {
            # review5-crowding: the button leaves out an indexer off in Prowlarr or without a definition, and the
            # page says so beside it ("X is left out: off in Prowlarr."): the table less those is the button's count
            "Indexers: suggestions in the table": (
                "the button leaves out the indexers its note names (off in Prowlarr, no definition)",
                lambda v: v.get("Indexers: suggestions in the table") is not None
                and v.get("Indexers: Set the suggested priorities (N)") is not None
                and v["Indexers: suggestions in the table"] == v["Indexers: Set the suggested priorities (N)"]
                + left_out(g("/indexers") or "")),
        }),
    ]
    # review 7 (17): the missing titles and episodes Wanted counts, as its every-library list lists them (each row
    # its own, a season's heading row apart). Only while the list lists them all (its heading then says "(N)", not
    # "newest N of M": the big demo's lists are capped)
    if section_count(g("/wanted") or "", "missing") is not None:
        out.append(("Missing (every library)", [
            R("Wanted: headline", "/wanted", lambda h: data_count(h, r"class=pans", "missing")),
            R("Wanted: Missing tab", "/wanted",
              lambda h: (lambda m: _n(m.group(1)) if m else None)(
                  re.search(r"aria-current=page>Missing<span class=sr> </span><span class=c>([\d,]+)", h))),
            R("Wanted: Missing heading", "/wanted", lambda h: section_count(h, "missing")),
            R("Wanted: Missing rows listed", "/wanted", wanted_missing_rows),
        ], {}))
    # review 8 (2): the update bar's button, as Status and the empty To fix count it (the jobs it runs: Service.
    # update_jobs), while To fix shows it (only when its list is empty and a check behind it is out of date)
    if update_button(g("/fix") or "") is not None:
        out.append(("Run new and out of date checks", [
            R("Status: update bar's button", "/", update_button),
            R("To fix: empty list's button", "/fix", update_button),
        ], {}))
    # per library: the profiles Profiles lists a changing setting in against Changes' Profiles and Other columns
    for lib, n in sorted(profiles_libs(g(PROFILES_EVERY) or "").items()):
        if not n:
            continue
        out.append((f"Profiles whose settings change, {lib}", [
            R("Profiles: library section", PROFILES_EVERY, lambda h, lib=lib: profiles_entries(h).get(lib)),
            R("Changes: table, Profiles + Other", "/changes",
              lambda h, lib=lib: _sum(lib_cell(h, lib, "Profiles"), lib_cell(h, lib, "Other"))
              if lib in changes_libs(h) else None),
        ], {
            # review 5 (A5): Changes counts a profile whose only change is a format score; Profiles lists settings
            "Changes: table, Profiles + Other": (
                "Changes also counts profiles whose only change is a format score: Profiles says so for this library",
                lambda v, lib=lib: f"On Changes, {lib} shows" in (g("/profiles") or "")),
        }))
    # review 6 (F1-1): the Upgrade until score the next Apply sets, per profile of the library the Ladder shows (1.1.2:
    # Organize, retired, showed it before): the Ladder's "after Apply" line against Profiles' cell (a Keep copy never
    # upgrades: the Ladder draws no line)
    olib = ladder_library(g("/ladder") or "")
    if olib:
        names = sorted(set(ladder_after(g("/ladder") or "")) |
                       {p for p in profiles_until_after(g(PROFILES_EVERY) or "", olib) if not p.endswith(" · Keep")})
        for pn in names:
            out.append((f"Upgrade until score after Apply, {olib} {pn}", [
                R("Ladder: after Apply line", "/ladder", lambda h, pn=pn: ladder_after(h).get(pn)),
                R("Profiles: Upgrade until score", PROFILES_EVERY,
                  lambda h, pn=pn: profiles_until_after(h, olib).get(pn)),
            ], {}))
    # per indexer: what its health row's button sets against what the scorecard suggests
    for name, v in sorted(indexer_priorities(g("/indexers") or "").items()):
        if "row" in v and "suggested" in v:
            out.append((f"Priority for indexer {name}", [
                R("Indexers: suggested (Grab results)", "/indexers",
                  lambda h, name=name: indexer_priorities(h).get(name, {}).get("suggested")),
                R("Indexers: its health row's button", "/indexers",
                  lambda h, name=name: indexer_priorities(h).get(name, {}).get("row")),
            ], {}))
    return out


def table(pages):
    """[{metric, where, page, value, status: ref|same|explained|DISAGREES|BROKEN READER|not shown|context,
    reason}] for one demo"""
    rows = []
    for metric, readings, exceptions in metrics(pages):
        vals, broken = {}, {}
        for r in readings:
            h = pages.get(r.page)
            # code review 2 (8): a reader that raises is a broken reader (a changed marker, a typo), never "not
            # shown": it is its own status, counted with the disagreements, so the tool and its test fail on it
            try:
                vals[r.where] = r.fn(h) if h else None
            except Exception as e:      # noqa: BLE001  any error of a reader is reported, with its type
                vals[r.where] = None
                broken[r.where] = f"{type(e).__name__}: {e}"
        ref = next((r.where for r in readings if vals[r.where] is not None and not r.aux), None)
        for r in readings:
            v, row = vals[r.where], {"metric": metric, "where": r.where, "page": r.page, "value": vals[r.where]}
            if r.where in broken:
                row.update(status="BROKEN READER", reason=broken[r.where])
            elif r.aux:
                row.update(status="context")
            elif v is None:
                row.update(status="not shown")
            elif r.where == ref:
                row.update(status="ref")
            elif v == vals[ref]:
                row.update(status="same")
            else:
                exc = exceptions.get(r.where)
                if exc and exc[1](vals):
                    row.update(status="explained", reason=exc[0])
                else:
                    row.update(status="DISAGREES", reason=f"{ref} says {vals[ref]}")
            rows.append(row)
    return rows


def disagreements(rows):
    """the rows that fail the tool: a count two pages say differently, or a reader that raised"""
    return [r for r in rows if r["status"] in ("DISAGREES", "BROKEN READER")]


def render(demo, rows):
    out = [f"== {demo} demo"]
    last = None
    for r in rows:
        if r["metric"] != last:
            out.append(f"\n{r['metric']}")
            last = r["metric"]
        v = "-" if r["value"] is None else f"{r['value']:,}"
        mark = {"DISAGREES": "!! ", "BROKEN READER": "!! ", "explained": " ~ "}.get(r["status"], "   ")
        out.append(f"{mark}{v:>7}  {r['where']:<48} {r['page']:<16} {r['status']}"
                   + (f": {r['reason']}" if r.get("reason") else ""))
    bad = disagreements(rows)
    out.append(f"\n{demo}: {len(bad)} disagreement(s), "
               f"{sum(1 for r in rows if r['status'] == 'explained')} explained difference(s)")
    return "\n".join(out)


# --- the demos -----------------------------------------------------------------------------------------------------
def read_demo(variant):
    """{path: html} of PAGES on the variant's demo, built and served in this process"""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from _bigdemo import big_demo, get       # noqa: E402  (tests/: the demo with no process or connection)
    with big_demo(**DEMOS[variant]) as d:
        pages = {}
        for p in PAGES:
            st, h = get(d.port, p)
            pages[p] = plain_names(h) if st == 200 else None
        libs = profiles_chips(pages.get("/profiles") or "")
        every = []
        for lib in libs:
            st, h = get(d.port, "/profiles?lib=" + urllib.parse.quote(lib))
            every.append(plain_names(h) if st == 200 else "")
        pages[PROFILES_EVERY] = "".join(every) if libs else pages.get("/profiles")
        return pages


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", choices=sorted(DEMOS), action="append", help="which demo (default: both)")
    ap.add_argument("--json", metavar="FILE", help="the rows as JSON too (- for stdout)")
    a = ap.parse_args(argv)
    every, bad = {}, 0
    for variant in a.demo or list(DEMOS):
        rows = table(read_demo(variant))
        every[variant] = rows
        bad += len(disagreements(rows))
        print(render(variant, rows) + "\n", file=sys.stderr if a.json == "-" else sys.stdout)
    if a.json:
        data = json.dumps(every, indent=1)
        if a.json == "-":
            print(data)
        else:
            with open(a.json, "w") as fh:
                fh.write(data)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
