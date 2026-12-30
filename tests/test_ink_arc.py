"""Ink & Arc, part 1: the palette as tokens (and only tokens), its contrast in both themes, the CSP, the style
attributes the page writes, the bundled-font plumbing, the ladder ramp, the all-clear card and the empty states"""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                        # so `python3 -m unittest tests.test_ink_arc` finds these as well
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

SRC = _testenv.service_source()


def lum(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def mix(a, b, p):
    """color-mix(in srgb, a p%, b)"""
    a, b = a.lstrip("#"), b.lstrip("#")
    a = "".join(c * 2 for c in a) if len(a) == 3 else a
    b = "".join(c * 2 for c in b) if len(b) == 3 else b
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * p + int(b[i:i + 2], 16) * (1 - p)):02x}" for i in (0, 2, 4))


def root_block(theme):
    css = S.CSS
    if theme == "dark":
        body = css[css.index(":root{") + 6:]
    else:
        body = css[css.index("html[data-theme=light]{") + len("html[data-theme=light]{"):]
    return body[:body.index("}")]


def tokens(theme):
    """the theme's tokens with var() references followed (light = the dark ones overridden by the light block)"""
    raw = dict(re.findall(r"--([a-z0-9-]+):([^;}]+)", re.sub(r"/\*.*?\*/", "", root_block("dark"), flags=re.S)))
    if theme == "light":
        raw.update(re.findall(r"--([a-z0-9-]+):([^;}]+)", re.sub(r"/\*.*?\*/", "", root_block("light"), flags=re.S)))
    out = {}
    for k, v in raw.items():
        v = v.strip()
        for _ in range(5):
            m = re.fullmatch(r"var\(--([a-z0-9-]+)\)", v)
            if not m:
                break
            v = raw[m.group(1)].strip()
        out[k] = v
    return out


