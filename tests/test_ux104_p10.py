"""1.0.4 UX, package P10: Queue, torrent clients, Leaving Soon and Schedule confirms; Copies default.

- 4.2: Copies side by side hides HD + 4K pairs by default (show4k=1 shows them, "kept on purpose in both"); the
  headline counts only titles kept twice at the same resolution (a title in three libraries with two HD copies
  counts, for its HD copies only).
- 4.7: the private-trackers tick list leaves out trackers Prowlarr marks public (named in a muted line); all public:
  "Nothing to list", and the Queue stops asking.
- 4.8: Set the suggested priorities leaves out indexers that are off or have lost their definition, in arrtool and in
  the page's count.
- 4.F2 / 4.F3: the upgrade search's row and turn-on confirm say it repairs recent imports; the danger confirm lists
  every change in the save and says the rest stays; both confirm kinds give the same undo.
- 4.F11: no Leaving Soon dry-run command while it is off. 4.F18: the household / requester options tell the truth.
- 4.F22: the remove-from-client line and its "Keep files in the client…" button.
- Queue: 4.F12 no import-as fold where Import… was withheld; 2.F1 the note in the Why cell; 4.F26 a plain Remove… for
  unpacking downloads, with honest confirm words; 5.23 one empty card; 7.28 "3 need you"; 7.F23 qBittorrent's state
  in words; 3.F34 "Waiting on a delay profile" in the Category menu.
- 4.20: quarantine says what it catches. 4.F28: Read only cutoff-score rows give the real reason."""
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
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None
AT = "2026-12-10T03:00:00"


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


