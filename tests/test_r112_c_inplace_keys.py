"""1.1.2 fix batch C, items 5 and 6: To fix stays in place after a Hide (the answer carries the new counts, the page
writes them as text and the keys go on from the next row; with script off the 303 names the row) and its keys (x
ticks, u reaches the newest message's button, a tick box is no text field, Escape from a row's menu goes back to the
row). Offline; made-up rows only."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


def js(name):
    with open(os.path.join(ROOT, "ui", "js", "lib", name), encoding="utf-8") as fh:
        return fh.read()


def row(n, area="import", **kw):
    base = {"id": f"{area}:radarr:{n}", "area": area, "library": "radarr", "what": f"Made Up {n}", "fix": "",
            "detail": "", "ignored": False}
    base.update(kw)
    return base


class Backs(unittest.TestCase):
    def test_hide_back_takes_a_row(self):
        rid = S.row_id("fix", "import:radarr:1")
        self.assertTrue(rid.startswith("r-fix-"))
        b = f"/fix?area=import&row={rid}"
        self.assertEqual(S.hide_back(b), b)
        self.assertEqual(S.hide_back(f"/fix?tab=problems&page=2&row={rid}"), f"/fix?tab=problems&page=2&row={rid}")
        # only a row id's shape, and the regex ends there
        self.assertEqual(S.hide_back("/fix?area=import&row=r-fix-a b"), "/fix")
        self.assertEqual(S.hide_back("/fix?area=import&row=r-fix-ab\n"), "/fix")
        self.assertEqual(S.hide_back("/fix?area=import&row=x-fix-ab"), "/fix")
        self.assertTrue(S.HIDE_BACK_RX.pattern.endswith("\\Z"))

    def test_flash_to_names_the_row(self):
        self.assertEqual(S.flash_to("/fix?area=import#r-fix-ab12", "msg", "k"), "/fix?area=import&row=r-fix-ab12&msg=k#msg")
        # other pages and other fragments as before
        self.assertEqual(S.flash_to("/fix?tab=problems#queue", "msg", "k"), "/fix?tab=problems&msg=k#msg")
        self.assertEqual(S.flash_to("/queue#r-fix-ab", "msg", "k"), "/queue?msg=k#msg")

    def test_row_param(self):
        self.assertEqual(S.fix_row_param("r-fix-ab_12"), "r-fix-ab_12")
        for bad in ("", None, "r-q-ab", "r-fix-<b>", "r-fix-" + "a" * 90):
            self.assertIsNone(S.fix_row_param(bad), bad)

    def test_back_to_the_row_link(self):
        items = [row(1), row(2)]
        rid = S.row_id("fix", "import:radarr:2")
        h = S.render_fix(items, area="import", note="Hidden: Made Up 1", row=rid)
        self.assertIn(f"<a href='#{rid}'>Back to the row ↓</a>", h)
        self.assertNotIn("Back to the row", S.render_fix(items, area="import", note="Hidden", row="r-fix-gone"))

    def test_hide_buttons_carry_the_row(self):
        h = S.render_fix([row(1)], area="import")
        rid = S.row_id("fix", "import:radarr:1")
        self.assertIn(f"row={rid}", h)


class Answer(unittest.TestCase):
    def test_counts(self):
        items = [row(1), row(2), row(3, ignored=True), row(4, area="misscored")]
        c = S.fix_answer_counts(items, "import")
        self.assertEqual(c["area"], "import")
        self.assertEqual(c["chip"], 2)
        self.assertEqual(c["head"], S.head_n([i for i in items if i["area"] == "import" and not i["ignored"]]))
        self.assertEqual(c["tabs"].get("problems"), 3)
        self.assertIsNone(c["badge"])
        c = S.fix_answer_counts(items, "import", {"red": ["<li>x</li>"], "amber": [], "split": (1, 3)})
        self.assertEqual(c["badge"], [1, 3])
        self.assertEqual(c["tabs"]["problems"], 4)

    def test_counts_follow_the_page_filter(self):
        # a page filtered by library or text (a remembered pick too) gets its own filtered numbers back, never every
        # library's written over its heading and tabs
        items = [row(1), row(2), row(3, library="sonarr", id="import:sonarr:3", what="Other 3")]
        self.assertEqual(S.fix_answer_counts(items, "import")["chip"], 3)
        self.assertEqual(S.fix_answer_counts(items, "import", lib="sonarr")["chip"], 1)
        self.assertEqual(S.fix_answer_counts(items, "import", q="Made Up")["chip"], 2)
        self.assertEqual(S.fix_answer_counts(items, "import", lib="radarr")["tabs"].get("problems"), 2)
        with open(os.path.join(ROOT, "service_parts", "20_handler.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertEqual(src.count("fix_answer_counts(ar_, *self._fix_filter_of("), 1)
        self.assertEqual(src.count("fix_answer_counts(area, *self._fix_filter_of(back))"), 1)

    def test_handler_replies_carry_counts(self):
        with open(os.path.join(ROOT, "service_parts", "20_handler.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertGreaterEqual(src.count("counts=self.service.fix_answer_counts("), 2)

    def test_page_writes_them_as_text(self):
        src = js("dialog-inplace.mjs")
        self.assertIn("function writeCounts(raw)", src)
        body = src[src.index("function writeCounts(raw)"):]
        body = body[:body.index("\n}\n")]
        self.assertNotIn("innerHTML", body)
        self.assertIn("setText(", body)
        self.assertIn("pollNow(false)", src)
        self.assertIn("head.focus(", src)               # no row left: the section's heading


class Keys(unittest.TestCase):
    def test_tick_box_is_no_text_field(self):
        src = js("power-keys.mjs")
        self.assertIn('t.type !== "checkbox" && t.type !== "radio"', src)

    def test_new_keys_listed(self):
        src = js("power-keys.mjs")
        for k in ('["x", ', '["u", ', '["Escape", '):
            self.assertIn(k, src)
        self.assertIn('case "x":', src)
        self.assertIn('ev.key === "u"', src)
        self.assertIn("Shift-click", src)
        # a tick is no press: the box is set and its change sent, never a click() or a submit
        self.assertNotRegex(src, r"\.click\(\s*\)|\.submit\(|requestSubmit")
        self.assertIn("function rowFromAddress()", src)

    def test_escape_back_to_the_row(self):
        src = js("quick-menus.mjs")
        self.assertIn("tr[id^='r-fix-']", src)
        self.assertIn("function focusRow(row)", src)

    def test_keep_the_first_n(self):
        src = js("quick-bulk.mjs")
        self.assertIn("Keep the first ${cap} ticked", src)
        self.assertIn('keep.type = "button"', src)
        self.assertIn("Shift-click ticks a run of rows.", src)
        self.assertIn("span.bsall a[href]", src)


if __name__ == "__main__":
    unittest.main()
