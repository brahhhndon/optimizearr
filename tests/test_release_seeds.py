"""1.0.8 backlog 5 and 42: Interactive Search's peer counts. arrtool keeps seeders and leechers apart from "unknown"
(the indexer left it out) and Usenet (no peers to count); the page marks a torrent with no seeders (a "no seeds"
badge, a dimmed row and a sentence, never color alone), notes 1-2 seeds, never hides or reorders by default, offers
"Most seeders first" and "Hide no seeds" as plain GET links on the result's /act/wait page (fixed allow-lists), and
sends a no-seed Grab anyway… through a confirm page. The Grab write itself is unchanged.
Run: python3 -m unittest discover -s tests -v"""
import os
import re
import sys
import threading
import time
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_page_routes as PR  # noqa: E402

F = {"instance": "radarr", "item": "7", "title": "Oak Tree", "do": "releases"}


def rel(guid, proto="torrent", seeders=None, leechers=None, score=100, title=None, **kw):
    r = {"guid": guid, "indexerId": 1, "title": title or f"Oak.Tree.{guid}", "protocol": proto, "score": score,
         "seeders": seeders, "leechers": leechers}
    r.update(kw)
    return r


def rows_in(h):
    """the release titles in the order the table shows them"""
    return re.findall(r"<span class=t>([^<]*)</span>", h)


class ReleaseRow(unittest.TestCase):
    def row(self, **kw):
        return T.release_row(dict({"guid": "g", "title": "x"}, **kw))

    def test_seeders_and_leechers_both_kept(self):
        r = self.row(protocol="torrent", seeders=12, leechers=3)
        self.assertEqual((r["seeders"], r["leechers"]), (12, 3))

    def test_zero_is_zero_and_missing_is_unknown(self):
        r = self.row(protocol="torrent", seeders=0, leechers=0)
        self.assertEqual((r["seeders"], r["leechers"]), (0, 0))
        r = self.row(protocol="torrent")
        self.assertEqual((r["seeders"], r["leechers"]), (None, None))
        r = self.row(protocol="torrent", seeders=0)
        self.assertEqual((r["seeders"], r["leechers"]), (0, None))

    def test_junk_is_unknown(self):
        for bad in ("5", 2.0, True, -1, [1], {"n": 1}):
            r = self.row(protocol="torrent", seeders=bad, leechers=bad)
            self.assertEqual((r["seeders"], r["leechers"]), (None, None), bad)

    def test_usenet_has_no_peer_counts(self):
        r = self.row(protocol="usenet", seeders=0, leechers=0)
        self.assertEqual((r["seeders"], r["leechers"]), (None, None))
        r = self.row(seeders=4)                                  # no protocol: not counted either
        self.assertIsNone(r["seeders"])


