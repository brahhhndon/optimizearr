"""The page-script contract for a rendered page (1.1.0), one helper for every test that used to say "no <script":
the only script a page may carry is the page script's own module tag (service.script_html), and nothing inline: no
other <script>, no on*= attribute, no javascript: URL."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import service as S  # noqa: E402

_SCRIPT_RX = re.compile(r"<script\b[^>]*>.*?</script\s*>|<script\b", re.I | re.S)
_ON_ATTR_RX = re.compile(r"<[a-z][^>]*?\son[a-z]+\s*=", re.I)
_JS_URL_RX = re.compile(r"""\s(?:href|src|action|formaction)\s*=\s*['"]?\s*javascript:""", re.I)
# a page where the owner confirms, types a secret or reads one (AGENTS.md "Page script": a confirm, the login, the
# setup code, a secret shown once and any page with a password box load none). Read here on its own, not from
# service.NO_SCRIPT_RX, so a change there can't quietly let a confirm load the page script past every test that
# calls assert_scripts_ok: render_confirm's dialog and heading, the confirm and danger fields, a password or setup
# code box
_NO_SCRIPT_PAGE_RX = re.compile(r"""<section class=['"]?dlg\b|<h1>Confirm</h1>"""
                                r"""|\bname=['"]?(?:confirmed|understood|code|ctok)['"\s>]|\btype=['"]?password\b""",
                                re.I)


def script_tags(html):
    """every <script ...> in the text (whole elements, or a stray opening)"""
    return _SCRIPT_RX.findall(html if isinstance(html, str) else html.decode("utf-8", "replace"))


def needs_no_script(html):
    """True for a page that must load no script at all (a confirm, a password, the setup code, a secret's form)"""
    text = html if isinstance(html, str) else html.decode("utf-8", "replace")
    return bool(_NO_SCRIPT_PAGE_RX.search(text))


def assert_scripts_ok(tc, html, msg=None):
    """html carries no script but the page script's own tag (none at all is fine). A confirm, a password or the
    setup code page (needs_no_script) is held to assert_no_script: not even the page script"""
    text = html if isinstance(html, str) else html.decode("utf-8", "replace")
    if needs_no_script(text):
        assert_no_script(tc, text, msg)
        return
    tag = S.script_html()
    for t in script_tags(text):
        tc.assertEqual(t, tag, msg)
    tc.assertIsNone(_ON_ATTR_RX.search(text), msg)
    tc.assertIsNone(_JS_URL_RX.search(text), msg)


def assert_no_script(tc, html, msg=None):
    """html loads no script at all (a confirm, the login, a secret shown once): not even the page script"""
    text = html if isinstance(html, str) else html.decode("utf-8", "replace")
    tc.assertEqual(script_tags(text), [], msg)
    tc.assertIsNone(_ON_ATTR_RX.search(text), msg)
    tc.assertNotIn("name=url-base", text, msg)
