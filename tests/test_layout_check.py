"""tools/layout_check.py: its stdlib websocket framing and each layout rule on made-up measurements (no browser), and,
where Chrome is installed, one real page through the whole path.
Run from the tool folder:  python3 -m unittest tests.test_layout_check -v"""
import base64, hashlib, json, os, socket, struct, subprocess, sys, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import layout_check as L  # noqa: E402


class Framing(unittest.TestCase):
    def test_accept_key_is_rfc6455s_example(self):
        self.assertEqual(L.ws_accept("dGhlIHNhbXBsZSBub25jZQ=="), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")

    def test_a_masked_text_frame_round_trips(self):
        fr = L.encode_frame(L.OP_TEXT, "Hello", mask=b"\x37\xfa\x21\x3d")
        self.assertEqual(fr, bytes.fromhex("818537fa213d7f9f4d5158"))       # RFC 6455 5.7, masked "Hello"
        self.assertEqual(L.decode_frame(fr), (True, L.OP_TEXT, b"Hello", len(fr)))

    def test_unmasked_server_frame(self):
        self.assertEqual(L.decode_frame(b"\x81\x05Hello+more"), (True, L.OP_TEXT, b"Hello", 7))

    def test_lengths_16_and_64_bit(self):
        for n, head in ((126, 4), (65535, 4), (65536, 10), (300000, 10)):
            body = os.urandom(n)
            fr = L.encode_frame(L.OP_BIN, body)
            self.assertEqual(len(fr), head + 4 + n)
            self.assertEqual(L.decode_frame(fr)[2], body)
            server = bytes([0x82, 126 if head == 4 else 127]) + (struct.pack("!H", n) if head == 4
                                                                   else struct.pack("!Q", n)) + body
            self.assertEqual(L.decode_frame(server), (True, L.OP_BIN, body, len(server)))

    def test_incomplete_frames_wait(self):
        fr = L.encode_frame(L.OP_TEXT, "x" * 70000)
        for cut in (0, 1, 3, 9, 13, len(fr) - 1):
            self.assertIsNone(L.decode_frame(fr[:cut]))

    def test_fragments_and_pings_against_a_tiny_server(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port, got = srv.getsockname()[1], {}

        def serve():
            c, _ = srv.accept()
            head = b""
            while b"\r\n\r\n" not in head:
                head += c.recv(4096)
            key = [ln.split(":", 1)[1].strip() for ln in head.decode().split("\r\n") if
                   ln.lower().startswith("sec-websocket-key")][0]
            c.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       f"Sec-WebSocket-Accept: {L.ws_accept(key)}\r\n\r\n").encode())
            # a ping, then "hello world" in two fragments
            c.sendall(b"\x89\x02hi" + b"\x01\x06hello " + b"\x80\x05world")
            buf = b""
            while len(buf) < 8:
                buf += c.recv(4096)
            fr = L.decode_frame(buf)
            got["pong"] = fr[1:3]
            buf = buf[fr[3]:]
            while L.decode_frame(buf) is None:
                buf += c.recv(4096)
            got["msg"] = L.decode_frame(buf)[2]
            c.close()

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        ws = L.WebSocket(f"ws://127.0.0.1:{port}/devtools/browser/x")
        self.assertEqual(ws.recv(), "hello world")
        ws.send(json.dumps({"id": 1}))
        t.join(10)
        ws.sock.close()
        srv.close()
        self.assertEqual(got["pong"], (L.OP_PONG, b"hi"))
        self.assertEqual(got["msg"], b'{"id": 1}')

    def test_only_loopback(self):
        with self.assertRaises(ValueError):
            L.WebSocket("ws://example.com:9222/x")


SETUP_ROW = {"row": "table.cards > tbody > tr:nth-of-type(2)", "rw": 1112, "cells": [
    {"sel": "table.cards > tbody > tr:nth-of-type(2) > td:nth-of-type(1)", "w": 584, "lines": 1, "chars": 40},
    {"sel": "table.cards > tbody > tr:nth-of-type(2) > td.stc:nth-of-type(2)", "w": 125, "lines": 21, "chars": 352}]}