class Marks(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def page(self, rows, tok=None, view=None):
        return S.render_releases({"releases": rows, "total": len(rows)}, F, "/title?lib=radarr&id=7", tok=tok,
                                 view=view)

    def test_kinds(self):
        self.assertEqual(S.release_seeds(rel("a", "usenet", 0, 0)), "usenet")
        self.assertEqual(S.release_seeds(rel("a")), "unknown")
        self.assertEqual(S.release_seeds(rel("a", seeders=0)), "none")
        self.assertEqual(S.release_seeds(rel("a", seeders=2)), "few")
        self.assertEqual(S.release_seeds(rel("a", seeders=3)), "ok")

    def test_no_seeds_badge_dim_row_and_sentence(self):
        h = self.page([rel("dead", seeders=0, leechers=4)])
        self.assertIn("<tr class=rdead>", h)
        self.assertIn("<span title='0 seeders, 4 leechers'>0 / 4</span>", h)
        self.assertRegex(h, r"<span class='pill p-warn nseed' title='No seeders reported, 4 leechers: [^']+'>"
                            r"no seeds</span>")
        self.assertIn("<div class=nseedw>No seeders reported, 4 leechers: it will likely stall", h)

    def test_no_seeds_wording_by_leechers(self):
        self.assertIn("No seeders and no leechers reported: it will likely never download.",
                      self.page([rel("d", seeders=0, leechers=0)]))
        h = self.page([rel("d", seeders=0)])
        self.assertIn("No seeders reported (leechers unknown)", h)
        self.assertIn("title='0 seeders. Leechers not reported'>0</span>", h)

    def test_usenet_and_unknown_never_marked(self):
        h = self.page([rel("u", "usenet", 0, 0), rel("q")])
        self.assertNotIn("rdead", h)
        self.assertNotIn("no seeds", h)
        self.assertNotIn("few seeds", h)
        self.assertIn("title='Usenet: no seeders or leechers to count'>–</span>", h)
        self.assertIn("title='The indexer did not report seeders'>?</span>", h)
        self.assertEqual(h.count(">Grab</button>"), 2)

    def test_few_seeds_note(self):
        h = self.page([rel("a", seeders=1, leechers=9), rel("b", seeders=2), rel("c", seeders=3)])
        self.assertEqual(h.count(">few seeds</div>"), 2)
        self.assertIn("title='Only 1 seeder: it may download slowly or stall'", h)
        self.assertNotIn("rdead", h)

    def test_grab_anyway_stays_on_every_row(self):
        h = self.page([rel("dead", seeders=0, leechers=0), rel("ok", seeders=50),
                       rel("rej", seeders=0, rejected=True)])
        self.assertEqual(h.count("name='seeds' value='0'"), 2)
        self.assertEqual(h.count(">Grab anyway…</button>"), 2)
        self.assertEqual(h.count("<button class='pri'"), 1)            # only the seeded one is the primary Grab
        self.assertIn("aria-label='Grab anyway: Oak Tree…'", h)

    def test_both_marks_on_one_row(self):
        res = {"releases": [rel("dead", seeders=0, score=10)], "total": 1, "current": {"score": 500}}
        h = S.render_releases(res, F, "/x")
        self.assertIn("<tr class='rlow rdead'>", h)

    def test_escaping(self):
        h = self.page([rel("x", seeders=0, title="<b>Oak</b>'s.x265", indexer="<i>idx</i>")])
        self.assertNotIn("<b>Oak</b>", h)
        self.assertIn("&lt;b&gt;Oak&lt;/b&gt;&#x27;s.x265", h.replace("&#39;", "&#x27;"))
        self.assertNotIn("<i>idx</i>", h)

    def test_default_keeps_order_and_rows(self):
        rows = [rel("a", seeders=0), rel("b", "usenet"), rel("c", seeders=40), rel("d")]
        h = self.page(rows, tok="0123456789abcdef")
        self.assertEqual(rows_in(h), ["Oak.Tree.a", "Oak.Tree.b", "Oak.Tree.c", "Oak.Tree.d"])

    def test_sort_by_seeders(self):
        rows = [rel("a", seeders=0), rel("b", "usenet"), rel("c", seeders=40), rel("d"), rel("e", seeders=2)]
        h = self.page(rows, tok="0123456789abcdef", view={"sort": "seeders", "hide": ""})
        # known counts first, most first; Usenet and unreported after them in the arr's order
        self.assertEqual(rows_in(h), ["Oak.Tree.c", "Oak.Tree.e", "Oak.Tree.a", "Oak.Tree.b", "Oak.Tree.d"])

    def test_hide_no_seeds_keeps_usenet_and_unknown(self):
        rows = [rel("a", seeders=0), rel("b", "usenet", 0, 0), rel("c", seeders=4), rel("d")]
        h = self.page(rows, tok="0123456789abcdef", view={"sort": "", "hide": "noseeds"})
        self.assertEqual(rows_in(h), ["Oak.Tree.b", "Oak.Tree.c", "Oak.Tree.d"])
        self.assertIn("1 torrent with no seeders hidden.", h)
        h = self.page([rel("a", seeders=0)], tok="0123456789abcdef", view={"sort": "", "hide": "noseeds"})
        self.assertIn("Every release here is a torrent with no seeders", h)

    def test_view_links(self):
        rows = [rel("a", seeders=0), rel("c", seeders=4)]
        h = self.page(rows, tok="0123456789abcdef", view={"sort": "seeders", "hide": ""})
        self.assertIn("<a href='/act/wait?t=0123456789abcdef&amp;sort=seeders' aria-current=page>Most seeders first"
                      "</a>", h)
        self.assertIn("<a href='/act/wait?t=0123456789abcdef'>Best first</a>", h)
        self.assertIn("href='/act/wait?t=0123456789abcdef&amp;sort=seeders&amp;hide=noseeds'>Hide no seeds (1)</a>",
                      h)
        # no token (or a bad one): no links, nothing else changes
        for tok in (None, "<x>"):
            self.assertNotIn("Most seeders first", self.page(rows, tok=tok))

    def test_view_allow_list(self):
        self.assertEqual(S.release_view({"sort": ["seeders"], "hide": ["noseeds"]}),
                         {"sort": "seeders", "hide": "noseeds"})
        for junk in ({"sort": ["score"], "hide": ["all"]}, {"sort": ["seeders\n"], "hide": ["noseeds "]},
                     {"sort": [], "hide": None}, None, {"sort": "<script>"}):
            self.assertEqual(S.release_view(junk), {"sort": "", "hide": ""}, junk)


class ConfirmText(unittest.TestCase):
    def test_wording(self):
        f = {"do": "grab", "instance": "radarr", "item": "7", "title": "Oak Tree", "release": "Oak.<x>", "seeds": "0"}
        self.assertTrue(S.grab_needs_confirm(f))
        t = S.confirm_flat(S.act_confirm_text(f))
        self.assertIn("Grab a release with no seeders for Oak Tree?", t)
        self.assertIn("The indexer reported <b>no seeders</b> for <b>Oak.&lt;x&gt;</b>", t)
        self.assertIn("usually stalls in the download client", t)
        self.assertIn("remove it from Radarr/Sonarr's queue", t)
        self.assertEqual(S.act_button_label(f, None), "Grab it anyway")

    def test_only_seeds_zero_asks(self):
        for seeds in ("", "1", "00", "0 ", None):
            self.assertFalse(S.grab_needs_confirm({"do": "grab", "seeds": seeds}), seeds)
        self.assertFalse(S.grab_needs_confirm({"do": "search", "seeds": "0"}))


class Routes(PR.Base):
    TOK = "00112233445566ff"

    def job(self, rows):
        self.svc.__dict__.setdefault("act_jobs", {})[self.TOK] = {
            "f": dict(F), "back": "/title?lib=radarr&id=7", "start": time.monotonic(), "done": True,
            "res": {"ok": True, "releases": rows, "total": len(rows)}, "err": ""}

    def get(self, path):
        return self.req("GET", path, self.html(self.ck))

    def test_a_slow_grab_shows_the_working_page_then_its_result(self):
        S.PAGE_AUTH_FN = lambda: "password"
        gate = threading.Event()
        self.addCleanup(gate.set)

        def act(f):
            gate.wait(10)
            return {"ok": True, "message": "Grabbed a"}
        with mock.patch.object(S, "ACT_WAIT_FIRST", 0.05), mock.patch.object(self.svc, "act", act):
            for do in ("grab", "queue-grab"):
                gate.clear()
                code, _, h = self.req("POST", "/act", self.html(dict(self.ck, **self.origin)), {
                    "do": do, "instance": "radarr", "item": "7", "confirmed": "1", "back": "/queue"})
                self.assertEqual((code, h["Location"][:12]), (303, "/act/wait?t="), do)
                self.assertIn("Working…", self.get(h["Location"])[1].decode())
                gate.set()
                for _ in range(100):
                    if self.svc.act_peek(h["Location"][12:])["done"]:
                        break
                    time.sleep(0.02)
                code, _, h = self.get(h["Location"])
                self.assertEqual((code, h["Location"][:11]), (303, "/queue?msg="))

    def test_wait_page_sorts_and_filters(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.job([rel("a", seeders=0), rel("b", seeders=9), rel("c", "usenet")])
        code, body, _ = self.get(f"/act/wait?t={self.TOK}")
        self.assertEqual(code, 200)
        self.assertEqual(rows_in(body.decode()), ["Oak.Tree.a", "Oak.Tree.b", "Oak.Tree.c"])
        code, body, _ = self.get(f"/act/wait?t={self.TOK}&sort=seeders&hide=noseeds")
        self.assertEqual(code, 200)
        self.assertEqual(rows_in(body.decode()), ["Oak.Tree.b", "Oak.Tree.c"])
        # off the allow-list: the default view, the value never echoed
        code, body, _ = self.get(f"/act/wait?t={self.TOK}&sort=%3Cscript%3E&hide=all")
        page = body.decode()
        self.assertEqual(rows_in(page), ["Oak.Tree.a", "Oak.Tree.b", "Oak.Tree.c"])
        self.assertNotIn("<script>", page)
        self.assertIn(self.TOK, self.svc.act_jobs)                        # looking again keeps the result

    def test_no_seed_grab_asks_first_then_sends_the_same_grab(self):
        form = {"do": "grab", "instance": "radarr", "item": "5", "indexer": "2", "guid": "g9", "release": "R.x265",
                "title": "Oak Tree", "seeds": "0", "back": "/fix"}
        code, body, _ = self.post(S.ACT_POST, form)
        self.assertEqual(code, 200, body[:300])
        page = body.decode()
        self.assertIn("Grab a release with no seeders for Oak Tree?", page)
        self.assertIn(">Grab it anyway</button>", page)
        self.assertEqual(self.ran, [])                                     # the confirm page sends nothing
        self.post(S.ACT_POST, dict(form, confirmed="1"))
        self.post(S.ACT_POST, {k: v for k, v in form.items() if k != "seeds"})    # no field: as before, no confirm
        self.assertEqual(len(self.ran), 2)
        for args in self.ran:
            self.assertIn("--do=grab", args)
            self.assertFalse(any("seeds" in a for a in args), args)
        self.assertEqual(self.ran[0], self.ran[1])                          # the very same write


if __name__ == "__main__":
    unittest.main()
