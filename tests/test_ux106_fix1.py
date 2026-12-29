"""1.0.6 fix pass 1: the write-path review (W1-W5), the page bug review (P1-P4) and visual review 1 (V1-V19).
Offline; made-up titles only. The replace-label gate's own flow (dry run, confirm, --apply) is in test_ux106_g."""
import inspect, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


FULL = _testenv.service_source()


def src(fn):
    return inspect.getsource(fn)


class W1SizeRowIds(unittest.TestCase):
    def test_two_files_of_one_name_are_two_rows(self):
        a = {"file_id": 11, "file": "Same.Name.mkv", "title": "A"}
        b = {"file_id": 12, "file": "Same.Name.mkv", "title": "B"}
        self.assertNotEqual(S.size_row_ident(a), S.size_row_ident(b))
        self.assertEqual(S.size_row_ident(a), "11")

    def test_no_id_falls_back_to_the_name(self):
        self.assertEqual(S.size_row_ident({"file": "X.mkv"}), "X.mkv")
        for bad in (True, 0, -3, "7"):
            self.assertEqual(S.size_row_ident({"file_id": bad, "file": "X.mkv"}), "X.mkv")

    def test_gate_only_for_the_rows_own_file(self):
        s = FULL
        self.assertIn("size_row_ident(r)", s)
        self.assertIn('f[0] == r.get("file_id")', s)


class W2ConfirmedList(unittest.TestCase):
    def test_hidden_fields_are_checked(self):
        ok = "radarr:12:LEGACY265:small"
        self.assertTrue(T.REPLABEL_FILE_RX.match(ok), "fixture must match the gate's own pattern")
        self.assertEqual(S.replabel_shown([ok]), {ok})
        for bad in ([], None, ["radarr:12:LEGACY265"], [ok, "x;rm"], [ok] * (S.REPLABEL_MAX + 1)):
            with self.assertRaises(ValueError):
                S.replabel_shown(bad)

    def test_post_needs_the_list_and_writes_only_it(self):
        s = src(S.Handler._replabel_post) if hasattr(S, "Handler") and hasattr(S.Handler, "_replabel_post") else \
            _testenv.service_source()
        self.assertIn("replabel_shown(", s)
        full = _testenv.service_source()
        self.assertIn("if only is not None and spec not in only", full)
        self.assertIn("None of the files the confirm page listed", full)
        self.assertIn("<input type=hidden name=file value=", src(S.render_replabel_confirm))


class W3LegacyRows(unittest.TestCase):
    def test_legacy_size_rows_get_no_replace_file(self):
        s = FULL
        self.assertIn('legacy = str(r.get("group_name") or "").upper() in LEGACY_GROUPS', s)
        self.assertIn("Compare it in your player.", s)


class W4Caps(unittest.TestCase):
    def test_real_groups_and_legacy_capped_apart(self):
        self.assertEqual(T.SIZE_OUTLIERS_MAX, 300)
        s = src(T.cmd_group_audit)
        self.assertIn("real[:SIZE_OUTLIERS_MAX] + leg[:SIZE_OUTLIERS_MAX]", s)


class P1LiveCounts(unittest.TestCase):
    def test_live_rows(self):
        self.assertTrue(S.fix_row_live({}))
        for k in ("ignored", "resolved", "staged", "info"):
            self.assertFalse(S.fix_row_live({k: True}))

    def test_review_all_hidden_under_a_filter(self):
        self.assertIn("fix_row_live", src(S._render_fix))
        self.assertIn("fix_row_live", src(S.fix_review_rows))


class P2Calendar(unittest.TestCase):
    def test_one_row_per_release_not_out_yet(self):
        r = {"title": "Made Up", "year": 2030, "date": "2030-01-02", "kind": "digital"}
        items = [("radarr", "radarr", r), ("radarr", "radarr-4k", dict(r))]
        self.assertEqual(S.calendar_shown_n(items, today="2029-12-01"), 1)
        self.assertEqual(S.calendar_shown_n(items, today="2030-02-01"), 2)


class P3SizeBar(unittest.TestCase):
    def test_tip_off_has_no_title(self):
        self.assertIn("title=", S.size_bar(-3.0))
        self.assertNotIn("title=", S.size_bar(-3.0, tip=False))
        self.assertIn("a full half of the bar is 10 GB or more", S.size_bar_title(-3.0))


class P4V1ApplyStrip(unittest.TestCase):
    def test_strip_points_only_to_what_is_there(self):
        s = src(S.apply_strip_html)
        self.assertIn('elif "Apply…</button>" in form', s)
        self.assertIn("Run plan again ↓", s)

    def test_short_form_button_is_plain(self):
        self.assertIn("<button>Apply…</button>", src(S.render_apply_form))


class V2V3Wording(unittest.TestCase):
    def test_hidden_link_words(self):
        self.assertIn("the Hidden link above the list", S.ignore_words(30))


class V4ReplaceConfirm(unittest.TestCase):
    def test_singular_words(self):
        s = src(S.render_replabel_confirm)
        self.assertIn("'The file itself' if one else 'The files themselves'", s)
        self.assertIn("class=rwhy data-stk", s)
        self.assertIn('"data-stk" not in attrs', src(S.cardify))


class V5Order(unittest.TestCase):
    def test_shared_advice_first(self):
        rows = [{"fix": "a"}, {"fix": "b"}, {"fix": "b"}, {"fix": "c"}]
        self.assertEqual([r["fix"] for r in S.fix_advice_order(rows)], ["b", "b", "a", "c"])
        imp = [{"fix": "a", "igroup": "Unreadable"}, {"fix": "b", "igroup": "Low"}, {"fix": "b", "igroup": "Low"}]
        self.assertEqual(S.fix_advice_order(imp), imp)          # the import check keeps worst first

    def test_leads(self):
        self.assertTrue(S.LANG_FIRST_LEGACY_LEAD.startswith("Change one player setting, or press"))
        self.assertTrue(S.LANG_FIRST_PLAIN_NOTE.startswith(" These files score normally"))
        self.assertNotIn("div.fxchkl.fxsolo>.fxchk{margin-left:0}", S.CSS)


class V6StatusBanner(unittest.TestCase):
    def test_pill_titles(self):
        h = S.fix_split_html((2, 3))
        self.assertIn("title='2 broken now'", h)
        self.assertIn("title='3 more problems'", h)


class V8WantedRest(unittest.TestCase):
    def test_rest_links(self):
        self.assertIn("The rest:", src(S.wanted_rest_links))


class V12V14V18Css(unittest.TestCase):
    def test_css(self):
        self.assertIn("ul.arealinks>li{min-width:0;white-space:normal;display:block;padding-right:12px}", S.CSS)
        fix1 = S._css_file("light/fix1.css")     # the light rules, ui/css/light/fix1.css
        self.assertEqual(fix1, "div.tabs .c,div.qf .c{background:var(--line)}")
        self.assertIn(S._theme_scope(fix1, "light"), S.CSS)
        self.assertIn("td.rwhy+td.q{white-space:normal}", S.CSS)


class V16Wording(unittest.TestCase):
    def test_connection_and_wizard(self):
        self.assertIn("connection type is Static", S.CONN_STATIC_WHY)
        self.assertIn("on step 2 when you press Save and test, on step 5 when you press Next", S.WIZ_FOOT)


class V17Queue(unittest.TestCase):
    def test_one_without_it(self):
        full = _testenv.service_source()
        self.assertIn("A row without that button is imported by hand in its own app", full)      # 1.3.0: the row's own words
        self.assertNotIn("a row without it is imported by hand", full)


if __name__ == "__main__":
    unittest.main()