class Rules(unittest.TestCase):
    def test_narrow_tall_text_is_squeezed(self):
        m = {"squeezed": [{"sel": "body > main > td.stc", "w": 44, "h": 900, "chars": 227, "lines": 40, "text": "1."},
                          {"sel": "body > main > td.stc > p", "w": 44, "h": 800, "chars": 200, "lines": 38,
                           "text": "x"}]}
        f = L.rule_squeezed(m)
        self.assertEqual([x["sel"] for x in f], ["body > main > td.stc"])   # the outermost of the nest only
        self.assertIn("44px wide", f[0]["detail"])

    def test_short_or_few_lines_or_wide_is_not_squeezed(self):
        for b in ({"w": 44, "chars": 30, "lines": 6}, {"w": 100, "chars": 200, "lines": 3},
                  {"w": 130, "chars": 200, "lines": 9}):
            self.assertEqual(L.rule_squeezed({"squeezed": [dict(b, sel="td", h=100, text="")]}), [], b)

    def test_a_cell_with_its_fair_share_of_a_crowded_row_is_not_squeezed(self):
        # Storage's side-by-side copies on a phone: three columns of about 115px, a long path in each
        cell = {"sel": "table.sbs td", "w": 113, "ow": 115, "fair": 115, "sib": 118, "h": 140, "chars": 108,
                "lines": 7, "text": "/data/media/..."}
        self.assertEqual(L.rule_squeezed({"squeezed": [cell]}), [])
        # Naming on a phone: the format's cell beside a 200px key column is squeezed though near its fair share
        self.assertEqual(len(L.rule_squeezed({"squeezed": [dict(cell, w=80, ow=98, sib=200, lines=32)]})), 1)

    def test_starved_column_beside_a_wide_one(self):
        f = L.rule_squeezed({"cells": [SETUP_ROW]})
        self.assertEqual(len(f), 1)
        self.assertTrue(f[0]["sel"].endswith("td.stc:nth-of-type(2)"))
        self.assertIn("125px of a 1112px row", f[0]["detail"])

    def test_balanced_columns_pass(self):
        row = json.loads(json.dumps(SETUP_ROW))
        row["cells"][1]["w"] = 400                     # a fair share of the row
        self.assertEqual(L.rule_squeezed({"cells": [row]}), [])
        row = json.loads(json.dumps(SETUP_ROW))
        row["cells"][0]["lines"] = 6                   # the wide neighbor needs its room too
        self.assertEqual(L.rule_squeezed({"cells": [row]}), [])

    def test_sideways_scroll_and_boxes_past_the_edge(self):
        f = L.rule_overflow({"vw": 390, "sw": 520, "overflow": [
            {"sel": "table.big", "left": 0, "right": 520, "w": 520, "text": "a"},
            {"sel": "span.tiny", "left": 0, "right": 391, "w": 391, "text": "b"},      # within tolerance
            {"sel": "div.left", "left": -40, "right": 200, "w": 240, "text": "c"}]})
        self.assertEqual([x["sel"] for x in f], ["html", "table.big", "div.left"])
        self.assertEqual(L.rule_overflow({"vw": 1400, "sw": 1400, "overflow": []}), [])

    def test_overlap(self):
        inter = [{"i": 0, "sel": "a.one", "rects": [[0, 0, 100, 20]], "anc": [], "pinned": False},
                 {"i": 1, "sel": "a.two", "rects": [[90, 5, 200, 25]], "anc": [], "pinned": False},
                 {"i": 2, "sel": "summary", "rects": [[0, 100, 300, 130]], "anc": [], "pinned": False},
                 {"i": 3, "sel": "summary > a", "rects": [[10, 105, 50, 125]], "anc": [2], "pinned": False},
                 {"i": 4, "sel": "a.touch", "rects": [[200, 0, 300, 20]], "anc": [], "pinned": False},
                 {"i": 5, "sel": "header a", "rects": [[0, 0, 300, 30]], "anc": [], "pinned": True}]
        f = L.rule_overlap({"inter": inter})
        self.assertEqual([(x["sel"], x["detail"]) for x in f], [("a.one", "overlaps a.two by 10x15px")])

    def test_overlap_on_a_wrapped_link_uses_its_line_boxes(self):
        inter = [{"i": 0, "sel": "a.wrap", "rects": [[300, 0, 400, 20], [0, 20, 80, 40]], "anc": [], "pinned": False},
                 {"i": 1, "sel": "a.next", "rects": [[90, 20, 200, 40]], "anc": [], "pinned": False}]
        self.assertEqual(L.rule_overlap({"inter": inter}), [])

    def test_clipped(self):
        f = L.rule_clipped({"clipped": [
            {"sel": "div.cut", "sw": 400, "cw": 200, "ellipsis": False, "text": "long"},
            {"sel": "div.cut > span", "sw": 400, "cw": 100, "ellipsis": False, "text": "long"},
            {"sel": "td.name", "sw": 400, "cw": 200, "ellipsis": True, "text": "long"},
            {"sel": "div.bit", "sw": 210, "cw": 200, "ellipsis": False, "text": "x"}]})
        self.assertEqual([x["sel"] for x in f], ["div.cut"])

    def test_spill_into_the_next_column(self):
        """1.0.6's Tasks: "tomorrow 03:10" ran 20 px past its Next cell, under the Run now button"""
        f = L.rule_spill({"spill": [
            {"sel": "tr#job-audit > td:nth-of-type(5)", "sw": 115, "cw": 95, "text": "tomorrow 03:10 in 24 h"},
            {"sel": "tr#job-audit > td:nth-of-type(4)", "sw": 61, "cw": 58, "text": "1m 11s"}]})   # rounding
        self.assertEqual([x["sel"] for x in f], ["tr#job-audit > td:nth-of-type(5)"])
        self.assertIn("20px into the next column", f[0]["detail"])
        self.assertIn(L.rule_spill, L.RULES)

    def test_scroll_a_table_past_its_card_at_desktop_widths(self):
        """round 7: Space hogs' Stage: Efficient column ran past its card at 1440 ("Stage: Effic"); the card scrolled
        sideways, so the overflow rule left it out"""
        m = {"vw": 1400, "scroll": [
            {"sel": "main > section", "sw": 1251, "cw": 1173, "text": "Title Library Codec"},
            {"sel": "main > section > div", "sw": 1251, "cw": 1100, "text": "inner"},      # inside the first: once
            {"sel": "main > section#b", "sw": 1180, "cw": 1173, "text": "rounding"}]}
        f = L.rule_scroll(m)
        self.assertEqual([x["sel"] for x in f], ["main > section"])
        self.assertIn("78px of its columns past the card's edge", f[0]["detail"])
        self.assertEqual(L.rule_scroll(dict(m, vw=390)), [])                  # a phone's wide tables scroll on purpose
        self.assertIn(L.rule_scroll, L.RULES)

    def test_sticky_header_below_its_table(self):
        """1.0.8 RC: Ranks' ladder header was sticky inside a card that scrolls, 134 px down over rank 3"""
        f = L.rule_sticky({"sticky": [
            {"sel": "section.ladder > table.cards > tbody > tr > th:nth-of-type(1)", "gap": 134, "text": "#"},
            {"sel": "section.ladder > table.cards > tbody > tr > th:nth-of-type(2)", "gap": 134, "text": "rank"},
            {"sel": "section#x > table > tbody > tr > th", "gap": 1, "text": "ok"}]})          # rounding
        self.assertEqual(len(f), 1)
        self.assertIn("134px below", f[0]["detail"])
        self.assertIn(L.rule_sticky, L.RULES)

    def test_a_sticky_bar_held_by_a_scrolling_box(self):
        """1.0.9 review (H3): a section's sideways scroll held the bulk bar, so it stuck nowhere"""
        f = L.rule_bar({"bars": [{"sel": "form#bh", "pos": "sticky", "holder": "section#queue", "ov": "auto/auto"},
                                 {"sel": "form#b2", "pos": "static", "holder": None, "ov": ""}]})
        self.assertEqual([x["sel"] for x in f], ["form#bh", "form#b2"])
        self.assertIn("section#queue (auto/auto) holds it", f[0]["detail"])
        self.assertIn("not sticky", f[1]["detail"])
        self.assertIn(L.rule_bar, L.RULES)

    def test_a_control_cut_by_a_hiding_box(self):
        f = L.rule_cut({"cut": [{"sel": "div.x > button", "w": 80, "h": 30, "cutw": 40, "cuth": 0, "text": "Go"},
                                {"sel": "div.y > select", "w": 80, "h": 30, "cutw": 1, "cuth": 2, "text": "a"}]})
        self.assertEqual([x["sel"] for x in f], ["div.x > button"])
        self.assertIn(L.rule_cut, L.RULES)

    def test_a_wall_of_text(self):
        def w(chars, lines, inrow=True):
            return {"sel": f"td > div.v{chars}x{lines}", "chars": chars, "lines": lines, "w": 300, "inrow": inrow,
                    "text": "radarr, radarr-anime, radarr-classics"}
        walls = [w(L.WALL_MAX_CHARS + 1, 2), w(150, L.WALL_MAX_LINES + 1, False), w(L.WALL_MAX_CHARS, L.WALL_MAX_LINES)]
        f = L.rule_wall({"vw": 1400, "walls": walls})
        self.assertEqual([x["sel"] for x in f], [walls[0]["sel"], walls[1]["sel"]])
        self.assertIn("in a table row", f[0]["detail"])
        self.assertIn("in a card", f[1]["detail"])
        # on a phone every sentence wraps: only the characters count there
        self.assertEqual([x["sel"] for x in L.rule_wall({"vw": 390, "walls": walls})], [walls[0]["sel"]])
        self.assertIn(L.rule_wall, L.RULES)

    def test_a_name_broken_mid_word(self):
        m = {"midword": [{"sel": "tr#r-q-1 > td", "at": "BluRay.x26 / 5-GRP", "text": "Alien.1979.BluRay.x265-GRP"},
                         {"sel": "tr#r-q-1 > td", "at": "Directors.C / ut", "text": "Alien.1979.BluRay.x265-GRP"},
                         {"sel": "tr#r-q-2 > td", "at": "WEB-DL.H26 / 4", "text": "Arrival.2016.WEB-DL.H264"}]}
        f = L.rule_midword(m)
        self.assertEqual([x["sel"] for x in f], ["tr#r-q-1 > td", "tr#r-q-2 > td"])   # one finding a cell
        self.assertIn("'BluRay.x26 / 5-GRP'", f[0]["detail"])
        self.assertIn(L.rule_midword, L.RULES)

    def test_a_pill_on_two_lines(self):
        m = {"pills": [{"sel": "td > span.pill", "lines": 2, "w": 90, "text": "waiting for Jellyfin or Emby"},
                       {"sel": "td > span.pill:nth-of-type(2)", "lines": 1, "w": 60, "text": "done"},
                       {"sel": "td > span.pill > span.pill", "lines": 2, "w": 40, "text": "inner"}]}
        f = L.rule_pill(m)
        self.assertEqual([x["sel"] for x in f], ["td > span.pill"])       # one line passes; the outermost only
        self.assertIn("on 2 lines", f[0]["detail"])
        self.assertIn(L.rule_pill, L.RULES)

    def test_a_tall_cell_at_desktop_widths_only(self):
        def t(sel, lines):
            return {"sel": sel, "cell": "tr > td", "lines": lines, "w": 148, "cw": 166, "text": "Alien.1979.Cut"}
        m = {"vw": 1280, "tall": [t("tr > td > div.rel", L.TALL_MAX_LINES + 1), t("tr > td > div.why", L.TALL_MAX_LINES)]}
        self.assertEqual([x["sel"] for x in L.rule_tall(m)], ["tr > td > div.rel"])
        self.assertEqual(L.rule_tall(dict(m, vw=390)), [])                 # a phone's cells are cards: not this rule
        self.assertIn(L.rule_tall, L.RULES)

    def test_tall_help_prose_is_allowlisted_and_a_name_is_not(self):
        f = {"rule": "tall", "page": "/system/tasks", "sel": "tr#job-audit > td:nth-of-type(1) > div.v > "
             "div.jfoot:nth-of-type(2) > details.jmore > div.mut"}
        self.assertTrue(L.allowed(f))
        self.assertIsNone(L.allowed(dict(f, page="/queue", sel="tr#r-q-1 > td:nth-of-type(1) > div.v > div.mut.rel")))
        # through wall's entries: a tall block uses them, a wall never uses tall's
        own = [("wall", r"^/x", r"div\.prose\Z", "prose"), ("tall", r"^/x", r"div\.name\Z", "a name")]
        self.assertEqual(L.allowed({"rule": "tall", "page": "/x", "sel": "td > div.prose"}, own), "prose")
        self.assertIsNone(L.allowed({"rule": "wall", "page": "/x", "sel": "td > div.name"}, own))

    def test_the_anchored_wall_entries_still_match_their_cases(self):
        # code review 2 (11): the five entries that gained \Z still allow the element they name, never a child of it
        def ok(page, sel, rule="wall"):
            return bool(L.allowed({"rule": rule, "page": page, "sel": sel}))
        cases = (
            ("/system/tasks", "tr#job-audit > td:nth-of-type(1) > div.v > div.jfoot:nth-of-type(2) > details.jmore > "
             "div.mut", "details.jmore > div.mut > a"),
            ("/system/tasks", "td > details.jmore > div.mut:nth-of-type(2)", "td > details.jmore > div.mut > code"),
            ("/changes", "section#plan > details#estimate > p.mut:nth-of-type(2)", "details#estimate > p.mut > b"),
            ("/changes", "details#estimate > details.planlib:nth-of-type(3) > p.mut",
             "details#estimate > details.planlib > p.mut > span"),
            ("/changes", "main > section#apply > details > p.mut:nth-of-type(2)", "section#apply > details > p > code"),
            ("/system/about", "section > details#lost-password > ol.help > li:nth-of-type(2)",
             "details#lost-password > ol.help > li > code"),
            ("/tiers", "main > section#legacy > ul.help > li:nth-of-type(3)", "section#legacy > ul.help > li > b"),
            ("/tiers", "section#legacy > div.lgpre > p.mut", "section#legacy > div.lgpre > p.mut > a"),
        )
        for page, good, child in cases:
            with self.subTest(sel=good):
                self.assertTrue(ok(page, good))
                self.assertTrue(ok(page, good, "tall"))
                self.assertFalse(ok(page, child), child)

    def test_the_crowding_thresholds_reach_the_script(self):
        self.assertIn("{%d,}" % L.MIDWORD_MIN_TOKEN, L.MEASURE_JS)
        for name in ("MIDWORD_MIN_TOKEN", "TALL_MAX_LINES", "TALL_MIN_VW"):
            self.assertNotIn(name, L.MEASURE_JS)

    def test_the_realistic_demo_is_checked_by_default_on_its_own_pages(self):
        self.assertEqual(L.DEMOS["realistic"], ["--unraid", "--big", "--out-of-step"])
        self.assertIn("realistic", L.DEFAULT_DEMOS)
        self.assertIn("/system/tasks", L.DEMO_PAGES["realistic"])
        self.assertIn("  wall ", L.__doc__)

    def test_the_second_look_ticks_rows_and_turns_the_light_theme_on(self):
        self.assertIn("for (const b of document.querySelectorAll('input.bsel')) b.checked = true;", L.MEASURE_JS)
        self.assertIn("D.dataset.theme = 'light';", L.MEASURE_JS)

    def test_widths_include_a_window_with_the_side_menu_open(self):
        self.assertIn(1280, L.WIDTHS)
        self.assertIn(390, L.WIDTHS)

    def test_http(self):
        self.assertEqual(L.rule_http(200, None), [])
        self.assertEqual(L.rule_http(404, None), [])
        self.assertEqual(L.rule_http(500, None)[0]["detail"], "HTTP 500")
        self.assertIn("did not load", L.rule_http(None, "net::ERR_CONNECTION_REFUSED")[0]["detail"])

    def test_allowlist_needs_rule_page_and_selector(self):
        f = {"rule": "overflow", "page": "/fix?tab=storage", "sel": "table.wide"}
        allow = [("overflow", r"^/fix\b", r"table\.wide", "scrolls inside its own frame")]
        self.assertEqual(L.allowed(f, allow), "scrolls inside its own frame")
        self.assertIsNone(L.allowed(dict(f, rule="clipped"), allow))
        self.assertIsNone(L.allowed(dict(f, page="/queue"), allow))
        for entry in L.ALLOWLIST:
            self.assertEqual(len(entry), 4, entry)
            self.assertGreater(len(entry[3]), 10, f"an allowlist entry needs a reason: {entry}")

    def test_help_prose_entries_stop_at_the_paragraph(self):
        # the entries that apply on every page end at the element they name (its classes and place allowed): never
        # a <pre>, a child inside the paragraph, or a mismatch cause's built text
        def ok(sel, page="/x"):
            return bool(L.allowed({"rule": "wall", "page": page, "sel": sel}))
        for sel in ("main > section > details.hcmd > p", "main > details.hcmd:nth-of-type(2) > p.mut:nth-of-type(1)",
                    "details.hfold > p.help", "details.hfold > ul.help > li:nth-of-type(3)",
                    "details.what > dl > dd:nth-of-type(2)", "details.setup > form.frow > span.hint",
                    "div.howto > div > p:nth-of-type(2)", "div.howto > div > p.mut"):
            self.assertTrue(ok(sel), sel)
        for sel in ("main > details.hcmd > pre", "main > details.hcmd > p.mut > b", "details.hfold > p > span",
                    "details.hmore > ul > li > div", "div.howto > div > p > a", "div.howto > div > pre",
                    "details.mmcause > p", "details.mmcause > p.mut"):
            self.assertFalse(ok(sel), sel)
        # a mismatch cause: only its fixed p.mut lines, only on Mismatches
        self.assertTrue(ok("details.mmcause:nth-of-type(2) > p.mut", "/mismatches"))
        self.assertFalse(ok("details.mmcause > p", "/mismatches"))                  # built: counts, library words
        self.assertFalse(ok("details.mmcause > p.mut > a", "/mismatches"))
        for rule, page, sel, _ in L.ALLOWLIST:
            # code review 2 (11): every wall entry, not only the page-"." ones (tall inherits them all)
            if rule == "wall":
                self.assertTrue(sel.endswith(r"\Z"), sel)
            self.assertNotIn("mmcause|", sel)
            self.assertNotIn("|mmcause", sel)


