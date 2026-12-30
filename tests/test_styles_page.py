"""1.1.2 (backlog 45): the Titles by style page (Preferences' second tab). One Managed library's titles by list
(Standard, Keep, Efficient, Lossless, the owner's styles) from the last audit, with where each title's choice comes
from (picked in Sonarr/Radarr, overlay.json, a staged change), filtered and paged; ticked rows go through the existing
bulk staging (the pending overlay.json only; Standard takes a title out of Keep). Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_overlay_stage as OS_  # noqa: E402


def files():
    show = dict(OS_.SHOW, profile="1080p · Keep", codec="x264", group="NTb", size=2_000_000_000)
    out = [show, dict(show, season=2, name="y.mkv", codec="x265", group="MeGusta", size=500_000_000),
           {"item": 7, "title": "Twin", "year": 2001, "tvdbId": 1, "profile": "1080p · Keep", "codec": "x265",
            "group": "MeGusta", "size": 300_000_000},
           {"item": 8, "title": "Arrow", "year": 2012, "tvdbId": 2, "profile": "1080p", "codec": "x265",
            "group": "Edge2020", "size": 400_000_000},
           {"item": 9, "title": "Small Show", "year": 2003, "tvdbId": 3, "profile": "1080p · Efficient",
            "codec": "x264", "group": "", "size": 100}]
    # many on Keep, for paging: items 100.. (all picked in Sonarr)
    out += [{"item": 100 + k, "title": f"Kept {k:03d}", "year": 2000, "tvdbId": 1000 + k, "profile": "1080p · Keep",
             "codec": "x264", "group": "GRP", "size": 10} for k in range(60)]
    return out


class Base(OS_.Base):
    def setUp(self):
        super().setUp()
        OS_.snap(self.sd, {"sonarr": files()})
        ov = self.live_overlay()
        ov["instances"]["sonarr"]["variants"]["Keep"].append({"title": "Twin", "year": 2001, "tvdbId": 1})
        with open(self.svc.overlay_path, "w") as fh:
            json.dump(ov, fh)


class View(Base):
    def test_lists_counts_and_default(self):
        v = self.svc.styles_view("sonarr")
        self.assertEqual(v["library"], "sonarr")
        self.assertEqual(v["style"], "Keep")                       # the list the owner most likely came for
        counts = dict(v["styles"])
        self.assertEqual((counts["Standard"], counts["Keep"], counts["Efficient"]), (1, 62, 1))
        self.assertEqual((v["total"], v["pages"], len(v["rows"])), (62, 2, S.STYLES_PAGE))
        self.assertEqual(S.STYLES_PAGE, S.BULK_MAX)                # Select all on a page fits one press
        self.assertEqual(v["stage"], ["Standard", "Efficient"])    # never the list it is in

    def test_an_empty_list_is_shown_empty(self):
        """1.3.0 (F11-6): Efficient with nothing in it opened Standard, and named nobody on the way there"""
        OS_.snap(self.sd, {"sonarr": [x for x in files() if x["item"] != 9]})
        v = self.svc.styles_view("sonarr", "Efficient")
        self.assertEqual((v["style"], v["rows"], v["waiting"]), ("Efficient", [], 0))
        self.assertEqual(dict(v["styles"])["Efficient"], 0)
        self.assertNotIn("Efficient", dict(self.svc.styles_view("sonarr", "Keep")["styles"]))    # only when asked for
        self.assertEqual(self.svc.styles_view("sonarr", "No such list")["style"], "Keep")
        self.svc.stage_bulk("Efficient", ["sonarr|8", "sonarr|7"])
        v = self.svc.styles_view("sonarr", "Efficient")
        self.assertEqual((v["rows"], v["waiting"]), ([], 2))
        h = S.render_styles(v)
        self.assertIn("No title of sonarr is in Efficient.", h)
        self.assertIn("2 titles wait on <a href='/changes'>Changes</a> to move here.", h)

    def test_the_help_names_the_buttons_there_are(self):
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep"))
        self.assertIn(">Move selected to Standard</button>", h)
        self.assertIn("press <b>Move selected to …</b> under the list", h)
        self.assertNotIn("<b>Stage selected</b>", h)

    def test_row_and_where_it_comes_from(self):
        v = self.svc.styles_view("sonarr", "Keep", q="bluey")
        (r,) = v["rows"]
        self.assertEqual((r["files"], r["size"], r["x264"], r["x265"]), (2, 2_500_000_000, 1, 1))
        self.assertEqual(r["groups"], ["NTb", "MeGusta"])
        self.assertEqual(r["src"], "arr")
        self.assertEqual(S.styles_source_words(r, "sonarr"), "picked in Sonarr (not in overlay.json)")
        (t,) = self.svc.styles_view("sonarr", "Keep", q="twin")["rows"]
        self.assertEqual((t["src"], S.styles_source_words(t, "sonarr")), ("overlay", "overlay.json: Keep"))
        (a,) = self.svc.styles_view("sonarr", "Standard")["rows"]
        self.assertEqual(S.styles_source_words(a, "sonarr"), "the library's own ladder")

    def test_filters_and_order(self):
        self.assertEqual([r["title"] for r in self.svc.styles_view("sonarr", "Keep", src="overlay")["rows"]], ["Twin"])
        self.assertEqual(self.svc.styles_view("sonarr", "Keep", mostly="x265")["total"], 2)       # Twin, Bluey
        self.assertEqual(self.svc.styles_view("sonarr", "Keep", mostly="x264")["total"], 60)
        self.assertEqual(self.svc.styles_view("sonarr", "Keep", sort="size")["rows"][0]["title"], "Bluey <Kids>")
        self.assertEqual(self.svc.styles_view("sonarr", "Keep", pg=2)["rows"][-1]["title"], "Twin")
        self.assertEqual(self.svc.styles_view("sonarr", "Keep", pg=99)["page"], 2)
        # anything outside the fixed sets is the default, never an error
        v = self.svc.styles_view("nope")
        self.assertEqual(v["library"], v["libraries"][0])          # the first Managed library
        v = self.svc.styles_view("sonarr", "<b>", src="x", mostly="y", sort="z", pg=-3)
        self.assertEqual((v["library"], v["style"], v["src"], v["mostly"], v["sort"], v["page"]),
                         ("sonarr", "Keep", "", "", "title", 1))

    def test_staged_shows_on_its_row(self):
        n, _ = self.svc.stage_bulk("Standard", ["sonarr|42"])
        self.assertEqual(n, 1)
        (r,) = self.svc.styles_view("sonarr", "Keep", q="bluey")["rows"]
        self.assertEqual(r["staged"], "Standard")
        self.assertIn("staged: Standard", S.render_styles(self.svc.styles_view("sonarr", "Keep", q="bluey")))

    def test_hide_staged_fills_the_pages_with_the_others(self):
        """1.2.10 (F11-3): the pages were cut first, so hiding a staged first page left it empty with more waiting"""
        first = self.svc.styles_view("sonarr", "Keep")
        self.svc.stage_bulk("Standard", [f"sonarr|{r['item']}" for r in first["rows"]])
        v = self.svc.styles_view("sonarr", "Keep", hide_staged=True)
        self.assertEqual((v["total"], v["pages"], v["hidden"], len(v["rows"])),
                         (62 - S.STYLES_PAGE, 1, S.STYLES_PAGE, 62 - S.STYLES_PAGE))
        self.assertFalse([r for r in v["rows"] if r["staged"]])
        h = S.render_styles(v, hide_staged=True)
        self.assertIn(f"{S.STYLES_PAGE} staged titles hidden", h)
        self.assertNotIn("page 1 of", h)
        self.assertEqual(self.svc.styles_view("sonarr", "Keep")["total"], 62)        # shown again without it
        self.svc.stage_bulk("Standard", [f"sonarr|{r['item']}" for r in v["rows"]])
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep", hide_staged=True), hide_staged=True)
        self.assertIn("Every title listed here is staged already: 62 staged titles hidden.", h)
        self.assertIn("<a href='/styles?lib=sonarr&amp;style=Keep'>Show staged titles</a>", h)
        self.assertNotIn("No title of", h)

    def test_no_audit(self):
        os.remove(os.path.join(self.sd, "snapshot-files.json.gz"))
        h = S.render_styles(self.svc.styles_view("sonarr"))
        self.assertIn("No library audit yet", h)

    def test_no_managed_library(self):
        h = S.render_styles({"library": None, "libraries": []})
        self.assertIn("No Managed library yet", h)


class Page(Base):
    def test_page(self):
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep"))
        self.assertIn("<title>", h)
        self.assertIn("aria-label='Styles pages'", h)                      # Styles' second tab
        self.assertIn("<a href='/styles' aria-current=page>Titles by style</a>", h)
        self.assertIn("Bluey &lt;Kids&gt;", h)
        self.assertNotIn("Bluey <Kids>", h)
        self.assertIn("form=bulk-styles name=sel value='sonarr|42'", h)
        self.assertIn("name=variant value='Standard'", h)
        self.assertIn("name=variant value='Efficient'", h)
        self.assertNotIn("name=variant value='Keep'", h)
        self.assertIn("picked in Sonarr (not in overlay.json)", h)
        self.assertIn("NTb, MeGusta", h)
        self.assertIn("Next</a>", h)
        # one POST form, the existing bulk staging; its way back is this page with its filters
        posts = set(re.findall(r"<form[^>]*method=post[^>]*action='([^']+)'", h))
        self.assertEqual(posts, {S.BULK_POST})
        back = re.search(r"name=back value='([^']+)'", h).group(1)
        self.assertTrue(S.STYLES_BACK_RX.match(back.replace("&amp;", "&")), back)
        self.assertNotIn("<script>", h)
        self.assertNotIn(" onclick", h)
        assert_scripts_ok(self, h)
        # Select all on this page ticks the page's rows (at most one press)
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep"), select_all=True)
        self.assertEqual(len(re.findall(r"form=bulk-styles name=sel [^>]* checked>", h)), S.STYLES_PAGE)

    def test_the_phones_bar_is_one_button_and_more(self):
        """1.3.0 (U4-6): the count, the first list's button and More; the other lists, the reason, the note and Select all open with it"""
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep"))
        form = h[h.index("<form id=bulk-styles"):]
        form = form[:form.index("</form>")]
        self.assertIn("class='bulk inline stick bmbar'", form)
        bar, more = form.split("<span class=bmx>")
        self.assertEqual(re.findall(r"<button class=bfirst name=variant value='(\w+)'", bar), ["Standard"])
        self.assertEqual(bar.count("<button"), 1)
        self.assertIn("name=variant value='Efficient'", more)
        for part in ("name=note", "Nothing changes in Radarr and Sonarr until you plan and Apply on Changes.", "Select all"):
            self.assertIn(part, more)
            self.assertNotIn(part, bar)

    def test_a_library_that_takes_no_list_gets_no_tick_box(self):
        del self.cfg["instances"]["sonarr"]["features"]["variants"]
        svc = self.service({"drift": {"enabled": False}})
        v = svc.styles_view("sonarr", "Keep")
        self.assertEqual(v["stage"], [])
        h = S.render_styles(v)
        self.assertNotIn("name=sel", h)
        self.assertIn("Nothing can be staged for this library", h)

    def test_escaped(self):
        v = self.svc.styles_view("sonarr", "Keep")
        v = dict(v, library="<b>x</b>", libraries=["<b>x</b>", "y"], styles=[("<i>s</i>", 1)], style="<i>s</i>",
                 q="<q>", files_at="<t>")
        h = S.render_styles(v)
        for bad in ("<b>x</b>", "<i>s</i>", "<q>", "<t>"):
            self.assertNotIn(bad, h)

    def test_links_to_it(self):
        self.assertIn(("/styles", "Titles by style"), dict((h, t) for h, _, t in S.HUB_TABS)["/styles/about"])
        self.assertIn("/styles", S.NAV_PAGES)
        self.cfg["instances"]["sonarr"]["styles"] = {"Cartoons": {"from": "Efficient"}}
        h = S.render_preferences(self.svc.preferences_view("sonarr"))
        self.assertIn("href='/styles?lib=sonarr&amp;style=Keep'", h)
        self.assertIn("href='/styles'>Titles by style</a>", h)
        h = S.variant_boxes("sonarr", {"mode": "tiered", "variants": ["Keep"]})
        self.assertIn("href='/styles?lib=sonarr'", h)
        self.assertNotIn("/styles", S.variant_boxes("sonarr", {"mode": "tiered", "variants": []}))


