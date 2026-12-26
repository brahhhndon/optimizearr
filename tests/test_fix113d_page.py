"""1.1.3, the third code review, PAGE: Hides and new marks when folder rows merge or split, one name for a second
qBittorrent, counts that add up on Upgrades and the upgrade search, the newest score judges a "probably fine" row, and
damaged reports. Offline; made-up titles only."""
import copy, datetime, glob, hashlib, html, json, os, random, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_routes_and_robustness as R  # noqa: E402
from test_fixhub import wj  # noqa: E402


def text(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(h))))


def rid(folder, lib="sonarr", kind="untracked-dir"):
    """a folder row's id as 1.1.2 made it"""
    return f"storage:{lib}:{kind}:{hashlib.sha1(folder.encode()).hexdigest()[:16]}"


SHOW = "/tv/Harbor (2001)"
S4, S5 = f"{SHOW}/Harbor Season 4", f"{SHOW}/Harbor Specials"       # their own rows before 1.1.3


class FolderHides(C.ServiceBase):
    """PAGE-1"""

    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={})

    def report(self, *files, kind="untracked"):
        """files: (path, why or None[, library])"""
        rows = [dict({"path": f[0], "gb": 1.0, "instances": [f[2] if len(f) > 2 else "sonarr"]},
                     **({"why": f[1]} if f[1] else {}),
                     **({"kept": "k.mkv", "kept_files": ["/k.mkv"]} if f[1] == "second" else {})) for f in files]
        wj(self.svc.state_dir, "storage-audit.json", {"at": "2026-12-20T10:00:00", "duplicates": [], "fs": dict(
            {"ran": True, "not_linked": [], "untracked": []}, **{kind: rows})})

    def rows(self):
        return {i["kind"] if i["kind"] != "not in any app" else "stray": i for i in self.svc.fix_items()
                if i["area"] == "storage"}

    def hidden(self):
        return {k: i["ignored"] for k, i in self.rows().items()}

    def upgraded(self, ignored=(), seen=()):
        """the state as 1.1.2 left it, read by a new start"""
        self.svc.ignored = ignored if isinstance(ignored, dict) else {i: "forever" for i in ignored}
        self.svc.fix_seen = {"ids": sorted(seen), "at": "2026-12-20T10:00:00"}
        self.svc.folder_hides = None
        self.svc.save()
        self.svc = self.service(jobs={})

    TWO = ((f"{S4}/a.mkv", "not-matched"), (f"{S4}/b.mkv", "not-matched"), (f"{S5}/c.mkv", "not-matched"))

    def test_merged_stays_hidden_only_when_every_old_row_was(self):
        self.report(*self.TWO)
        old = [rid(S4), rid(S5)]
        for ign, want in ((old, True), (old[:1], False), (old[1:], False), ([], False)):
            self.upgraded(ign, old)
            row, = self.rows().values()
            self.assertEqual((row["ignored"], row["new"]), (want, False), ign)
            self.assertEqual(self.hidden(), {"not matched": want})                      # the same on the next page
            again = self.service(jobs={})                                                # and after a restart
            self.assertEqual([i["ignored"] for i in again.fix_items() if i["area"] == "storage"], [want])
        self.assertEqual(self.svc.fix_scan("storage-audit"), [])

    def test_the_merged_row_has_the_id_one_of_its_old_rows_had(self):
        # a file right in the show's folder: 1.1.2's row for it has the id the merged row has now
        self.report(*self.TWO, (f"{SHOW}/loose.mkv", "not-matched"))
        self.upgraded([rid(SHOW)], [rid(SHOW), rid(S4), rid(S5)])
        self.assertEqual(self.hidden(), {"not matched": False})
        self.upgraded([rid(SHOW), rid(S4), rid(S5)])
        self.assertEqual(self.hidden(), {"not matched": True})

    def test_what_the_owner_presses_afterwards_counts(self):
        self.report(*self.TWO, (f"{SHOW}/loose.mkv", "not-matched"))
        self.upgraded([rid(SHOW), rid(S4)])
        row, = self.rows().values()
        self.svc.ignore_fix(row["id"], "forever")
        self.assertEqual(self.hidden(), {"not matched": True})
        self.svc.ignore_fix(row["id"], "0")
        self.assertEqual(self.hidden(), {"not matched": False})
        self.upgraded([rid(SHOW), rid(S4), rid(S5)])                                    # carried, then shown again
        row, = self.rows().values()
        self.svc.ignore_fix(row["id"], "0")
        self.assertEqual(self.hidden(), {"not matched": False})
        self.assertEqual(self.hidden(), {"not matched": False})

    def test_the_shortest_hide_counts(self):
        self.report(*self.TWO)
        soon = S.iso(self.svc.clock() + datetime.timedelta(days=3))
        late = S.iso(self.svc.clock() + datetime.timedelta(days=20))
        for a, b, want in ((soon, late, soon), ("forever", soon, soon), ("forever", "forever", "forever")):
            self.upgraded({rid(S4): a, rid(S5): b})
            row, = self.rows().values()
            self.assertEqual(self.svc.ignored.get(row["id"]), want)
        self.upgraded({rid(S4): "forever", rid(S5): "2026-01-01T00:00:00"})              # one ran out
        self.assertEqual(self.hidden(), {"not matched": False})

    SPLIT = ((f"{SHOW}/Season 1/a.mkv", "not-matched"), (f"{SHOW}/Season 1/b.mkv", "second"))

    def test_both_halves_of_a_split_folder(self):
        self.report(*self.SPLIT)
        for ign in ([rid(SHOW)], []):
            self.upgraded(ign, [rid(SHOW)])
            got = self.rows()
            self.assertEqual({k: (i["ignored"], i["new"]) for k, i in got.items()},
                             {"not matched": (bool(ign), False), "second copy": (bool(ign), False)})
        self.assertEqual(self.svc.fix_scan("storage-audit"), [])

    def test_split_and_merged_at_once(self):
        # Season 4 has both kinds, the specials one: only the row whose old rows were all hidden stays hidden
        self.report((f"{S4}/a.mkv", "second"), (f"{S4}/b.mkv", "not-matched"), (f"{S5}/c.mkv", "not-matched"))
        self.upgraded([rid(S4)], [rid(S4), rid(S5)])
        self.assertEqual(self.hidden(), {"second copy": True, "not matched": False})
        self.assertFalse(any(i["new"] for i in self.rows().values()))
        self.upgraded([rid(S4), rid(S5)])
        self.assertEqual(self.hidden(), {"second copy": True, "not matched": True})

    def test_an_older_report_first_then_the_split(self):
        plain = [(p, None) for p, _w in self.SPLIT]
        for press in (False, True):
            self.report(*plain)
            self.upgraded([] if press else [rid(SHOW)], [rid(SHOW)])
            row, = self.rows().values()
            if press:                                       # hidden by the owner after the update, before the split
                self.svc.ignore_fix(row["id"], "forever")
            self.svc.fix_scan("storage-audit")
            self.report(*self.SPLIT)
            self.assertEqual(self.hidden(), {"not matched": True, "second copy": True})
            self.assertFalse(any(i["new"] for i in self.rows().values()))
        self.report(*plain)
        self.upgraded([], [rid(SHOW)])
        self.svc.fix_scan("storage-audit")
        self.report(*self.SPLIT)
        self.assertEqual(self.hidden(), {"not matched": False, "second copy": False})
        self.assertEqual(self.svc.fix_scan("storage-audit"), [])

    def test_hiding_one_half_never_hides_the_other_and_a_new_kind_is_new(self):
        self.report(self.SPLIT[0])
        self.upgraded()
        row, = self.rows().values()
        self.svc.ignore_fix(row["id"], "forever")
        self.svc.fix_scan("storage-audit")
        self.report(*self.SPLIT)                            # a second copy turned up since: the owner never saw it
        got = self.rows()
        self.assertEqual({k: (i["ignored"], i["new"]) for k, i in got.items()},
                         {"not matched": (True, False), "second copy": (False, True)})
        self.assertEqual([i["kind"] for i in self.svc.fix_scan("storage-audit")], ["second copy"])

    def test_an_all_second_folder_and_other_library_names(self):
        self.report((f"{SHOW}/Season 1/b.mkv", "second", "sonarr-4k"))
        self.upgraded([rid(SHOW, "sonarr")], [rid(SHOW, "sonarr")])
        row, = self.rows().values()
        self.assertEqual((row["ignored"], row["new"]), (True, False))
        self.report((f"{SHOW}/Season 1/b.mkv", "second", "sonarr"))
        self.assertEqual(self.hidden(), {"second copy": True})

    def test_copies_stored_twice_merge_the_same_way(self):
        self.report((f"{S4}/a.mkv", None), (f"{S5}/c.mkv", None), kind="not_linked")
        old = [rid(S4, kind="not_linked-dir"), rid(S5, kind="not_linked-dir")]
        for ign, want in ((old, True), (old[:1], False)):
            self.upgraded(ign, old)
            row, = self.rows().values()
            self.assertEqual((row["ignored"], row["new"]), (want, False))

    def test_a_hide_waits_while_the_folder_is_not_listed(self):
        self.upgraded([rid(S4), rid(S5)])
        self.assertEqual(self.rows(), {})
        self.svc.save()
        self.svc = self.service(jobs={})
        self.report(*self.TWO)
        self.assertEqual(self.hidden(), {"not matched": True})


