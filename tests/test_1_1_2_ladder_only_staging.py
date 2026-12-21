"""1.1.2 (the owner's decision of 2026-12-21): the Ladder is the only place a rank change is staged. Every page of the
demo is rendered and its forms scanned: only /ladder posts a rank or group staging route (Move a release group, the
suggested ranks, a rank move's way back, a rank's place, a legacy label's, your own ranks), and Changes' Score
override offers no rank's or legacy label's key. Ranks, What if, Changes, To fix, TRaSH and Dictionarry link to the
Ladder with the move filled in (a GET that stages nothing); the Ladder's Move a release group stages through the same
POST /changes/move and lands back on the Ladder.
Run: python3 -m unittest tests.test_1_1_2_ladder_only_staging -v"""
import collections
import html.parser
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402
import service as S  # noqa: E402

# the routes that stage a rank change: a group's rank, a rank's place or order, a legacy label's place, your own ranks
RANK_ROUTES = {"/changes/move", S.RANK_PLACE_POST, S.RANK_ORDER_POST, S.LEGACY_POST, S.LEGACY_STEP_POST, S.CTIER_POST}
# the pages a crawl from / may not reach (a What if answer, the guides' pages, a Ladder filled in)
SEEDS = ["/", "/tiers", "/tiers?sug=all", "/what-if", "/what-if?group=NTb&tier=t1", "/what-if?group=NTb&tier=lq",
         "/preferences", "/styles", "/changes", "/changes?at=add", "/profiles", "/fix?tab=suggestions", "/trash", "/dict",
         "/setup", "/ladder", "/ladder?lib=sonarr&group=NTb&tier=shipped&library=sonarr"] + \
    [f"/wizard?step={i}" for i in range(1, 8)]
SKIP = re.compile(r"^/(?:logout|login|api/|metrics|healthz|ui/|img/|__)|/export\b|\.(?:csv|json|zip|png|svg|ico|woff2|"
                  r"txt|gz|xml)$")
MAX_PAGES, PER_SHAPE = 600, 8


class Forms(html.parser.HTMLParser):
    """every POST form of a page: (action, {field: [values]}), a select's options among its values"""
    def __init__(self):
        super().__init__()
        self.forms, self.cur, self.sel = [], None, None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "form" and (a.get("method") or "").lower() == "post":
            self.cur = (a.get("action") or "", collections.defaultdict(list))
        elif self.cur is None:
            return
        elif tag == "input" and a.get("name"):
            self.cur[1][a["name"]].append(a.get("value") or "")
        elif tag == "select":
            self.sel = a.get("name")
        elif tag == "option" and self.sel:
            self.cur[1][self.sel].append(a.get("value") or "")

    def handle_endtag(self, tag):
        if tag == "form" and self.cur is not None:
            self.forms.append(self.cur)
            self.cur = None
        elif tag == "select":
            self.sel = None


