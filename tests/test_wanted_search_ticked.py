"""Wanted's tick boxes and Search the ticked… (1.3.0, M7-6; docs/write-gates.md, To fix's bulk forms): To fix's own bulk search, at
most 10 a press and inside the searches a day. The ids come from the service's own Wanted reads. Made-up names."""
import datetime, json, os, re, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402

LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}


def movie(i, **kw):
    return dict({"item": i, "title": f"Made <Up> {i}", "year": 2001, "date": "2001-02-03", "kind": "digital", "available": True}, **kw)


def ep(i, e, s=1, **kw):
    return dict({"item": i, "ep_id": i * 100 + s * 10 + e, "season": s, "episode": e, "title": f"Show {i}", "ep_title": "x",
                 "date": "2001-02-03T01:00:00Z"}, **kw)


class Boxes(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def html(self, app, rows, **kw):
        return S._wanted_list_html([(app, app, r) for r in rows], "/wanted?lib=" + app, LIBS, **kw)

    @staticmethod
    def ids(h):
        return re.findall(r"name=id value='([^']+)'", h)

    def test_a_box_only_where_there_is_a_search(self):
        h = self.html("radarr", [movie(1), movie(2, available=False), movie(0)])
        self.assertEqual(self.ids(h), ["wanted:radarr:1:0"])
        self.assertIn("Select Made &lt;Up&gt; 1 (2001) for Search the ticked", h)
        self.assertEqual(h.count(f"<form id={S.WANTED_TICK_FORM} "), 1)
        self.assertIn(f"action='{S.FIX_BULK_ACT_POST}'", h)
        self.assertIn("name=kind value=search", h)
        self.assertNotIn("name=id", self.html("radarr", [movie(2, available=False)]))
        self.assertNotIn(S.WANTED_TICK_FORM, self.html("radarr", [movie(2, available=False)]))

    def test_a_season_has_one_and_so_has_each_episode(self):
        self.assertEqual(self.ids(self.html("sonarr", [ep(7, 1), ep(7, 2)])),
                         ["wanted:sonarr:7:s1", "wanted:sonarr:7:711", "wanted:sonarr:7:712"])
        self.assertEqual(self.ids(self.html("sonarr", [ep(7, 1), ep(7, 2, s=2)])), ["wanted:sonarr:7:711", "wanted:sonarr:7:722"])
        self.assertEqual(self.ids(self.html("sonarr", [ep(7, 1)])), ["wanted:sonarr:7:711"])

    def test_not_on_the_calendar(self):
        self.assertNotIn("name=id", S._calendar_html([("radarr", "radarr", movie(1))], "/wanted?lib=radarr", LIBS))

    def test_off_without_a_login_and_with_report_only(self):
        with mock.patch.object(S, "REPORT_ONLY_FN", lambda: True):
            self.assertIn("disabled title='All changes are paused", self.html("radarr", [movie(1)]))
        S.PAGE_AUTH_FN = lambda: None
        self.assertRegex(self.html("radarr", [movie(1)]), "disabled title='[^']+'>Search the ticked…")


class Count(D.HttpBase):
    def test_both_kinds_of_search_of_a_day(self):
        self.start()
        now = time.time()
        d = self.svc.state_dir
        os.makedirs(os.path.join(d, "journals"), exist_ok=True)
        self.assertEqual(S.searches_last_day(d, now), 0)
        with open(os.path.join(d, "sweep-state.json"), "w") as fh:
            json.dump({"radarr:1:": now - 5, "radarr:2:": now - 90000, "_x": now}, fh)

        def row(ago, phase="attempt", path="/command", name="MoviesSearch"):
            return json.dumps({"at": datetime.datetime.fromtimestamp(now - ago).isoformat(), "path": path, "phase": phase, "body": {"name": name}}) + "\n"
        day = datetime.datetime.fromtimestamp(now)
        with open(os.path.join(d, "journals", f"actions-{day:%Y%m%d}.jsonl"), "w") as fh:
            fh.write(row(9) + row(9, "ok") + row(8, name="EpisodeSearch") + row(7, name="RefreshMovie") + row(90000) + "cut off")
        self.assertEqual(S.searches_last_day(d, now), 3)
        with mock.patch.object(T, "page_searches", lambda *a, **k: "it can't be read"):
            self.assertIsNone(S.searches_last_day(d, now))
        with open(os.path.join(d, "sweep-state.json"), "w") as fh:
            fh.write("{")
        self.assertIsNone(S.searches_last_day(d, now))


class Press(D.HttpBase):
    html = ST.Page.html
    BACK = "/wanted?lib=radarr"

    def setUp(self):
        super().setUp()
        self.start()
        self.ck = dict(self.origin, Accept="text/html", **ST.Page.set_password(self))
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.sent = []
        self.svc.act = lambda f: self.sent.append(f) or {"ok": True}
        self.svc.wanted_libs = lambda: LIBS
        self.svc.wanted_cache = {
            ("radarr", 1, "newest"): (0, {"instance": "radarr", "app": "radarr", "missing": {"rows": [movie(i) for i in range(1, 15)]
                                                                                            + [movie(99, available=False)]}}),
            ("sonarr", 1, "newest"): (0, {"instance": "sonarr", "app": "sonarr", "cutoff": {"rows": [ep(7, 1), ep(7, 2), ep(8, 1)]}}),
            ("gone", 1, "newest"): (0, {"instance": "gone", "app": "radarr", "missing": {"rows": [movie(1)]}})}
        self.cap(0)

    def cap(self, n):
        self.svc.cfg.setdefault("sweep", {})["max_searches_per_day"] = n

    def post(self, ids, *more, kind="search", back=None, hd=None):
        return self.req("POST", S.FIX_BULK_ACT_POST, hd or self.ck,
                        [("kind", kind), ("back", back or self.BACK)] + [("id", i) for i in ids] + list(more))

    def confirm(self, ids):
        code, body, _ = self.post(ids)
        self.assertEqual(code, 200)
        self.assertEqual(self.sent, [])
        return body.decode()

    def go(self, h):
        cmds = [("cmd", c) for c in re.findall(r"name=cmd value='([^']+)'", h)]
        ids = re.findall(r"name=id value='([^']+)'", h)
        code, _, hd = self.post(ids, *cmds, ("confirmed", "1"))
        self.assertEqual(code, 303)
        t = time.time() + 10
        while len(self.sent) < len(cmds) and time.time() < t:
            time.sleep(0.02)
        return hd["Location"]

    def refused(self, *a, words, **kw):
        code, _, hd = self.post(*a, **kw)
        self.assertEqual(code, 303)
        self.assertIn("error=", hd["Location"])
        self.assertTrue(hd["Location"].startswith("/wanted"), hd["Location"])
        self.assertIn(words, str(list(self.svc.flash.values())[-1]))
        self.assertEqual(self.sent, [])

    def test_the_list_then_each_as_its_own_search(self):
        h = self.confirm(["wanted:radarr:1:0", "wanted:sonarr:8:811", "wanted:radarr:99:0", "wanted:radarr:5000:0", "wanted:gone:1:0"])
        self.assertIn("Made &lt;Up&gt; 1 (2001)", h)
        self.assertIn("Show 8 · S01E01", h)
        self.assertEqual(h.count(S._e(S.WANTED_GONE_WORDS)), 3)
        self.assertNotIn("name=understood", h)
        self.go(h)
        self.assertEqual([(f["do"], f["instance"], f["item"], f.get("episode")) for f in self.sent],
                         [("search", "radarr", "1", None), ("episode-search", "sonarr", "8", "811")])
        self.assertTrue(all(f["bulk"] == "2" for f in self.sent))

    def test_a_season_is_searched_once(self):
        p = self.svc.fix_bulk_plan("search", ["wanted:sonarr:7:s1", "wanted:sonarr:7:711", "wanted:sonarr:7:712"])
        self.assertEqual([(f["do"], f["season"]) for _r, _t, _l, f in p["cmds"]], [("search", "1")])

    def test_ten_a_press(self):
        p = self.svc.fix_bulk_plan("search", [f"wanted:radarr:{i}:0" for i in range(1, 15)])
        self.assertEqual((len(p["cmds"]), p["over"], p["room"]), (10, 4, None))

    def test_inside_the_searches_a_day(self):
        self.cap(20)
        ids = [f"wanted:radarr:{i}:0" for i in range(1, 15)]
        with mock.patch.object(S, "searches_last_day", lambda *a: 17):
            h = self.confirm(ids)
            self.assertIn("leaves room for 3 more", h)
            self.assertEqual(h.count("name=cmd"), 3)
        with mock.patch.object(S, "searches_last_day", lambda *a: 20):
            self.refused(ids, words="20 searches a day is used up")
        with mock.patch.object(S, "searches_last_day", lambda *a: None):
            self.refused(ids, words="can't be counted")

    def test_counted_again_before_each(self):
        self.cap(20)
        h = self.svc.fix_bulk_plan("search", ["wanted:radarr:1:0", "wanted:radarr:2:0", "wanted:radarr:3:0"])
        n = iter((17, 17, 18, 20))
        with mock.patch.object(S, "searches_last_day", lambda *a: next(n)):
            r = self.svc.fix_bulk_send("search", h["ids"], [S.fix_bulk_key(c[3]) for c in h["cmds"]], self.BACK)
        self.assertEqual(len(self.sent), 2)
        self.assertIn("Not sent (1)", r["message"])

    def test_only_a_search_and_never_beside_to_fix_rows(self):
        self.refused(["wanted:radarr:1:0"], kind="unmonitor", words="")
        self.refused(["wanted:radarr:1:0"], kind="refresh", words="")
        self.refused(["wanted:radarr:1:0", "language:x"], words="")
        self.refused(["wanted:radarr:99:0"], words="nothing to send")

    def test_a_forged_command_and_report_only(self):
        self.refused(["wanted:radarr:1:0"], ("cmd", "search|radarr|2||||"), ("confirmed", "1"), words=S.WANTED_GONE_WORDS)
        with mock.patch.object(self.svc, "report_only_on", lambda: True):
            self.assertEqual(self.post(["wanted:radarr:1:0"])[0], 409)
        self.assertEqual(self.post(["wanted:radarr:1:0"], hd=dict(self.ck, Origin="http://evil.invalid"))[0], 403)
        self.assertEqual(self.sent, [])

    def test_nothing_ticked_goes_back_to_the_list(self):
        code, _, hd = self.post([])
        self.assertEqual((code, hd["Location"].startswith(self.BACK), "note=" in hd["Location"]), (303, True, True))


if __name__ == "__main__":
    unittest.main()
