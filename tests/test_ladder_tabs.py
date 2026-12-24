"""1.1.5 (package G): Ranks and Preferences went into the Ladder's tabs and Styles. Where each piece is now: every old
address goes to its new home with its query, every group of every rank is on Groups (none cut off, LQ too), Explain has
each rank's sample, the score per profile is there on request, the legacy labels and Styles say what they said; and a
press lands where it was made (its row open, the tab it came from). Offline.
Run: python3 -m unittest tests.test_ladder_tabs -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
from ladder_facts import Ladder, read  # noqa: E402

HTML = {"Accept": "text/html"}


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        S.PAGE_PREFS.lib = None
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def get(self, path):
        code, body, _ = self.req("GET", path, headers=HTML)
        self.assertEqual(code, 200, path)
        return read(body.decode())

    def goes(self, path):
        code, _, r = self.req("GET", path, headers=HTML)
        return code, r.getheader("Location")

    def press(self, path, fields, referer=None):
        h = dict(self.origin, **HTML)
        if referer:
            h["Referer"] = self.origin["Origin"] + referer
        code, body, r = self.req("POST", path, fields, h)
        self.assertEqual(code, 303, body[:300])
        return re.sub(r"&?(?:msg|error)=[0-9a-f]{12}", "", r.getheader("Location"))

    def tab(self, page):
        hub = page.all("div", aria_label="Ladder pages")[0]
        return next(a.get("href") for a in hub.all("a") if a.get("aria-current") == "page")


class OldAddresses(Pages):
    def test_the_query_is_kept_and_the_right_tab_opens(self):
        for old, new, tab in (
                ("/tiers", "/ladder", "/ladder"),
                ("/tiers?lib=sonarr", "/ladder?lib=sonarr", "/ladder"),
                ("/tiers?lib=sonarr&q=MeGusta", "/ladder?lib=sonarr&q=MeGusta", "/ladder?tab=groups"),
                ("/tiers?sug=all", "/ladder?sug=all", "/ladder?tab=groups"),
                ("/tiers?at=legacy", "/ladder?at=legacy", "/ladder?tab=own")):
            self.assertEqual(self.goes(old), (301, new))
            page = self.get(new)
            path, _, q = tab.partition("?")
            lib = "sonarr" if "sonarr" in new else "radarr"
            self.assertEqual(self.tab(page), f"{path}?lib={lib}" + (f"&{q}" if q else ""), old)
        self.assertEqual(self.goes("/preferences?lib=sonarr"), (301, "/styles/about?lib=sonarr"))
        self.assertEqual(self.goes("/tiers/organize?lib=sonarr"), (303, "/ladder?lib=sonarr"))

    def test_a_query_that_isnt_plain_is_dropped(self):
        self.assertEqual(self.goes("/tiers?q=<b>")[1], "/ladder")

    def test_old_places_say_where_they_are_now(self):
        page = Ladder(self.get("/ladder?lib=radarr").raw() if False else self.html("/ladder?lib=radarr"))
        for i, tab in (("legacy", "own"), ("ranks-in-use", "groups"), ("suggested-ranks", "groups")):
            line = page.all("p", id=i)[0]
            self.assertEqual(line.hrefs, [f"/ladder?lib=radarr&tab={tab}#{i}"])

    def html(self, path):
        return self.req("GET", path, headers=HTML)[1].decode()

    def test_no_page_links_to_an_old_address(self):
        for u in ("/ladder", "/ladder?tab=groups&groups=1", "/ladder?tab=own", "/styles/about", "/styles", "/what-if",
                  "/what-if?group=QxR", "/profiles", "/changes", "/help", "/trash", "/dict", "/templates", "/"):
            h = self.html(u)
            self.assertEqual(re.findall(r"href='(/(?:tiers|preferences)[^']*)'", h), [], u)
            self.assertNotIn("Edit on Ladder", h, u)


class Groups(Pages):
    def section(self, q=""):
        return self.get("/ladder?lib=radarr&tab=groups" + q).all("section", id="lgroups")[0]

    def test_every_group_of_every_rank_is_there(self):
        d = self.svc.tier_ladder("radarr")
        sec = self.section()
        lis = {li.get("id"): li for li in sec.all("li", id=True)}
        self.assertEqual(len(lis), len(d["rows"]))
        self.assertTrue(any(len(r["groups"]) > S.LADDER_GROUPS_SHOWN for r in d["rows"]), "a rank past the fold's cap")
        for r in d["rows"]:
            chips = [n.text for n in lis[S.ladder_groups_id(r["tier"])].all() if "chip" in str(n.get("class") or "").split()]
            self.assertEqual(sorted(chips), sorted(str(g) for g in r["groups"]), r["cf"])
        self.assertTrue([r for r in d["rows"] if r["tier"] in S.LQ_ROW_WORDS and r["groups"]])
        self.assertIsNone(sec.all("details")[0].get("open"))       # folded until it is asked for

    def test_the_search_narrows_and_opens(self):
        sec = self.section("&q=qxr")
        self.assertIn("open", sec.all("details")[0])
        ids = [li.get("id") for li in sec.all("li", id=True)]
        self.assertIn("lg-qxr", ids)
        self.assertLess(len(ids), len(self.svc.tier_ladder("radarr")["rows"]))
        self.assertEqual(sec.all("input", name="q")[0].get("value"), "qxr")
        bad = self.section("&q=%3Cb%3Enope")
        self.assertEqual(bad.all("li", id=True), [])
        self.assertEqual(bad.all("b"), [n for n in bad.all("b") if n.text == "Each rank's release groups:"])

    def test_a_group_fills_in_the_move_and_a_sole_group_goes_to_its_rank(self):
        sec = self.section("&groups=1")
        sole = self.svc.tier_ladder("radarr")["sole"]
        for a in sec.all("a", href=True):
            if "chip" not in str(a.get("class") or "").split():
                continue
            if a.text.lower() in sole:
                self.assertRegex(a.get("href"), r"^/ladder\?lib=radarr&row=[\w-]+#lr-[\w-]+\Z")
            else:
                self.assertIn(f"group={S.urllib.parse.quote_plus(a.text)}", a.get("href"))
                self.assertTrue(a.get("href").endswith("#lmove"))

    def test_what_if_for_the_group_picked(self):
        page = self.get("/ladder?lib=radarr&group=QxR")
        self.assertTrue([h for h in page.all("section", id="lmove")[0].hrefs if h.startswith("/what-if?group=QxR")])
        card = page.all("section", data_oa="whatif")[0]
        self.assertIn("hidden", card)                              # the page script shows it
        self.assertEqual(card.all("input", name="group")[0].get("value"), "QxR")

    def test_explain_a_sample_of_each_rank(self):
        samples = S.tier_samples("radarr")
        want = {r["tier"] for r in self.svc.tier_ladder("radarr")["rows"] if samples.get(r["cf"])}
        self.assertTrue(want)
        got = {li.get("id") for li in self.section("&groups=1").all("li", id=True)
               if any(h.startswith("/explain?title=") and "instance=radarr" in h for h in li.hrefs)}
        self.assertEqual(got, {S.ladder_groups_id(t) for t in want})
        row = Ladder(self.req("GET", "/ladder?lib=radarr", headers=HTML)[1].decode()).row("qxr")
        self.assertTrue(any(h.startswith("/explain?title=") for h in row.hrefs))

    def test_ranks_in_use_is_whole(self):
        self.assertTrue(self.get("/ladder?lib=radarr&tab=groups").all(id="ranks-in-use"))


class Scores(Pages):
    def test_only_on_request_and_as_the_ladder_has_them(self):
        page = self.get("/ladder?lib=radarr")
        self.assertEqual(page.all(id="lscores"), [])
        band = page.all(id="lband")[0]
        self.assertNotIn("open", band)
        self.assertIn("/ladder?lib=radarr&scores=1#lscores", band.hrefs)
        sec = self.get("/ladder?lib=radarr&scores=1").all(id="lscores")[0]
        d = self.svc.tier_ladder("radarr")
        vs = [v for v in d["variants"] if v in d["own"]]
        self.assertEqual([th.text for th in sec.all("th")], ["rank", "Standard"] + vs)
        rows = [[td.text for td in tr.all("td")] for tr in sec.all("tr")][1:]
        self.assertEqual(len(rows), len(d["rows"]))
        for got, r in zip(rows, d["rows"]):
            self.assertEqual(got[1:], [S.fmt_n(r["scores"].get(v)) for v in ["Standard"] + vs])


class Legacy(Pages):
    def test_the_labels_are_on_the_own_tab(self):
        lv = self.svc.legacy_view("radarr")
        fold = self.get("/ladder?lib=radarr&tab=own").all(id="legacy")[0]
        self.assertNotIn("open", fold.all("details")[0])
        for r in lv["labels"]:
            self.assertIn(r["tag"], fold.text)
            if r["libs"]["radarr"]["score"] is not None:
                rid = S.ladder_row_id(r["key"])
                self.assertIn(f"/ladder?lib=radarr&row={rid[3:]}#{rid}", fold.hrefs)
        self.assertIn("open", self.get("/ladder?lib=radarr&at=legacy").all(id="legacy")[0].all("details")[0])

    def test_the_preset_says_what_it_would_stage(self):
        want = [f"{S.score_key_word(k)} {S.fmt_n(a)} → {S.fmt_n(b)}"
                for lib, k, a, b in self.svc.legacy_view("radarr")["preset"] if lib == "radarr"]
        self.assertTrue(want)
        sec = self.get("/ladder?lib=radarr&tab=own").all(id="lpreset")[0]
        self.assertEqual([li.text for li in sec.all("li")], want)
        self.assertEqual(sec.form(S.LEGACY_POST).hidden["preset"], "low")

    def test_nothing_to_stage_is_said(self):
        h = S._ladder_preset({"library": "radarr", "preset": {"rows": [], "at": "x265 Tier 7"}})
        self.assertIn("Nothing to stage", h)
        self.assertNotIn("<form", h)


class Presses(Pages):
    def test_a_press_lands_at_its_row_open(self):
        self.assertEqual(self.press(S.RANK_PLACE_POST, {"do": "down", "instance": "radarr", "key": "qxr"}),
                         "/ladder?lib=radarr&row=qxr#lr-qxr")
        # an old Preferences page still open: the same row, on the Ladder
        self.assertEqual(self.press(S.RANK_PLACE_POST, {"do": "up", "instance": "radarr", "key": "qxr",
                                                        "from": "preferences"}), "/ladder?lib=radarr&row=qxr#lr-qxr")
        self.assertEqual(self.press(S.RANK_PLACE_POST, {"do": "place", "instance": "radarr", "key": "qxr",
                                                        "place": S.RANK_PLACE_OWN, "from": "ladder"}),
                         "/ladder?lib=radarr&row=qxr#lr-qxr")
        self.assertEqual(self.press(S.LEGACY_STEP_POST, {"do": "up", "instance": "radarr", "key": "legacy264"}),
                         "/ladder?lib=radarr&row=legacy264#lr-legacy264")

    def test_a_rank_of_your_own(self):
        add = {"do": "add", "instance": "radarr", "name": "My Rank", "groups": "ZZNEW", "codec": "any",
               "place": next(p for p in self.places()), "confirmed": "1"}
        self.assertEqual(self.press(S.CTIER_POST, add), "/ladder?lib=radarr&row=my-rank#lr-my-rank")
        # a refusal of the form lands on the form's tab
        self.assertEqual(self.press(S.CTIER_POST, dict(add, name="<bad>")), "/ladder?lib=radarr&tab=own")
        self.assertEqual(self.press(S.CTIER_POST, {"do": "remove", "instance": "radarr", "key": "My Rank",
                                                   "confirmed": "1"}), "/ladder?lib=radarr&tab=own&open=My%20Rank")

    def places(self):
        form = self.get("/ladder?lib=radarr&tab=own").all(id="own")[0].form(S.CTIER_POST, do="add")
        return [p for p in form.offers("place") if p]

    def test_unstage_without_script_returns_to_its_tab(self):
        for ref, want in (("/ladder?lib=sonarr&tab=groups", "/ladder?lib=sonarr&tab=groups"),
                          ("/ladder?lib=sonarr&at=legacy", "/ladder?lib=sonarr&tab=own"),
                          ("/ladder?lib=sonarr&tab=nope", "/ladder?lib=sonarr"),
                          ("/ladder?lib=sonarr", "/ladder?lib=sonarr"),
                          ("/queue?tab=groups", "/ladder?lib=sonarr"),
                          (None, "/ladder?lib=sonarr")):
            self.press("/changes/move", {"group": "ZZNEW", "tier": "qxr"})
            self.assertEqual(self.press("/changes/remove", {"index": "0", "back": "ladder", "lib": "sonarr"}, ref), want, ref)
        # another host's Referer says nothing
        self.assertEqual(S.ladder_unstage_dest({"back": "ladder", "lib": "sonarr"}, "http://evil/ladder?tab=groups", "h:1"),
                         "/ladder?lib=sonarr")
        self.assertIsNone(S.ladder_unstage_dest({"index": "0"}, "http://h:1/ladder?tab=groups", "h:1"))


class Styles(Pages):
    def test_it_says_what_preferences_said(self):
        page = self.get("/styles/about?lib=radarr")
        for i in ("ladder", "lists", "guards", "others"):
            self.assertEqual(len(page.all("section", id=i)), 1, i)
        v = self.svc.preferences_view("radarr")
        self.assertEqual(len(page.all(id="lists")[0].all("table")[0].all("tr")) - 1, len(v["copies"]))
        self.assertEqual(len(page.all(id="guards")[0].all("li")), len(v["guards"]))
        self.assertIn("/ladder?lib=radarr", page.all(id="ladder")[0].hrefs)
        # the copies this library doesn't use, and what each would change (from Ranks)
        d = self.svc.tier_ladder("radarr")
        for off in [x for x in d["variants"] if x not in d["own"]]:
            self.assertIn(off, page.all(id="lists")[0].all("details")[-1].text)


class TrueWords(unittest.TestCase):
    """two lines the login choice (package D) made untrue"""

    def test_a_proxy_shows_nothing_without_a_password(self):
        h = S.render({"jobs": {}, "sweep": {"state": "running"}, "guards": [], "disk": [],
                      "security": {"proxy_seen": "2026-12-01T10:00:00", "token": False, "password": False}})
        sec = next(s for s in read(h).all("section") if "reverse proxy" in s.text)
        self.assertNotIn("anyone who reaches", sec.text)
        self.assertIn("doesn't count there", sec.text)
        self.assertIn("/settings?tab=login", sec.hrefs)

    def test_a_lost_password_ends_at_the_locked_page(self):
        last = read(S.lost_password_html("/config/state/setup-code.txt", "/config/secrets.json")).all("li")
        steps = " ".join(li.text for li in last)
        self.assertIn("locked until you choose a login", steps)
        self.assertNotIn("Open Settings", steps)


if __name__ == "__main__":
    unittest.main()
