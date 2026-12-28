"""Every confirm page is sent as HTML: a confirm sent as text/plain shows its markup instead of its buttons (the
Discard staged changes bug). Reads service.py's source. Offline. Run: python3 -m unittest discover -s tests -v"""
import ast, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def _name(fn):
    return fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else ""


class ConfirmPagesAreHtml(unittest.TestCase):
    def test_every_render_confirm_send_is_text_html(self):
        tree = ast.parse(_testenv.service_source())
        sends = []
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and _name(node.func) == "_send" and len(node.args) >= 2):
                continue
            body = node.args[1]
            if isinstance(body, ast.Call) and (_name(body.func) == "render_confirm" or
                                               _name(body.func).endswith("_confirm")):
                sends.append(node)
                ctype = node.args[2] if len(node.args) >= 3 else None
                self.assertTrue(isinstance(ctype, ast.Constant) and str(ctype.value).startswith("text/html"),
                                f"service.py:{node.lineno} sends a confirm page without text/html")
        self.assertGreater(len(sends), 10)          # the check found the confirm pages


def _segment(lines, node):
    return "\n".join(lines[node.lineno - 1:node.end_lineno])


def render_confirm_calls():
    """every render_confirm call in service.py: (line, enclosing function, what makes the body, says the undo)"""
    src = _testenv.service_source()
    lines, tree = src.split("\n"), ast.parse(src)
    funcs = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            funcs.setdefault(n.name, _segment(lines, n))
    out = []

    def walk(node, where):
        for c in ast.iter_child_nodes(node):
            w = c.name if isinstance(c, ast.FunctionDef) else where
            if isinstance(c, ast.Call) and _name(c.func) == "render_confirm" and len(c.args) >= 2:
                b = c.args[1]
                made = _name(b.func) if isinstance(b, ast.Call) else b.id if isinstance(b, ast.Name) else "literal"
                # a body built in a variable is read in the function that builds it
                built = funcs.get(w if isinstance(b, ast.Name) else made, "")
                # a body built whole says its undo with "Undo:" or through confirm_lines(undo=...)
                said = (any(k.arg in ("undo", None) for k in c.keywords) or "Undo:" in _segment(lines, b)
                        or "Undo:" in built or "undo=" in built)
                out.append((c.lineno, w, made, said))
            walk(c, w)
    walk(tree, "")
    return out


# the confirms packages F and G (and H, Restore…) still move onto the undo= slot; each entry leaves this list as its
# caller passes undo= or says "Undo:" in its body. The list only shrinks.
UNDO_NOT_YET = {
}


