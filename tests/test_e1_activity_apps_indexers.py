"""1.0.8 package E1: the Activity log, Apps and Indexers pages (backlog 28-30; reviews C1-C3, C7, C14, C21, C23, C26,
C30, C31, F18). Offline; made-up names only.

- C1: a write's attempt row and its outcome are one Activity entry, named by its title, with what changed; one run's
  writes fold under one line with their count; an attempt nothing closed says so in amber.
- C2: "Runs and how to undo them" is at the top, the newest few, the rest under "Older runs".
- C3: Apps' libraries table says each library's first warning in words, linked to its fold; no "Optimizearr's checks"
  column; the summary's library rows are one line.
- C7: Changed from this page: one press over several indexers is one row, its indexers in a fold.
- C14/F18: severity as a pill; a delete on a note row is the outline button, never filled red.
- C21: the libraries table and Prowlarr's findings sort and filter by allow-listed values only.
- C23: Indexers leaves out a column that says the same for every row, and says it once.
- C26: Ignored downloads explains its lines in a "More about this" fold, not a lone "?".
- C30: Config backups lead with what replaced it and when; the file name under it; older ones folded.
- C31: Indexers' and Apps' sort headings look like links.
Run: python3 -m unittest discover -s tests -v"""
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

PATH = "/api/v3/moviefile/editor"