class Auth(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth


# ---------------------------------------------------------------- 4.2 Copies
def frow(lib, item, fid, title, size, tmdb, res="1920x1080", quality="Bluray-1080p"):
    return {"lib": lib, "app": "radarr", "item": item, "file": fid, "title": title, "size": size, "tmdb": tmdb,
            "res": res, "quality": quality, "score": 100, "points": "same", "path": f"/media/{lib}/{title}/{title}.mkv"}


class Copies(Auth):
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-4k": {"app": "radarr", "mode": "protect"},
            "radarr-kids": {"app": "radarr", "mode": "tiered"}}
    FILES = [frow("radarr", 1, 11, "Quiet Orchard", 9e9, 101),
             frow("radarr-4k", 5, 51, "Quiet Orchard", 40e9, 101, res="3840x2160", quality="Bluray-2160p"),
             frow("radarr", 2, 12, "Amber Field", 8e9, 102), frow("radarr-kids", 6, 61, "Amber Field", 6e9, 102)]

    def page(self, q):
        return S._storage_copies({"files": {"files": self.FILES, "at": AT}, "libs": self.LIBS, "arrs": {}}, q)

    def test_pairs_hidden_by_default_and_the_headline_is_same_kind(self):
        h = self.page({})
        self.assertIn("<b>1 title kept twice at the same resolution</b>", h)
        self.assertIn("Show the 1 pair of an HD and a 4K copy</a>: usually kept on purpose", h)
        self.assertIn("Amber Field", h)
        self.assertNotIn("Quiet Orchard", h)
        self.assertIn("about 6\xa0GB", h)                                       # only the same-kind copy counts

    def test_shown_pairs_say_kept_on_purpose_and_keep_the_button_inside_the_fold(self):
        h = self.page({"show4k": "1"})
        self.assertIn("Quiet Orchard", h)
        self.assertIn("HD + 4K: kept on purpose in both", h)
        self.assertIn("Hide the 1 pair of an HD and a 4K copy</a> (kept on purpose in both)", h)
        self.assertIn("<b>1 title kept twice at the same resolution</b>", h)  # the headline doesn't count the pair
        summary = h[h.index("<table class=cpsum>"):]
        summary = summary[:summary.index("</table>")]
        self.assertNotIn("delete-file", summary)                            # the button only in the opened comparison
        self.assertIn("name=back value='/storage?view=copies&amp;show4k=1'", h)
        self.assertEqual(S.act_back("/storage?view=copies&show4k=1"), "/storage?view=copies&show4k=1")
        self.assertEqual(S.act_back("/storage?view=copies&show4k=2"), "/fix")

    def test_only_pairs_says_so(self):
        self.FILES = self.FILES[:2]
        h = self.page({})
        # A13-empty-copies (round 26 check): the calm dashed card, no filter row on an empty tab
        self.assertIn("<h2>No title is kept twice at the same resolution</h2>", h)
        self.assertIn("<section class=empty>", h)
        self.assertNotIn("filter by title or library", h)
        self.assertNotIn("No title has files in two libraries", h)
        h = self.page({"q": "nothing"})                                     # a query keeps its filter row
        self.assertIn("filter by title or library", h)

    def test_three_libraries_with_two_hd_copies_are_a_real_duplicate(self):
        self.FILES = self.FILES[:2] + [frow("radarr-kids", 7, 71, "Quiet Orchard", 8e9, 101)]
        g = S.storage_copies(self.FILES, "")[0]
        self.assertFalse(S.copies_is_4k_pair(g))
        self.assertEqual(S.copies_same_kind(g), ["radarr-kids"])           # the smaller HD copy, not the 4K's neighbor
        self.assertEqual(S.copies_back(g), 8e9)
        self.assertEqual(S.copies_smaller_words(g), "The radarr-kids copy: 8.0\xa0GB back")
        h = self.page({})
        self.assertIn("<b>1 title kept twice at the same resolution</b>", h)
        self.assertIn("about 8\xa0GB", h)                                   # not the 9 GB HD copy beside the 4K
        self.assertIn("Quiet Orchard", h)
        self.assertNotIn("of an HD and a 4K copy", h)
        self.assertNotIn(S.COPIES_PAIR_WORDS, h)
        self.assertNotIn("No title is kept twice", h)
        # two 4K copies and one HD: the smaller 4K counts
        g2 = {"app": "radarr", "copies": {"a": [frow("a", 1, 1, "X", 30e9, 9, res="3840x2160")],
                                          "b": [frow("b", 2, 2, "X", 20e9, 9, res="3840x2160")],
                                          "c": [frow("c", 3, 3, "X", 5e9, 9)]}}
        self.assertFalse(S.copies_is_4k_pair(g2))
        self.assertEqual(S.copies_same_kind(g2), ["b"])

    def test_big_demo_leads_with_the_two_duplicates(self):
        st, h = get(DEMO.port, "/storage?view=copies")
        self.assertEqual(st, 200)
        lead = re.search(r"<p class=pans>.*?</p>", h).group(0)
        self.assertIn("2 titles kept twice at the same resolution", lead)
        self.assertRegex(lead, r"Show the \d{3} pairs of an HD and a 4K copy")
        summary = h[h.index("<table class=cpsum>"):]
        self.assertEqual(summary[:summary.index("</table>")].count("<tr>"), 3)   # head + the two titles


