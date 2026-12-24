"""1.1.2 (the owner's decision of 2026-12-21): the Ladder is the only place a rank change is staged. Every page of the
demo is rendered and its forms scanned: only /ladder posts a rank or group staging route (Move a release group, the
suggested ranks, a rank move's way back, a rank's place, a legacy label's, your own ranks), and Changes' Score
override offers no rank's or legacy label's key. Ranks, What if, Changes, To fix, TRaSH and Dictionarry link to the
Ladder with the move filled in (a GET that stages nothing); the Ladder's Move a release group stages through the same
POST /changes/move and lands back on the Ladder. Stage the conversion of an old /config/tiers.json is on the Ladder too
(the same POST /changes/convert-tiers), and every row a staged change touches shows a Staged badge until it is applied
or unstaged.
Run: python3 -m unittest tests.test_1_1_2_ladder_only_staging -v"""
import collections
import html.parser
import json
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
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402

# the routes that stage a rank change: a group's rank, a rank's place or order, a legacy label's place, your own ranks
# and the conversion of an old full copy of the tier data into rank moves (1.1.2: moved from Changes)
RANK_ROUTES = {"/changes/move", S.RANK_PLACE_POST, S.RANK_ORDER_POST, S.LEGACY_POST, S.LEGACY_STEP_POST, S.CTIER_POST,
               S.CONVERT_POST}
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
        self.svc.page_cache = True      # as the running service has it (main())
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
        self.assertIn("data-oa=wistage hidden><a class=btn href='/ladder", h)
        self.assertIn(">Edit on the Ladder →</a>", h)                       # ranks-16: one link
        _, _, h = self.req("/changes?at=add")
        self.assertIn("<b>Move a group</b> <a href='/ladder?tab=groups#lmove'>on the Ladder →</a>", h)
        _, _, h = self.req("/fix?tab=suggestions")
        self.assertRegex(h, r"href='/ladder\?group=[A-Za-z0-9._+-]+&amp;tier=lq#lmove'")

    def test_the_ladder_move_form_is_filled_in_by_a_get(self):
        def move(q):
            sec = Ladder(self.req("/ladder?lib=sonarr" + q)[2]).section("lmove")
            return sec.form("/changes/move"), sec
        f, sec = move("&group=NTb&tier=t2&library=sonarr")
        self.assertEqual(f.sends(), {"group": "NTb", "tier": "t2", "library": "sonarr", "back": "ladder", "lib": "sonarr"})
        self.assertTrue("/what-if?group=NTb&tier=t2&lib=sonarr" in sec.hrefs)
        self.assertEqual(move("&group=NTb&tier=shipped")[0].picked["tier"], "shipped")
        # odd values are left out, never echoed
        f, sec = move("&group=%3Cb%3E&tier=zz&library=nope")
        self.assertEqual(f.typed["group"], "")
        self.assertFalse(f.picked["tier"])
        self.assertEqual([x for x in ("<b>", "zz", "nope") if x in sec.spoken or x in str(f.sends())], [])
        self.assertEqual(f.picked["library"], "sonarr")                          # 1.1.3: this page's library
        # the suggested ranks and the rank moves in use stage from here, back to the Ladder
        L = Ladder(self.req("/ladder?lib=radarr&tab=groups")[2])
        for sid in ("suggested-ranks", "ranks-in-use"):
            if L.has(sid):
                self.assertEqual({(f.hidden["back"], f.hidden["lib"]) for f in L.section(sid).forms_to("/changes/move")}
                                 - {("ladder", "radarr")}, set(), sid)
        self.assertTrue(L.section("suggested-ranks").forms_to("/changes/move"))

    def test_a_library_without_a_ladder_is_never_shown_another_one_silently(self):
        """WHO-ANIME-2: an anime library's own link showed the first Managed library's ladder, and said nothing"""
        with open(self.svc.config_path, encoding="utf-8") as fh:
            c = json.load(fh)
        lib = {"url": "http://made-up:1", "api_key_env": "MADE_UP_API_KEY"}
        c["instances"]["made-up-anime"] = dict(lib, app="sonarr", mode="addon", pack="anime", score_profiles=["HD"])
        c["instances"]["made-up-archive"] = dict(lib, app="radarr", mode="protect")
        with open(self.svc.config_path, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        self.svc.reload_if_changed()
        self.assertFalse(self.svc.config_error)
        _, _, h = self.req("/ladder?lib=made-up-anime")
        L = Ladder(h)
        self.assertEqual(lacks(L.main.text, "made-up-anime: what its formats score"), [])
        self.assertEqual((L.tables, L.rows), ([], []))                    # no row of another library's ladder
        self.assertTrue("/ladder?lib=radarr" in L.main.hrefs)             # the way to the ones that have one
        for path in ("/ladder", "/preferences"):
            _, _, h = self.req(path + "?lib=made-up-archive")
            note, = read(h).all(id="noladder")
            self.assertIn("made-up-archive has no x265 ladder", note.text)       # a refusal: its exact words
            note, = read(self.req(path + "?lib=nowhere")[2]).all(id="noladder")
            self.assertIn("There is no library named nowhere", note.text)
            for ok in ("", "?lib=sonarr"):
                self.assertEqual(read(self.req(path + ok)[2]).all(id="noladder"), [])

    def test_stage_from_the_ladder_lands_back_there(self):
        st, hd, _ = self.req("/changes/move", {"group": "NTb", "tier": "t2", "library": "", "back": "ladder",
                                               "lib": "sonarr"})
        self.assertEqual(st, 303)
        loc = hd["Location"]
        self.assertTrue(loc.startswith("/ladder?lib=sonarr&library=%2A&at=move&msg="), loc)
        self.assertTrue(loc.endswith("#lmove"), loc)
        self.assertTrue(any(e.get("kind") == "move" and e.get("group") == "NTb" and e.get("tier") == "t2"
                            for e in self.svc.pending_edits()))
        said, at = Ladder(self.req(loc.split("#")[0])[2]).said
        self.assertEqual((at, lacks(said, "Staged", "NTb")), ("lmove", []))
        # a refusal comes back to the same section; a back that isn't the Ladder's library is not followed
        st, hd, _ = self.req("/changes/move", {"group": "NTb", "tier": "zz", "back": "ladder", "lib": "//evil"})
        self.assertEqual(st, 303)
        self.assertTrue(hd["Location"].startswith("/ladder?at=move&error="), hd["Location"])


def old_copy(svc):
    """an old full copy in /config, as a rank move saved one before rank-moves.json: ZZOWN in Tier 7"""
    with open(S.IMAGE_TIERS, encoding="utf-8") as fh:
        d = json.load(fh)
    with open(svc.tiers_copy, "w", encoding="utf-8") as fh:
        json.dump(T.apply_moves(d, [("ZZOWN", "sev")]), fh)


class Conversion(CH.Base):
    """Stage the conversion on the Ladder, and the Staged badge on every row a pending change touches"""
    def ladder(self, lib="sonarr"):
        return Ladder(S.render_ladder(S.ladder_view(self.svc, lib)))

    def apply(self):
        """what Apply does to the files once its command ran: the staged files are live, the old copy retired, and the
        pending change is cleared because it matches the live one (Service.pending_promoted)"""
        for n, src in self.svc.pending_files().items():
            dst = self.svc.live_files()[n]
            with open(src, encoding="utf-8") as a, open(dst, "w", encoding="utf-8") as b:
                b.write(a.read())
        if os.path.exists(self.svc.tiers_copy):
            os.remove(self.svc.tiers_copy)
        self.assertTrue(self.svc.pending_promoted())
        self.assertEqual(self.svc.pending_edits(), [])

    def test_only_the_ladder_has_stage_the_conversion(self):
        old_copy(self.svc)
        L = self.ladder()
        sec = L.section("convert")
        # the same explanation as on Changes
        self.assertEqual(lacks(sec.text, "an old full copy", "every difference is one of your moves"), [])
        self.assertEqual([(f.action, f.hidden) for f in sec.forms],
                         [("/changes/convert-tiers", {"back": "ladder", "lib": "sonarr"})])
        self.assertEqual(L.staged_keys(), [])                              # nothing staged yet
        cs = self.svc.changes_status()
        ch = S.render_changes(cs, self.svc.change_choices())
        self.assertEqual(read(ch).forms_to("/changes/convert-tiers"), [])
        self.assertTrue("/ladder#convert" in read(ch).hrefs)
        rk = S.ranks_in_use_html(self.svc.tiers_source(), None, None, self.svc.rank_moves_view(),
                                 self.svc.conversion_view())
        self.assertTrue("/ladder#convert" in read(rk).hrefs)
        # no old copy: no section
        os.remove(self.svc.tiers_copy)
        self.assertFalse(self.ladder().has("convert"))

    def test_the_conversion_shows_staged_until_apply(self):
        old_copy(self.svc)
        self.assertEqual(self.svc.stage_conversion(), 1)
        L = self.ladder()
        sec = L.section("convert")
        self.assertEqual(lacks(sec.text, "staged", "waits for plan and Apply"), [])
        self.assertEqual([f.action for f in sec.forms], ["/changes/remove"])   # its own Unstage, with the digest
        self.assertRegex(sec.forms[0].hidden["digest"], r"\A[0-9a-f]{12}\Z")
        self.assertTrue("/changes" in sec.hrefs)
        self.assertEqual(L.staged_keys(), ["sev"])          # the rank the conversion moves ZZOWN to, no other
        self.assertEqual(lacks(L.row("sev").spoken, "Staged: it waits for plan and Apply on Changes"), [])
        self.apply()
        L = self.ladder()
        self.assertEqual((L.staged_keys(), L.has("convert")), ([], False))

    def test_unstage_takes_the_badge_away(self):
        old_copy(self.svc)
        self.svc.stage_conversion()
        self.assertEqual(self.ladder().staged_keys(), ["sev"])
        self.svc.unstage(0)
        L = self.ladder()
        self.assertEqual((L.staged_keys(), [f.action for f in L.section("convert").forms]),
                         ([], ["/changes/convert-tiers"]))

    def test_every_staged_ladder_change_shows_on_its_rows_until_apply(self):
        self.svc.stage_ladder_score("megusta", "sonarr", "3600")                       # a score
        self.svc.stage_rank_place("qxr", "sonarr", "place", "top")                     # a place
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "sev"})              # a group into a rank
        self.svc.stage({"kind": "move", "group": "GRiMM", "tier": "t1"})               # and one out of a rank
        e = S.profile_form_edit({"section": "thresholds", "instance": "sonarr", "until_score": "4321"})
        self.svc.stage(S.profile_stage_merge(e, self.svc.profile_entry_staged("sonarr", "thresholds", e["match"])))
        L = self.ladder()
        self.assertEqual({"megusta", "qxr", "sev", "mid"} - set(L.staged_keys()), set())
        self.assertEqual([r.key for r in L.rows if r.staged != (S.LADDER_STAGED_WORDS in r.spoken)], [])     # said on each, only there
        self.assertTrue(L.shown("lband"))                                  # ranks-6: the profiles' fold opens on a staged one
        self.assertTrue(any(p["staged"] and p["until"] == 4321 for p in L.profiles.values()), L.profiles)
        other = self.ladder("radarr")                                      # another library's profiles: not staged
        self.assertEqual(([p["staged"] for p in other.profiles.values() if p["staged"]], other.shown("lband")), ([], False))
        self.apply()
        L = self.ladder()
        self.assertEqual((L.staged_keys(), [p for p, x in L.profiles.items() if x["staged"]]), ([], []))

    def test_order_and_unstage(self):
        before = self.ladder()
        self.assertEqual(before.staged_keys(), [])
        self.svc.stage_rank_place("qxr", "sonarr", "up")                # ▲ swaps QxR with Sartre: both rows
        L = self.ladder()
        self.assertEqual(L.staged_keys(), ["qxr", "sartre"])
        self.assertEqual((L.row("qxr").score, L.row("sartre").score), (L.row("sartre").now, L.row("qxr").now))
        self.svc.unstage(0)                                             # 1.1.3 (Q-01): one move, both rows back
        L = self.ladder()
        self.assertEqual((L.staged_keys(), L.keys()), ([], before.keys()))