class Staging(Base):
    def test_standard_from_the_page_takes_a_title_out_of_keep(self):
        n, skipped = self.svc.stage_bulk("Standard", ["sonarr|42", "sonarr|7"])
        self.assertEqual((n, skipped), (2, []))
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertEqual(sorted(x["tvdbId"] for x in v["Standard"]), [1, 353546])
        self.assertNotIn(1, [x.get("tvdbId") for x in v["Keep"]])       # one list per title
        with self.assertRaises(ValueError):
            self.svc.stage_bulk("Standard", [f"sonarr|{100 + k}" for k in range(S.BULK_MAX + 1)])

    def test_script_may_send_standard(self):
        self.assertEqual(S.script_form_refusal(S.BULK_POST, {"variant": "Standard"}), "")
        for bad in ("standard", "<b>X</b>", "Lossless"):
            self.assertNotEqual(S.script_form_refusal(S.BULK_POST, {"variant": bad}), "", bad)

    def test_back_rx(self):
        ok = S.page_url(S.STYLES_PATH, lib="sonarr", style="Best Only", q="the <b> & x", page=2)
        self.assertTrue(S.STYLES_BACK_RX.match(ok), ok)
        for bad in ("//evil.example/styles", "/styles/../x", "/styles?x=1\n", "/stylesx", "https://x/styles",
                    "/styles?a=<b>", "/styles?a=1#x"):
            self.assertIsNone(S.STYLES_BACK_RX.match(bad), bad)