class Palette(unittest.TestCase):
    def test_the_review_tokens(self):
        d = tokens("dark")
        for k, v in {"bg": "#0e1319", "side": "#0a0e13", "head": "#0a0e13", "surf": "#151c24", "surf2": "#1c2530",
                     "line": "#253040", "line2": "#33414f", "inb": "#66778a", "text": "#c5d0db", "hi": "#eef3f8",
                     "mut": "#8d9bab", "link": "#93b4ff", "focus": "#93b4ff", "accent": "#2ec478", "sky": "#38bdf8",
                     "amber": "#f59e0b", "x264": "#a9b4c3", "ok": "#34d399", "warn": "#fbbf24", "bad": "#f87171",
                     "other": "#64748b", "ink": "#04130b", "t1": "#2ec478", "t2": "#2bc59a", "t3": "#2fc2bb",
                     "t4": "#38bdf8", "t5": "#4fa3c7", "t6": "#7f9cb3",
                     # 1.0.8 (F12, F13): the x264 rungs sand, LQ muted brick: never the warning amber or red
                     "x1": "#d6b98a", "x2": "#c2a578", "x3": "#a8916f", "tlq": "#c0705c"}.items():
            self.assertEqual(d[k], v, k)
        lt = tokens("light")
        for k, v in {"text": "#2b3643", "hi": "#0d1620", "mut": "#5b6878", "link": "#2456c8", "accent": "#0c7446",
                     "ok": "#0f7f4b", "warn": "#a15c00", "bad": "#c2312f", "sky": "#0572a8", "side": "#10171f",
                     "head": "#10171f"}.items():
            self.assertEqual(lt[k], v, k)

    def test_text_on_surfaces_passes_aa(self):
        for theme in ("dark", "light"):
            t = tokens(theme)
            for fg in ("text", "hi", "mut", "link", "accent", "ok", "warn", "bad", "sky", "x264"):
                for bg in ("surf", "surf2", "bg"):
                    self.assertGreaterEqual(ratio(t[fg], t[bg]), 4.5, (theme, fg, bg))

    def test_outlines_and_marks_pass_3_to_1(self):
        for theme in ("dark", "light"):
            t = tokens(theme)
            for fg in ("inb", "btnb", "accent", "focus", "other"):
                self.assertGreaterEqual(ratio(t[fg], t["surf"]), 3, (theme, fg))
            # 1.1.10: a field's edge in an open Ladder row too, where --wash lies over the surface (it was 2.86)
            wash = mix("#ffffff" if theme == "dark" else "#0d1620", t["surf"], .04)
            self.assertGreaterEqual(ratio(t["inb"], wash), 3, theme)
            for rung in ("t1", "t2", "t3", "t4", "t5", "t6", "x1", "x2", "x3", "tlq"):
                self.assertGreaterEqual(ratio(t[rung], t["surf"]), 3, (theme, rung))

    def test_text_on_fills(self):
        """primary, danger and amber buttons and the solid badges: ink text on the dark theme's bright fills, white
        on the light theme's darker ones"""
        for theme in ("dark", "light"):
            t = tokens(theme)
            for fill in ("accent", "bad", "amber", "sky"):
                self.assertGreaterEqual(ratio(t["onfill"], t[fill]), 4.5, (theme, fill))

    def test_status_pills_read_on_their_tint(self):
        """dark: the state color on a 15% tint; light: a 10% tint and the text 85% state color, 15% --hi"""
        self.assertIn("background:color-mix(in srgb,var(--c) 15%,transparent)", S.CSS)
        self.assertIn(":where(html[data-theme=light]) .content .pill:not(.zz){background:color-mix(in srgb,var(--c) 10%,"
                      "transparent);color:color-mix(in srgb,var(--c) 85%,var(--hi))}", S.CSS)
        d, lt = tokens("dark"), tokens("light")
        for c in ("ok", "warn", "bad", "sky", "mut", "violet", "x264", "accent"):
            self.assertGreaterEqual(ratio(d[c], mix(d[c], d["surf"], .15)), 4.5, ("dark", c))
            self.assertGreaterEqual(ratio(mix(lt[c], lt["hi"], .85), mix(lt[c], lt["surf"], .10)), 4.5, ("light", c))

    def test_the_your_files_only_pill_reads_on_an_open_row(self):
        """1.1.10: its dimmed words were 4.37 to 1 on an open Ladder row in dark; they take the page's text color"""
        self.assertIn("table.lgrid td.lname .pill.lfo{color:var(--text)}", S.CSS)
        t = tokens("dark")
        wash = mix("#ffffff", t["surf"], .04)
        self.assertGreaterEqual(ratio(t["text"], mix(t["mut"], wash, .15)), 4.5)

    def test_large_browser_text_wraps_instead_of_being_cut(self):
        """1.1.10: at 150% and more the Ladder's names were cut on a phone, and Activity's kinds pushed the page sideways"""
        self.assertIn("table.lgrid td.lname b{min-width:0;white-space:normal;overflow-wrap:anywhere}", S.CSS)
        self.assertRegex(S.CSS, r"@media \(max-width:15em\)\{div\.qf\.kinds\{grid-template-columns:repeat\(2,minmax\(0,1fr\)\)\}")

    def test_the_ink_band_is_the_same_in_both_themes(self):
        d, lt = tokens("dark"), tokens("light")
        for k in ("sidetext", "sidehi", "sidemut", "sideacc", "sidefocus", "sok", "swarn", "sbad", "ssky"):
            self.assertEqual(d[k], lt[k], k)
            for theme in (d, lt):
                for bg in ("side", "sideact", "sideline"):
                    self.assertGreaterEqual(ratio(theme[k], theme[bg]), 4.5, (k, bg))
        self.assertIn("<meta name=theme-color content='#10171f'>", S.THEME_COLOR["light"])
        self.assertIn("content='#0a0e13'", S.THEME_COLOR["dark"])

    def test_no_color_outside_the_token_blocks(self):
        """a color lives in :root (or the light theme's :root) and nowhere else, so a new rule can only pick a
        token (VI3)"""
        css = re.sub(r"/\*.*?\*/", "", S.CSS, flags=re.S)
        css = re.sub(r"@media \(prefers-color-scheme:light\)\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
        bad = []
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"(^|,)\s*(:root|html\[data-theme=\w+\])\s*$", sel.strip()) or "data-theme=light]" in sel:
                continue
            bad += [(sel.strip()[-50:], h) for h in re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", body)]
        self.assertEqual(bad, [])

    def test_no_group_colors_in_the_sidebar(self):
        self.assertNotRegex(S.CSS, r"nav \.grp\.g\d\{--gc")
        self.assertIn("nav .grp{--gc:var(--sideline2);--gt:var(--sidehi)}", S.CSS)   # the dark band's own line

    def test_one_focus_ring(self):
        self.assertIn(":focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid "
                      "var(--focus)", S.CSS)
        self.assertNotRegex(S.CSS, r"0 0 8px (rgba|color-mix)")    # the old focus glow
        self.assertIn("input:focus,select:focus,textarea:focus{border-color:var(--focus);box-shadow:none}", S.CSS)

    def test_reduced_motion_turns_it_all_off(self):
        self.assertIn("@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;"
                      "transition:none!important}}", S.CSS)
        self.assertIn("@media (prefers-reduced-motion:no-preference){", S.CSS)


class Csp(unittest.TestCase):
    def test_pinned(self):
        self.assertEqual(S.CSP, "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self'; font-src 'self'; "
                                "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.assertNotIn("script-src", S.CSP)

    def test_style_attributes_hold_only_tokens_and_ui_urls(self):
        """every style= the page writes: --name:number, var(--token) or url(/ui/…), so no request value ever reaches
        a style attribute (a {placeholder} stands for a number or an escaped /ui/ icon name)"""
        allowed = re.compile(r"(--[a-z0-9-]+:(\{[^{}]+\}|[0-9.]+|var\(--[a-z0-9-]+\)|url\(/ui/(\{[^{}]+\}|[a-z0-9-]+)\.svg\)))"
                             r"(;(--[a-z0-9-]+:(\{[^{}]+\}|[0-9.]+|var\(--[a-z0-9-]+\))))*\Z")
        found = re.findall(r"style='([^']*)'", SRC)
        self.assertGreater(len(found), 10)
        bad = [v for v in found if not allowed.match(v)]
        self.assertEqual(bad, [])
        self.assertNotRegex(SRC, r'style="')


class Font(unittest.TestCase):
    def test_no_file_no_face_and_404(self):
        if os.path.isfile(S.FONT_FILE):
            self.skipTest("a font is bundled")
        self.assertNotIn("@font-face", S.CSS)
        self.assertIsNone(S.font_bytes())
        self.assertIn("system-ui", S.CSS)                       # the fallback stack is always there

    def test_a_bundled_file_is_served(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "font-latin.woff2")
            with open(p, "wb") as fh:
                fh.write(b"wOF2test")
            with mock.patch.object(S, "FONT_FILE", p), mock.patch.dict(S._FONT_CACHE, clear=True):
                self.assertEqual(S.font_bytes(), b"wOF2test")
        self.assertIn('"font/woff2"', SRC)

    def test_the_two_files(self):
        """1.3.0: the letters nearly every page needs, and the rest, fetched only for a title that has them"""
        def codes(rule):
            return {c for x in rule.split(",") for a, _, b in [x[2:].partition("-")] for c in range(int(a, 16), int(b or a, 16) + 1)}
        rest, latin = codes(S.FONT_RANGES["font-rest"]), codes(S.FONT_RANGES["font-latin"])
        self.assertEqual(list(S.FONT_RANGES), ["font-rest", "font-latin"])        # the later rule wins where both have one
        for ch in "aZ09éüßŁőž→…–“”·↗✓▲⚠≤€":
            self.assertIn(ord(ch), latin, ch)
        for ch in "Ωдя":
            self.assertIn(ord(ch), rest - latin, ch)
        for ch in "▾▴▸✕⋯東":                              # signs and letters the font never had: nothing is fetched for them
            self.assertNotIn(ord(ch), rest | latin, ch)
        for path in S.FONT_PATHS:
            self.assertTrue(S.font_bytes(path).startswith(b"wOF2"), path)
            self.assertIn(f"url({path})", S.CSS)
        self.assertLess(len(S.font_bytes()), 80_000)

    def test_both_files_or_the_system_font(self):
        with mock.patch.object(S, "FONT_REST_FILE", "/nowhere/x.woff2"):
            self.assertEqual(S.font_css(), "")

    def test_the_image_copies_the_folder(self):
        df = _testenv.read(os.path.join(os.path.dirname(HERE), "Dockerfile"))
        self.assertIn("COPY fonts/ ./fonts/", df)


class Ladder(unittest.TestCase):
    def test_every_score_has_a_known_token(self):
        import json
        data = json.loads(_testenv.read(os.path.join(os.path.dirname(HERE), "data", "tiers.json")))
        root = tokens("dark")
        for k in data["scores"]:
            tok = S.ladder_token(k)
            self.assertIn(tok, root, k)
        self.assertEqual(S.ladder_token("prof"), "t1")
        self.assertEqual(S.ladder_token("T1"), "x1")
        self.assertEqual(S.ladder_token("lq"), "tbad")
        self.assertEqual(S.ladder_token("no-such"), "tunk")
        self.assertEqual(S.ladder_token(None), "tunk")


class AllClear(unittest.TestCase):
    def test_card(self):
        h = S.all_clear("The queue is clean.", "Nothing stuck.")
        self.assertIn("<section class='ok allclear' role=status><svg class=ac", h)
        self.assertIn("<b class=ach>The queue is clean.</b><p>Nothing stuck.</p>", h)
        self.assertIn("<b class=ach>&lt;x&gt;</b>", S.all_clear("<x>"))

    def test_status_all_good_and_apply_verified(self):
        h = S.needs_you_html({"to_fix": {}, "jobs": {}})
        self.assertIn("<section class='needs hero ok allclear' role=status><svg class=ac", h)
        self.assertIn("<b>All good.</b>", h)
        a = S.render_apply_state({"at": "2026-12-10T10:00:00", "by": "page", "rc": 0, "verify_rc": 0,
                                  "summary": "3 changes", "verify_summary": "ok"})
        self.assertIn("<div class='allclear sc' role=status><svg class=ac", a)
        self.assertIn("Applied and checked", a)
        f = S.render_apply_state({"at": "2026-12-10T10:00:00", "by": "page", "rc": 0, "verify_rc": 1})
        self.assertNotIn("allclear", f)

    def test_empty_state_has_the_pages_icon(self):
        h = S.empty_state("No search report yet", "It fills in later.", back="/search")
        self.assertRegex(h, r"<section class=empty><span class=eic style='--ic:url\(/ui/[a-z-]+\.svg\)' aria-hidden=true>")
        self.assertIn("--ic:url(/ui/clock.svg)", S.empty_state("x", "y", back="/no-such-page"))



def css_rules():
    """(selector list, body) of every rule in S.CSS, comments out, in order (rules inside @media included)"""
    css = re.sub(r"/\*.*?\*/", "", S.CSS, flags=re.S)
    return [(sel.strip(), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


class Pills(unittest.TestCase):
    def test_negative_score_is_red_again(self):
        self.assertIn("sneg", S.score_pill(-10000))
        self.assertIn("spos", S.score_pill(50))
        self.assertNotIn(".pill.lab{color:var(--text)}", S.CSS)
        self.assertIn(".pill.lab:not(.sneg){color:var(--text)}", S.CSS)
        last_pill = S.CSS.rindex(".pill:not(.zz){")
        neg = S.CSS.index(".pill.lab.sneg:not(.zz){--c:var(--bad);")
        self.assertGreater(neg, last_pill)

    def test_light_mode_keeps_fact_tags_outlined(self):
        ink = S._css_file("light/ink.css")       # Ink & Arc's light rules, ui/css/light/ink.css
        tint = ink.index(".content .pill:not(.zz){")
        for c in ("p-usenet", "p-torrent", "q-bluray", "q-web", "q-hdtv", "q-remux", "c265", "c264", "p-off"):
            self.assertGreater(ink.index(f".content .pill.{c}:not(.zz)"), tint, c)
        self.assertIn(":where(html[data-theme=light]) .content .pill.c264:not(.zz)", S.CSS)
        self.assertNotIn(":is(.p-usenet", ink)     # _theme_scope splits a selector list at its commas


class DarkBand(unittest.TestCase):
    """the sidebar and header stay dark in light mode: their rules use the --side* tokens, not the page's"""
    PAGE_TOKENS = re.compile(r"var\(--(mut|link|surf2|line2)\)")
    # set from a page token, then overridden by a later rule from a --side* token: the later selector
    OVERRIDDEN = {"nav .n.mut": "nav .n:not(.zz)"}

    def test_no_page_token_on_the_band(self):
        rules = css_rules()
        bad = []
        for i, (sel, body) in enumerate(rules):
            band = [x.strip() for x in sel.split(",") if x.strip().startswith(("nav ", "header.top "))]
            if not band or not self.PAGE_TOKENS.search(body):
                continue
            later = self.OVERRIDDEN.get(sel)
            if later and any(s_ == later for s_, _ in rules[i + 1:]):
                continue
            bad.append(sel)
        self.assertEqual(bad, [])

    def test_the_fixed_rules(self):
        self.assertIn("nav .links a .offw{font-size:11.5px;color:var(--sidemut)", S.CSS)
        self.assertIn("nav input.mtog:focus-visible+label.mbtn{outline:2px solid var(--sidefocus)", S.CSS)
        self.assertIn("header.top form.find input:focus-visible{outline:2px solid var(--sidefocus)", S.CSS)
        self.assertIn("border-top:1px solid var(--sideline);max-height:70vh", S.CSS)


class Markup(unittest.TestCase):
    def test_empty_state_heading_keeps_its_own_margins(self):
        self.assertIn("section:not(.dlg):not(.empty)>h2:first-child{margin:-14px -18px 12px", S.CSS)
        self.assertNotIn("section:not(.dlg)>h2:first-child{", S.CSS)

    def test_phone_padding_after_the_card_rules(self):
        card = S.CSS.index("section:not(.dlg):not(.empty)>h2:first-child{margin:-14px -18px 12px")
        phone = S.CSS.index("@media (max-width:760px){section{padding:12px}section:not(.dlg):not(.empty)>"
                            "h2:first-child,section.fold>details>summary{")
        self.assertGreater(phone, card)

    def test_unknown_group_text_is_muted(self):
        self.assertIn("code.rel .grp.lt-tunk{color:var(--mut)}", S.CSS)

    def test_wrapping_pills_have_the_small_radius(self):
        self.assertIn(".pill.pw{white-space:normal;overflow-wrap:break-word;text-align:left;max-width:100%;"
                      "border-radius:var(--rs)}", S.CSS)
        self.assertIn("table.fmttab .pill{margin-left:6px;white-space:normal;border-radius:var(--rs)}", S.CSS)

    def test_a_form_line_is_a_div(self):
        self.assertIn("div.pline{margin:6px 0}", S.CSS)
        self.assertNotIn("<p class=flashfix>", SRC)
        self.assertIn("<div class='pline wiz-offer'>", S.WIZARD_OFFER)


if __name__ == "__main__":
    unittest.main()