# ---------------------------------------------------------------- 4.7 private trackers
class PrivateTrackers(unittest.TestCase):
    def card(self, names, public, val=None):
        cur = {"keep_in_client_indexers": val} if val else {}
        return S._integration_card("queue_clean", cur, None, None, names, public=public, switches={}, rule_on=False)

    def test_public_ones_are_named_not_offered(self):
        h = self.card(["Open Feed (Prowlarr)", "Quiet Club (Prowlarr)"], ["Open Feed (Prowlarr)"])
        picks = h[h.index("<fieldset class=picks>"):h.index("</fieldset>", h.index("<fieldset class=picks>"))]
        self.assertIn("Quiet Club", picks)
        self.assertNotIn("Open Feed", picks)
        self.assertIn("Public, not offered (Prowlarr marks them public, no ratio to keep): Open Feed.", h)

    def test_all_public_says_nothing_to_list(self):
        h = self.card(["Open Feed (Prowlarr)"], ["Open Feed (Prowlarr)"])
        self.assertNotIn("<fieldset class=picks>", h)
        self.assertIn("Nothing to list: every tracker seen in your queues and Prowlarr is public.", h)

    def test_listed_private_and_a_public_one_is_not_all_public(self):
        h = self.card(["Priv A (Prowlarr)", "Pub One (Prowlarr)"], ["Pub One (Prowlarr)"], val=["Priv A (Prowlarr)"])
        self.assertNotIn("Nothing to list", h)
        self.assertIn("Every private tracker seen in your queues and Prowlarr is already listed.", h)
        self.assertIn("Public, not offered (Prowlarr marks them public, no ratio to keep): Pub One.", h)

    def test_big_demo_rules_and_queue(self):
        self.assertTrue(DEMO.svc.every_tracker_public())
        self.assertEqual(DEMO.svc.private_trackers_note(), "")
        st, h = get(DEMO.port, "/settings?tab=rules")
        self.assertIn("Nothing to list: every tracker seen in your queues and Prowlarr is public.", text(h))
        st, h = get(DEMO.port, "/queue")
        self.assertNotIn("Do you use private trackers?", text(h))
        self.assertNotIn("<section class=warn id=trackers>", h)
        self.assertIn("Do you use private trackers?", S.queue_trackers_banner("Do you use private trackers? x"))


# ---------------------------------------------------------------- 4.8 suggested priorities
class SuggestedPriorities(unittest.TestCase):
    REP = {"at": "2026-12-10T03:00:00",
           "indexers": [{"indexer": "On", "priority": 25, "suggest": 10}, {"indexer": "Off", "priority": 25, "suggest": 5},
                        {"indexer": "Gone", "priority": 25, "suggest": 7}],
           "indexer_health": {"rows": [{"name": "On", "id": 1, "enable": True},
                                       {"name": "Off", "id": 2, "enable": False},
                                       {"name": "Gone", "id": 3, "enable": True, "no_definition": True}]}}

    def test_page_count_leaves_them_out(self):
        self.assertEqual(S.scorecard_batch_list(self.REP), ["On"])

    def test_arrtool_leaves_them_out(self):
        with tempfile.TemporaryDirectory() as d:
            model = type("M", (), {"state_dir": d})()
            with open(os.path.join(d, "scorecard.json"), "w") as fh:
                json.dump(self.REP, fh)
            stamp, moves = T.suggested_priority_moves(model)
        self.assertTrue(stamp)
        self.assertEqual([m["name"] for m in moves], ["On"])

    def test_health_marks_a_lost_definition(self):
        class P:
            def get(self, path):
                if path == "/indexer":
                    return [{"id": 1, "name": "Kept", "enable": True}, {"id": 2, "name": "Lost", "enable": True}]
                if path == "/health":
                    return [{"source": "IndexerNoDefinitionCheck",
                             "message": "Indexers have no definition and will not work: Lost. Please remove them"}]
                return [] if path != "/indexerstats?startDate=" else {}
        ih = T.indexer_health(P(), now_ts=1.8e9)
        by = {r["name"]: r for r in ih["rows"]}
        self.assertFalse(by["Kept"]["no_definition"])
        self.assertTrue(by["Lost"]["no_definition"])
        self.assertTrue(T.priority_move_skipped(by["Lost"]))
        self.assertFalse(T.priority_move_skipped({"name": "old report"}))   # no flags: an older report counts as on


