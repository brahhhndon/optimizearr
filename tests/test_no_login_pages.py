"""With a password or token set, no address shows anything of the install to a reader who isn't logged in (1.3.0, I7-3). The
addresses are walked from the handler's own code, as tests/test_login_choice.py does for a page with no login chosen yet, so
a new page is covered the day it is written: one that answers before the login check fails here. Offline.
Run: python3 -m unittest tests.test_no_login_pages -v"""
import ast
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_login_choice as L  # noqa: E402

# what is open on purpose: the page's own files (the same for every install), the health check, the version (only on the
# owner's own network: tests/test_version_address.py) and the login itself
OPEN_FILES = set(S.LOCKED_FILES) | {S.JUMP_PATH, S.JUMP_FIELDS_PATH}
OPEN_PAGES = {"/healthz", "/version", "/login", S.LOGIN_CHOICE_PATH}
# the address patterns _get matches, each with an address that fits: a new pattern needs its example here
PATTERNS = {"CSS_PATH_RX": lambda: S.css_href(), "LOCKED_ICON_RX": lambda: f"/ui/{sorted(S.UI_ICONS)[0]}.svg",
            "JS_PATH_RX": lambda: f"/ui/js/{S.js_bundle()['hash']}/{sorted(S.js_bundle()['files'])[0]}",
            "IMG_PATH_RX": lambda: "/img/radarr/1.jpg"}
OPEN_PATTERNS = {"CSS_PATH_RX", "LOCKED_ICON_RX", "JS_PATH_RX"}
STRANGERS = {"nobody": {}, "a wrong token": {"Authorization": "Bearer " + "x" * 32},
             "an old session": {"Cookie": f"{S.SESSION_COOKIE}={'0' * 64}"}}
# what the handler may ask the service for before it knows who is reading: whether there is a login, never what a page shows
BEFORE_LOGIN = L.LOCK_READS | {"home_look", "session_role", "viewer_state"}


def patterns():
    """the names of the regexes `_get` matches the path with"""
    tree = ast.parse(_testenv.read(os.path.join(_testenv.SERVICE_PARTS_DIR, "20_handler.py")))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Handler")
    get = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_get")
    return {n.func.value.id for n in ast.walk(get)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("match", "fullmatch", "search")
            and isinstance(n.func.value, ast.Name) and any(isinstance(a, ast.Name) and a.id == "path" for a in n.args)}


class NoLogin(L.Base):
    def setUp(self):
        super().setUp()
        self.start(L.TOKEN)
        self.seen = self.handler().service = L.Seen(self.svc)

    def refused(self, method, path, headers):
        c, body, h = self.req(method, path, headers)
        if method == "HEAD" and c == 405:
            self.assertEqual(body, b"")
            return
        self.assertIn(c, (303, 401))
        if c == 303:
            self.assertRegex(h["Location"], r"\A/login(\?|\Z)")
        self.assertNotIn("ETag", h)
        self.assertNotIn("Set-Cookie", h)
        for word in (b"radarr", b"sonarr", self.svc.state_dir.encode()):
            self.assertNotIn(word, body.replace(path.encode(), b""))

    def test_every_pattern_has_an_example(self):
        self.assertEqual(patterns(), set(PATTERNS))

    def test_no_page_answers_a_stranger(self):
        walk = [p for p in L.get_paths() if p.partition("?")[0] not in OPEN_FILES | OPEN_PAGES]
        walk += [ex() for name, ex in PATTERNS.items() if name not in OPEN_PATTERNS]
        self.assertGreater(len(walk), 80)
        for path in walk:
            if re.match(r"/ui/(js/|.*\.svg\Z)", path):           # the name of no file of the page: 404 in two words, nothing else
                c, body, _ = self.req("GET", path)
                self.assertEqual((c, body.strip()), (404, b"not found"), path)
                continue
            for method in ("GET", "HEAD"):
                for accept in ("text/html,*/*", "application/json", "text/event-stream", ""):
                    for who, login in STRANGERS.items():
                        with self.subTest(path=path, method=method, accept=accept, who=who):
                            self.refused(method, path, dict(login, **({"Accept": accept} if accept else {})))
        self.assertEqual(self.seen.names - BEFORE_LOGIN, set())

    def test_the_open_files_are_the_same_for_every_install(self):
        for path in sorted(OPEN_FILES) + [PATTERNS[n]() for n in sorted(OPEN_PATTERNS)]:
            with self.subTest(path=path):
                c, body, _ = self.req("GET", path)
                self.assertEqual(c, 200)
                self.assertNotIn(self.svc.state_dir.encode(), body)
        self.assertEqual(self.seen.names - BEFORE_LOGIN, set())

    def test_the_login_page_names_nothing_of_the_install(self):
        for path in ("/login", "/login?next=/queue", "/login?r=1"):
            body = self.req("GET", path, self.html())[1].decode()
            for word in ("radarr", "sonarr", self.svc.state_dir):
                self.assertNotIn(word, body, path)

    def test_with_the_login_the_same_pages_answer(self):
        """the control: the walk above isn't refused for another reason"""
        got = {p: self.req("GET", p, {"Authorization": f"Bearer {L.TOKEN}", "Accept": "text/html"})[0]
               for p in ("/", "/queue", "/upgrades", "/api/status", "/settings")}
        self.assertEqual(set(got.values()), {200}, got)


if __name__ == "__main__":
    unittest.main()