class TwoQbits(C.ServiceBase):
    """PAGE-3"""

    def test_the_server_is_named_once(self):
        svc = self.service(jobs={})
        said = "the global share limit removes torrents with their files"

        def rows(*msgs, names=("qbit-a", "qbit-b")):
            wj(svc.state_dir, "fleet.json", {"at": "2026-12-20T10:00:00", "instances": {}, "download_clients": [
                {"kind": "qbit", "client": n, "ok": True, "findings": []} for n in names], "qbit": {"findings": [
                    {"sev": "danger", "check": "qbit-share", "msg": m, "fix": "f"} for m in msgs]}})
            return [i["detail"] for i in svc.fix_items() if i["area"] == "health"]
        self.assertEqual(rows(f"qbit-b: {said}"), [f"qbit-b: {said}"])
        self.assertEqual(rows(said, names=("qbit-a",)), [f"qbit-a: {said}"])


class NewestScore(C.ServiceBase):
    """PAGE-7"""
    FILE = "Made Up Harbor (2016) [WEBDL-1080p][x264]-AAA.mkv"

    def row(self, plan=None, app="radarr", at="2026-12-20T21:00:00Z", **kw):
        """the title's Replaced with worse row, with a plan's held row"""
        svc = self.svc = self.service(jobs={})
        c = {"date": "2026-12-10T10:00:00", "release": "Made.Up.Harbor.2016.1080p.WEB.x264-BBB", "old": "Old-CCC.mkv",
             "score": 900, "old_score": 1900, "old_now_score": 1900, "change": "down", "by": "arr"}
        f = dict({"title": "Made Up Harbor" + (" S02E03" if app == "sonarr" else ""), "item": 7, "key": 7,
                  "season": 2 if app == "sonarr" else None, "flags": ["score went down"], "imports": 1, "gap": 100,
                  "managed": True, "chain": [c], "now_score": 2450, "now_file": self.FILE,
                  "now_at": "2026-12-20T13:00:00"}, **kw)
        wj(svc.state_dir, "upgrades.json", {"at": "2026-12-20T13:00:00", "days": 30, "instances": {
            app: {"app": app, "flagged": [f], "counts": {}}}})
        if plan:
            wj(svc.state_dir, "sweep-preview.json", {"schema": 1, "at": at, "rows": [dict(
                {"instance": app, "app": app, "id": 7, "title": "Made Up Harbor", "season": 2 if app == "sonarr" else "",
                 "guard": "drift", "holds": [["drift", "moved"]], "files_n": 1, "files_names": [self.FILE]}, **plan)]})
        i, = [i for i in svc.fix_items() if i["area"] == "loops"]
        return i, text(S.loop_row_item(i)[1])

    def test_a_newer_lower_score_is_no_longer_fine(self):
        i, h = self.row()
        self.assertIn("Probably fine: the file on disk scores 2,450", i["filed"])
        i, h = self.row({"score": 100})
        self.assertFalse(i.get("filed"))
        self.assertTrue(S.fix_row_live(i))
        self.assertNotIn("Probably fine", h)
        self.assertIn("Radarr/Sonarr scores this file 100 now, less than at the last audit", h)
        self.assertNotIn("2,450", h)
        self.assertIn("less", text(S.loop_verdict(["score went down"], i["chain"])) + h)

    def test_only_the_same_file_and_a_newer_plan(self):
        for plan, at in (({"score": 100}, "2026-12-19T01:00:00Z"), ({"score": 100, "files_names": ["Other.mkv"]}, None),
                         ({"score": 2450}, None), ({"score": 2000}, None), ({"score": None}, None), ({"score": 3000}, None)):
            i, _h = self.row(plan, **({"at": at} if at else {}))
            self.assertTrue(i.get("filed"), plan)
        self.assertIn("scores 2,000, above the 1,900", self.row({"score": 2000})[0]["filed"])       # still fine, by the newest
        # a real drop is never filed by a plan's higher score
        self.assertFalse(self.row({"score": 5000}, now_score=1000)[0].get("filed"))

    def test_a_season_names_the_file_or_says_it_cannot(self):
        words = "S02E03's file ({}) scored 2,450 when it was grabbed and scores {} now: the scores moved, not the file{}"
        more = " (2 more of its files dropped too)"
        ep = dict(app="sonarr")
        i, h = self.row({"score": 60, "files_n": 8, "files_names": [], "holds": [["drift", words.format(self.FILE, "1,200", more)]]},
                        **ep)
        self.assertFalse(i.get("filed"))
        self.assertEqual(i["chain"]["now_score"], 1200)                       # its own score, not the season's lowest
        i, h = self.row({"score": 60, "files_n": 8, "files_names": [], "holds": [["drift", words.format("B.mkv", "60", more)]]},
                        **ep)
        self.assertFalse(i.get("filed"))
        self.assertIn("has a file of this season at 60, but doesn't say which one", h)
        self.assertIn("has a file of this season at 60", text(S.render_upgrades(     # and on Upgrades' short row
            self.svc.report("upgrades"), libs=self.svc.libs(), q={}, loops=S.upgrades_loops_tally(self.svc, {}))))
        # only another file dropped, or no file's score moved: nothing against this one
        for holds in ([["drift", words.format("B.mkv", "60", "")]], [["handpicked", "by hand"]]):
            self.assertTrue(self.row({"score": 60, "files_n": 8, "files_names": [], "holds": holds}, **ep)[0].get("filed"))

    def test_a_file_the_owner_marked_since_keeps_the_audits_score(self):
        self.row({"score": 100})
        os.makedirs(os.path.join(self.svc.state_dir, "journals"), exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "journals", "replace-label-20261220-200000.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": "2026-12-20T20:00:00", "phase": "ok", "instance": "radarr", "path": "/moviefile/70",
                                 "body": {"releaseGroup": "LEGACYREPLACE"}}) + "\n")
        wj(self.svc.state_dir, "import-check.json", {"at": "2026-12-20T12:00:00", "instances": {"radarr": {
            "app": "radarr", "rows": [{"title": "Made Up Harbor", "item_id": 7, "file_id": 70, "problems": []}]}}})
        i, = [i for i in self.svc.fix_items() if i["area"] == "loops"]
        self.assertTrue(i.get("filed"))

    def test_a_marked_title_no_other_report_lists(self):
        """the journal's own title is enough: a pressed file soon leaves the lists that hold its file id"""
        for app, title, filed in (("radarr", "Made Up Harbor (2016)", True), ("radarr", "Made Up Harbor (1999)", False),
                                  ("sonarr", "Made Up Harbor (2016) S02", True), ("sonarr", "Made Up Harbor (2016) S03", False)):
            with self.subTest(app=app, title=title):
                self.row({"score": 100}, app=app, year=2016)
                os.makedirs(os.path.join(self.svc.state_dir, "journals"), exist_ok=True)
                with open(os.path.join(self.svc.state_dir, "journals", "replace-real-20261220-200000.jsonl"), "w") as fh:
                    fh.write(json.dumps({"at": "2026-12-20T20:00:00", "phase": "ok", "instance": app, "title": title,
                                         "path": "/moviefile/70" if app == "radarr" else "/episodefile/70",
                                         "body": {"releaseGroup": "LEGACYREPLACE"}}) + "\n")
                i, = [i for i in self.svc.fix_items() if i["area"] == "loops"]
                self.assertEqual(bool(i.get("filed")), filed)