class Demo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = M.build(self.tmp)
        srv = M.serve(self.svc, 0)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]

    def req(self, path, data=None):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        hd = {"Accept": "text/html"}
        if data is not None:
            hd["Origin"] = f"http://127.0.0.1:{self.port}"
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
                                   data=None if data is None else urllib.parse.urlencode(data).encode(), headers=hd)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(r, timeout=60) as x:
                return x.status, x.headers, x.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")

    def crawl(self):
        seen, queue, shapes = set(), list(SEEDS), collections.Counter()
        while queue and len(seen) < MAX_PAGES:
            p = queue.pop(0)
            if p in seen:
                continue
            seen.add(p)
            u = urllib.parse.urlsplit(p)
            shape = (u.path, tuple(sorted(urllib.parse.parse_qs(u.query))))
            shapes[shape] += 1
            if shapes[shape] > PER_SHAPE and p not in SEEDS:
                continue
            st, _, body = self.req(p)
            if st != 200:
                continue
            yield p, body
            for h in re.findall(r"href='([^'#]+)", body) + re.findall(r'href="([^"#]+)', body):
                h = h.replace("&amp;", "&")
                if h.startswith("/") and not h.startswith("//") and not SKIP.search(urllib.parse.urlsplit(h).path):
                    queue.append(h)

    def test_only_the_ladder_stages_a_rank_change(self):
        rank_keys = S.ladder_rank_keys()
        bad, ladder_routes, pages = [], set(), 0
        for p, body in self.crawl():
            pages += 1
            fp = Forms()
            fp.feed(body)
            on_ladder = urllib.parse.urlsplit(p).path == S.LADDER_PATH
            for action, fields in fp.forms:
                if action in RANK_ROUTES:
                    if on_ladder:
                        ladder_routes.add(action)
                    else:
                        bad.append((p, action))
                elif action == "/changes/score" and not on_ladder and set(fields.get("key") or ()) & rank_keys:
                    bad.append((p, action, sorted(set(fields["key"]) & rank_keys)[:3]))
        self.assertGreater(pages, 60)
        self.assertEqual(bad, [])
        # the Ladder has them all (its own ranks' forms included)
        self.assertTrue({"/changes/move", S.RANK_PLACE_POST, S.LEGACY_POST, S.LEGACY_STEP_POST,
                         S.CTIER_POST} <= ladder_routes, ladder_routes)

    def test_pages_that_read_link_to_the_ladder_filled_in(self):
        _, _, h = self.req("/what-if?group=NTb&tier=t1")
        self.assertIn("href='/ladder?group=NTb&amp;tier=t1#lmove'", h)
        self.assertIn("Stage this move on the Ladder →", h)
        _, _, h = self.req("/what-if?group=NTb&tier=t1&lib=sonarr")
        self.assertIn("href='/ladder?lib=sonarr&amp;group=NTb&amp;tier=t1&amp;library=sonarr#lmove'", h)
        _, _, h = self.req("/tiers")
        self.assertIn("data-oa=wistage hidden><a class='btn pri' href='/ladder", h)
        self.assertIn("Edit radarr on the Ladder", h)
        _, _, h = self.req("/changes?at=add")
        self.assertIn("<b>Move a group</b> <a href='/ladder#lmove'>on the Ladder →</a>", h)
        _, _, h = self.req("/fix?tab=suggestions")
        self.assertRegex(h, r"href='/ladder\?group=[A-Za-z0-9._+-]+&amp;tier=lq#lmove'")

    def test_the_ladder_move_form_is_filled_in_by_a_get(self):
        _, _, h = self.req("/ladder?lib=sonarr&group=NTb&tier=t2&library=sonarr")
        sec = h[h.index("<section id=lmove"):]
        sec = sec[:sec.index("</section>")]
        self.assertIn("<input type=hidden name=back value='ladder'><input type=hidden name=lib value='sonarr'>", sec)
        self.assertIn("value='NTb'", sec)
        self.assertIn("<option value='t2' selected>", sec)
        self.assertIn("<option value='sonarr' selected>in sonarr only</option>", sec)
        self.assertIn("/what-if?group=NTb&amp;tier=t2&amp;lib=sonarr", sec)
        _, _, h = self.req("/ladder?lib=sonarr&group=NTb&tier=shipped")
        self.assertIn("<option value='shipped' selected>", h)
        self.assertNotIn("<option value='' selected disabled>pick a rank", h[h.index("<section id=lmove"):])
        # odd values are left out, never echoed
        _, _, h = self.req("/ladder?lib=sonarr&group=%3Cb%3E&tier=zz&library=nope")
        sec = h[h.index("<section id=lmove"):]
        sec = sec[:sec.index("</section>")]
        self.assertIn("value=''", sec)
        self.assertNotIn("&lt;b&gt;", sec)
        self.assertNotIn(" selected>in ", sec)
        # the suggested ranks and the rank moves in use stage from here, back to the Ladder
        _, _, h = self.req("/ladder?lib=radarr")
        if "id=suggested-ranks" in h:
            self.assertIn("<input type=hidden name='back' value='ladder'><input type=hidden name='lib' "
                          "value='radarr'>", h[h.index("id=suggested-ranks"):])

    def test_stage_from_the_ladder_lands_back_there(self):
        st, hd, _ = self.req("/changes/move", {"group": "NTb", "tier": "t2", "library": "", "back": "ladder",
                                               "lib": "sonarr"})
        self.assertEqual(st, 303)
        loc = hd["Location"]
        self.assertTrue(loc.startswith("/ladder?lib=sonarr&at=move&msg="), loc)
        self.assertTrue(loc.endswith("#lmove"), loc)
        self.assertTrue(any(e.get("kind") == "move" and e.get("group") == "NTb" and e.get("tier") == "t2"
                            for e in self.svc.pending_edits()))
        _, _, h = self.req(loc.split("#")[0])
        sec = h[h.index("<section id=lmove"):]
        self.assertIn("Staged", sec[:sec.index("</form>")])
        # a refusal comes back to the same section; a back that isn't the Ladder's library is not followed
        st, hd, _ = self.req("/changes/move", {"group": "NTb", "tier": "zz", "back": "ladder", "lib": "//evil"})
        self.assertEqual(st, 303)
        self.assertTrue(hd["Location"].startswith("/ladder?at=move&error="), hd["Location"])