def ev(method, **params):
    return {"method": method, "params": params}


class ScriptErrors(unittest.TestCase):
    """1.1.0: the page script's console errors, CSP reports and failed module loads, from made-up DevTools events"""

    def test_console_error_and_assert_count_and_log_or_info_do_not(self):
        frames = {"callFrames": [{"url": "http://127.0.0.1:1/ui/js/abc/lib/x.mjs", "lineNumber": 11}]}
        events = [ev("Runtime.consoleAPICalled", type="error", args=[{"type": "string", "value": "bad  thing"},
                                                                     {"type": "number", "value": 3}],
                     stackTrace=frames),
                  ev("Runtime.consoleAPICalled", type="assert", args=[]),
                  ev("Runtime.consoleAPICalled", type="log", args=[{"type": "string", "value": "hello"}]),
                  ev("Runtime.consoleAPICalled", type="warning", args=[{"type": "string", "value": "careful"}])]
        f = L.script_findings(events)
        self.assertEqual([(x["rule"], x["sel"]) for x in f], [("console", "bad thing 3"),
                                                              ("console", "console.assert()")])
        self.assertEqual(f[0]["detail"], "console.error at /ui/js/abc/lib/x.mjs:12")

    def test_an_uncaught_exception_keeps_its_first_line(self):
        f = L.script_findings([ev("Runtime.exceptionThrown", exceptionDetails={
            "text": "Uncaught", "url": "http://127.0.0.1:1/ui/js/abc/app.mjs", "lineNumber": 4,
            "exception": {"description": "TypeError: x is undefined\n    at f (app.mjs:5:3)"}})])
        self.assertEqual(f, [dict(rule="console", sel="TypeError: x is undefined",
                                  detail="uncaught exception at /ui/js/abc/app.mjs:5")])

    def test_csp_reports_from_the_log_and_the_console(self):
        refused = ("Refused to execute inline script because it violates the following Content Security Policy "
                   "directive: \"script-src 'self'\".")
        events = [ev("Log.entryAdded", entry={"source": "security", "level": "error", "text": refused}),
                  ev("Log.entryAdded", entry={"source": "other", "level": "error", "text": refused}),
                  ev("Runtime.consoleAPICalled", type="error",
                     args=[{"type": "string", "value": "This document requires 'TrustedHTML' assignment."}]),
                  ev("Log.entryAdded", entry={"source": "security", "level": "warning", "text": "a warning"})]
        f = L.script_findings(events)
        self.assertEqual([x["rule"] for x in f], ["csp", "csp"])
        self.assertEqual(f[0]["detail"], "log security (2 times)")       # one finding per message, counted

    def test_network_errors_count_only_for_the_page_scripts_files(self):
        events = [ev("Log.entryAdded", entry={"source": "network", "level": "error",
                                              "text": "Failed to load resource: 404", "url": "http://h/title?id=9"}),
                  ev("Log.entryAdded", entry={"source": "network", "level": "error",
                                              "text": "Failed to load resource: 404", "url": "http://h/img/p.jpg"}),
                  ev("Network.requestWillBeSent", requestId="1", request={"url": "http://h/ui/js/abc/lib/y.mjs"}),
                  ev("Network.loadingFailed", requestId="1", errorText="net::ERR_FAILED"),
                  ev("Network.requestWillBeSent", requestId="2", request={"url": "http://h/ui/api/pulse"}),
                  ev("Network.loadingFailed", requestId="2", errorText="net::ERR_ABORTED", canceled=True),
                  ev("Network.requestWillBeSent", requestId="3", request={"url": "http://h/ui/api/x"}),
                  ev("Network.loadingFailed", requestId="3", errorText="net::ERR_FAILED"),
                  ev("Network.responseReceived", response={"url": "http://h/ui/js/abc/lib/z.mjs", "status": 404}),
                  ev("Network.responseReceived", response={"url": "http://h/ui/js/abc/lib/ok.mjs", "status": 200}),
                  ev("Network.responseReceived", response={"url": "http://h/title?id=9", "status": 404})]
        f = L.script_findings(events)
        self.assertEqual([(x["rule"], x["sel"]) for x in f],
                         [("module", "/ui/js/abc/lib/y.mjs did not load: net::ERR_FAILED"),
                          ("module", "/ui/js/abc/lib/z.mjs answered HTTP 404")])

    def test_a_request_blocked_by_the_csp(self):
        f = L.script_findings([ev("Network.requestWillBeSent", requestId="7", request={"url": "http://x.test/a.js"}),
                               ev("Network.loadingFailed", requestId="7", errorText="net::ERR_BLOCKED_BY_CLIENT",
                                  blockedReason="csp", canceled=False)])
        self.assertEqual([(x["rule"], x["sel"]) for x in f], [("csp", "blocked (csp): /a.js")])

    def test_a_long_message_is_cut_and_allowlisted_by_its_text(self):
        f = L.script_findings([ev("Runtime.consoleAPICalled", type="error",
                                  args=[{"type": "string", "value": "pulse: " + "x" * 400}])])[0]
        self.assertEqual(len(f["sel"]), L.MESSAGE_MAX)
        f = dict(f, page="/", demo="normal", width=390)
        self.assertEqual(L.allowed(f, [("console", r".", r"^pulse: ", "a made-up reason for the test")]),
                         "a made-up reason for the test")
        self.assertIsNone(L.allowed(dict(f, rule="csp"), [("console", r".", r"^pulse: ", "a made-up reason")]))

    def test_the_script_started_or_not(self):
        self.assertEqual(L.rule_started({"ready": "complete", "script": True, "js": True}), [])
        self.assertEqual(L.rule_started({"ready": "complete", "script": False, "js": False}), [])
        f = L.rule_started({"ready": "complete", "script": True, "js": False})
        self.assertEqual([(x["rule"], x["sel"]) for x in f], [("module", "the page script did not start")])
        self.assertIn("no js class", f[0]["detail"])
        self.assertEqual(L.rule_started({"ready": "complete", "script": True, "js": False}, script_on=False), [])
        self.assertEqual(L.rule_started({"script": True, "js": True}, script_on=False)[0]["sel"],
                         "the page script ran in the script-off pass")

    def test_the_new_rules_are_in_the_docstring(self):
        for rule in ("  console ", "  csp ", "  module ", "  midword ", "  pill ", "  tall ", "--no-script-off"):
            self.assertIn(rule, L.__doc__)


