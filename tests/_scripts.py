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


def script_tags(html):
    """every <script ...> in the text (whole elements, or a stray opening)"""
    return _SCRIPT_RX.findall(html if isinstance(html, str) else html.decode("utf-8", "replace"))


def assert_scripts_ok(tc, html, msg=None):
    """html carries no script but the page script's own tag (none at all is fine)"""
    text = html if isinstance(html, str) else html.decode("utf-8", "replace")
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