class Counts(C.ServiceBase):
    """PAGE-4, PAGE-5"""

    def flagged(self, n, old=1900, now=100, **kw):
        return dict({"title": f"Film {n}", "item": n, "key": n, "season": None, "flags": ["score went down"], "imports": 1,
                     "gap": 100, "managed": True, "now_score": now, "now_file": "x-AAA.mkv", "now_at": "2026-12-20T13:00:00",
                     "chain": [{"date": "2026-12-10T10:00:00", "release": "Y-BBB", "old": "Old-CCC.mkv", "score": 90,
                                "old_score": old, "old_now_score": old, "change": "down", "by": "arr"}]}, **kw)

    def funnel(self, *rows, hide=(), rested=None):
        svc = self.service(jobs={})
        rep = {"at": "2026-12-20T13:00:00", "days": 30, "instances": {"radarr": {
            "app": "radarr", "flagged": list(rows), "counts": {"down": len(rows)}, "imports": 9}}}
        wj(svc.state_dir, "upgrades.json", rep)
        for x in hide:
            svc.ignored[f"loops:radarr:{x}"] = "forever"
        with mock.patch.object(svc, "loop_rested", lambda: rested or {}):
            lp = S.upgrades_loops_tally(svc, {})
        h = S.render_upgrades(svc.report("upgrades"), loops=lp, libs=svc.libs(), q={})
        return text(re.search(r"<p class='mut ufunnel'>.*?</p>", h, re.S).group(0))

    def test_the_parts_add_up_to_the_to_do_number(self):
        h = self.funnel(self.flagged(1), self.flagged(2), self.flagged(3), self.flagged(4, now=2500), hide=(3,))
        self.assertIn("4 scored lower: 2 still worse or looping, 1 better now or no real drop, 1 resting, hidden or handled "
                      "since", h)
        self.assertIn("→ 2 to do", h)

    def test_a_resting_loop_is_said_apart(self):
        rows = (self.flagged(1), self.flagged(2, old=120, gap=5))
        with mock.patch.object(S, "loop_rest_worse", lambda r, until: None):
            h = self.funnel(*rows, rested={"radarr:2:": 1797200000})
        self.assertIn("2 scored lower: 1 still worse or looping, 1 resting, hidden or handled since", h)
        self.assertIn("→ 1 to do", h)

    def test_the_held_link_says_its_list_is_longer(self):
        svc = self.service(jobs={})
        with open(os.path.join(svc.state_dir, "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\n")
            fh.write('radarr,radarr,1,F,,1,x264,1,r,"held: picked by hand"\nradarr,radarr,2,F,,1,x264,1,r,""\n')
        wj(svc.state_dir, "sweep-preview.json", {"at": "2026-12-20T21:00:00Z", "held": {"drift": 3, "until": 9}, "rows": []})
        self.assertIn("1 held by its guards (see why; that list also has 2 it searched before)",
                      text(S.sweep_progress_html(svc.sweep_progress())))
        wj(svc.state_dir, "sweep-preview.json", {"at": "2026-12-20T21:00:00Z", "held": {"drift": 1, "until": 9}, "rows": []})
        self.assertIn("1 held by its guards (see why).", text(S.sweep_progress_html(svc.sweep_progress())))


# ---------------------------------------------------------------------------------------------------- PAGE-8
BROKEN = (None, [], {}, "x", -1, 1.5, True, [None], ["x"], [[1]], [[]], {"a": None}, "GONE", 10 ** 15)
FUZZ_PAGES = ["/fix?ignored=1", "/upgrades", "/queue", "/storage", "/storage?view=space", "/apps", "/language"]


def shapes(o, p=(), out=None):
    """every place in a report, one per shape: a list's items and an object keyed by names count as one"""
    out = {} if out is None else out
    if p:
        out.setdefault(tuple(k if isinstance(k, str) and re.match(r"[a-z_0-9]{1,30}\Z", k) else "*" for k in p), p)
    for k, v in (list(o.items())[:40] if isinstance(o, dict) else enumerate(o[:4]) if isinstance(o, list) else ()):
        shapes(v, p + (k,), out)
    return out


def break_at(o, p, v):
    """the value at p, in every item of the lists on the way, becomes v ("GONE": its key is taken out)"""
    if len(p) > 1:
        for x in o if isinstance(o, list) else [o[p[0]]] if isinstance(o, dict) and p[0] in o else []:
            break_at(x, p[1:], v)
    elif isinstance(o, dict) and p[0] in o:
        if v == "GONE":
            del o[p[0]]
        else:
            o[p[0]] = copy.deepcopy(v)
    elif isinstance(o, list) and isinstance(p[0], int) and p[0] < len(o):
        o[p[0]] = copy.deepcopy(v)


class DamagedReports(R.Demo):
    def titles(self):
        rep = self.svc.report("upgrades")
        return [S.title_href(n, r["flagged"][0]["item"]) for n, r in rep["instances"].items() if r["flagged"]][:1]

    def answers(self, pages, why):
        for p in pages:
            st, _h, body = self.get(p)
            self.assertLess(st, 500, f"{p}: {why}: {text(body)[-300:]}")

    def test_the_chain_that_took_upgrades_down(self):
        path = os.path.join(self.svc.state_dir, "upgrades.json")
        rep = json.loads(_testenv.read(path, encoding="utf-8"))
        n = next(n for n, r in rep["instances"].items() if r.get("flagged"))
        for v in (-1, "x", {"a": 1}, [None], None, True):
            rep["instances"][n]["flagged"][0]["chain"] = v
            wj(self.svc.state_dir, "upgrades.json", rep)
            self.answers(["/upgrades", "/upgrades?q=a", "/fix?area=loops"], f"chain {v!r}")

    def test_a_kept_twice_copy_with_a_broken_library_name(self):
        path = os.path.join(self.svc.state_dir, "storage-audit.json")
        rep = json.loads(_testenv.read(path, encoding="utf-8"))
        for d in rep["duplicates"]:
            d["app"], d["copies"][0]["instance"] = "radarr", [[1]]
        wj(self.svc.state_dir, "storage-audit.json", rep)
        with mock.patch.object(self.svc, "deleted_since", lambda *_a: {("radarr", 1)}):
            self.answers(["/fix?ignored=1"], "a list as the library's name")

    def test_queue_with_a_broken_library_or_reason_in_every_row(self):
        path = os.path.join(self.svc.state_dir, "queue-clean.json")
        rep = json.loads(_testenv.read(path, encoding="utf-8"))
        self.assertGreater(len(rep["rows"]), 1)
        for key in ("instance", "category"):
            for v in ([[1]], [], {"a": None}):
                bad = dict(rep, rows=[dict(r, **{key: v}) for r in rep["rows"]])
                wj(self.svc.state_dir, "queue-clean.json", bad)
                self.answers(["/queue", "/queue/strikes"], f"{key} {v!r}")

    def test_random_damage_with_fixed_seeds(self):
        """dozens of broken values at once in every report these pages read (a wrong type, an empty list, a missing key,
        at any depth): no page may fail. A longer run finds more; what it found is fixed"""
        sd, rnd = self.svc.state_dir, random.Random(1131)
        wj(sd, "watch-audit.json", dict(at=S.datetime.datetime.now().isoformat(timespec="seconds"), rows=[], uhd_unplayed={
            "window_days": 730, "since": "2020-01-01", "why": "", "young": False, "kept": {"played": 2, "poor": 1}, "not_read": ["radarr"],
            "titles": [{"app": "radarr", "lib": "radarr-4k", "item": i, "hd": "radarr", "hd_item": i, "title": f"Made Up {i}", "year": 2001,
                        "hd_res": 1080, "last": "2020-02-02", "files": [[i, 10 ** 10]]} for i in (1, 2)]}))
        base = {}
        for f in sorted(glob.glob(os.path.join(sd, "*.json"))):
            if os.path.basename(f) not in ("service.json", "secrets.json"):
                base[os.path.basename(f)] = json.loads(_testenv.read(f, encoding="utf-8"))
        cases = [(f, p, v) for f in base for p in shapes(base[f]).values() for v in BROKEN]
        self.assertGreater(len(cases), 5000)
        rnd.shuffle(cases)
        pages = FUZZ_PAGES + self.titles()
        for k in range(12):
            batch, now = cases[k * 60:k * 60 + 60], copy.deepcopy(base)
            for f, p, v in batch:
                break_at(now[f], p, v)
            for f, d in now.items():
                wj(sd, f, d)
            self.answers(pages, "; ".join(f"{f} {p} = {v!r}" for f, p, v in batch))


if __name__ == "__main__":
    unittest.main()