def write_journal(d, name, rows):
    os.makedirs(os.path.join(d, "journals"), exist_ok=True)
    with open(os.path.join(d, "journals", name), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def quality_rows(n, title=True, last_open=False):
    out = []
    for i in range(n):
        at = f"2026-12-16T03:{i // 60:02d}:{i % 60:02d}"
        base = {"at": at, "instance": "radarr", "method": "PUT", "path": PATH, "item": 10 + i,
                "body": {"movieFileIds": [500 + i], "quality": {"quality": {"name": "Bluray-1080p"}}},
                "old": {"quality": {"quality": {"name": "Remux-1080p"}}}}
        if title:
            base["title"] = f"Made Up Film {i}"
        out.append(dict(base, phase="attempt"))
        if not (last_open and i == n - 1):
            out.append(dict(base, phase="ok"))
    return out


class ActivityMerge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def events(self, rows, name="quality-20261216-030000.jsonl"):
        write_journal(self.tmp, name, rows)
        jr, files = S.journal_rows(self.tmp, 1000)
        return S.history_events(jr, [], [], []), files

    def test_attempt_and_ok_are_one_entry_with_title_and_change(self):
        ev, files = self.events(quality_rows(3))
        self.assertEqual(len(ev), 3)
        self.assertTrue(all(e["result"] == "ok" for e in ev))
        self.assertEqual(ev[0]["what"], "radarr: Made Up Film 2")       # newest first, by its title
        self.assertEqual(ev[0]["change"], "quality: Remux-1080p → Bluray-1080p")
        self.assertEqual(files[0]["writes"], 3)                           # not 6 journal lines
        self.assertEqual(files[0]["rows"], 6)                             # the journal itself is unchanged

    def test_an_attempt_with_no_outcome_says_attempt_only(self):
        ev, files = self.events(quality_rows(2, last_open=True))
        self.assertEqual([e["result"] for e in ev], ["attempt only", "ok"])
        self.assertEqual(ev[0]["pill"], "p-warn")
        self.assertIn("<span class='pill p-warn'>attempt</span>", S.history_result_html(ev[0]))
        self.assertEqual(files[0]["unknown"], 1)

    def test_an_error_outcome_closes_its_attempt(self):
        rows = quality_rows(1)
        rows[1] = dict(rows[1], phase="error", error="HTTP 400")
        ev, _ = self.events(rows)
        self.assertEqual(len(ev), 1)
        self.assertTrue(ev[0]["bad"])
        self.assertEqual(ev[0]["result"], "error HTTP 400")

    def test_a_title_from_the_audit_when_the_row_names_only_an_id(self):
        write_journal(self.tmp, "quality-20261216-030000.jsonl", quality_rows(1, title=False))
        jr, _ = S.journal_rows(self.tmp, 1000)
        S.journal_titles(jr, lambda: [{"lib": "radarr", "item": 10, "title": "Made Up Film", "year": 2001}])
        ev = S.history_events(jr, [], [], [])
        self.assertEqual(ev[0]["what"], "radarr: Made Up Film (2001)")

    def test_a_season_search_shows_its_title_and_season(self):
        """1.1.9 (G6-3): the upgrade search's rows name their target; a command's name is no title"""
        base = {"at": "2026-12-16T03:00:00", "instance": "sonarr", "method": "POST", "path": "/command", "phase": "ok",
                "body": {"name": "SeasonSearch", "seriesId": 7, "seasonNumber": 2}}
        write_journal(self.tmp, "sweep-20261216-030000.jsonl", [
            dict(base, target="sonarr:7:2"), dict(base, target="sonarr:7:3:missing"), dict(base, target="other:7:4"),
            dict(base, target="sonarr:7:x"), base])
        jr, _ = S.journal_rows(self.tmp, 1000)
        S.journal_titles(jr, lambda: [{"lib": "sonarr", "item": 7, "title": "Made Up Show", "year": 2001}])
        ev = S.history_events(jr, [], [], [])
        self.assertEqual(sorted(e["what"] for e in ev), ["sonarr: Made Up Show (2001) S02",
                                                         "sonarr: Made Up Show (2001) S03"] + ["sonarr: ran a command"] * 3)
        self.assertEqual({e["item"] for e in ev if "Made Up" in e["what"]}, {7})

    def test_change_words_never_show_a_key_like_field(self):
        self.assertEqual(S.journal_change_words({"apiKey": "x1", "enable": True}, {"apiKey": "x0", "enable": False}),
                         "enable: off → on")
        self.assertEqual(S.journal_change_words({"a": 1}, None), "")

    def test_one_run_folds_under_one_line_with_its_count(self):
        ev, files = self.events(quality_rows(100))
        h = S.render_history(ev, "", files=files, cmd=lambda a: "x", libs={"radarr": {"app": "radarr"}})
        self.assertEqual(h.count("<tr class=hrun>"), 1)
        self.assertIn("100 changes in radarr", h)
        self.assertIn("all of them", h)
        self.assertNotIn("Page 1 of", h)                              # 100 writes are one line, not two pages
        # the run's line links to its row in the runs table
        self.assertIn(f"<a href='#{S.run_row_id(files[0]['journal'])}'>Its undo ↑</a>", h)
        self.assertIn(f"<tr id={S.run_row_id(files[0]['journal'])}>", h)

    def test_runs_table_is_at_the_top(self):
        ev, files = self.events(quality_rows(3))
        h = S.render_history(ev, "", files=files, cmd=lambda a: "x")
        self.assertLess(h.index(S.HISTORY_RUNS_ALL), h.index("<tr class=hrun>"))

    def test_older_runs_fold(self):
        files = [{"journal": f"queue-clean-202612{10 + i:02d}-030000.jsonl", "path": "/nowhere", "rows": 2,
                  "unknown": 0} for i in range(7)]
        h = S.render_history([], "", files=files, cmd=lambda a: "x")
        self.assertIn("<summary>Older runs (2)</summary>", h)
        h = S.render_history([], "undo", files=files, cmd=lambda a: "x")
        self.assertNotIn("Older runs", h)                              # the Undo tab lists every run

    def test_page_buttons_are_never_folded_as_a_run(self):
        ev = [{"at": f"2026-12-16T03:00:0{i}", "kind": "command", "what": f"radarr: press {i}", "result": "ok",
               "journal": "actions-20261216.jsonl"} for i in range(3)]
        self.assertEqual([k for k, _ in S.history_units(ev)], ["one"] * 3)


def fix_row(at, ix, lib="radarr-made"):
    return {"at": at, "what": f"{lib}: Idx{ix} (Prowlarr): Reject Blocklisted Torrent Hashes While Grabbing off → on",
            "undo": {"do": "indexer-reject-blocklisted", "instance": lib, "target": str(ix), "value": "false",
                     "label": "Undo…"}, "why": "", "do": "indexer-reject-blocklisted", "instance": lib}


class ChangedFromThisPage(unittest.TestCase):
    def test_one_press_is_one_row_with_its_indexers_folded(self):
        rows = [fix_row("2026-12-15T22:41:05", i) for i in range(7)] + [fix_row("2026-12-15T22:41:09", 9, "sonarr-made")]
        h = S.render_fix_recent(rows)
        self.assertEqual(len(S.fix_recent_presses(rows)), 2)
        self.assertIn("radarr-made: Reject Blocklisted Torrent Hashes While Grabbing <span class=nw>off → on</span> · "
                      "<b>7 indexers</b>", h)
        self.assertIn("<summary>Each indexer</summary>", h)
        self.assertEqual(h.count("Undo…"), 8)                          # each indexer keeps its own Undo

    def test_older_presses_fold(self):
        rows = [fix_row(f"2026-12-15T{10 + i:02d}:00:00", i, f"lib{i}") for i in range(12)]
        h = S.render_fix_recent(rows)
        self.assertIn("<summary>Older (2)</summary>", h)


def apps_rep():
    fs = [{"sev": "warn", "check": "indexer-blocklist", "key": "indexer-blocklist", "msg": "Reject is off"},
          {"sev": "warn", "check": "propers", "key": "propers", "msg": "Propers prefer"}]
    return {"at": "2026-12-16T03:00:00", "instances": {
        "radarr-a": {"app": "radarr", "version": "5.1.0", "health": [], "findings": fs},
        "radarr-b": {"app": "radarr", "version": "5.2.0", "health": [], "findings": []},
        "sonarr-a": {"app": "sonarr", "version": "4.0.1", "health": [], "findings": fs[1:]}},
        "prowlarr": {"health": [], "findings": [
            {"sev": "info", "check": "prowlarr-definition", "key": "prowlarr-definition", "msg": "gone",
             "ref": {"indexer": 4}},
            {"sev": "warn", "check": "prowlarr-missing", "key": "prowlarr-missing", "msg": "not synced"}]}}


class AppsPage(unittest.TestCase):
    def test_one_table_says_the_warning_and_links_its_fold(self):
        h = S.render_fleet(apps_rep())
        self.assertNotIn("Optimizearr's checks", h)
        self.assertNotIn("<th>app's own health</th>", h)               # every row is clear
        # live re-check system-6: one shape on every row, the finding's title then its links (details ↓)
        self.assertIn(f"{S.check_words('indexer-blocklist')} <span class=mut>+1 more</span>"
                      f"<span class=dsep> · </span><a class=nw href='{S.fleet_lib_href('radarr-a')}'>details ↓</a>", h)
        self.assertIn("2 Radarr/Sonarr libraries with something to look at: <a href='#arrs'>Radarr and Sonarr ↓</a>", h)
        self.assertNotIn("<td><a href='/apps?open=radarr-a", h.split("id='arrs'")[0])

    def test_sort_and_filters_take_only_allowed_values(self):
        self.assertEqual(S.apps_view({"sort": "x' onload", "sev": "nope", "app": "lidarr", "psev": "<b>"}),
                         {"sort": None, "dir": "asc", "sev": "", "app": "", "psev": ""})
        h = S.render_fleet(apps_rep(), view={"sev": "ok"})
        body = h.split("id='arrs'")[1].split("</table>")[0]
        self.assertIn("radarr-b", body)
        self.assertNotIn(">radarr-a<", body)
        self.assertIn("1 of 3 libraries shown", h)
        h = S.render_fleet(apps_rep(), view={"sort": "state", "dir": "asc"})
        body = h.split("applibs")[1]
        self.assertLess(body.index("radarr-a"), body.index("radarr-b"))  # warnings before OK
        self.assertIn("href='/apps?sort=library&amp;dir=asc#arrs'", h)

    def test_prowlarr_warnings_first_and_a_delete_on_a_note_is_the_outline(self):
        # 1.1.2 (F5-5): Prowlarr opens on its warnings; Every finding shows the notes after them
        h = S.render_fleet(apps_rep())
        pr = h.split("id='prowlarr'")[1]
        self.assertIn("aria-current=page>Warnings</a>", pr)
        self.assertNotIn("<span class='pill p-mut'>info</span>", pr.split("</table>")[0])
        h = S.render_fleet(apps_rep(), view={"psev": "all"})
        pr = h.split("id='prowlarr'")[1]
        self.assertLess(pr.index("<span class='pill p-warn'>warning</span>"),
                        pr.index("<span class='pill p-mut'>info</span>"))
        self.assertNotIn("class='danger'", pr)
        self.assertIn("aria-current=page>Every finding</a>", pr)       # severity pills: both kinds are there
        only = S.render_fleet(apps_rep(), view={"psev": "info"}).split("id='prowlarr'")[1]
        self.assertNotIn("pill p-warn", only.split("</table>")[0])

    def test_a_delete_on_a_problem_row_stays_filled(self):
        h = S._findings_table([{"sev": "danger", "check": "x", "acts": [{"do": "indexer-delete", "target": "4",
                                                                         "label": "Delete…"}]}])
        self.assertIn("<span class='pill p-bad'>danger</span>", h)


class IndexersPage(unittest.TestCase):
    def fleet(self, **kw):
        rows = [dict({"name": f"Idx{i}", "id": i, "enable": i != 3, "priority": 25, "flags": [], "queries": 10 * i,
                      "grabs": i}, **kw) for i in range(1, 5)]
        return {"at": "2026-12-16T03:00:00", "prowlarr": {"indexer_health": {"days": 7, "rows": rows}}}

    def test_uniform_columns_are_left_out_and_said_once(self):
        h = S.render_fleet_indexers(self.fleet())
        self.assertNotIn("<th>disabled till</th>", h)
        self.assertNotIn("<th>flags</th>", h)
        self.assertIn("The same for every indexer, so not a column:</p><ul class=alist>", h)
        for line in ("no flags, and no indexer is backed off by Prowlarr (Prowlarr switches an indexer off for a while after failures)",
                     "no failed queries", "no answer times"):
            self.assertIn(f"<li>{line}</li>", h)
        self.assertIn("<th>enabled</th>", h)                           # one is off: the column stays
        self.assertIn("<b>Turned off in Prowlarr (1)</b>", h)

    def test_same_columns_keeps_a_column_that_differs(self):
        keys, said = S.same_columns(["a", "b", "c"], [{"a": "1", "b": "<td>-</td>", "c": "<td></td>"},
                                                      {"a": "2", "b": "<td>-</td>", "c": "<td></td>"}],
                                    labels={"b": "bee"})
        self.assertEqual(keys, ["a"])
        self.assertEqual(said, ["bee: - for each"])

    def test_scorecard_removed_column_only_with_removals(self):
        rep = {"at": "2026-12-16T03:00:00", "days": 30, "grabs": 9, "indexers": [
            {"indexer": "IdxA", "grabs": 5, "success": 80}, {"indexer": "IdxB", "grabs": 4, "success": 50}]}
        h = S.render_scorecard(rep)
        self.assertNotIn("<th>removed</th>", h)
        self.assertIn("so there is no removed column", h)
        rep["indexers"][0]["removed_by"] = {"fake": 1}
        self.assertIn("<th>removed</th>", S.render_scorecard(rep))

    def test_sort_headings_look_like_links(self):
        rep = {"at": "2026-12-16T03:00:00", "days": 30, "grabs": 9, "indexers": [
            {"indexer": "IdxA", "grabs": 5, "success": 80}, {"indexer": "IdxB", "grabs": 4, "success": 50}]}
        h = S.render_scorecard(rep)
        self.assertRegex(h, r"<div class=ixsort>(<div class='qf sortp'>.*?</div>)?<table class=cards>")
        self.assertIn(":is(div.ixsort,div.applibs) th a.srt{color:var(--link);text-decoration:underline", S.CSS)
        self.assertIn("a.srt:not(.asc):not(.desc)::after{content:' \\2195'", S.CSS)


class SettingsCards(unittest.TestCase):
    def test_ignored_downloads_has_a_more_fold_not_a_question_mark(self):
        h = S.render_ignored_downloads({"ignored": {}})
        self.assertIn("<summary>More about this: the kinds of line</summary>", h)
        self.assertNotIn("class='fq", h)

    def test_config_backups_lead_with_meaning_then_fold_older(self):
        rows = [{"name": f"instances-202612{10 + i:02d}-100000.json", "summary": f"Before a save: Schedule, {i} changes",
                 "at": f"2026-12-{10 + i:02d}T10:00:00", "size": 900} for i in range(7)]
        h = S.render_config_backups(rows)
        self.assertIn("<th>what replaced it</th><th>taken</th>", h)
        self.assertNotIn("<th>backup</th>", h)
        self.assertIn("<td>Before a save: Schedule, 0 changes<div class='mut bkname'><code>instances-20261210-100000.json"
                      "</code></div></td>", h)
        self.assertIn("<summary>Older backups (2)</summary>", h)
        # the one open below is never hidden in a closed fold
        h = S.render_config_backups(rows, diff={"name": rows[6]["name"], "rows": []})
        self.assertIn("<details class=hfold id=older-config-backups open><summary>Older backups (2)</summary>", h)


class QualityRepairJournalsItsTitle(unittest.TestCase):
    def test_the_write_carries_the_title(self):
        src = _testenv.arrtool_source()
        self.assertIn('file=f["id"], item=r["item"],\n                            title=str(r.get("title") or "")', src)


if __name__ == "__main__":
    unittest.main()
