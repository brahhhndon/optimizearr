"""The page script in a real Chrome (1.3.0): what the keys, the focus, the messages and the live updates do on a small
made-up page. A tiny server on 127.0.0.1 serves the page, the real modules under ui/js and made-up answers.
Run: python3 -m unittest tests.test_page_script_live -v"""
import http.server, json, os, sys, threading, time, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import layout_check as L  # noqa: E402

try:
    CHROME = L.chrome_path()
except Exception:                            # noqa: BLE001
    CHROME = ""

PULSE = {"v": 1, "gen": "g0", "state": "s0", "running": None, "nav": {"links": {}, "groups": [], "mfix": None},
         "foot": [], "queue": [], "batch": None, "checked": []}
KEYS = {"End": ("End", 35, ""), "Enter": ("Enter", 13, "\r"), "Tab": ("Tab", 9, ""), "Escape": ("Escape", 27, ""),
        "ArrowDown": ("ArrowDown", 40, ""), "ArrowUp": ("ArrowUp", 38, "")}
ALT, CTRL, META, SHIFT = 1, 2, 4, 8


def fix_row(n, tick=True, back="/fix?tab=problems", more=""):
    """a To fix row as the page draws one: its tick box (of the section's bar), title link, and Hide in place"""
    rid = f"r-fix-{n}"
    form = (f"<form class=inline method=post action='/fix/ignore' data-inplace><input type=hidden name=id value='import:{n}'>"
            f"<input type=hidden name=days value=30><input type=hidden name=back value='{back}'>"
            f"<button id=hide-{n}>Hide 30 days</button></form>")
    box = f"<input type=checkbox class=bsel name=id value='import:{n}' form=bar>" if tick else ""
    return (f"<tr id={rid}><td>{box}</td><td class=t><a class=tl href='/title?id={n}'>Made Up {n}</a></td>"
            f"<td>{form}{more}</td></tr>")


def section(area, rows, opened=False, extra=""):
    return (f"<section id={area}><details{' open' if opened else ''}><summary><h2>{area} <span class=mut>(2 to do)</span></h2>"
            f"</summary>{extra}<table><tbody>{''.join(rows)}</tbody></table></details></section>")


BAR = ("<form id=bar class='bulk' method=post action='/fix/ignore-bulk' data-inplace><input type=hidden name=back "
       "value='/fix?tab=problems'><button data-cap=4>Hide selected</button></form>")