class ConversionPost(Demo):
    def test_stage_the_conversion_from_the_ladder_lands_back_there(self):
        old_copy(self.svc)
        self.svc.discard()             # the demo's staged moves would bring the conversion with them on a page load
        L = Ladder(self.req("/ladder?lib=sonarr")[2])
        self.assertTrue(L.section("convert").form("/changes/convert-tiers"))
        for p in ("/changes", "/tiers"):
            self.assertEqual(read(self.req(p)[2]).forms_to("/changes/convert-tiers"), [], p)
        st, hd, _ = self.req(S.CONVERT_POST, {"back": "ladder", "lib": "sonarr"})
        self.assertEqual(st, 303)
        loc = hd["Location"]
        self.assertTrue(loc.startswith("/ladder?lib=sonarr&at=convert&msg="), loc)
        self.assertTrue(loc.endswith("#convert"), loc)
        self.assertTrue(any(e.get("kind") == "convert" for e in self.svc.pending_edits()))
        L = Ladder(self.req(loc.split("#")[0])[2])
        self.assertEqual((L.said[1], lacks(L.said[0], "Staged the conversion")), ("convert", []))   # in the section
        self.assertEqual([f.action for f in L.section("convert").forms], ["/changes/remove"])
        # again: refused, back in the same section; a lib that isn't a name is not followed
        st, hd, _ = self.req(S.CONVERT_POST, {"back": "ladder", "lib": "//evil"})
        self.assertEqual(st, 303)
        self.assertTrue(hd["Location"].startswith("/ladder?at=convert&error="), hd["Location"])