class FakeChrome:
    """what measure() and run_demo() ask of Chrome, recorded; every page measures clean"""

    def __init__(self, events=(), started=True):
        self.calls, self.on, self.width, self.events, self.started = [], True, None, list(events), started

    def viewport(self, width):
        self.width = width

    def script(self, on):
        self.on = on
        self.calls.append(("script", on))

    def load(self, url):
        self.calls.append(("load", url, self.width, self.on))
        return 200, None

    def settle(self):
        self.calls.append(("settle",))
        return {"ready": "complete", "script": True, "js": self.started}

    def evaluate(self, expr):
        if expr == L.SETTLE_JS:
            self.calls.append(("settle-look",))
            return {"ready": "complete", "script": True, "js": False}
        if expr == L.HIDDEN_JS:                 # 1.1.3 (U5-01): every row the page hides leaves the screen
            return []
        self.calls.append(("measure", expr[len(L.MEASURE_JS):]))
        return json.dumps({"vw": self.width, "sw": self.width, "links": []})


class ScriptPasses(unittest.TestCase):
    """the script-on pass at every width, then the script-off pass at one width, script turned back on after"""

    def run_demo(self, ch, widths, script_off=True):
        demo = type("Demo", (), {"origin": "http://127.0.0.1:1"})()
        return L.run_demo(ch, demo, "normal", widths, ["/", "/fix"], 400, lambda s: None, script_off=script_off)

    def test_on_at_every_width_then_off_at_the_phone_width(self):
        ch = FakeChrome()
        findings, _, _ = self.run_demo(ch, [1400, 1280, 390])
        loads = [c[1:] for c in ch.calls if c[0] == "load"]
        self.assertEqual(loads, [(u, w, True) for w in (1400, 1280, 390) for u in ("http://127.0.0.1:1/",
                                                                                    "http://127.0.0.1:1/fix")]
                         + [(u, 390, False) for u in ("http://127.0.0.1:1/", "http://127.0.0.1:1/fix")])
        self.assertEqual([c for c in ch.calls if c[0] == "script"], [("script", False), ("script", True)])
        self.assertTrue(ch.on)
        self.assertEqual(findings, [])
        # script on waits for the script, then measures with timers; script off measures at once
        self.assertEqual(ch.calls[:4], [("load", "http://127.0.0.1:1/", 1400, True), ("settle",),
                                        ("measure", "(false)"), ("measure", "(true)")])
        self.assertEqual(ch.calls[-4:], [("settle-look",), ("measure", "(false, true)"), ("measure", "(true, true)"),
                                         ("script", True)])

    def test_without_the_phone_width_the_first_width_and_skipping_it(self):
        self.assertEqual(L.script_off_width([1280, 1400]), 1280)
        self.assertEqual(L.script_off_width([1400, 390]), 390)
        ch = FakeChrome()
        self.run_demo(ch, [1400], script_off=False)
        self.assertEqual([c for c in ch.calls if c[0] == "script"], [])
        self.assertTrue(all(c[3] for c in ch.calls if c[0] == "load"))

    def test_findings_name_their_pass(self):
        err = ev("Runtime.consoleAPICalled", type="error", args=[{"type": "string", "value": "boom"}])
        ch = FakeChrome(events=[err], started=False)
        findings, _, _ = self.run_demo(ch, [390])
        got = {(f["rule"], f["sel"], f["script"]) for f in findings}
        self.assertIn(("module", "the page script did not start", "on"), got)
        self.assertIn(("console", "boom", "on"), got)
        self.assertIn(("console", "boom", "off"), got)
        f = next(x for x in findings if x["script"] == "off")
        text = L.report([dict(f, allowed=None)], {"normal": {}}, {"normal": ["/"]}, 1, 390)
        self.assertIn("normal / @ 390px, script off", text)
        self.assertIn("script off: every page again at 390px", text)
        self.assertIn("LAYOUT CHECK FAILED", text)
        self.assertIn("script off: skipped (--no-script-off)", L.report([], {}, {}, 1, None))