class Units(unittest.TestCase):
    def test_suggested_and_moves_link_on_ranks_stage_on_the_ladder(self):
        rows = [{"group": "NTb", "tier": "t2", "source": "TRaSH", "grabs": 3}]
        h = S.suggested_ranks_html(rows, lib="radarr")
        self.assertNotIn("<form", h)
        self.assertIn("href='/ladder?lib=radarr&amp;group=NTb&amp;tier=t2#lmove'", h)
        h = S.suggested_ranks_html(rows, lib="radarr", ladder="radarr")
        self.assertIn("action='/changes/move'", h)
        self.assertIn("<input type=hidden name='back' value='ladder'>", h)
        mv = {"rows": [{"group": "NTb", "to": "t1", "shipped_now": ["t2"]},
                       {"group": "EVO", "to": "lq", "library": "sonarr", "shipped_now": []}]}
        h = S.ranks_in_use_html("moves", None, moves=mv)
        self.assertNotIn("<form", h)
        self.assertIn("href='/ladder?group=NTb&amp;tier=shipped#lmove'", h)
        self.assertIn("href='/ladder?lib=sonarr&amp;group=EVO&amp;tier=shipped&amp;library=sonarr#lmove'", h)
        h = S.ranks_in_use_html("moves", None, moves=mv, ladder="sonarr", short=True)
        self.assertEqual(h.count("action='/changes/move'"), 2)
        self.assertIn("<input type=hidden name='library' value='sonarr'>", h)
        self.assertEqual(S.ranks_in_use_html("moves", None, moves={"rows": []}, ladder="sonarr", short=True), "")

    def test_whatif_link_is_set_by_script_as_url_parameters(self):
        pv = "<section class=wipv data-oa=whatif hidden><form class=whatif></form></section>"
        h = S.whatif_stage_into(pv, "radarr", ["radarr", "sonarr"])
        self.assertIn("<p class=wistage data-oa=wistage hidden><a class='btn pri' "
                      "href='/ladder?lib=radarr&amp;library=radarr#lmove'>", h)
        self.assertNotIn("<form method=post", h)
        with open(os.path.join(os.path.dirname(HERE), "ui", "js", "lib", "power-whatif.mjs")) as fh:
            js = fh.read()
        self.assertIn('u.searchParams.set("group", asked.group);', js)
        self.assertNotIn("data-inplace", js)

    def test_js_posts_unchanged(self):
        self.assertIn("/changes/move", S.JS_POSTS)
        self.assertNotIn(S.RANK_ORDER_POST, S.JS_POSTS)


if __name__ == "__main__":
    unittest.main()