class ConfirmFrame(unittest.TestCase):
    def page(self, **kw):
        return S.render_confirm("Confirm", "<h2>Remove the <b>thing</b> &amp; more?</h2><p>The lead.</p><table>"
                                "<tr><td>row</td></tr></table>", "/act", {"do": "x"}, "Remove 3 things",
                                "/settings?tab=keys", **kw)

    def test_the_three_lines_come_in_order_before_any_table(self):
        html = self.page(does="It goes.", keeps="The rest stays.", undo="none: this can't be undone",
                         detail="<code>key.name</code>")
        b = html.index("<div class=dlg-b>")
        at = [html.index(w, b) for w in ("<b>What happens:</b> It goes.", "<b>What stays as it is:</b> The rest",
                                         "<b>Undo:</b> none", "<table")]
        self.assertEqual(at, sorted(at))
        self.assertLess(html.index("<table"), html.index("<details class=fold><summary>Details</summary>"
                                                         "<code>key.name</code></details>"))

    def test_alerts_stay_above_the_three_lines(self):
        html = S.render_confirm("Confirm", "<h2>Delete?</h2><div class='banner bad' role=alert><b>Gone.</b></div>"
                                "<table></table>", "/act", {}, "Delete it", "/fix", danger=True, does="It goes.")
        self.assertLess(html.index("banner bad"), html.index("What happens:"))
        self.assertLess(html.index("What happens:"), html.index("<table"))

    def test_no_slots_no_lines(self):
        html = self.page()
        for w in ("What happens:", "What stays as it is:", "<b>Undo:</b>", "<summary>Details</summary>"):
            self.assertNotIn(w, html)

    def test_cancel_names_the_page_it_goes_back_to(self):
        self.assertIn(">Cancel, back to Settings → Keys</a>", self.page())
        for back, name in (("/leaving-soon#past-grace", "Leaving Soon"), ("/fix?area=group", "To fix"),
                           ("/backups", "Undo an apply"), ("/settings?tab=backups", "Settings → General"),
                           ("/queue#r-1", "Queue"), ("/title?lib=r&id=1", "the title")):
            self.assertEqual(S.confirm_back_words(back), name, back)
        self.assertEqual(S.confirm_back_words("/no/such/page"), "")
        html = S.render_confirm("Confirm", "<h2>x?</h2>", "/act", {}, "Do it", "/no/such/page")
        self.assertIn(">Cancel</a>", html)

    def test_the_tab_title_is_the_heading_never_the_bare_confirm(self):
        html = self.page()
        self.assertIn("<title>Remove the thing &amp; more? · Optimizearr</title>", html)
        self.assertNotIn("<title>Confirm ·", html)
        self.assertIn("<h1>Confirm</h1>", html)
        named = S.render_confirm("Undo this run", "<h2>Undo?</h2>", "/act", {}, "Undo 2 changes", "/")
        self.assertIn("<title>Undo this run · Optimizearr</title>", named)

    def test_no_label_no_button(self):
        html = S.render_confirm("Confirm", "<h2>Save the schedule?</h2>", "/settings/config", {}, None,
                                "/settings?tab=schedule")
        self.assertNotIn("<button", html)
        self.assertNotIn("action='/settings/config'", html)
        self.assertIn(">Back to Settings → Schedule</a>", html)

    def test_every_confirm_says_its_undo(self):
        calls = render_confirm_calls()
        self.assertGreater(len(calls), 15)
        missing = {(w, made) for _, w, made, said in calls if not said}
        for line, w, made, said in calls:
            if not said:
                self.assertIn((w, made), UNDO_NOT_YET, f"service.py:{line} ({w}, body {made}) passes no undo= and "
                                                       "its body says no Undo:")
        self.assertEqual(set(UNDO_NOT_YET) - missing, set(), "these say their undo now: take them off UNDO_NOT_YET")


class LeavingSoonDelete(unittest.TestCase):
    P = {"rows": [{"title": "Alpha", "size": 1e9, "instance": "radarr", "path": "/m/A"}],
         "recycle": {"radarr": "", "sonarr": "/r"}, "total": 1e9, "cap": 5}

    def test_it_is_a_standard_confirm_with_the_three_lines(self):
        html = S.render_ls_delete_confirm("delete", self.P, ["radarr:tmdb:1"], False)
        self.assertIn(">Cancel, back to Leaving Soon</a>", html)
        self.assertIn("<h1>Confirm</h1>", html)
        self.assertIn("<title>Delete 1 title and its files? · Optimizearr</title>", html)
        at = [html.index(w) for w in ("banner bad", "What happens:", "What stays as it is:", "<b>Undo:</b>",
                                      "<table")]
        self.assertEqual(at, sorted(at))
        self.assertIn("<code>deleteFiles=true</code>", html[html.index("<summary>Details</summary>"):])
        self.assertNotIn("deleteFiles=true", html[:html.index("<summary>Details</summary>")])
        self.assertIn("At most 5 titles a press", html)

    def test_the_press_sends_only_what_the_page_deletes(self):
        """1.2.8 (H1-2): Bravo is listed as not deleted, so the button doesn't name it"""
        p = dict(self.P, rows=[dict(self.P["rows"][0], key="tmdb:1")],
                 refused=[{"instance": "radarr", "key": "tmdb:2", "title": "Bravo", "why": "a keep tag"}])
        html = S.render_ls_delete_confirm("delete", p, ["radarr:tmdb:1", "radarr:tmdb:2"], False)
        self.assertIn("Bravo", html)
        self.assertEqual(re.findall(r"name=sel value='([^']*)'", html), ["radarr:tmdb:1"])
        html = S.render_ls_delete_confirm("seerr", {"title": "Alpha"}, ["radarr:tmdb:1"], True)
        self.assertEqual(re.findall(r"name=sel value='([^']*)'", html), ["radarr:tmdb:1"])

    def test_the_heading_the_warning_and_the_button_name_seasons(self):
        """1.2.8: a title kept by season goes only in part, and the page called it a title"""
        title, season = self.P["rows"][0], dict(self.P["rows"][0], title="Show One", key="tvdb:501", seasons=[1])
        for rows, head, warn, label in (
                ([title], "Delete 1 title and its files?", "This title and its files are deleted.", "Delete 1 title"),
                ([title, title], "Delete 2 titles and their files?", "These titles and their files are deleted.",
                 "Delete 2 titles"),
                ([season], "Delete 1 season and its files?", "This season and its files are deleted.", "Delete 1 season"),
                ([dict(season, seasons=[1, 2])], "Delete 2 seasons and their files?",
                 "These seasons and their files are deleted.", "Delete 2 seasons"),
                ([title, season], "Delete 1 title and 1 season, with their files?",
                 "These titles and seasons, with their files, are deleted.", "Delete 1 title and 1 season")):
            html = S.render_ls_delete_confirm("delete", dict(self.P, rows=rows), [], False)
            with self.subTest(head):
                self.assertIn(f"<title>{head} · Optimizearr</title>", html)
                self.assertRegex(html, rf"<h\d[^>]*>{re.escape(head)}</h\d>")
                self.assertIn(f"<b>{warn}</b>", html)
                self.assertRegex(html, f"<button[^>]*>{label}</button>")

    def test_the_no_recycle_bin_tick_is_a_sentence(self):
        html = S.render_ls_delete_confirm("delete", self.P, ["radarr:tmdb:1"], False)
        self.assertIn("name=no_recycle value=1 required> I understand radarr has no Recycle Bin: its files are gone "
                      "for good</label>", html)
        self.assertEqual(S.ls_no_recycle_tick(["radarr", "sonarr"]),
                         "I understand radarr and sonarr have no Recycle Bin: their files are gone for good")
        self.assertNotIn("this can't be undone (radarr)", html)