class ChromeFlags(unittest.TestCase):
    """every headless Chrome the tools start: no macOS keychain dialog on the owner's screen"""

    def test_layout_check_argv(self):
        argv = L.chrome_argv("/bin/chrome", "/tmp/p")
        self.assertEqual(argv[1:4], ["--headless=new", "--use-mock-keychain", "--password-store=basic"])
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", argv)

    def test_no_sandbox_in_the_ci_job_only(self):
        """owner, 2026-12-19: --no-sandbox on GitHub's runner in the layout-browser job, never locally"""
        cases = [({}, False), ({"CI": "true"}, False), ({"GITHUB_ACTIONS": "true"}, False),
                 ({"OPTIMIZEARR_CHROME_NO_SANDBOX": "1"}, False),
                 ({"GITHUB_ACTIONS": "false", "OPTIMIZEARR_CHROME_NO_SANDBOX": "1"}, False),
                 ({"GITHUB_ACTIONS": "true", "OPTIMIZEARR_CHROME_NO_SANDBOX": "1"}, True)]
        for env, want in cases:
            clean = {k: v for k, v in os.environ.items()
                     if k not in ("CI", "GITHUB_ACTIONS", "OPTIMIZEARR_CHROME_NO_SANDBOX")}
            with mock.patch.dict(os.environ, dict(clean, **env), clear=True):
                argv = L.chrome_argv("/bin/chrome", "/tmp/p")
            self.assertEqual("--no-sandbox" in argv, want, env)
            self.assertEqual(argv[1:4], ["--headless=new", "--use-mock-keychain", "--password-store=basic"])
            self.assertEqual(argv[-1], "about:blank")

    def test_screenshot_and_poster_tools_too(self):
        # the screenshots start Chrome only through this tool's Chrome (review 4, A5: no plain --screenshot run)
        make = _testenv.read(os.path.join(ROOT, "docs/screenshots/make.py"))
        self.assertIn("chrome = L.Chrome(CHROME)", make)
        self.assertNotIn("--headless", make)
        for rel in ("tools/make_demo_posters.py", "tools/layout_check.py"):
            src = _testenv.read(os.path.join(ROOT, rel))
            n = src.count('"--headless=new"')
            self.assertGreater(n, 0, rel)
            self.assertEqual(src.count('"--headless=new", "--use-mock-keychain", "--password-store=basic"'), n, rel)