# ---------------------------------------------------------------- 4.F2 / 4.F3 Schedule
class ScheduleConfirms(unittest.TestCase):
    def test_danger_confirm_lists_every_change_and_the_repairs(self):
        h = S.schedule_danger_text([("sweep", "Upgrade search")], (),
                                   ["Upgrade search: on: off → on", "Library audit: on: off → on"])
        self.assertIn("Everything this save changes:", h)
        self.assertIn("<li>Library audit: on: off → on</li>", h)              # a read-only job in the same save
        self.assertIn("Everything not listed stays as it is.", h)
        self.assertNotIn("Jobs you didn't tick", h)
        self.assertIn(S.SWEEP_REPAIRS_WORDS, h)                               # in the main list, not only Details
        self.assertLess(h.index(S.SWEEP_REPAIRS_WORDS), h.index("<details"))
        self.assertIn("<code>sweep.repair_imports</code>", h)
        off = S.schedule_danger_text([("sweep", "Upgrade search")], (), repairs=False)
        self.assertNotIn(S.SWEEP_REPAIRS_WORDS, off)

    def test_both_confirms_give_the_same_undo(self):
        _body, slots = S.save_confirm_page({"section": "schedule"}, "the schedule", "", [], [], [])
        self.assertIn("Roll back… puts the schedule back as it was before this save", slots["undo"])
        self.assertIn("Untick a job on Settings → Schedule", slots["undo"])
        said = S.schedule_danger_text([("repair-imports", "Repair imports")])
        self.assertIn(S.SCHEDULE_UNDO, said.replace("</p><p class=dlg-undo>", " "))        # 1.3.0: a paragraph for each part

    def test_rows_say_it_on_the_big_demo(self):
        st, h = get(DEMO.port, "/settings?tab=schedule")
        sweep = h[re.search(r"<tr[^>]*id='job-sweep'>", h).start():]
        sweep = sweep[:sweep.index("</tr>")]
        self.assertIn(S.SWEEP_REPAIRS_WORDS, sweep)
        self.assertIn("<summary>Config file</summary>", sweep)
        rep = h[re.search(r"<tr[^>]*id='job-repair-imports'>", h).start():]
        self.assertIn(S.REPAIR_IMPORTS_SWEEP_WORDS, rep[:rep.index("</tr>")])

    def test_more_than_the_cap_lists_the_keys_in_details(self):
        words = [f"Job {i}: on: off → on" for i in range(40)] + ["and 2 more (see Details)"]
        raw = [f"service.jobs.j{i}.enabled: false → true" for i in range(42)]
        h = S.schedule_danger_text([("sweep", "Upgrade search")], (), words, raw=raw)
        det = h[h.index("<details class=fold>"):]
        self.assertIn("<code>service.jobs.j41.enabled: false → true</code>", det)
        self.assertIn("Everything not listed stays as it is.", h)

    def test_unread_config_says_the_rest_could_not_be_listed(self):
        h = S.schedule_danger_text([("repair-imports", "Repair imports")], (), None)
        self.assertNotIn("Everything not listed stays as it is.", h)
        self.assertIn("the other changes in this save could not be listed", h)

    def test_roll_back_confirm_names_the_repairs(self):
        on = S.writers_turned_on({}, {"service": {"jobs": {"sweep": {"enabled": True}}}})
        sweep = [x for x in on if x[0] == "sweep"][0]
        self.assertIn(S.SWEEP_REPAIRS_WORDS, sweep[2])
        self.assertIn(S._e(S.SWEEP_REPAIRS_WORDS), S.rollback_danger_text("config-1.json", 1, on))
        off = S.writers_turned_on({}, {"service": {"jobs": {"sweep": {"enabled": True}}},
                                       "sweep": {"repair_imports": False}})
        self.assertNotIn(S.SWEEP_REPAIRS_WORDS, [x for x in off if x[0] == "sweep"][0][2])
        # both confirms share one helper
        self.assertEqual(S.writer_does("sweep"), (S.SCHEDULE_WRITER_DOES["sweep"], S.SWEEP_REPAIRS_WORDS))
        self.assertEqual(S.writer_does("sweep", False)[1], "")

    def test_turned_off_in_the_config_says_so(self):
        self.assertFalse(S.sweep_repairs_on({"sweep": {"repair_imports": False}}))
        self.assertTrue(S.sweep_repairs_on({}))
        self.assertIn("Take it out", S.sweep_repairs_fold(False))


