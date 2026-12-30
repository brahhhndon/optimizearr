"""The stylesheet lives in ui/css/*.css (1.1.0): service.load_css joins the files in name order, drops the reader's
notes, puts the light theme's rules where a /*@light NAME*/ marker stands and fills ICONCSS from the sidebar. The image
ships the folder."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LIGHT_DIR = os.path.join(S.CSS_DIR, "light")


class CssFiles(unittest.TestCase):
    def test_files_are_numbered_parts_in_order(self):
        names = S.css_files()
        self.assertGreater(len(names), 10)
        self.assertEqual(names[0], "01-base.css")
        nums = [n.split("-", 1)[0] for n in names]
        self.assertTrue(all(re.fullmatch(r"\d\d", x) for x in nums), names)
        self.assertEqual(len(set(nums)), len(nums), "two parts share a number: their order would be by name")

    def test_served_css_is_the_joined_files(self):
        self.assertEqual(S.CSS, S.font_css() + S.load_css())
        self.assertEqual(S.css_bytes()[0], S.css_plain(S.css_font_rem(S.CSS)).encode())

    def test_comments_are_not_served_and_nothing_else_is_lost(self):
        """1.3.0: nothing shows before the stylesheet is in, and a sixth of it was comments"""
        css = S.css_bytes()[0].decode()
        self.assertNotIn("/*", css)
        self.assertNotIn("*/", css)
        for m in re.finditer(r"\"[^\"\n]*\"|'[^'\n]*'|url\([^)]*\)", re.sub(r"/\*.*?\*/", "", S.CSS, flags=re.S)):
            self.assertNotRegex(m.group(0), r"/\*|\*/")           # a comment sign in a string would cut it
        for m in re.finditer(r"/\*.*?\*/", S.CSS, re.S):          # gone, its neighbors must not become one word
            around = S.CSS[max(0, m.start() - 1):m.start()] + S.CSS[m.end():m.end() + 1]
            self.assertRegex(around, r"[\s{};,]|^.?\Z", S.CSS[max(0, m.start() - 30):m.end() + 30])
        self.assertEqual(S.css_plain("a{b:c}  /* x\n y */\nd{e:f}/* z */g{h:i}"), "a{b:c}d{e:f}g{h:i}")
        self.assertEqual(css.count("{"), re.sub(r"/\*.*?\*/", "", S.CSS, flags=re.S).count("{"))

    def test_text_follows_the_browsers_text_size(self):
        css = S.css_bytes()[0].decode()
        self.assertEqual(re.findall(r"(?<![\w-])(?:font-size|font|--fs-\w+):[^;{}]*\dpx[^;{}]*", css), [])
        self.assertEqual(S.css_font_rem("a{font-size:13px;height:13px}b{font:700 12px/20px x}c{font-size:.9em}"),
                         "a{font-size:.8125rem;height:13px}b{font:700 .75rem/1.25rem x}c{font-size:.9em}")

    def test_nothing_of_the_files_own_syntax_is_served(self):
        self.assertNotIn("/**", S.CSS)          # a reader's note
        self.assertNotIn("/*@", S.CSS)          # a light marker
        self.assertNotIn("ICONCSS", S.CSS)
        self.assertIn("nav .links a[href='/']{--ic:url(/ui/", S.CSS)
        self.assertIn("nav .links a[href^='/settings']{--ic:url(/ui/", S.CSS)

    def test_each_file_is_served_in_order(self):
        at = 0
        for n in S.css_files():
            for chunk in re.split(r"/\*@light [a-z0-9]+\*/|ICONCSS", S._css_file(n)):
                if not chunk:
                    continue
                i = S.CSS.find(chunk, at)
                self.assertGreaterEqual(i, at, f"{n}: a part is missing or out of order")
                at = i + len(chunk)

    def test_every_light_file_has_one_marker_and_every_marker_a_file(self):
        markers = re.findall(r"/\*@light ([a-z0-9]+)\*/", "".join(S._css_file(n) for n in S.css_files()))
        files = sorted(n[:-4] for n in os.listdir(LIGHT_DIR) if n.endswith(".css"))
        self.assertEqual(sorted(markers), files)
        self.assertEqual(len(markers), len(set(markers)))
        for name in files:
            rules = S._css_file(f"light/{name}.css")
            self.assertNotIn("@media", rules, name)   # _theme_scope scopes flat rules only
            self.assertIn("@media (prefers-color-scheme:light){" + S._theme_scope(rules, "auto") + "}\n" +
                          S._theme_scope(rules, "light"), S.CSS)

    def test_the_base_light_rules_are_scoped_for_both_themes(self):
        self.assertIn("html[data-theme=light]{color-scheme:light;", S.CSS)
        self.assertIn("@media (prefers-color-scheme:light){html[data-theme=auto]{color-scheme:light;", S.CSS)

    def test_notes_and_the_last_line_break_are_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "x.css"), "w", encoding="utf-8") as fh:
                fh.write("/** a note\n    on two lines */\na{b:c}/** glued */\nd{e:f}\n/* kept */\n")
            with open(os.path.join(d, "y.css"), "w", encoding="utf-8") as fh:
                fh.write("g{h:i}\n\n")
            with mock.patch.object(S, "CSS_DIR", d):
                self.assertEqual(S._css_file("x.css"), "a{b:c}d{e:f}\n/* kept */")
                self.assertEqual(S._css_file("y.css"), "g{h:i}\n")
                self.assertEqual(S.css_files(), ["x.css", "y.css"])

    def test_every_class_with_a_rule_is_on_a_page(self):
        """1.3.0: 72 rules styled classes no page had any more. A class counts as used when its whole name stands in the
        page code or the script, or when that code puts it together: 'f-' + a word, or a chart line's c0 to c5"""
        root = os.path.dirname(HERE)
        src = _testenv.service_source()
        for d, dirs, files in os.walk(os.path.join(root, "ui", "js")):
            dirs[:] = [x for x in dirs if x != "vendor"]
            src += "".join(_testenv.read(os.path.join(d, n)) for n in files if n.endswith((".mjs", ".js")))
        words = set(re.findall(r"[A-Za-z_][\w-]*", src))
        stems = set(re.findall(r"(?<![\w-])([A-Za-z][\w-]*-)(?:\$?\{|['\"]\s*\+)", src))
        css = re.sub(r"/\*.*?\*/|\"[^\"\n]*\"|'[^'\n]*'|url\([^)]*\)", "", S.CSS, flags=re.S)
        used = {c for sel in re.findall(r"([^{};]+)\{", css) if not sel.strip().startswith("@")
                for c in re.findall(r"\.(-?[A-Za-z_][\w-]*)", sel)}
        self.assertGreater(len(used), 500)
        gone = {c for c in used - words if not any(c.startswith(x) for x in stems)}
        self.assertEqual(gone - {"zz", "c4", "c5"}, set())            # zz: a :not() that only adds weight

    def test_the_image_copies_the_folder(self):
        df = _testenv.read(os.path.join(os.path.dirname(HERE), "Dockerfile"))
        self.assertIn("COPY ui/ ./ui/", df)


if __name__ == "__main__":
    unittest.main()
