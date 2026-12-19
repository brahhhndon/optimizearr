"""Code review 2, H1 (1.1.0): every form the server marks data-inplace sends, as the browser builds it, a body the
server's own check takes (script_form_refusal; search_now_refusal for /act). The marking read only single-quoted
hidden fields, so Setup's decision card (unquoted, with then=plan) was marked and then refused with a 403. This test
renders the big demo's pages with their page script, parses every marked form the way a browser's FormData does
(any quoting, any order, entities, a button outside the form by its form= attribute, the pressed button's own name
and value) and checks each press it can make. Offline.
Run: python3 -m unittest tests.test_inplace_forms_fit -v"""
import html.parser
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import big_demo, get  # noqa: E402
import service as S  # noqa: E402

PAGES = ["/", "/status", "/fix", "/fix?area=problem", "/fix?area=drift", "/changes",
         "/changes?decision=require_x264_text", "/apps", "/indexers", "/system/tasks", "/system/logs", "/storage",
         "/trends", "/leaving-soon", "/upgrades", "/help", "/ranks", "/profiles", "/wanted", "/organize", "/setup",
         "/settings?tab=libraries", "/settings?tab=schedule", "/settings?tab=general", "/settings?tab=integrations",
         "/settings?tab=rules", "/settings?tab=notifications", "/queue", "/history", "/activity"]
MAX_PAGES = 120             # the fixed pages, then links found on them, one per path and set of query keys
SKIP = re.compile(r"^/(?:logout|login|api/|metrics\b|healthz\b|ui/|img/|__)|/export\b|\.(?:csv|json|zip|png|svg|ico|"
                  r"woff2|txt|gz|xml)$|[?&](?:download|format|fmt)=")


class FormsOfPage(html.parser.HTMLParser):
    """every form of a page as the browser sends it: its attributes, its fields (hidden and text inputs with their
    value, ticked boxes, a select's chosen option) and the buttons that submit it, wherever they stand"""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms, self.by_id, self.open = [], {}, []
        self.select = None                 # (form, name, [options], chosen) while inside a <select>
        self.loose = []                    # (form id, kind, attrs) of a field or button outside its form

    def _owner(self, a):
        if "form" in a:
            return None, a["form"]
        return (self.open[-1] if self.open else None), None

    def handle_starttag(self, tag, attrs):
        a = {}
        for k, v in attrs:
            a.setdefault(k, "" if v is None else v)
        if tag == "form":
            f = {"attrs": a, "fields": [], "buttons": []}
            self.forms.append(f)
            self.open.append(f)
            if a.get("id"):
                self.by_id[a["id"]] = f
            return
        if tag not in ("input", "button", "select", "option"):
            return
        if tag == "option":
            if self.select is not None:
                self.select[2].append(a.get("value", ""))
                if "selected" in a:
                    self.select[3].append(a.get("value", ""))
            return
        form, fid = self._owner(a)
        if tag == "select":
            self.select = (form, a.get("name"), [], [], fid, "disabled" in a)
            return
        self._field(form, fid, tag, a)

    handle_startendtag = handle_starttag

    def _field(self, form, fid, tag, a):
        if form is None and fid is not None:
            self.loose.append((fid, tag, a))
            return
        if form is None:
            return
        kind = (a.get("type") or ("submit" if tag == "button" else "text")).strip().lower()
        if kind in ("submit", "image") or (tag == "button" and kind not in ("button", "reset")):
            form["buttons"].append(a)
            return
        if "disabled" in a or not a.get("name") or kind in ("button", "reset", "file"):
            return
        if kind in ("checkbox", "radio") and "checked" not in a:
            return
        form["fields"].append((a["name"], a.get("value", "on" if kind in ("checkbox", "radio") else "")))

    def handle_endtag(self, tag):
        if tag == "form" and self.open:
            self.open.pop()
        if tag == "select" and self.select is not None:
            form, name, opts, chosen, fid, off = self.select
            self.select = None
            if name and not off and (chosen or opts):
                self._field(form, fid, "input", {"type": "hidden", "name": name,
                                                 "value": (chosen or opts)[0]})

    def finish(self):
        for fid, tag, a in self.loose:
            f = self.by_id.get(fid)
            if f is not None:
                self._field(f, None, tag, a)
        return self.forms


def presses(form):
    """(route, fields) of each press a marked form can make: each of its submit buttons (its name and value, its
    formaction: dialog-rules.mjs inplaceRoute sends only to JS_POSTS and /act), or Enter when it has none"""
    action = form["attrs"].get("action", "")
    for b in form["buttons"] or [{}]:
        fields = list(form["fields"])
        if b.get("name") and "disabled" not in b:
            fields.append((b["name"], b.get("value", "")))
        yield b.get("formaction") or action, fields


def refusal(route, fields):
    f = dict(fields)
    if len(f) != len(fields) and route not in S.SCRIPT_REPEATS_OK:
        return "a field comes more than once"
    if route == "/act":
        return S.search_now_refusal(f) or ("opens a confirm" if f.get("do") in S.CONFIRM_ACTS else "")
    return S.script_form_refusal(route, f)


def shape(url):
    u = urllib.parse.urlsplit(url)
    return u.path, tuple(sorted(k for k, _ in urllib.parse.parse_qsl(u.query, keep_blank_values=True)))