class GenericSave(unittest.TestCase):
    def test_headings_and_buttons_name_what_is_saved(self):
        for sec, head, button in (("schedule", "Save the schedule?", "Save the schedule"),
                                  ("notify", "Save the notification settings?", "Save the notification settings"),
                                  ("connection", "Save the connection?", "Save the connection"),
                                  ("start_jobs", "Start the jobs?", "Start the jobs")):
            self.assertEqual(S.save_confirm_words({"section": sec}, sec), (head, button))
        self.assertEqual(S.save_confirm_words({"section": "instance_remove", "instance": "radarr"}, "x"),
                         ("Remove the library radarr from Optimizearr?", "Remove the library"))
        self.assertEqual(S.save_confirm_words({"section": "general"}, "the theme and the host names"),
                         ("Save the theme and the host names?", "Save the theme and the host names"))
        for sec in list(S.SAVE_CONFIRM_WORDS) + ["something-new"]:
            self.assertNotEqual(S.save_confirm_words({"section": sec}, "x")[1], "Save", sec)

    def test_the_page_says_what_happens_what_stays_and_the_undo(self):
        body, slots = S.save_confirm_page({"section": "schedule"}, "schedule", "<p>What changes:</p>",
                                          ["service.jobs.verify.at: 1 → 2"], [], [])
        self.assertTrue(body.startswith("<h2>Save the schedule?</h2>"))
        self.assertNotIn("Schedule.", slots["does"])
        self.assertIn("Radarr, Sonarr", slots["keeps"])
        self.assertIn("Config backups", slots["undo"])
        self.assertIn("<code>service.jobs.verify.at: 1 → 2</code>", slots["detail"])
        _, slots = S.save_confirm_page({"section": "integration_remove", "block": "seerr"}, "Seerr removed", "",
                                       [], ["SEERR_API_KEY"], [])
        self.assertIn("isn't in that backup", slots["undo"])

    def test_removing_a_library_names_its_type_in_words(self):
        cfg = {"instances": {"a": {"app": "radarr", "url": "http://x:7878", "mode": "protect"},
                             "b": {"app": "sonarr", "url": "http://x:8989", "mode": "tiered"}}}
        _, what = S.instance_remove_mutation({"instance": "a"}, cfg)
        self.assertIn("(Radarr, Read only)", what)
        self.assertNotIn("protect", what)


if __name__ == "__main__":
    unittest.main()