# ---------------------------------------------------------------- 4.F11 / 4.F18 Leaving Soon
class LeavingSoon(unittest.TestCase):
    def test_no_paste_command_while_off(self):
        d = {"enabled": False, "dry_run": "python3 arrtool.py leaving-soon", "libraries": {}, "rows": []}
        self.assertNotIn("A dry run you can paste", S.render_leaving_soon(d))
        st, h = get(DEMO.port, "/leaving-soon")
        self.assertNotIn("A dry run you can paste", text(h))

    def test_household_and_requester_say_titles_go_out(self):
        _m, w = S.config_mutation({"section": "notify_add", "type": "ntfy", "url_env": "NTFY_URL",
                                   "household": "on"}, {})
        self.assertIn("household notice", w)
        self.assertIn("titles and details are sent although the details box is unticked", w)
        _m, w = S.config_mutation({"section": "notify_add", "type": "ntfy", "url_env": "NTFY_URL",
                                   "household": "on", "requester": "alice", "details": "on"}, {})
        self.assertIn("the requester choice applies", w)
        self.assertNotIn("although", w)
        st, h = get(DEMO.port, "/settings?tab=notifications")
        self.assertIn("Titles are sent even with the box above unticked", h)
        self.assertIn("With Leaving Soon only ticked too, this one applies", h)


# ---------------------------------------------------------------- 4.F22 remove from client
class RemoveFromClient(Auth):
    def test_line_and_button(self):
        h = S.render_writer_switch("queue_clean.remove_from_client", True, removals_on=False)
        self.assertIn("<b>Files:</b> deleted with the torrent when queue cleaning removes it (the default).", h)
        self.assertIn("Nothing happens while queue cleaning's removals are off", h)
        self.assertIn("a cross-seed (another torrent shares its files)", h)
        self.assertIn(">Keep files in the client…</button>", h)
        self.assertNotIn("Turn off…", h)
        on = S.render_writer_switch("queue_clean.remove_from_client", True, removals_on=True)
        self.assertNotIn("Nothing happens while", on)
        self.assertIn(">Turn off…</button>", S.render_writer_switch("qbit_writes.enabled", True))


# ---------------------------------------------------------------- Queue
LIBS = {"radarr": {"app": "radarr", "mode": "tiered", "ui": "http://radarr.local:7878"}}


def qrow(i, cat, **kw):
    return dict({"instance": "radarr", "downloadId": f"D{i}", "queue_id": i, "movieId": i, "title": f"Film {i}",
                 "release": f"Film.{i}.1080p.x265-GRP", "protocol": "torrent", "category": cat, "detail": "why"}, **kw)