class Crawl(unittest.TestCase):
    O = "http://127.0.0.1:8799"

    def test_same_origin_gets_only(self):
        k = lambda u: L.page_key(u, self.O)  # noqa: E731
        self.assertEqual(k(self.O + "/fix?tab=storage&b=1#top"), ("/fix?b=1&tab=storage", None))
        self.assertEqual(k(self.O + "/"), ("/", None))
        self.assertEqual(k("http://127.0.0.1:9999/fix")[0], None)
        for path in ("/logout", "/api/status", "/metrics", "/storage/export?fmt=csv", "/ui/site.abc.css",
                     "/__phone?u=/", "/backups?download=x", "/x.zip", "/healthz"):
            self.assertIsNone(k(self.O + path)[0], path)

    def test_shape_groups_by_query_keys(self):
        self.assertEqual(L.shape("/title?id=5&lib=radarr"), L.shape("/title?id=9&lib=sonarr"))
        self.assertNotEqual(L.shape("/title?id=5&lib=radarr"), L.shape("/title?lib=radarr"))


CHROME = L.chrome_path()


class ChromeWhereCIPromisesIt(unittest.TestCase):
    """code review 2 (3): the layout-browser CI job (.github/workflows/layout.yml) sets OPTIMIZEARR_NEED_CHROME=1. There
    the Chrome classes below must run: a missing Chrome fails here instead of quietly skipping them"""

    def test_chrome_is_there_when_the_job_needs_it(self):
        if os.environ.get("OPTIMIZEARR_NEED_CHROME") == "1":
            self.assertTrue(os.path.exists(CHROME), f"no Chrome at {CHROME!r}: set $CHROME")

    def test_the_ci_job_runs_these_tests_with_chrome(self):
        wf = _testenv.read(os.path.join(ROOT, ".github", "workflows", "layout.yml"))
        self.assertIn("OPTIMIZEARR_NEED_CHROME: \"1\"", wf)
        self.assertIn("OPTIMIZEARR_CHROME_NO_SANDBOX: \"1\"", wf)      # --no-sandbox in this job only
        self.assertNotIn("--no-sandbox", wf)                          # never passed by hand: layout_check decides
        self.assertIn("python3 -m unittest tests.test_layout_check -v", wf)
        self.assertIn("node --check", wf)               # MEASURE_JS parses, as its own step with its own message
        self.assertIn("layout_check.MEASURE_JS", wf)
        self.assertNotIn("container:", wf)              # the runner's own Chrome, not a container without one
        self.assertEqual(wf.count("actions/checkout@"), wf.count("persist-credentials: false"))