class Units(unittest.TestCase):
    def test_suggested_and_moves_link_on_ranks_stage_on_the_ladder(self):
        rows = [{"group": "NTb", "tier": "t2", "source": "TRaSH", "grabs": 3}]
        h = S.suggested_ranks_html(rows, lib="radarr")
        self.assertNotIn("<form", h)
        self.assertIn("href='/ladder?lib=radarr&amp;group=NTb&amp;tier=t2&amp;library=%2A#lmove'", h)
        h = S.suggested_ranks_html(rows, lib="radarr", ladder="radarr")
        self.assertEqual(read(h).form("/changes/move").hidden["back"], "ladder")
        mv = {"rows": [{"group": "NTb", "to": "t1", "shipped_now": ["t2"]},
                       {"group": "EVO", "to": "lq", "library": "sonarr", "shipped_now": []}]}
        h = S.ranks_in_use_html("moves", None, moves=mv)
        self.assertNotIn("<form", h)
        self.assertIn("href='/ladder?group=NTb&amp;tier=shipped#lmove'", h)
        self.assertIn("href='/ladder?lib=sonarr&amp;group=EVO&amp;tier=shipped&amp;library=sonarr#lmove'", h)
        h = S.ranks_in_use_html("moves", None, moves=mv, ladder="sonarr", short=True)
        self.assertEqual([(f.hidden["group"], f.hidden.get("library", "")) for f in read(h).forms_to("/changes/move")],
                         [("NTb", ""), ("EVO", "sonarr")])
        self.assertEqual(S.ranks_in_use_html("moves", None, moves={"rows": []}, ladder="sonarr", short=True), "")

    def test_whatif_link_is_set_by_script_as_url_parameters(self):
        pv = "<section class=wipv data-oa=whatif hidden><form class=whatif></form></section>"
        h = S.whatif_stage_into(pv, "radarr", ["radarr", "sonarr"])
        self.assertIn("<p class=wistage data-oa=wistage hidden><a class=btn "
                      "href='/ladder?lib=radarr&amp;tab=groups&amp;library=radarr#lmove'>", h)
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