class Queue(Auth):
    def render(self, rows, **kw):
        rep = {"at": AT, "rows": rows, "normal": [], "delayed": kw.pop("delayed", [])}
        rep, bar = S.filter_queue(S.clean_report("queue", rep), kw.get("q") or {})
        return S.render_queue(rep, "report only", "cmd", bar, libs=LIBS, **kw)

    def test_usenet_withheld_import_has_no_command_and_the_note_is_in_why(self):
        r = qrow(1, "needs_you", protocol="usenet")
        h = self.render([r], import_cmd=lambda n, d: f"python3 arrtool.py import-as --download {d}")
        self.assertNotIn("import-as", h)
        row = h[h.index("<tr id='"):]
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row[:row.index("</tr>")], re.S)
        # round 26: the group's lead says why and where; the row's Open in Radarr ↗ goes there (its hover names
        # the menu), so the Why cell has no second copy of it
        self.assertNotIn("No Import… here", cells[2])
        self.assertNotIn("No Import… here", cells[4])                        # not the buttons' column
        self.assertIn("Open in Radarr ↗", cells[4])
        lead = h[h.index("<p class=mut>", h.index("id='q-needs_you'")):]
        # review 3 (C21): the why is folded right under the group's lead line
        fold = lead[lead.index("</p>"):]
        self.assertTrue(fold.startswith("</p><details class='hmore qusnet'><summary>Why a Usenet download has no "
                                        "Import…</summary>"), fold[:120])
        self.assertIn("its Remove Completed setting), so import those in Radarr/Sonarr (Activity → Queue → Manual "
                      "Import)", fold[:fold.index("</details>")])
        # a torrent row in a Read only library keeps the command (its Import… is withheld for another reason)
        libs = {"radarr": dict(LIBS["radarr"], mode="protect")}
        rep = S.clean_report("queue", {"at": AT, "rows": [qrow(2, "needs_you")], "normal": [], "delayed": []})
        h = S.render_queue(rep, "report only", "cmd", libs=libs,
                           import_cmd=lambda n, d: f"python3 arrtool.py import-as --download {d}")
        self.assertIn("import-as --download D2", h)
        self.assertIn("Import it in Radarr: Activity → Queue → Manual Import.", h)

    def test_unpacking_gets_a_plain_remove_and_honest_words(self):
        acts = S.queue_acts(qrow(3, "unpacking", protocol="usenet"), LIBS)
        rm = [a for a in acts if a["do"] == "queue-remove"][0]
        self.assertTrue(rm.get("neutral"))
        self.assertNotIn("del", S.act_form(rm, "/queue").split("<button class='")[1].split("'")[0].split())
        self.assertIn("class='del'", S.act_form([a for a in S.queue_acts(qrow(4, "stalled"), LIBS)
                                                 if a["do"] == "queue-remove"][0], "/queue"))
        self.assertNotIn("neutral", S.ACT_FIELDS)                             # never posted
        f = {"do": "queue-remove", "instance": "radarr", "title": "Film 3", "item": "3", "queue": "3"}
        t = S.confirm_flat(S.act_confirm_text(f, {"protocol": "usenet", "unpacking": True}))
        self.assertIn("It is still unpacking.", t)
        self.assertIn("won't import it by itself", t)
        self.assertIn("finishes unpacking it. Once it is done", t)
        plain = S.confirm_flat(S.act_confirm_text(f, {"protocol": "usenet"}))
        self.assertNotIn("still unpacking", plain)
        tor = S.confirm_flat(S.act_confirm_text(f, {"protocol": "torrent", "unpacking": True}))
        self.assertIn("It is still unpacking.", tor)
        self.assertIn("none for the deleted files, including what was being unpacked", tor)
        bl = S.confirm_flat(S.act_confirm_text(dict(f, blocklist="1"), {"protocol": "torrent", "unpacking": True}))
        self.assertIn("the deleted files, including what was being unpacked, can't be brought back", bl)
        unk = S.confirm_flat(S.act_confirm_text(f, {"unpacking": True}))
        self.assertIn("wait until it finishes unpacking", unk)

    def test_row_context_marks_an_unpacking_row(self):
        class Svc:
            report = staticmethod(lambda k: {"rows": [qrow(8, "unpacking", queue_id=8), qrow(9, "stalled",
                                                                                            queue_id=9)]})
        self.assertTrue(S.Service.queue_row_context(Svc(), "radarr", "8")["unpacking"])
        self.assertFalse(S.Service.queue_row_context(Svc(), "radarr", "9")["unpacking"])

    def test_empty_queue_is_one_card_without_filters(self):
        h = self.render([])
        self.assertIn("Nothing is downloading.", h)
        self.assertIn("Problems show here.", h)
        self.assertNotIn("The queue is clean", h)
        self.assertNotIn("The queue is empty", h)
        self.assertNotIn("<select", h)
        self.assertNotIn("id=fq", h)
        self.assertEqual(S.filter_queue({"rows": [], "normal": [], "delayed": []}, {})[1], "")
        self.assertNotIn("grab loop", h)
        loops = [{"title": "Lemon", "instance": "radarr", "grabs": 5, "imported": 0, "releases": ["a"]}]
        rep = S.clean_report("queue", {"at": AT, "rows": [], "normal": [], "delayed": [], "grab_loops": loops})
        h = S.render_queue(rep, "report only", "cmd", libs=LIBS)
        self.assertIn("Nothing is downloading.", h)
        self.assertIn("<a href='#q-grab-loops'>1 grab loop is listed below.</a>", h)
        self.assertIn("id='q-grab-loops'", h)

    def test_need_you_plural(self):
        by = {"needs_you": [qrow(1, "needs_you"), qrow(2, "needs_you"), qrow(3, "needs_you")]}
        self.assertIn("3 need you", S.queue_summary_html({}, by, None, False, []))
        self.assertIn("1 needs you", S.queue_summary_html({}, {"needs_you": [qrow(1, "needs_you")]}, None, False, []))

    def test_qbittorrent_state_in_words(self):
        self.assertEqual(S.qb_state_words("stalledDL"), "stalled: nothing is coming in")
        self.assertEqual(S.qb_state_words("metaDL"), "fetching its metadata")
        self.assertEqual(S.qb_state_words("somethingNew"), "somethingNew")
        h = self.render([qrow(5, "stalled", qb={"state": "stalledDL", "num_seeds": 0, "availability": 0.5})])
        self.assertIn("Stalled: nothing is coming in, no seeders</b>", h)
        self.assertIn("availability", h)
        self.assertNotIn("0 seeds", h)
        self.assertNotIn("stalledDL", h)
        h = self.render([qrow(5, "stalled", qb={"state": "stalledDL", "num_seeds": 3, "availability": 0.5})])
        self.assertIn("Stalled: nothing is coming in, 3 seeds", h)
        self.assertNotIn("no seeders", h)

    def test_delay_profile_is_a_category_choice(self):
        dl = [{"instance": "radarr", "title": "Held", "downloadId": "H1", "protocol": "torrent", "status": "delay"}]
        rep = {"at": AT, "rows": [qrow(6, "stalled")], "normal": [], "delayed": dl}
        _r, bar = S.filter_queue(rep, {})
        self.assertIn("<option value='delayed'>Waiting on a delay profile</option>", bar)
        r2, _ = S.filter_queue(rep, {"kind": "delayed"})
        self.assertEqual(r2["rows"], [])
        self.assertEqual(len(r2["delayed"]), 1)
        r3, _ = S.filter_queue(rep, {"kind": "stalled"})
        self.assertEqual(r3["delayed"], [])

    def test_big_demo_queue(self):
        st, h = get(DEMO.port, "/queue")
        t = text(h)
        self.assertIn("3 need you", t)
        self.assertNotIn("stalledDL", t)
        self.assertIn("Waiting on a delay profile</option>", h)