@unittest.skipUnless(os.path.exists(CHROME), "no Chrome here")
class RealPage(unittest.TestCase):
    def test_setup_passes_at_both_widths(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "layout_check.py"), "--demo", "normal",
                            "--only", "/setup", "--quiet", "--json", "-"], capture_output=True, text=True,
                           timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["findings"], [])


    def test_a_link_cut_off_by_a_clamp_overlaps_nothing(self):
        # a link in the lines a clamp hides sits under the button after it: not an overlap; unclipped, it is one
        page = ("<style>p{width:200px;line-height:20px;margin:0}p.c{height:20px;overflow:clip}"
                "button{display:block;margin-top:-20px;width:200px;height:20px}</style>"
                "<p class=c>word word word word word word word word word word <a href='#x'>a link here</a></p>"
                "<button>after</button>")
        ch = L.Chrome()
        try:
            ch.viewport(800)
            found = {}
            for name, html in (("clamped", page), ("open", page.replace("p class=c", "p"))):
                ch.load("data:text/html;base64," + base64.b64encode(html.encode()).decode())
                found[name] = L.rule_overlap(json.loads(ch.evaluate(L.MEASURE_JS + "(false)")))
        finally:
            ch.close()
        self.assertEqual(found["clamped"], [])
        self.assertEqual(len(found["open"]), 1, found["open"])


@unittest.skipUnless(os.path.exists(CHROME), "no Chrome here")
class RealWalls(unittest.TestCase):
    def test_a_joined_list_in_a_cell_is_a_wall_and_code_or_a_short_line_is_not(self):
        names = ", ".join(f"The Amber Frontier {i} (19{60 + i})" for i in range(12))
        page = ("<style>td{width:400px}</style><section><table><tr><td><div id=long>" + names + "</div></td>"
                "<td><div id=short>radarr, sonarr</div></td></tr></table><pre id=log>" + names + "</pre>"
                "<p id=card>" + names + "</p></section><p id=outside>" + names + "</p>")
        ch = L.Chrome()
        try:
            ch.viewport(1400)
            ch.load("data:text/html;base64," + base64.b64encode(page.encode()).decode())
            f = L.rule_wall(json.loads(ch.evaluate(L.MEASURE_JS + "(false)")))
        finally:
            ch.close()
        self.assertEqual(sorted(x["sel"] for x in f), ["div#long", "p#card"])


