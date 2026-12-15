"""Every Settings form posted back exactly as the page drew it (the injected cfg_stamp included), through its confirm
page where there is one: none may be refused for carrying a field the page itself put there.
Run: python3 -m unittest discover -s tests -v"""
import html.parser
import os
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_host_guards_field as HG  # noqa: E402

TABS = ("general", "schedule", "notifications", "libraries", "rules", "integrations", "keys")


class Forms(html.parser.HTMLParser):
    """the forms posting to action, each as {name: value} the way a browser would send it unedited"""
    def __init__(self, action):
        super().__init__()
        self.action, self.forms, self.cur, self.ta, self.sel = action, [], None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.cur = {} if a.get("action") == self.action and (a.get("method") or "").lower() == "post" else None
            if self.cur is not None:
                self.forms.append(self.cur)
        elif self.cur is None or not a.get("name"):
            return
        elif tag == "input":
            t = (a.get("type") or "text").lower()
            if t in ("checkbox", "radio"):
                if "checked" in a or "required" in a:       # a required tick box: the owner ticks it
                    self.cur[a["name"]] = a.get("value") or "on"
            elif t not in ("submit", "button", "file"):
                self.cur[a["name"]] = a.get("value") or ""
        elif tag == "textarea":
            self.ta = a["name"]
            self.cur[self.ta] = ""
        elif tag == "select":
            self.sel = a["name"]
            self.cur.setdefault(self.sel, None)
        elif tag == "option" and self.sel:
            if "selected" in a or self.cur.get(self.sel) is None:
                self.cur[self.sel] = a.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.cur = None
        elif tag == "textarea":
            self.ta = None
        elif tag == "select":
            self.sel = None

    def handle_data(self, data):
        if self.cur is not None and self.ta:
            self.cur[self.ta] += data


def forms(body):
    p = Forms(S.CONFIG_POST)
    p.feed(body)
    return [{k: v for k, v in f.items() if v is not None} for f in p.forms]


class RoundTrip(HG.VR.Base):
    local = HG.Page.local                  # the connection set to local (not Page's own tests)

    def error(self, h):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        return str(self.svc.flash.get((q.get("error") or [""])[0], ""))

    def test_every_settings_form_posts_back_without_a_refused_field(self):
        self.go()
        ck = self.set_password()
        self.local()                       # the Safety checks form is drawn only for the local method
        seen, sections = 0, set()
        for tab in TABS:
            n = len(forms(self.req("GET", f"/settings?tab={tab}", self.html(ck))[1].decode()))
            for i in range(n):
                fs = forms(self.req("GET", f"/settings?tab={tab}", self.html(ck))[1].decode())
                if i >= len(fs):
                    break
                f = fs[i]
                seen += 1
                sections.add(f.get("section"))
                code, body, h = self.req("POST", S.CONFIG_POST, self.html(ck), f)
                if code == 200:                                   # a confirm page: post its form back
                    nxt = forms(body.decode())
                    if nxt:
                        code, body, h = self.req("POST", S.CONFIG_POST, self.html(ck), nxt[0])
                err = self.error(h) if code in (302, 303) else ""
                self.assertNotIn("refused; nothing was changed", err, (tab, f.get("section"), err))
                self.assertNotIn("cfg_stamp", err, (tab, f.get("section"), err))
        self.assertIn("host_guards", sections)
        self.assertGreater(seen, 5)


if __name__ == "__main__":
    unittest.main()