# ---------------------------------------------------------------- 4.20 quarantine, 4.F28 Apps
class QuarantineAndApps(unittest.TestCase):
    def test_quarantine_says_what_it_catches(self):
        h = S._storage_quarantine({"quarantine": {"conf": {"roots": ["/media"], "expire_days": 30}, "folders": []}}, {})
        self.assertIn("It catches only files this tool", h)
        self.assertIn("does not catch deletes made through Radarr or Sonarr", h)
        c = S.quarantine_confirm_text("on", {"roots": ["/media"], "max_per_confirm": 20})
        self.assertIn(S._e(S.QUARANTINE_CATCHES), c)
        st, h = get(DEMO.port, "/storage?view=quarantine")
        self.assertIn("It catches only files this tool", text(h))
        self.assertIn("Remove with files when its files are under one of the media folders", S.QUARANTINE_CATCHES)
        self.assertIn("its confirm says whether they go to the quarantine or the client deletes them",
                      S.QUARANTINE_CATCHES)

    def test_read_only_cutoff_row_gives_the_real_reason(self):
        # 1.0.7: a Read only row with the profile's id gets the button; one without (an older report) says why
        rows = S.fleet_rows("arr", "radarr-4k", [{"key": "cutoff-score"}], "", "radarr",
                            {"radarr-4k": {"app": "radarr", "mode": "protect"}})
        self.assertIn("No button for this row (the Apps check that found it ran on an older version", rows[0]["note"])
        self.assertNotIn("Read only here", rows[0]["note"])



if __name__ == "__main__":
    unittest.main()