@unittest.skipUnless(os.path.exists(CHROME), "no Chrome here")
class RealCrowding(unittest.TestCase):
    def test_a_name_split_mid_word_a_wrapped_pill_and_a_tall_cell(self):
        name = "Alien.1979.Directors.Cut.1080p.BluRay.x264-UnknownUploader"
        prose = " ".join(["word"] * 60)
        page = ("<style>body{font:14px/20px sans-serif}td{vertical-align:top}.pill{display:inline-block}"
                "#n1{width:90px;word-break:break-all}#n2{width:90px;overflow-wrap:anywhere}"
                "#p1{width:60px}</style><table><tr>"
                f"<td id=n1>{name}</td><td id=n2>{name}</td>"
                # code review 2 (3): the negatives, the same width: a name that wraps after its dashes, and one that
                # breaks at its dots (<wbr>), is no midword finding
                f"<td id=n3 style='width:90px'>{name.replace('.', '-')}</td>"
                f"<td id=n4 style='width:90px'>{name.replace('.', '.<wbr>')}</td>"
                "<td id=p1><span class=pill id=pw>waiting for Jellyfin or Emby</span></td>"
                "<td><span class=pill id=pok>done</span> beside text <span class=pill>ok</span></td>"
                f"<td style='width:120px'><div id=tl>{prose}</div></td><td style='width:400px'>short</td>"
                "</tr></table>")
        ch = L.Chrome()
        try:
            ch.viewport(1280)
            ch.load("data:text/html;base64," + base64.b64encode(page.encode()).decode())
            m = json.loads(ch.evaluate(L.MEASURE_JS + "(false)"))
        finally:
            ch.close()
        mid = {x["sel"] for x in L.rule_midword(m)}
        self.assertIn("td#n1", mid)          # break-all splits anywhere: a break inside a word
        self.assertNotIn("td#n3", mid)       # a break after "-" is between the name's parts
        self.assertNotIn("td#n4", mid)       # and one at a <wbr> after a "."
        self.assertEqual([x["sel"] for x in L.rule_pill(m)], ["span#pw"])
        # the prose at 120px and the names at 90px run past three lines; the short cell and the pills' cells don't.
        # (n3 and n4 tall too: they did wrap, so their breaks were looked at and found clean)
        self.assertEqual(sorted(x["sel"] for x in L.rule_tall(m)), ["div#tl", "td#n1", "td#n2", "td#n3", "td#n4"])


@unittest.skipUnless(os.path.exists(CHROME), "no Chrome here")
class RealBars(unittest.TestCase):
    def test_a_bar_in_a_scrolling_card_is_found_and_a_cut_button_too(self):
        page = ("<style>section{overflow-x:auto;width:300px}section.ok{overflow:visible}"
                "form.bulk.stick{position:sticky;bottom:0}div.h{width:50px;overflow:hidden;white-space:nowrap}"
                "</style><section id=a><form class='bulk stick' id=f1><button>Go</button></form></section>"
                "<section class=ok id=b><form class='bulk stick' id=f2><input type=hidden name=id value=1>"
                "<button>Go</button></form></section><div class=h><button style='width:120px'>cut off</button></div>")
        ch = L.Chrome()
        try:
            ch.viewport(800)
            ch.load("data:text/html;base64," + base64.b64encode(page.encode()).decode())
            m = json.loads(ch.evaluate(L.MEASURE_JS + "(false)"))
        finally:
            ch.close()
        self.assertEqual([f["sel"] for f in L.rule_bar(m)], ["form#f1"])
        self.assertEqual([f["sel"] for f in L.rule_cut(m)], ["body > div.h > button"])

    def test_a_phones_unticked_bar_may_sit_still(self):
        # on a phone a bar sticks only while a row of its section is ticked: unticked and static is no finding,
        # ticked and static is
        page = ("<style>@media (max-width:760px){section:not(:has(input.bsel:checked)) form.bulk.stick"
                "{position:static}}form.bulk.stick{position:sticky;bottom:0}form#f2{position:static}</style>"
                "<section><input type=checkbox class=bsel form=f1><form class='bulk stick' id=f1><button>Go</button>"
                "</form></section><section><input type=checkbox class=bsel form=f2 checked>"
                "<form class='bulk stick' id=f2><button>Go</button></form></section>")
        ch = L.Chrome()
        try:
            found = {}
            for w in (390, 800):
                ch.viewport(w)
                ch.load("data:text/html;base64," + base64.b64encode(page.encode()).decode())
                found[w] = [f["sel"] for f in L.rule_bar(json.loads(ch.evaluate(L.MEASURE_JS + "(false)")))]
        finally:
            ch.close()
        self.assertEqual(found[390], ["form#f2"])
        self.assertEqual(found[800], ["form#f2"])


class FoundByTheLayoutCheck(unittest.TestCase):
    """page bugs the layout check found, fixed with a text test each"""

    def test_naming_format_is_not_an_80px_column_on_a_phone(self):
        # Naming's Now/After table: the key column's usual 200px (tr:has(td)>th) starved the format on a phone
        from _csscheck import css_winner
        self.assertEqual(css_winner("table.ndiff tr>th", "tr:has(td)>th", "width", media="(max-width:760px)"),
                         "table.ndiff tr>th")


if __name__ == "__main__":
    unittest.main()