class MarkedFormsFit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo()
        cls.pages = {}
        todo, seen = list(PAGES), {shape(p) for p in PAGES}
        while todo and len(cls.pages) < MAX_PAGES:
            p = todo.pop(0)
            st, page = get(cls.demo.port, p)
            if st != 200:
                continue
            cls.pages[p] = page
            for href in re.findall(r"<a\b[^>]*?\bhref='(/[^'#]*)", page):
                href = href.replace("&amp;", "&")
                if SKIP.search(href) or shape(href) in seen:
                    continue
                seen.add(shape(href))
                todo.append(href)

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def test_the_pages_came_back_with_their_script(self):
        self.assertGreaterEqual(len(self.pages), 25, sorted(self.pages))
        with_script = [p for p, h in self.pages.items() if S.script_html() in h]
        self.assertGreaterEqual(len(with_script), 20, "the demo's pages load the page script")

    def test_every_marked_form_fits_the_servers_check(self):
        marked, bad = 0, []
        for p, page in self.pages.items():
            parser = FormsOfPage()
            parser.feed(page)
            parser.close()
            for form in parser.finish():
                if "data-inplace" not in form["attrs"]:
                    continue
                self.assertEqual(form["attrs"].get("method", "").lower(), "post", p)
                for route, fields in presses(form):
                    if route != "/act" and route not in S.JS_POSTS:
                        continue      # a button's formaction to a route script never sends: it posts as a page
                    marked += 1
                    why = refusal(route, fields)
                    if why:
                        bad.append((p, route, fields, why))
        self.assertFalse(bad, bad[:5])
        self.assertGreater(marked, 20, "the demo has in-place buttons to check")

    def test_setup_card_is_left_as_a_form(self):
        page = self.pages.get("/changes?decision=require_x264_text") or ""
        card = page[page.index("id=decision-card"):] if "id=decision-card" in page else ""
        self.assertIn("action='/changes/decision'", card)
        form = card[:card.index("</form>")]
        self.assertNotIn("data-inplace", form)
        self.assertEqual(S._hidden_fields(form).get("then"), "plan")

    def test_schedule_run_these_now_goes_in_place(self):
        # its button stands in the Save form and submits form ra-N by its form= attribute; the jobs it queues only
        # read (run_all keeps recheck_ok_job ones only), so it is one of the in-place Run all buttons
        page = self.pages.get("/settings?tab=schedule") or ""
        parser = FormsOfPage()
        parser.feed(page)
        parser.close()
        ra = [f for f in parser.finish() if re.match(r"ra-\d\Z", f["attrs"].get("id", ""))]
        self.assertTrue(ra, "the demo's Schedule has a Run these now")
        for f in ra:
            self.assertIn("data-inplace", f["attrs"])
            self.assertTrue(f["buttons"], "its button is found by its form= attribute")
            for route, fields in presses(f):
                self.assertEqual(route, "/jobs/run")
                self.assertTrue(S.RUN_ALL_RX.match(dict(fields)["job"]))
                self.assertEqual(refusal(route, fields), "")


class HiddenFieldsAsTheBrowserReadsThem(unittest.TestCase):
    def test_any_quoting_order_and_case(self):
        inner = ("<input type=hidden name=key value=x><INPUT value=\"a&amp;b\" TYPE='HIDDEN' name=\"then\">"
                 "<input type=hidden name=gone value=1 disabled><input name=typed value=2>"
                 "<input type=hidden value=nameless>")
        self.assertEqual(S._hidden_fields(inner), {"key": "x", "then": "a&b"})

    def test_unquoted_card_is_not_marked(self):
        card = ("<form method=post action='/changes/decision'><input type=hidden name=key value='x'>"
                "<input type=hidden name=enabled value=on><input type=hidden name=then value=plan>"
                "<button>Stage it</button></form>")
        self.assertNotIn("data-inplace", S.inplace_forms(card))
        self.assertIn("data-inplace", S.inplace_forms(card.replace("<input type=hidden name=then value=plan>", "")))

    def test_a_repeated_field_is_not_marked(self):
        one = S.post_form("/fix/ignore", {"id": "a:b", "days": "30"}, "Hide")
        self.assertIn("data-inplace", S.inplace_forms(one))
        two = one.replace("<button", "<input type=hidden name=id value=c><button")
        self.assertNotIn("data-inplace", S.inplace_forms(two))

    def test_act_search_now_reads_unquoted_extras(self):
        ok = S.post_form("/act", {"do": "search", "instance": "radarr", "item": "1"}, "Search now")
        self.assertIn("data-inplace", S.inplace_forms(ok))
        # a field Search now doesn't send, unquoted: the server would refuse it, so it is never marked
        extra = ok.replace("<button", "<input type=hidden name=confirmed value=1><button")
        self.assertNotIn("data-inplace", S.inplace_forms(extra))

    def test_dialog_reads_an_unquoted_do(self):
        conf = sorted(S.CONFIRM_ACTS)[0]
        f = f"<form class=inline method=post action='/act'><input type=hidden name=do value={conf}><button>Go…</button></form>"
        self.assertIn("data-dialog", S.inplace_forms(f, dialog=True))


if __name__ == "__main__":
    unittest.main()