class Page:
    """what the made-up server answers: the page's own body, the pulse, and each POST's JSON"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.body, self.head, self.pulse, self.answers, self.posts, self.gets = "", "", dict(PULSE), {}, [], []
        self.api, self.nav = {}, ""

    def html(self):
        return (f"<!doctype html><html><head><meta charset=utf-8><title>t</title><meta name=live-state content="
                f"'{self.pulse['state']}'><meta name=live-reload content=1>{self.head}<style>{S.CSS}</style>"
                f"<script type=module src='/ui/js/x/app.mjs'></script></head><body>{self.nav or '<nav aria-label=Main></nav>'}<main>"
                f"<div class=toolbar><h1>Made up</h1></div>{self.body}</main></body></html>")


PAGE = Page()


class Answer(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, kind="text/html; charset=utf-8", code=200):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/ui/js/x/"):
            # the one file a page loads (1.3.0), with its modules within reach of a test
            data = S.js_bundle()["files"][path[len("/ui/js/x/"):]]
            return self.send(data + b"\nwindow.modules = $m;\n" if path.endswith("/app.mjs") else data, "text/javascript")
        if path == "/ui/api/pulse":
            return self.send(json.dumps(PAGE.pulse), "application/json")
        if path in PAGE.api:
            code, got = PAGE.api[path]
            return self.send(json.dumps(got), "application/json", code)
        if path == "/favicon.ico":
            return self.send("", code=404)
        PAGE.gets.append(self.path)
        try:
            return self.send(PAGE.html())
        except BrokenPipeError:              # a tab closed before its page came
            return None

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        PAGE.posts.append((path, urllib.parse.parse_qsl(raw, keep_blank_values=True)))
        if path in PAGE.answers:
            return self.send(json.dumps(PAGE.answers[path]), "application/json")
        return self.send(PAGE.html())


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128                 # the script is some 30 modules, asked for at once


@unittest.skipUnless(CHROME and os.path.exists(CHROME), "no Chrome here")
class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = Server(("127.0.0.1", 0), Answer)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.ch, cls.closed = L.Chrome(), set()
        cls.ch.viewport(1280)

    @classmethod
    def tearDownClass(cls):
        cls.ch.close()
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        PAGE.reset()

    def open(self, path="/fix?tab=problems", body=None):
        if body is not None:
            PAGE.body = body
        self.ev("[...document.forms].forEach((f) => f.reset())")  # else Settings asks before leaving, and Chrome waits
        # a page of its own first: an address that differs only in its fragment would not load again
        self.ch.load("about:blank")
        self.ch.load(self.base + path)
        # the blank page's own load event can come late, so the wait is for this page with its script started
        self.assertTrue(self.until("location.host && document.readyState === 'complete' && "
                                   "document.documentElement.classList.contains('js')"))
        self.ch.call("Page.bringToFront", session=True)

    def ev(self, js):
        return self.ch.evaluate(js)

    def key(self, k, mods=0, commands=()):
        """one real key press"""
        name, code, text = KEYS.get(k, (k, ord(k.upper()[0]), k))
        p = {"key": name, "windowsVirtualKeyCode": code, "modifiers": mods}
        if text and not mods & (ALT | CTRL | META):
            p["text"] = text
        self.ch.call("Input.dispatchKeyEvent", dict(p, type="keyDown" if "text" in p else "rawKeyDown"), session=True)
        self.ch.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": name, "windowsVirtualKeyCode": code,
                                                "modifiers": mods}, session=True)

    def click(self, css, mods=0):
        """a real mouse press on the middle of an element"""
        x, y = self.ev(f"(() => {{ const e = document.querySelector({json.dumps(css)}); e.scrollIntoView({{block: 'center'}});"
                       " const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        for t in ("mousePressed", "mouseReleased"):
            self.ch.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1,
                                                      "modifiers": mods}, session=True)

    def until(self, js, max_s=10):
        """wait for a condition on the page, never a fixed time; its last value"""
        end = time.time() + max_s
        while True:
            try:
                got = self.ev(js)
            except RuntimeError:                 # the page is loading
                got = None
            if got or time.time() > end:
                return got
            time.sleep(0.05)

    def test_wanted_shows_the_new_read_when_it_is_in(self):
        """1.3.0 (F5-8): the page said "open it again" and kept the old list; a page in use gets a link instead"""
        line = "<p class='mut wfresh' data-reading='radarr sonarr'>Read 9 min ago · reading again… <span>(open it again)</span></p>"
        PAGE.api["/api/wanted"] = (200, {"reading": True})
        self.open("/wanted?all=1&fresh=1&msg=x", line + "<input id=q>")
        n = len(PAGE.gets)
        self.assertTrue(self.until("document.querySelector('p.wfresh span').textContent === '(it shows here when it is in)'", 5))
        time.sleep(4)                                                    # the first look: still being read
        self.assertEqual(len(PAGE.gets), n)
        PAGE.api["/api/wanted"] = (200, {"at": "2026-12-29T10:00:00"})
        self.assertTrue(self.until("location.search === '?all=1'", 15))   # never asks for a fresh read, or shows a message twice
        self.open("/wanted?all=1", line + "<input id=q>")
        self.ev("document.querySelector('#q').focus()")
        self.assertTrue(self.until("!!document.querySelector('p.wfresh a')", 15))
        self.assertEqual(self.ev("document.querySelector('p.wfresh').textContent"), "The new read is in. Show it")

    def tabs(self):
        """the addresses of the tabs besides this one, each closed again"""
        out = []
        for t in self.ch.call("Target.getTargets")["targetInfos"]:
            if t["type"] == "page" and not t["attached"] and t["targetId"] not in self.closed:
                self.closed.add(t["targetId"])
                out.append(t["url"].replace(self.base, ""))
                self.ch.call("Target.closeTarget", {"targetId": t["targetId"]})
        return [u for u in out if u != "about:blank"]

    def new_tab(self, max_s=10):
        end = time.time() + max_s
        while time.time() < end:
            got = self.tabs()
            if got:
                return got
            time.sleep(0.05)
        return []

    def at(self):
        """the element with the focus: its id, else its tag"""
        return self.ev("document.activeElement.id || document.activeElement.tagName")


class Menu(Live):
    """1.3.0 (U3-5): beside the page the Library section stays open, when the whole menu fits the window"""

    def test_library_is_open_only_where_the_menu_fits(self):
        PAGE.nav = S.nav_html("/settings")
        self.assertIn("<details class='grp g0'>", PAGE.nav)              # the server sends it closed
        got = {}
        for w, h in ((1280, 1000), (1280, 480), (390, 844)):
            self.ch.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1,
                                                                "mobile": False}, session=True)
            self.open("/settings", "<p>x</p>")
            got[w, h] = self.ev("document.querySelector('nav .links details.g0').open")
        self.ch.viewport(1280)
        self.assertEqual(got, {(1280, 1000): True, (1280, 480): False, (390, 844): False})


class Rows(Live):
    def test_j_walks_through_closed_sections_and_opens_them(self):
        folded = ("<div class=foldt><input type=checkbox class=moret id=m1><table><tbody>" + fix_row("b2")
                  + "</tbody><tbody class=more>" + fix_row("b3") + "</tbody></table><label class=morel for=m1>more</label></div>")
        self.open(body=BAR + section("one", [fix_row("a1"), fix_row("a2")], True)
                  + section("two", [fix_row("b1")], extra=folded) + section("three", [fix_row("c1")]))
        seen = []
        for _ in range(6):
            self.key("j")
            seen.append(self.at())
        # the row behind "Show N more" is on no list; the last row stays the last
        self.assertEqual(seen, ["r-fix-a1", "r-fix-a2", "r-fix-b2", "r-fix-b1", "r-fix-c1", "r-fix-c1"])
        self.assertEqual(self.ev("document.querySelectorAll('main details[open]').length"), 3)
        self.key("k")
        self.assertEqual(self.at(), "r-fix-b1")
        self.assertEqual(self.ev("document.querySelectorAll('tr.kfocus').length"), 1)

    def test_a_section_is_opened_only_when_j_gets_there(self):
        self.open(body=BAR + section("one", [fix_row("a1")], True) + section("two", [fix_row("b1")]))
        self.key("j")
        self.assertFalse(self.ev("document.querySelector('#two details').open"))
        self.key("j")
        self.assertTrue(self.ev("document.querySelector('#two details').open"))


class NewTab(Live):
    def test_ctrl_enter_on_a_row_opens_its_title_in_a_new_tab(self):
        self.open(body=BAR + section("one", [fix_row("a1")], True))
        self.tabs()
        self.key("j")
        for mod in (CTRL, META):
            self.key("Enter", mod)
            self.assertEqual(self.new_tab(), ["/title?id=a1"])
            self.assertEqual(self.ev("location.pathname"), "/fix")
        # on a button in the row the key is the button's, never the row's
        self.ev("document.getElementById('hide-a1').focus()")
        self.ev("document.addEventListener('submit', (e) => e.preventDefault(), true)")
        self.key("Enter", CTRL)
        time.sleep(0.3)
        self.assertEqual(self.tabs(), [])

    def test_ctrl_enter_in_the_jump_box_opens_a_new_tab(self):
        find = "<header class=top><form class=find method=get action='/find'><input type=search name=q id=q></form></header>"
        nav = "<nav><div class=links><a href='/queue/strikes'>Strikes</a></div></nav>"
        self.open(body=find + nav)
        self.tabs()
        PAGE.api["/ui/api/find"] = (200, {"q": "strikes", "release": None, "titles": [], "total": 0})
        self.ev("document.getElementById('q').focus()")
        self.ch.call("Input.insertText", {"text": "strikes"}, session=True)
        self.assertTrue(self.until("!!document.querySelector('#jumpl a[aria-selected=true]')"))
        for mod in (CTRL, META):
            self.key("Enter", mod)
            self.assertEqual(self.new_tab(), ["/queue/strikes"])
            self.assertEqual(self.ev("location.pathname"), "/fix")
        self.key("Enter")
        self.assertTrue(self.until("location.pathname === '/queue/strikes'"))


class TickRun(Live):
    def ticked(self):
        return self.ev("[...document.querySelectorAll('input.bsel:checked')].map((b) => b.value.slice(7))")

    def rows(self, n=6, hide=()):
        self.open(body=BAR + section("one", [fix_row(f"a{i}") for i in range(1, n + 1)], True))
        for i in hide:
            self.ev(f"document.getElementById('r-fix-a{i}').hidden = true")

    def test_shift_x_ticks_the_run_from_the_last_tick(self):
        self.rows(hide=(3,))
        self.key("j")
        self.key("x")
        self.key("j")
        self.key("j")                            # a3 is off the list: this is a4
        self.key("X", SHIFT)
        self.assertEqual(self.ticked(), ["a1", "a2", "a4"])
        self.assertIn("3 selected", self.ev("document.querySelector('.qk-sel').textContent"))
        self.assertIn("Ticked 2 rows, to: ", self.ev("document.querySelector('p.sr').textContent"))
        # pressed again on the first row it unticks the run
        self.key("k")
        self.key("k")
        self.key("X", SHIFT)
        self.assertEqual(self.ticked(), [])

    def test_shift_x_stops_at_the_bars_cap(self):
        self.rows()
        self.key("j")
        self.key("x")
        for _ in range(5):
            self.key("j")
        self.key("X", SHIFT)
        self.assertEqual(self.ticked(), ["a1", "a2", "a3", "a6"])
        self.assertIn("At most 4 a press.", self.ev("document.querySelector('.qk-over').textContent"))

    def test_a_key_tick_is_where_a_shift_click_run_starts(self):
        self.rows(4)
        self.key("j")
        self.key("x")
        self.click("#r-fix-a3 input.bsel", SHIFT)
        self.assertEqual(self.ticked(), ["a1", "a2", "a3"])


class KeyList(Live):
    def keys(self):
        self.key("?", SHIFT)
        return self.ev("[...document.querySelectorAll('dialog.keyhelp dl')].map((d) => "
                       "[...d.querySelectorAll('kbd')].map((k) => k.textContent))")

    def test_the_list_says_which_keys_work_on_every_page(self):
        self.open("/health", body="<p>nothing here</p>")
        self.assertEqual(self.keys(), [["/", "u", "?"]])
        self.open(body=BAR + section("one", [fix_row("a1")], True))
        every, rows = self.keys()
        self.assertEqual(every, ["/", "u", "?"])
        self.assertEqual(rows, ["j", "k", "o or Enter", "e", "s", "h", "x", "Escape"])


FILTERS = ("<form class=filters method=get action='/fix'><select name=lib><option value=''>All</option>"
           "<option value='made-up'>made-up</option></select><input type=search name=q id=fq><button>Filter</button></form>")


class Filter(Live):
    def words(self, text):
        self.ev("(() => { const b = document.getElementById('fq'); b.focus(); b.value = " + json.dumps(text) +
                "; b.dispatchEvent(new Event('input', {bubbles: true})); })()")
        want = json.dumps(text.strip())
        self.assertTrue(self.until(f"(new URLSearchParams(location.search).get('q') || '') === {want}"))

    def test_a_press_that_leaves_the_page_comes_back_to_the_filtered_list(self):
        page = "<form method=post action='/act/confirm'><input type=hidden name=back value='{}'><button id=ask-{}>Remove…</button></form>"
        backs = ["/fix?tab=problems", "/fix?lib=made-up&amp;area=at-quality#r-fix-a1", "/fix", "/queue"]
        rows = [fix_row(f"a{i}", more=page.format(b, i)) for i, b in enumerate(backs)]
        links = "<p><a id=csv href='/fix/export?lib=made-up&amp;tab=problems&amp;fmt=csv'>CSV</a></p>"
        self.open(body=FILTERS + BAR + section("one", rows, True) + links)
        # words the server's own check has to take: a space, a quote, brackets, a plus, a letter with an accent
        q = "Made Up (a+b)'s é*!"
        self.words(q)
        got = self.ev("[...document.querySelectorAll('form[action=\"/act/confirm\"] input[name=back]')].map((b) => b.value)")
        enc = "Made%20Up%20%28a%2Bb%29%27s%20%C3%A9%2A%21"
        self.assertEqual(got, [f"/fix?q={enc}&tab=problems", f"/fix?lib=made-up&q={enc}&area=at-quality#r-fix-a1", "/fix",
                               "/queue"])
        self.assertEqual(self.ev("document.querySelector('#bar input[name=back]').value"), "/fix?tab=problems")
        self.assertEqual(S.act_back(got[0]), got[0])
        self.assertEqual(S.act_back(got[1]), got[1])
        self.assertEqual(S.hide_back(got[0]), got[0])
        self.assertEqual(self.ev("document.getElementById('csv').getAttribute('href')"),
                         f"/fix/export?lib=made-up&q={enc}&tab=problems&fmt=csv")
        # more words than the server takes: the way back is the one it wrote; the box emptied: the same
        for text in ("é" * 250, ""):
            self.words(text)
            self.assertEqual(self.ev("document.querySelector('#r-fix-a0 form[action=\"/act/confirm\"] input[name=back]').value"),
                             "/fix?tab=problems")
        self.assertEqual(self.ev("document.getElementById('csv').getAttribute('href')"),
                         "/fix/export?lib=made-up&tab=problems&fmt=csv")

    def test_an_in_place_press_sends_the_way_back_the_server_wrote(self):
        self.open(body=FILTERS + BAR + section("one", [fix_row("a1"), fix_row("a2")], True))
        PAGE.answers["/fix/ignore"] = {"ok": True, "message": "Hidden for 30 days."}
        self.words("made up a1")
        self.click("#hide-a1")
        self.assertTrue(self.until("document.getElementById('r-fix-a1').hidden"))
        self.assertEqual(dict(PAGE.posts[0][1])["back"], "/fix?tab=problems")


class Library(Live):
    PICK = FILTERS.replace("value='made-up'", "value='made-up' selected")

    def test_the_library_on_show_is_in_the_tabs_own_address(self):
        self.open("/fix?tab=problems#one", body=self.PICK + section("one", [fix_row("a1")], True))
        self.assertEqual(self.ev("location.search + location.hash"), "?lib=made-up&tab=problems#one")
        self.ev("location.reload()")
        self.assertTrue(self.until("performance.getEntriesByType('navigation')[0].type === 'reload'"))
        # the last page asked for: the browser may ask for the font after it
        self.assertEqual([x for x in PAGE.gets if x.startswith("/fix")][-1], "/fix?lib=made-up&tab=problems")
        self.open("/fix", body=FILTERS)
        self.assertEqual(self.ev("location.search"), "?lib=")
        self.open("/fix?lib=other", body=self.PICK)
        self.assertEqual(self.ev("location.search"), "?lib=other")
        # a page that remembers no library keeps its address
        self.open("/wanted", body=self.PICK)
        self.assertEqual(self.ev("location.search"), "")

    def test_the_pages_are_the_ones_that_remember_a_library(self):
        with open(os.path.join(ROOT, "ui", "js", "lib", "quick-table.mjs"), encoding="utf-8") as fh:
            src = fh.read()
        got = json.loads(src.split("LIB_PAGES = Object.freeze(", 1)[1].split(")", 1)[0])
        self.assertEqual(sorted(got), sorted(S.LIB_MEMORY))


HIDDEN = {"ok": True, "message": "Hidden for 30 days.", "hidden": True,
          "undo": {"path": "/fix/ignore", "label": "Undo: show it again",
                   "fields": {"id": "import:a1", "days": "0", "back": "/fix?tab=problems"}},
          "counts": {"area": "one", "head": "nothing left here", "chip": 0, "tabs": {"problems": 4}, "bsall": 0}}
SHOWN = {"ok": True, "message": "Shown again.", "hidden": False,
         "counts": {"area": "one", "head": "1 to do", "chip": 1, "tabs": {"problems": 5}, "bsall": 1}}


class Undo(Live):
    INDEX = ("<div class=tabs><a href='/fix?tab=problems'>Problems <span class=c>5</span></a></div>"
             "<div class=sidx><a class=sp href='/fix?tab=problems#one'>One <span class=c>1</span></a></div>")

    def hide_first(self):
        self.open(body=self.INDEX + BAR + section("one", [fix_row("a1"), fix_row("a2")], True))
        PAGE.answers["/fix/ignore"] = HIDDEN
        self.key("j")
        self.key("h")
        self.key("Enter")
        self.assertTrue(self.until("document.querySelector('#oa-toasts .toast') && document.getElementById('r-fix-a1').hidden"))
        self.assertEqual(self.at(), "r-fix-a2")

    def counts(self):
        return self.ev("[document.querySelector('#one h2 .mut').textContent, document.querySelector('.tabs .c').textContent, "
                       "document.querySelector('.sidx .c').textContent, document.querySelector('.sidx a').hidden]")

    def test_undo_writes_the_counts_back_and_goes_to_the_row(self):
        self.hide_first()
        self.assertEqual(self.counts(), ["(nothing left here)", "4", "0", True])
        PAGE.answers["/fix/ignore"] = SHOWN
        self.key("u")
        self.assertIn("Undo", self.ev("document.activeElement.textContent"))
        self.key("Enter")
        self.assertTrue(self.until("!document.getElementById('r-fix-a1').hidden"))
        self.assertEqual(self.counts(), ["(1 to do)", "5", "1", False])
        self.assertEqual(self.at(), "r-fix-a1")
        self.assertEqual(self.ev("[...document.querySelectorAll('tr.kfocus')].map((r) => r.id)"), ["r-fix-a1"])
        self.key("j")
        self.assertEqual(self.at(), "r-fix-a2")

    def test_closing_a_message_goes_back_to_where_the_focus_was(self):
        self.hide_first()
        self.key("u")
        self.key("Tab")
        self.assertEqual(self.ev("document.activeElement.className"), "small toast-x")
        self.key("Enter")
        self.assertEqual(self.ev("document.querySelectorAll('.toast').length"), 0)
        self.assertEqual(self.at(), "r-fix-a2")

    def test_an_undo_that_fails_goes_back_too(self):
        self.hide_first()
        PAGE.answers["/fix/ignore"] = {"ok": False, "error": "Made-up refusal."}
        self.key("u")
        self.key("Enter")
        self.assertTrue(self.until("!!document.querySelector('.toast-bad')"))
        self.assertTrue(self.ev("document.getElementById('r-fix-a1').hidden"))
        self.assertEqual(self.at(), "r-fix-a2")


class LeftBehind(Live):
    """what an in-place press must not leave on the page: it would hold the page's own reload"""
    HOLD = "window.modules['lib/live-pulse.mjs'].holdReason()"

    def test_a_ticked_row_hidden_by_its_own_button_is_ticked_no_more(self):
        self.open(body=BAR + section("one", [fix_row("a1"), fix_row("a2")], True))
        PAGE.answers["/fix/ignore"] = {"ok": True, "message": "Hidden for 30 days.", "hidden": True}
        for n in ("a1", "a2"):
            self.click(f"#r-fix-{n} input.bsel")
        self.click("#hide-a1")
        self.assertTrue(self.until("document.getElementById('r-fix-a1').hidden"))
        self.assertEqual(self.ev("[...document.querySelectorAll('input.bsel:checked')].map((b) => b.value)"), ["import:a2"])
        self.assertEqual(self.ev("document.querySelector('.qk-sel').textContent"), "1 selected:")

    def test_a_copy_that_worked_leaves_nothing_selected(self):
        self.open("/help", body="<p><code class=cmd>optimizearr made-up command</code></p>")
        # as on plain HTTP: no clipboard API, so the text is selected and copied
        self.ev("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
        self.click(".qk-copy")
        self.assertEqual(self.until("document.querySelector('.qk-copy').textContent === 'Copied'"), True)
        self.assertEqual(self.ev("String(getSelection())"), "")
        self.assertEqual(self.ev(self.HOLD), "")


class Messages(Live):
    def test_a_plain_message_holds_the_pages_own_reload_only_while_it_is_read(self):
        self.open("/changes", body="<section id=staged><h2>Staged</h2></section>")
        self.ev("window.T = window.modules['lib/dialog-toast.mjs'].showToast; "
                "window.H = window.modules['lib/live-pulse.mjs'].holdReason; 1")
        # every real message has its close button: only one that offers something waits for it
        self.ev("T('Staged: made up.')")
        self.assertEqual(self.ev("H(true)"), "open")
        start = time.time()
        self.assertTrue(self.until("H(true) === ''", 6))
        self.assertGreater(time.time() - start, 2)
        self.assertEqual(self.ev("[document.querySelectorAll('.toast').length, H(false)]"), [1, "open"])
        self.ev("document.querySelector('.toast-x').focus()")
        self.assertEqual(self.ev("H(true)"), "open")
        self.ev("document.activeElement.blur()")
        self.assertEqual(self.ev("H(true)"), "")
        self.ev("T('Hidden.', {action: {label: 'Undo', run() {}}}); T('Refused.', {tone: 'bad'})")
        time.sleep(3.3)
        for left in ("open", "open", ""):
            self.assertEqual(self.ev("H(true)"), left)
            self.ev("document.querySelector('.toast[data-hold]')?.remove()")


class SchedulePreview(Live):
    BODY = ("<form method=post action='/settings/schedule'><details class=when open><summary>When</summary>"
            "<input type=radio name=kind_audit value=at checked><input name=at_audit id=at value='04:00'></details></form>")
    NOTE = "document.querySelector('.when-preview').textContent"
    API = "/ui/api/schedule-preview"

    def test_no_old_answer_stands_beside_a_new_time(self):
        PAGE.api[self.API] = (200, {"ok": True, "words": "daily at 04:00", "next": "tomorrow 04:00"})
        self.open("/settings?tab=schedule", body=self.BODY)
        self.assertTrue(self.until(self.NOTE + ".includes('daily at 04:00')"))
        self.ev("document.getElementById('at').focus()")
        self.key("End")
        self.ch.call("Input.insertText", {"text": "5"}, session=True)
        self.assertEqual(self.ev(self.NOTE), "")
        # the check that can't be made says so, and says the save still checks it
        PAGE.api[self.API] = (500, {})
        self.ch.call("Input.insertText", {"text": "6"}, session=True)
        self.assertEqual(self.until(self.NOTE), "Can't check this now. Save checks it.")
        PAGE.api[self.API] = (401, {})
        self.ch.call("Input.insertText", {"text": "7"}, session=True)
        self.assertEqual(self.until(self.NOTE), "Your login has ended. Reload the page to log in again.")
        PAGE.api[self.API] = (200, {"ok": True, "words": "daily at 05:00"})
        self.ch.call("Input.insertText", {"text": "8"}, session=True)
        self.assertTrue(self.until(self.NOTE + ".includes('daily at 05:00')"))
        self.assertFalse(self.ev("document.querySelector('.when-preview').classList.contains('bad')"))


class ListSelect(Live):
    """a list's select stepped by key. Chrome on a Mac opens the list for an arrow key, so the step Windows and Linux
    make (the key, then its change, in one go) is made here by hand"""
    STEP = ("((key, to) => {{ const s = document.querySelector('select[name=lib]'); s.focus(); "
            "s.dispatchEvent(new KeyboardEvent('keydown', {{key, bubbles: true, cancelable: true}})); s.value = to; "
            "s.dispatchEvent(new Event('change', {{bubbles: true}})); }})({!r}, {!r})")
    MANY = FILTERS.replace("</select>", "<option value='b'>b</option></select>")

    def at_list(self, wait=0.4):
        time.sleep(wait)
        return self.ev("location.search")

    def setUp(self):
        super().setUp()
        self.open("/wanted", body=self.MANY)

    def test_a_step_by_key_waits_for_enter(self):
        self.ev(self.STEP.format("ArrowDown", "made-up"))
        self.ev(self.STEP.format("b", "b"))
        self.assertEqual(self.at_list(), "")
        self.key("Enter")
        self.assertTrue(self.until("location.search === '?lib=b&q='"))

    def test_or_for_the_focus_to_leave_the_select(self):
        self.ev(self.STEP.format("ArrowDown", "made-up"))
        self.ev("window.dispatchEvent(new Event('blur'))")
        self.assertEqual(self.at_list(), "")
        self.ev("document.getElementById('fq').focus()")
        self.assertTrue(self.until("location.search === '?lib=made-up&q='"))

    def test_a_step_back_to_the_choice_on_show_opens_nothing(self):
        self.ev(self.STEP.format("ArrowDown", "made-up"))
        self.ev(self.STEP.format("ArrowUp", ""))
        self.ev("document.getElementById('fq').focus()")
        self.assertEqual(self.at_list(), "")

    def test_a_pick_goes_at_once(self):
        # with the mouse, or from the open list with Enter
        self.ev(self.STEP.format("Enter", "made-up"))
        self.assertTrue(self.until("location.search === '?lib=made-up&q='"))


class Unsaved(Live):
    BODY = ("<details class=icard id=c1><summary><h2>Card one</h2></summary><form method=post action='/settings/save'>"
            "<input type=hidden name=section value=x><input name=days id=days value=30><input type=checkbox name=on id=on>"
            "<div class=saverow><span class='ok cardsaved'>Saved at 14:05</span><button>Save…</button></div></form></details>"
            "<details class=icard id=c2 open><summary><h2>Card two</h2></summary><form method=post action='/settings/save'>"
            "<input name=other id=other value=1><div class=saverow><button>Save…</button></div></form></details>")

    def marks(self):
        return self.ev("[...document.querySelectorAll('.notsaved')].map((s) => s.closest('details').id + ' ' + s.parentElement.tagName)")

    def type(self, css, text):
        self.ev(f"(() => {{ const b = document.querySelector('{css}'); b.focus(); b.select(); }})()")
        self.ch.call("Input.insertText", {"text": text}, session=True)

    def test_a_changed_card_says_it_is_not_saved(self):
        self.open("/settings?tab=general", body=self.BODY)
        self.ev("document.getElementById('c1').open = true")
        self.assertEqual(self.marks(), [])
        self.type("#days", "45")
        self.assertEqual(self.marks(), ["c1 SUMMARY", "c1 DIV"])
        self.assertTrue(self.ev("document.querySelector('.cardsaved').hidden"))
        self.ev("document.getElementById('c1').open = false")
        self.assertIn("Not saved yet", self.ev("document.querySelector('#c1 summary').innerText"))
        # back to what it was: the mark goes, and "Saved at" is back
        self.ev("document.getElementById('c1').open = true")
        self.type("#days", "30")
        self.assertEqual(self.marks(), [])
        self.assertFalse(self.ev("document.querySelector('.cardsaved').hidden"))
        self.click("#on")
        self.assertEqual(self.marks(), ["c1 SUMMARY", "c1 DIV"])
        self.ev("document.querySelector('#c1 form').reset()")
        self.assertTrue(self.until("!document.querySelector('.notsaved')"))

    def test_only_settings_cards_say_it(self):
        self.open("/wizard", body=self.BODY.replace("class=saverow", "class='wnav saverow'"))
        self.type("#other", "2")
        self.assertEqual(self.marks(), [])
        self.open("/changes", body=self.BODY)
        self.type("#other", "2")
        self.assertEqual(self.marks(), [])


class OwnReload(Live):
    """the page's own reload, once the pulse says something changed"""

    def moved(self):
        """the server's state moves, the page loads itself again; its new self has started"""
        self.ev("window.oldPage = true")
        PAGE.pulse = dict(PULSE, state="s1", gen="g1")
        self.assertTrue(self.until("!window.oldPage && document.readyState === 'complete' && "
                                   "document.documentElement.classList.contains('js')", 25))
        time.sleep(0.2)

    def test_the_keyboard_stands_where_it_stood(self):
        rows = [fix_row("a1"), fix_row("a2", more="<a class=x href='/title?id=2'>why (3)</a>")]
        self.open(body=BAR + section("one", rows, True))
        self.ev("document.querySelector('#r-fix-a2 a.x').focus()")
        self.key("Tab")
        self.key("Tab", SHIFT)
        self.assertEqual(self.ev("document.activeElement.className"), "x")
        PAGE.body = PAGE.body.replace("why (3)", "why (4)")
        self.moved()
        self.assertEqual(self.ev("document.activeElement.textContent"), "why (4)")

    def test_and_so_do_the_rows_keys(self):
        self.open(body=BAR + section("one", [fix_row("a1"), fix_row("a2"), fix_row("a3")], True))
        self.key("j")
        self.key("j")
        self.assertEqual(self.at(), "r-fix-a2")
        self.moved()
        self.assertEqual(self.at(), "r-fix-a2")
        self.key("j")
        self.assertEqual(self.at(), "r-fix-a3")

    def test_a_row_that_went_leaves_the_focus_alone(self):
        self.open(body=BAR + section("one", [fix_row("a1"), fix_row("a2")], True))
        self.key("j")
        PAGE.body = BAR + section("one", [fix_row("a2")], True)
        self.moved()
        self.assertEqual(self.at(), "BODY")


class OwnCheck(Live):
    """X8-4: the page's own Check again"""
    BODY = ("<form class='inline tba' method=post action='/jobs/run'><input type=hidden name=job value=fleet>"
            "<input type=hidden name=via value=toolbar><button>Check again</button></form>"
            "<input name=typed id=typed form=held><form id=held method=post action='/x'></form>")
    SPOT = "document.querySelector('.live-upd').textContent"
    ROW = {"pos": "1", "job": "fleet", "label": "Apps check", "chip": False, "state": "waiting", "src": "Run now",
           "time": "", "log": False, "since": None, "started": None, "age": None}

    def test_checking_then_checked_just_now(self):
        self.open("/apps", body=self.BODY)
        self.ev("document.getElementById('typed').value = 'x'")     # the owner's words hold the reload
        PAGE.pulse = dict(PULSE, state="s1", gen="g1", queue=[self.ROW])
        self.assertEqual(self.until(self.SPOT), "Checking…")
        PAGE.pulse = dict(PULSE, state="s2", gen="g2", checked=["fleet"])
        self.assertTrue(self.until(self.SPOT + " === 'Updated: reload'"))
        self.ev("document.getElementById('typed').value = ''")
        self.ev("window.oldPage = true")
        # nothing holds it: the page loads itself again, and says at once that it was checked
        self.assertTrue(self.until("!window.oldPage && " + self.SPOT + " === 'Checked just now'", 20))
        PAGE.pulse = dict(PULSE, state="s2", gen="g3")
        self.assertTrue(self.until(self.SPOT + " === ''"))

    def test_a_check_that_failed_or_another_job_says_nothing_of_it(self):
        self.open("/apps", body=self.BODY)
        PAGE.pulse = dict(PULSE, gen="g1", queue=[self.ROW])
        self.assertTrue(self.until(self.SPOT + " === 'Checking…'"))
        PAGE.pulse = dict(PULSE, gen="g2", queue=[dict(self.ROW, job="audit")], checked=["verify"])
        self.assertTrue(self.until(self.SPOT + " === ''"))


if __name__ == "__main__":
    unittest.main()