class Http(D.HttpBase):
    def test_get_and_stage_back_to_the_page(self):
        self.start()
        OS_.snap(self.svc.state_dir, {"sonarr": files()})
        code, body, _ = self.req("GET", "/styles?lib=sonarr&style=Keep&q=bluey")
        body = body.decode()
        self.assertEqual(code, 200, body[:300])
        self.assertIn("Bluey &lt;Kids&gt;", body)
        back = S.page_url(S.STYLES_PATH, lib="sonarr", style="Keep", q="bluey")
        code, _, h = self.req("POST", S.BULK_POST, dict(self.origin, Accept="text/html"),
                              [("back", back), ("variant", "Standard"), ("sel", "sonarr|42")])
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith(back), h["Location"])
        with open(self.svc.pending_files()["overlay.json"]) as fh:
            v = json.load(fh)["instances"]["sonarr"]["variants"]
        self.assertEqual([x["tvdbId"] for x in v["Standard"]], [353546])
        # a back that isn't this page's goes to Changes
        code, _, h = self.req("POST", S.BULK_POST, dict(self.origin, Accept="text/html"),
                              [("back", "//evil.example/styles"), ("variant", "Keep"), ("sel", "sonarr|8")])
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/changes"), h["Location"])
        self.assertEqual(urllib.parse.urlsplit(h["Location"]).netloc, "")


if __name__ == "__main__":
    unittest.main()
