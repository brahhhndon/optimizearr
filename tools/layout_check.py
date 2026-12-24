#!/usr/bin/env python3
"""Layout check: every page of the demo, rendered by headless Chrome, measured for layout bugs a text test can't see.

1.0.4 shipped the Setup steps squeezed into a 44 px column (a stale `td.stc{width:44px}`): thousands of tests passed,
because they read HTML strings, not boxes. This tool starts the demo itself (docs/screenshots/make.py, the same made-up
data the screenshots use) on a free 127.0.0.1 port, drives headless Chrome over the DevTools protocol (a small stdlib
websocket client below), crawls every same-origin GET link from / and measures each page at a desktop and a phone
width. It exits 1 when any finding is not in ALLOWLIST. Run it before every release; it must pass.

    python3 tools/layout_check.py                       # normal, big and realistic demos, 1400, 1280 and 390 px:
                                                        # the release check
    python3 tools/layout_check.py --demo big --width 390
    python3 tools/layout_check.py --demo realistic --crawl  # crawl the realistic demo too, not just its own pages
    python3 tools/layout_check.py --only /setup /fix    # just these pages (path or path?query), no crawl
    python3 tools/layout_check.py --json report.json    # the findings as JSON too ("-" for stdout)
    python3 tools/layout_check.py --only / --no-script-off  # a quick look: script on only, no script-off pass
    python3 tools/layout_check.py --root /some/checkout # check another tree's service.py with its own make.py

The rules (each finding names the page, the width, a CSS selector path to the element and its numbers):

  squeezed   A block or table cell whose content box is under SQUEEZE_MAX_W px wide while it holds more than
             SQUEEZE_MIN_CHARS characters that wrap to SQUEEZE_MIN_LINES lines or more: very tall and very narrow, the
             1.0.4 Setup bug. A table cell is exempt while it has SQUEEZE_FAIR_SHARE of its fair share of the row
             (the row's width over its cells) and no cell beside it is SQUEEZE_SIBLING_RATIO times wider: every column
             of a crowded row is narrow on a phone. Also a table cell holding COLUMN_MIN_CHARS+ characters wrapped to COLUMN_MIN_LINES+
             lines that is under COLUMN_MAX_SHARE of its row's width while a sibling cell in that row is at least
             COLUMN_RATIO times wider and fits its own text in COLUMN_SIBLING_LINES lines or fewer (a text column
             starved by its neighbors). Only the outermost squeezed box of a nest is reported.
  overflow   The document scrolls sideways (scrollWidth wider than the viewport), or a visible element's box runs past
             the viewport's left or right edge by more than OVERFLOW_TOL px while no ancestor scrolls or clips it
             sideways. Elements entirely off screen (skip links, visually hidden text) are not counted; only the
             outermost offender of a nest is reported.
  overlap    Two interactive elements (a, button, input, select, textarea, summary) whose line boxes overlap by at
             least OVERLAP_MIN px both ways, where neither contains the other. Each box is first cut to the
             ancestors that clip its overflow (a Read more clamp): the part cut off is not on screen. Padding on an element with no
             background or border counts as tap area, not box, so it is left out. Pinned (fixed/sticky) elements are only
             compared with other pinned elements, since the page scrolls under them.
  spill      A table cell whose content runs past its own right edge into the next column by more than SPILL_MIN_PX px
             (overflow visible, so nothing clips it): 1.0.6's Tasks "Next" time ran under the Run now button at
             about 1000 px of content.
  clipped    An element with overflow-x hidden or clip whose scrollWidth passes its clientWidth by more than
             CLIP_MIN_PX px (and CLIP_MIN_SHARE of its width) while it holds text and does not end in an ellipsis
             (text-overflow: ellipsis is intentional).
  sticky     A sticky table header cell that, with the page at the top, sits more than STICKY_TOL px below its own
             table's top: its sticky offset is measured from a card that keeps its own scroll, not the window, so it
             covers the first rows (1.0.8's Ranks ladder hid rank 3 under its header).
  bar        A sticky bulk bar (form.bulk.stick) that is not sticky, or that sits inside a box that scrolls or hides
             its overflow (any overflow but visible or clip): it would stick to that box, not the window, so it never
             stays in view (1.0.9's bars stuck nowhere: their card scrolled sideways). On a phone (760 px or less)
             a bar whose section has nothing ticked sits at the end of its list on purpose, so it is checked only
             in the pass with every row ticked. In that pass a bar over its limit also has its "Keep the first N
             ticked" button: a button past the bar's own bottom edge is reported too (1.1.3: on a phone the bottom
             menu covered it). A part of the bar more than 2 px off the middle of a button in its row is reported
             too (1.1.3: "Per press, at most…" and "Select all…" sat higher than the buttons).
  cut        A button, field, summary or a.btn that a box which hides its overflow (hidden or clip, so no scrolling
             reaches it) cuts by more than CUT_MIN_PX px either way: a control a reader can't see whole or can't
             reach. (The overlap rule leaves out what such a box hides; this one reports the control itself.)
  wall       A wall of text: one text block (an innermost block box with text of its own and no block box inside it
             that holds text) inside a table row or a card (a section) with more than WALL_MAX_CHARS characters, or,
             at desktop widths, wrapped to more than WALL_MAX_LINES lines. On a phone (under WALL_PHONE_W px) only
             the characters count, since every sentence wraps there. Code, logs and form fields are left out. Lists
             joined into one sentence ("radarr, radarr-anime, radarr-classics ...") are what it finds; break them into
             rows or a fold. Help prose a reader opens on purpose is in ALLOWLIST, each entry with its reason.
  scroll     At TALL_MIN_VW px and wider (1280 and 1400), a table wider than the box that scrolls it sideways (overflow
             auto or scroll) by more than SCROLL_MIN_PX px: on a desktop its last columns sit past the card's edge
             until the reader scrolls the card (round 7: Space hogs' Stage: Efficient buttons cut at "Stage: Effic").
             The overflow rule leaves out what a scrolling box holds; this one reports the box. A table meant to
             scroll at desktop widths goes in ALLOWLIST with its reason.
  midword    A release or file name broken across two lines in the middle of a word: in a table cell, a token of
             MIDWORD_MIN_TOKEN+ characters with no space that holds a dot, dash or underscore, wrapped at a place
             where neither side of the break is a space, a separator (. - _ /), a bracket, a comma, a colon or a
             quote ("x26 / 5"). Measured per character with a DOM Range, only in tokens that do wrap.
  pill       A pill or chip (.pill, .chip) whose words wrap onto a second line. Boxes that overlap up and down count
             as one line, so an inline-block pill beside text is not two.
  tall       At TALL_MIN_VW px and wider (1280 and 1400), one text block in a table cell that wraps onto more than
             TALL_MAX_LINES lines (its line boxes, less the ones a <br> starts): a column squeezed so its text runs
             on and on. A block a `wall` entry allows (fixed help prose) is allowed here too.
  confirm    A confirm page's footer (.dlg-f) that hides its own way out. A confirm answers a POST, so the crawl never
             opens one: Status is given confirm cards of render_confirm's own markup (CONFIRM_SHAPES:
             short and long, two and three buttons, with and without a tick box). A footer stuck to the window must
             show every button whole, clear of the phone's bottom bar, and take at most CONFIRM_MAX_SHARE of the
             window; scrolled to the end, every button is whole and clear (1.1.2 hid Cancel under the bar).
  level      A table row whose button isn't level with the row's name: the middle of the first button in a cell that
             starts with one, against the middle of the first line of text in the row's first cell that has text, more
             than LEVEL_TOL px apart (1.1.3: Restore… sat 6 px under its library's name). Only real table rows, and
             only cells whose text starts at the top, or holds one line: a middle-aligned button beside three lines of
             text is level with the row, not with a line. Looked at 768 px too, with button. More than LEVEL_MAX px is a button on a line of its own.
  button     A button (button or a.btn) whose words run past its own top or bottom edge by more than BUTTON_TOL px: a
             label wrapped in a button with one line's height (1.1.3: Interactive Search in a narrow column).
  http       A page that answers 500 or more, or fails to load. (4xx answers are listed in the log, not failed:
             the demo links a few titles that are deliberately not found.)
  console    The page script's errors: console.error or console.assert, an uncaught exception or rejected promise,
             and any error the browser logs for the page (Log.entryAdded at level error) that is not a CSP one. Network
             errors (a missing poster, the 404 page itself) are not counted, except for the page script's own files.
  csp        A Content Security Policy or Trusted Types violation ("Refused to ...", a blocked TrustedHTML
             assignment), from any of those sources, or a request the browser blocked for the CSP.
  module     A page script file under /ui/js/ that failed to load (a network failure or an HTTP 4xx/5xx), or a page
             that carries the module tag whose script never started: <html> has no js class SETTLE_MAX_S seconds
             after load (lib/mark-js.mjs, app.mjs's first import, sets it; every module runs in that same task,
             and one that throws is a console finding, above). In the script-off pass, a page whose script ran
             anyway.
             For these three the finding's selector is the message itself (whitespace collapsed, cut at
             MESSAGE_MAX characters), so an ALLOWLIST entry matches the message; its detail says where it came from.

The demos: normal (the README's), big (make.py --unraid --big: twelve libraries) and realistic (--unraid --big
--out-of-step: every Managed library out of step with the plan, two read-only ones down, a job stopped by a long exact
error). The first two are crawled; realistic only changes Status, Tasks and To fix, so it is checked on DEMO_PAGES
(its own pages, about a minute) unless --crawl is given.

Two passes (1.1.0): every page is measured with its script on (the pages load ui/js/app.mjs; the tool waits until
document.readyState is complete and the page script has put the js class on <html>, up to SETTLE_MAX_S seconds, so the UI the
script adds is measured too), at every width. Then every page of that demo is loaded once more with script execution
turned off (Emulation.setScriptExecutionDisabled: the page as a reader with JavaScript off sees it, <noscript> parts
included) at one width only, SCRIPT_OFF_WIDTH (the phone, where a crowded row breaks first; the first --width when
390 isn't among them). That adds about a third more page loads, not three times as many. --no-script-off skips it for a
quick local run. Every finding says which pass found it ("script on" / "script off"). The script-off look never
waits on page timers or animation frames (Chrome may not run them with script off): it measures straight away.

The measurements run through Runtime.evaluate, which DevTools runs outside the page's CSP (and with script off).
Closed <details> folds are measured closed, then again open (all opened at once; the open pass skips the overlap rule,
since opened menus are meant to sit over the page). The open pass also ticks every row tick box (input.bsel: the bulk
bars' ticked state, Leaving Soon's bar shows only then) and turns the light theme on (html[data-theme=light]), so the
second look covers those states without another load.

Nothing here contacts a host but 127.0.0.1: Chrome runs with its background networking off and a resolver that
maps every other name to nothing."""
import argparse, base64, collections, hashlib, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# --- the rules' thresholds (see the docstring) -----------------------------------------------------------------------
SQUEEZE_MAX_W = 120          # px of content width
SQUEEZE_MIN_CHARS = 60
SQUEEZE_MIN_LINES = 4
SQUEEZE_FAIR_SHARE = 0.8     # a table cell at least this share of (row width / cells) is not squeezed,
SQUEEZE_SIBLING_RATIO = 1.8  # unless a cell beside it is this many times wider
COLUMN_MIN_CHARS = 80
COLUMN_MIN_LINES = 6
COLUMN_MAX_SHARE = 0.15      # of the row's width
COLUMN_RATIO = 4.0
COLUMN_SIBLING_LINES = 2
OVERFLOW_TOL = 2             # px
OVERLAP_MIN = 3              # px both ways
SPILL_MIN_PX = 4             # px a table cell's content may pass its own edge (subpixel rounding, an italic)
CLIP_MIN_PX = 24
CLIP_MIN_SHARE = 0.10
HTTP_FAIL = 500
SETTLE_MAX_S = 5.0           # s to wait after load for the page script to start (the js class on <html>)
SETTLE_STEP_S = 0.05
SCRIPT_OFF_WIDTH = 390       # the one width of the script-off pass
SCRIPT_DIR = "/ui/js/"       # where the page script's files are served (service.py script_html)
MESSAGE_MAX = 160            # characters of a console, csp or module message kept as its finding's selector
STICKY_TOL = 2               # px a sticky header may sit below its table's top at scroll 0
CUT_MIN_PX = 4               # px of a control a hiding box may cut (a border, subpixel rounding)
WALL_MAX_CHARS = 220         # characters one text block in a table row or card may hold
WALL_MAX_LINES = 3           # rendered lines it may wrap to (counted at desktop widths only)
WALL_PHONE_W = 768           # below this viewport width only the characters count: every sentence wraps on a phone
MIDWORD_MIN_TOKEN = 16       # characters with no space that make a token name-like (a release or file name)
TALL_MAX_LINES = 3           # lines one text block in a table cell may wrap to at desktop widths
LEVEL_TOL = 3                # px between the middle of a row's button and the middle of its name's first line
LEVEL_MAX = 14               # px: past this the button is on a line of its own, not beside the name
BUTTON_TOL = 1               # px a button's words may pass its top or bottom edge (rounding)
CONFIRM_MAX_SHARE = 0.25     # of the window's height a confirm's stuck footer may cover
TALL_MIN_VW = 1000           # the tall rule runs at this viewport width and up (1280 and 1400/1440, not a phone)
SCROLL_MIN_PX = 8            # px a table may pass the box that scrolls it sideways at desktop widths (rounding, a border)

# a wide desktop, a 1280 px window with the side menu open (about 1000 px of content: where 1.0.6's Tasks table ran its
# Next time under Run now) and a phone
WIDTHS = (1400, 1280, 390)
DEMOS = {"normal": [], "big": ["--unraid", "--big"], "broken": ["--broken"],
         # every library out of step with the plan and a job's long exact error: the long per-library lists
         "realistic": ["--unraid", "--big", "--out-of-step"]}
DEFAULT_DEMOS = ("normal", "big", "realistic")
# demos checked on a fixed list of pages, not crawled: the realistic demo is the big one with its Status, Tasks and
# To fix states changed, so only the pages those states reach are looked at again (about a minute, not three more).
# --crawl crawls them from / like the others
# (1.1.1) and Upgrades, whose looping titles are a long list there (make.py's long_flagged: the page script's windowed
# list, its toolbar over the rows), and Styles, a library's lists
# (1.1.5) and Queue and a ten-season show's page (its season map)
DEMO_PAGES = {"realistic": ["/", "/fix", "/fix?area=problem", "/fix?area=drift", "/system/tasks", "/system/logs",
                            "/changes", "/apps", "/indexers", "/upgrades", "/styles/about?lib=radarr",
                            "/queue", "/title?lib=sonarr&id=190"]}
MAX_PAGES = 400              # per demo
PER_SHAPE = 15               # pages per path and set of query keys (/title?lib=&id= has thousands)

# links never followed: actions, sign-out, downloads and machine answers, the demo's own helper pages
SKIP_PATH = re.compile(r"^/(?:logout|login|api/|metrics\b|healthz\b|ui/|img/|__)|/export\b|\.(?:csv|json|zip|png|svg|"
                       r"ico|woff2|txt|gz|xml)$")
SKIP_QUERY = re.compile(r"(?:^|&)(?:download|format|fmt)=")

# an element's place among its siblings, as the selector path writes it when there are several of its kind
_N = r"(?::nth-of-type\(\d+\))?"
# an element's classes, as the selector path writes them (its first two, each after a dot)
_C = r"(?:\.[\w-]+)*"

# Intentional cases: (rule, page regex, selector regex, reason). Each must say why the layout is right as it is.
# A wall is allowed only for fixed help prose (the same words on every server, read on purpose), never for text built
# from a list of libraries, titles, items or errors: that is broken into lines in service.py instead (1.0.10, 36)
ALLOWLIST = [
    # 1.1.2 (owner, 2026-12-21, decision 14): narrow on purpose; each item is an icon and one short word, and the text
    # measured holds its badge's screen-reader sentence (span.sr, never seen: "2 changes staged, not applied yet")
    ("squeezed", r".", r"^body > nav(?: > div\.pbar" + _N + r"(?: > (?:a|label)\.pb" + _C + _N + r")?)?\Z",
     "the phone's bottom bar and the tablet's icon rail: one page each, an icon over a short word, narrow by design; the "
     "measured text holds each badge's screen-reader sentence"),
    ("wall", r"^/system/tasks", r"details\.jmore > div" + _C + _N + r"\Z",
     "a job's full description behind its More fold on Tasks: help prose the reader opens to read"),
    ("wall", r".", r"details\.hcmd" + _N + r" > p" + _C + _N + r"\Z",
     "the paragraph under a Command line fold that says what the command does: help prose, opened on purpose"),
    # --- help folds: prose behind a fold the reader opens to read it
    ("wall", r".", r"details\.fq(?:\.\w+)*" + _N + r" > span\.fhelp" + _N + r"\Z",
     "a setting's help behind its ? fold: fixed prose the reader opens on purpose"),
    # (a help fold may carry a second class of its own: Profiles' "What Optimizearr manages here" is hfold.manhere)
    ("wall", r".", r"details\.(?:hfold|hmore|uwhy|lsrules|what|setup)" + _C + _N + r" > (?:p" + _C + r"|dl > dd" + _C
     + r"|ul(?:\.\w+)* > li" + _C + r"|form\.frow > span\.hint" + _C + r")" + _N + r"\Z",
     "a help fold (how it works, More, why, what it changes, setup): fixed prose the reader opens on purpose"),
    # a mismatch cause's fold also holds built text (counts and library words, no_release_name_words): only its
    # fixed p.mut lines are allowed, the cause's meaning and the scene-name repair or Renaming fixes these too
    ("wall", r"^/mismatches", r"details\.mmcause" + _N + r" > p\.mut" + _N + r"\Z",
     "a mismatch cause's fixed meaning and its fixed note on what fixes it"),
    ("wall", r"^/changes", r"details#estimate > (?:details\.planlib" + _N + r" > )?p\.mut" + _N + r"\Z",
     "the estimate fold's fixed notes on how the estimate is made (a promise it is not, the 5-file minimum)"),
    ("wall", r"^/changes", r"section#plan > details\.planlib" + _N + r" > table\.cards\.chg > tbody > tr" + _N
     + r" > td" + _N + r" > div\.v\Z",
     "a profile's planned changes in the plan table: one setting a line (semi_lines), so a profile with three changed "
     "settings (1.1.1: the until score among them) runs to four lines"),
    ("wall", r"^/changes", r"section#apply > details > p" + _C + _N + r"\Z",
     "the Command line fold's fixed words on where to run the apply command"),
    # --- field help under a setting, shown with it
    ("wall", r".", r"\.fhelp" + _N + r"\Z",
     "a setting's field help under the field: fixed prose read while setting it"),
    ("wall", r"^/settings", r"(?:p|ul|ol)\.help" + _N + r"(?: > li" + _N + r"(?: > div\.recnote)?)?\Z",
     "Settings' help lines (what a card does, how to recover a lost password, what a found app is): fixed prose"),
    ("wall", r"^/settings", r"div#sw-[\w-]+ > p\Z",
     "a Keep it fixed switch's fixed explanation of what turning it on does"),
    ("wall", r"^/settings", r"section#what-sent > (?:p\.mut|ul > li" + _N + r")\Z",
     "the notifications card's fixed list of what is always sent and what each level means"),
    ("wall", r"^/settings", r"details#int-queue_clean > form > p\.mut\.qcnotitle\Z",
     "queue cleaning's fixed note on downloads the arr can't link to a title"),
    ("wall", r"^/settings", r"span\.mut\.kwhere\Z",
     "where to find a key in its app: fixed steps, one short sentence in a narrow cell"),
    ("wall", r"^/system/about", r"details#lost-password > ol\.help > li" + _N + r"\Z",
     "the lost-password fold's fixed steps"),
    ("wall", r"^/ladder", r"section#legacy > ul\.help > li" + _N + r"\Z",
     "the Ladder's fixed explanation of legacy labels"),
    # --- a job's description where jobs are set
    ("wall", r"^/(?:settings|media|plex)", r"tr(?:#job-[\w-]+)?" + _N + r" > td" + _N + r" > div\.v > div\.mut" + _N +
     r"\Z",
     "a job's description next to its switch: fixed prose saying what it reads or changes, said once in full here"),
    # --- What to do and What it means: fixed advice for a kind of problem
    ("wall", r".", r"div\.howto > div" + _N + r" > (?:p" + _C + r"|div\.fxp)" + _N + r"\Z",
     "a section's What it means / What to do: fixed explanation of that kind of problem"),
    ("wall", r"^/(?:fix|title)", r"> div\.(?:fxone|mut\.fxadv)" + _N + r"\Z",
     "a row's What to do: fixed advice for its kind of problem (advice over 480 characters is shown as steps)"),
    ("wall", r"^/(?:fix|title)", r"> div\.mut\.fxadv" + _N + r" > ul\.fxsteps > li" + _N + r"\Z",
     "one step of a row's What to do (long advice shown as steps): fixed advice, a menu path in a media server"),
    # (1.1.2: its first sentence shows, the rest are steps behind More, div.fxp: measured with More open)
    ("wall", r"^/fix", r"tr\.grp" + _N + r" > td" + _N + r" > div\.v(?: > div\.bgrp > div\.bgtx(?: > div\.fxp)?)?\Z",
     "a What to do band over the rows it covers: fixed advice for that kind of problem"),
    ("wall", r"^/apps", r"^tr#r-f-[\w-]+ > td:nth-of-type\(3\) > div\.v\Z",
     "a finding's What it means column: the fixed meaning of that check, the same for every library"),
    ("wall", r"^/queue", r"div\.recnote\Z",
     "a recommendation's fixed words under a grab loop's reason"),
    ("wall", r"^/system/tasks", r"div\.mut\.oldres" + _N + r"\Z",
     "the fixed note that a run's result is from before the last Apply"),
    # --- a page's or section's fixed introduction
    ("wall", r"^/help", r"(?:dl\.gloss > dd|section#start > p" + _N + r")\Z",
     "Help's glossary definitions and how-to paragraphs: the page is read for them"),
    ("wall", r"^/queue", r"section#q-[\w-]+ > details > p\.mut" + _N + r"\Z",
     "a Queue section's fixed introduction (what it lists, when it was read, what it never does)"),
    ("wall", r"^/what-if", r"section > p\.mut" + _N + r"\Z",
     "What if's fixed introduction to libraries, Tier 7 and reading the estimate"),
    ("wall", r"^/apps", r"(?:section#bulk > p\.mut|section#recommendations > details > p\.help)" + _N + r"\Z",
     "an Apps section's fixed introduction"),
    ("wall", r"^/indexers", r"(?:section#groups > details|section#results) > p\.mut" + _N + r"\Z",
     "an Indexers section's fixed note on where its counts come from"),
    ("wall", r"^/changes", r"(?:section#summary > p\.mut|div#add" + _N + r"(?: > details\.hfold)? > form\.frow > "
     r"span\.hint)" + _N + r"\Z",
     "Changes' fixed notes: what the rank formats found in a library are, how a score override works"),
    ("wall", r"^/profiles", r"section#lib-[\w-]+ > details > p\.mut" + _N + r"\Z",
     "the fixed note that the config sets none of these settings for this library"),
    ("wall", r"^/search", r"section#(?:lanes > p|safety > details > p)\.mut" + _N + r"\Z",
     "the upgrade search's fixed notes on where daily limits are set and what a static connection skips"),
    ("wall", r"^/explain", r"section#sandbox > p\.mut" + _N + r"\Z",
     "the sandbox's fixed introduction"),
    ("scroll", r"^/apps", r"section#matrix > details(?: > details\.hmore)? > div\.ox" + _N + r"\Z",
     "Apps' settings matrix: one column per setting (up to 17) scrolls sideways in its own box on purpose, the library "
     "column first; a phone gets one card per library instead"),
    ("wall", r"^/storage", r"details\.mut\.hp > div\.hpfull\Z",
     "Space hogs: a file's whole path, opened on purpose under its title: a path, not prose, wraps at the Title "
     "column's width (on one line it pushed the table past its card, round 7)"),
    ("tall", r"^/storage", r"details\.mut\.hp > div\.hpfull\Z",
     "Space hogs: a file's whole path, opened on purpose under its title: a path, not prose, wraps at the Title "
     "column's width (on one line it pushed the table past its card, round 7)"),
]


# --- a minimal websocket client (RFC 6455), enough for the DevTools protocol -----------------------------------------
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONT, OP_TEXT, OP_BIN, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


def ws_accept(key):
    """the Sec-WebSocket-Accept a server must answer to key"""
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()


def encode_frame(opcode, payload, mask=None, fin=True):
    """one frame; a client masks every frame (mask: 4 bytes, random when None)"""
    if isinstance(payload, str):
        payload = payload.encode()
    mask = os.urandom(4) if mask is None else mask
    head = bytes([(0x80 if fin else 0) | opcode])
    n = len(payload)
    if n < 126:
        head += bytes([0x80 | n])
    elif n < 1 << 16:
        head += bytes([0x80 | 126]) + struct.pack("!H", n)
    else:
        head += bytes([0x80 | 127]) + struct.pack("!Q", n)
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def decode_frame(buf):
    """(fin, opcode, payload, bytes used) for the first whole frame in buf, or None while it is incomplete"""
    if len(buf) < 2:
        return None
    fin, opcode = bool(buf[0] & 0x80), buf[0] & 0x0F
    masked, n, i = bool(buf[1] & 0x80), buf[1] & 0x7F, 2
    if n == 126:
        if len(buf) < 4:
            return None
        n, i = struct.unpack("!H", buf[2:4])[0], 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n, i = struct.unpack("!Q", buf[2:10])[0], 10
    mask = b""
    if masked:
        if len(buf) < i + 4:
            return None
        mask, i = buf[i:i + 4], i + 4
    if len(buf) < i + n:
        return None
    data = bytes(buf[i:i + n])
    if masked:
        data = bytes(b ^ mask[j % 4] for j, b in enumerate(data))
    return fin, opcode, data, i + n


class WebSocket:
    """a blocking websocket to ws://127.0.0.1:port/path (the only host this tool talks to)"""

    def __init__(self, url, timeout=60):
        u = urllib.parse.urlparse(url)
        if u.scheme != "ws" or u.hostname != "127.0.0.1":
            raise ValueError("only ws://127.0.0.1 is allowed")
        self.sock = socket.create_connection((u.hostname, u.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {u.path or '/'} HTTP/1.1\r\nHost: 127.0.0.1:{u.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
                          .encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("websocket handshake: connection closed")
            head += chunk
        head, self.buf = head.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise ConnectionError(f"websocket handshake refused: {lines[0]}")
        hdr = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
        if hdr.get("sec-websocket-accept") != ws_accept(key):
            raise ConnectionError("websocket handshake: wrong Sec-WebSocket-Accept")
        self.buf = bytearray(self.buf)

    def send(self, text):
        self.sock.sendall(encode_frame(OP_TEXT, text))

    def recv(self):
        """the next whole text message (continuations joined; pings answered)"""
        parts, first = [], None
        while True:
            fr = decode_frame(self.buf)
            if fr is None:
                chunk = self.sock.recv(1 << 20)
                if not chunk:
                    raise ConnectionError("websocket closed")
                self.buf += chunk
                continue
            fin, op, data, used = fr
            del self.buf[:used]
            if op == OP_PING:
                self.sock.sendall(encode_frame(OP_PONG, data))
                continue
            if op == OP_CLOSE:
                raise ConnectionError("websocket closed by the server")
            if op != OP_CONT:
                first = op
            parts.append(data)
            if fin:
                msg = b"".join(parts)
                return msg.decode() if first == OP_TEXT else msg

    def close(self):
        try:
            self.sock.sendall(encode_frame(OP_CLOSE, b""))
        except OSError:
            pass
        self.sock.close()


# --- DevTools ------------------------------------------------------------------------------------------------------
def chrome_path():
    try:
        sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
        import make  # noqa: F401  the screenshots' Chrome ($CHROME, Chrome or Chromium on the PATH, the macOS app)
        return make.CHROME
    except Exception:  # noqa: BLE001  make.py needs service.py; the path below is the same lookup
        return (os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
                or shutil.which("chromium-browser") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def ci_no_sandbox():
    """True only on GitHub's runner in the layout-browser job (.github/workflows/layout.yml sets
    OPTIMIZEARR_CHROME_NO_SANDBOX=1, GitHub sets GITHUB_ACTIONS=true): its Chrome may refuse to start in its sandbox
    there (owner, 2026-12-19). Never on a machine of yours: both must be set"""
    return os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("OPTIMIZEARR_CHROME_NO_SANDBOX") == "1"


def chrome_argv(chrome, profile):
    """headless Chrome on a private profile: no macOS keychain prompt (a mock keychain, passwords in the profile),
    no background networking, every host name but 127.0.0.1 resolving to nothing, DevTools on a free port.
    --no-sandbox in the CI job only (ci_no_sandbox)"""
    return [chrome, "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu",
            "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--disable-extensions", "--disable-default-apps",
            "--no-pings", "--disable-domain-reliability", "--disable-client-side-phishing-detection",
            "--disable-features=OptimizationHints,MediaRouter,Translate,AutofillServerCommunication",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--remote-debugging-port=0",
            f"--user-data-dir={profile}"] + (["--no-sandbox"] if ci_no_sandbox() else []) + ["about:blank"]


class Chrome:
    """headless Chrome on a private profile, one page target driven over one websocket"""

    def __init__(self, chrome=None):
        self.profile = tempfile.mkdtemp(prefix="optimizearr-layout-chrome-")
        self.proc = subprocess.Popen(chrome_argv(chrome or chrome_path(), self.profile),
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = os.path.join(self.profile, "DevToolsActivePort")
        deadline = time.time() + 30
        while not (os.path.exists(port_file) and len(open(port_file).read().split()) >= 2):
            if time.time() > deadline or self.proc.poll() is not None:
                self.close()
                raise RuntimeError("Chrome did not start (set $CHROME to a Chrome or Chromium)")
            time.sleep(0.1)
        port, path = open(port_file).read().split()[:2]
        self.ws = WebSocket(f"ws://127.0.0.1:{port}{path}")
        self.next_id, self.events = 0, collections.deque()
        target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        # Runtime: console calls and uncaught exceptions; Log: the browser's own errors (CSP reports among them)
        for m in ("Page.enable", "Network.enable", "Runtime.enable", "Log.enable"):
            self.call(m, session=True)

    def call(self, method, params=None, session=False, timeout=120):
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = self.session
        self.ws.send(json.dumps(msg))
        deadline = time.time() + timeout
        while time.time() < deadline:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.next_id:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message')}")
                return m.get("result", {})
            if "method" in m:
                self.events.append(m)
        raise TimeoutError(method)

    def wait_event(self, method, pred=lambda p: True, timeout=60):
        deadline = time.time() + timeout
        while True:
            for e in list(self.events):
                if e["method"] == method and pred(e.get("params", {})):
                    self.events.remove(e)
                    return e["params"]
            if time.time() > deadline:
                raise TimeoutError(method)
            self.ws.sock.settimeout(max(0.1, deadline - time.time()))
            try:
                m = json.loads(self.ws.recv())
            except socket.timeout:
                raise TimeoutError(method)
            finally:
                self.ws.sock.settimeout(60)
            if "method" in m:
                self.events.append(m)

    def viewport(self, width):
        phone = width < 768
        self.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 844 if phone else 900,
                                                         "deviceScaleFactor": 2 if phone else 1, "mobile": phone},
                  session=True)
        self.call("Emulation.setTouchEmulationEnabled", {"enabled": phone}, session=True)
        # the settled layout: the page turns its motion off for reduced motion (a fold eases open with a translate,
        # which makes it a containing block for its popups until the transition ends)
        self.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]},
                  session=True)

    def script(self, on):
        """turn the page's script execution on or off (it stays so across navigations, until turned back)"""
        self.call("Emulation.setScriptExecutionDisabled", {"value": not on}, session=True)

    def settle(self, max_s=SETTLE_MAX_S):
        """after load: wait until document.readyState is complete and, on a page that carries a module script, until
        that script has started (app.mjs puts the js class on <html> after every import has run). Polled from here,
        not with page timers. The last look: {"ready", "script", "js"}"""
        deadline = time.time() + max_s
        while True:
            st = self.evaluate(SETTLE_JS) or {}
            if st.get("ready") == "complete" and (not st.get("script") or st.get("js")):
                return st
            if time.time() > deadline:
                return st
            time.sleep(SETTLE_STEP_S)

    def load(self, url, timeout=90):
        """navigate; (HTTP status or None, error text or None)"""
        self.events.clear()
        r = self.call("Page.navigate", {"url": url}, session=True)
        if r.get("errorText"):
            return None, r["errorText"]
        loader, status = r.get("loaderId"), None
        try:
            self.wait_event("Page.loadEventFired", timeout=timeout)
        except TimeoutError:
            return None, "the page did not finish loading"
        for e in self.events:
            p = e.get("params", {})
            if e["method"] == "Network.responseReceived" and p.get("type") == "Document" and \
                    p.get("loaderId") == loader:
                status = p["response"].get("status")
        return status, None

    def evaluate(self, expr):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True},
                      session=True)
        if "exceptionDetails" in r:
            raise RuntimeError("measure: " + json.dumps(r["exceptionDetails"])[:400])
        return r["result"].get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)


# --- what the page is asked (run by DevTools; the page's CSP doesn't apply) ---------------------------------------------
# where the page stands after load: loaded, carrying a module script, and whether that script has started
SETTLE_JS = (r"""(() => ({ready: document.readyState, script: !!document.querySelector('script[type=module][src]'),"""
             r""" js: document.documentElement.classList.contains('js')}))()""")

# (openAll, noTimers): noTimers measures straight away, with no animation frame or timer to wait on (the script-off
# pass: Chrome may not run either while script execution is off)
MEASURE_JS_SRC = r"""
(async (openAll, noTimers) => {
  await document.fonts.ready;
  const D = document.documentElement, VW = D.clientWidth;
  if (openAll) {
    for (const d of document.querySelectorAll('details:not([open])')) d.open = true;
    // the second look: every row ticked (the bulk bars' ticked state) and the light theme
    for (const b of document.querySelectorAll('input.bsel')) b.checked = true;
    // the page's script counts again: a bar over its limit shows "Keep the first N ticked" (1.1.3, FIX-1)
    document.dispatchEvent(new Event('oa-ticks'));
    D.dataset.theme = 'light';
  }
  // let the page settle: two frames, then every finite animation or transition (folds animate as they open)
  if (!noTimers) {
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const finite = document.getAnimations().filter(a => isFinite(a.effect && a.effect.getComputedTiming().endTime));
    await Promise.race([Promise.all(finite.map(a => a.finished.catch(() => null))),
                        new Promise(r => setTimeout(r, 3000))]);
  }
  const csCache = new Map();
  const cs = el => { let c = csCache.get(el); if (!c) { c = getComputedStyle(el); csCache.set(el, c); } return c; };
  const sel = el => {
    const parts = [];
    while (el && el.nodeType === 1 && el !== D) {
      let s = el.tagName.toLowerCase();
      // the attribute, not el.id: a form with a field named "id" answers el.id with that field
      const id = el.getAttribute('id');
      if (id) { parts.unshift(s + '#' + id); break; }
      const cls = [...el.classList].slice(0, 2);
      if (cls.length) s += '.' + cls.join('.');
      const p = el.parentElement;
      if (p) { const same = [...p.children].filter(c => c.tagName === el.tagName);
               if (same.length > 1) s += ':nth-of-type(' + (same.indexOf(el) + 1) + ')'; }
      parts.unshift(s); el = p;
    }
    return parts.join(' > ');
  };
  // rendered and visible: not display:none, not visibility:hidden, not inside a closed <details> (whose content
  // Chrome keeps laid out under content-visibility: hidden)
  // nor clipped away by an ancestor (the visually hidden pattern: clip: rect(0 0 0 0), a 1px box with overflow hidden)
  const gone = new Map();
  const clippedAway = el => {
    if (!el || el === D) return false;
    if (gone.has(el)) return gone.get(el);
    const c = cs(el);
    let v = (c.clip !== 'auto' && c.position === 'absolute') || (c.clipPath !== 'none' && /inset\(50%|rect\(0/.test(c.clipPath));
    if (!v && c.overflow !== 'visible') { const r = el.getBoundingClientRect(); v = r.width <= 1 || r.height <= 1; }
    v = v || clippedAway(el.parentElement);
    gone.set(el, v); return v;
  };
  const shown = el => el.checkVisibility({visibilityProperty: true}) && !clippedAway(el);
  const words = el => ((el.innerText === undefined ? el.textContent : el.innerText) || '').replace(/\s+/g, ' ').trim();
  const lh = c => { const v = parseFloat(c.lineHeight); return isNaN(v) ? parseFloat(c.fontSize) * 1.2 : v; };
  const textLines = (el, c) => {
    const r = document.createRange(); r.selectNodeContents(el);
    const h = r.getBoundingClientRect().height;
    return Math.round(h / Math.max(1, lh(c)));
  };
  const BLOCKY = new Set(['block', 'table-cell', 'list-item', 'flex', 'grid', 'inline-block', 'flow-root',
                          'inline-flex', 'inline-grid']);
  const out = {vw: VW, sw: D.scrollWidth, title: document.title, squeezed: [], cells: [], overflow: [],
               clipped: [], spill: [], inter: [], links: [], sticky: [], bars: [], cut: [], walls: [],
               midword: [], pills: [], tall: [], scroll: [], level: [], buttons: []};
  const all = document.body ? document.body.querySelectorAll('*') : [];
  const offenders = new Set();
  for (const el of all) {
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1 || !shown(el)) continue;
    const c = cs(el);
    // squeezed: narrow and tall boxes with a lot of text
    if (r.width < 220 && r.height > 50 && BLOCKY.has(c.display)) {
      const t = words(el);
      if (t.length > 40) {
        const cw = el.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight);
        // a table cell's fair share: its row's width over its cell count
        let fair = 0, sib = 0;
        if (c.display === 'table-cell' && el.parentElement) {
          const sibs = [...el.parentElement.children].filter(x => x.tagName === 'TD' || x.tagName === 'TH');
          fair = Math.round(el.parentElement.getBoundingClientRect().width / Math.max(1, sibs.length));
          for (const x of sibs) if (x !== el) sib = Math.max(sib, Math.round(x.getBoundingClientRect().width));
        }
        out.squeezed.push({sel: sel(el), w: Math.round(cw), ow: Math.round(r.width), fair, sib, h: Math.round(r.height),
                           chars: t.length, lines: textLines(el, c), text: t.slice(0, 80)});
      }
    }
    // overflow past the viewport's edges
    if ((r.right > VW + 2 || r.left < -2) && !(r.right <= 0 || r.left >= VW)) offenders.add(el);
    // a table cell whose content runs past its own edge into the next column
    if (c.display === 'table-cell' && c.overflowX === 'visible' && el.scrollWidth > el.clientWidth + 1) {
      const t = words(el);
      if (t) out.spill.push({sel: sel(el), sw: el.scrollWidth, cw: el.clientWidth, text: t.slice(0, 80)});
    }
    // clipped sideways
    if ((c.overflowX === 'hidden' || c.overflowX === 'clip') && el.scrollWidth > el.clientWidth + 8) {
      const t = words(el);
      if (t) out.clipped.push({sel: sel(el), sw: el.scrollWidth, cw: el.clientWidth,
                               ellipsis: c.textOverflow === 'ellipsis', text: t.slice(0, 80)});
    }
  }
  // tables wider than the box that scrolls them sideways (the overflow rule leaves those boxes out): the box, once
  const scrollers = new Set();
  for (const t of document.querySelectorAll('table')) {
    if (!shown(t)) continue;
    for (let a = t.parentElement; a && a !== D && a !== document.body; a = a.parentElement) {
      const ox = cs(a).overflowX;
      if (ox === 'visible') continue;
      if ((ox === 'auto' || ox === 'scroll') && !scrollers.has(a) && a.scrollWidth > a.clientWidth) {
        // the table's own right edge against the box's inner one (with the box scrolled to its start): a box that
        // scrolls for something else is not this table's
        const ar = a.getBoundingClientRect(), tr = t.getBoundingClientRect();
        const inner = ar.left + a.clientLeft + a.clientWidth + a.scrollLeft;
        if (tr.right > inner + 1) {
          scrollers.add(a);
          const th = t.querySelector('tr') || t;
          out.scroll.push({sel: sel(a), sw: Math.round(tr.right - ar.left - a.clientLeft + a.scrollLeft),
                           cw: a.clientWidth, text: words(th).slice(0, 80)});
        }
      }
      break;
    }
  }
  for (const el of offenders) {
    if (el.parentElement && offenders.has(el.parentElement)) continue;
    let clipped = false;
    for (let a = el.parentElement; a && a !== D; a = a.parentElement) {
      const ox = cs(a).overflowX;
      if (ox !== 'visible') { clipped = true; break; }
    }
    if (clipped) continue;
    const r = el.getBoundingClientRect();
    out.overflow.push({sel: sel(el), left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width),
                       text: words(el).slice(0, 60)});
  }
  // sticky table headers: where they sit against their table, with the page scrolled to the top
  if (!openAll) {
    const sx = scrollX, sy = scrollY;
    window.scrollTo(0, 0);
    for (const th of document.querySelectorAll('th')) {
      if (cs(th).position !== 'sticky' || !shown(th)) continue;
      const t = th.closest('table');
      if (!t) continue;
      const gap = Math.round(th.getBoundingClientRect().top - t.getBoundingClientRect().top);
      if (gap > 0) out.sticky.push({sel: sel(th), gap, text: words(th).slice(0, 40)});
    }
    window.scrollTo(sx, sy);
  }
  // sticky bulk bars: sticky, and no box between them and the window that scrolls or hides its overflow
  for (const f of document.querySelectorAll('form.bulk.stick')) {
    if (!shown(f)) continue;
    // a phone's bar sticks only while a row of its section is ticked (unticked it sits at the end of its list), and
    // so does every bar with script on (1.1.0 review A2: html.js); the open pass ticks every row, so the sticky state
    // is still measured, and the script-off pass measures every bar sticky
    const sec = f.closest('section');
    if ((innerWidth <= 760 || D.classList.contains('js')) && !(sec && sec.querySelector('input.bsel:checked'))) continue;
    const pos = cs(f).position;
    let holder = null;
    for (let a = f.parentElement; a && a !== D && a !== document.body; a = a.parentElement) {
      const c = cs(a);
      if (![c.overflowX, c.overflowY].every(v => v === 'visible' || v === 'clip')) { holder = a; break; }
    }
    if (pos !== 'sticky' || holder)
      out.bars.push({sel: sel(f), pos, holder: holder ? sel(holder) : null,
                     ov: holder ? cs(holder).overflowX + '/' + cs(holder).overflowY : ''});
    // one row, one center line: a part of the bar (through a display:contents wrapper too) off the buttons' middle
    const parts = [], take = e => { for (const c of e.children) {
      if (cs(c).display === 'contents') take(c);
      else if (shown(c) && cs(c).position !== 'absolute' && words(c)) parts.push([c, c.getBoundingClientRect()]);
    } };
    take(f);
    const btn = parts.filter(([e]) => e.tagName === 'BUTTON');
    for (const [e, r] of parts) {
      const mate = btn.find(([b, q]) => b !== e && Math.min(q.bottom, r.bottom) - Math.max(q.top, r.top) > 4);
      const off = mate ? Math.round(((r.top + r.bottom) - (mate[1].top + mate[1].bottom)) / 2) : 0;
      if (Math.abs(off) > 2) {
        out.bars.push({sel: sel(f), pos, holder: null, off, text: words(e).slice(0, 60)});
        break;
      }
    }
    // a stuck bar held to a height its own buttons run past: what sticks out is under the phone's bottom menu
    const end = f.getBoundingClientRect().bottom;
    for (const b of cs(f).overflowY === 'visible' ? f.querySelectorAll('button,a.btn,select') : []) {
      const over = b.getBoundingClientRect().bottom - end;
      if (shown(b) && over > 1) {
        out.bars.push({sel: sel(f), pos, holder: null, past: Math.round(over), text: b.textContent.trim().slice(0, 60)});
        break;
      }
    }
  }
  // controls a box that hides its overflow (no scrolling reaches the rest) cuts: the box a reader sees of each
  for (const el of document.querySelectorAll('button,select,textarea,summary,a.btn,input:not([type=hidden])')) {
    if (!shown(el) || parseFloat(cs(el).opacity) === 0) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    let box = [r.left, r.top, r.right, r.bottom];
    for (let a = el.parentElement; a && a !== D && a !== document.body; a = a.parentElement) {
      const c = cs(a);
      // only along an axis that hides: a box that scrolls that way lets a reader reach the rest
      const hx = c.overflowX === 'hidden' || c.overflowX === 'clip', hy = c.overflowY === 'hidden' || c.overflowY === 'clip';
      if (hx || hy) {
        const q = a.getBoundingClientRect();
        box = [hx ? Math.max(box[0], q.left) : box[0], hy ? Math.max(box[1], q.top) : box[1],
               hx ? Math.min(box[2], q.right) : box[2], hy ? Math.min(box[3], q.bottom) : box[3]];
      }
      if (c.position === 'absolute' || c.position === 'fixed') break;
    }
    const w = Math.max(0, box[2] - box[0]), h = Math.max(0, box[3] - box[1]);
    const cutw = Math.round(r.width - w), cuth = Math.round(r.height - h);
    if (cutw > 0 || cuth > 0)
      out.cut.push({sel: sel(el), w: Math.round(r.width), h: Math.round(r.height), cutw, cuth,
                    text: (words(el) || el.getAttribute('aria-label') || '').slice(0, 60)});
  }
  // walls of text: each innermost text block (a block box with its own text and no block box inside that holds
  // text) inside a table row or a card (a section), with its characters and rendered lines. Code, logs and fields
  // are left out: they are text to read as it is, not sentences
  const WALLY = new Set(['block', 'list-item', 'table-cell', 'flow-root', 'table-caption']);
  const ownText = el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  const holdsBlock = el => [...el.querySelectorAll('*')].some(d => {
    const dc = cs(d); return WALLY.has(dc.display) || dc.display === 'flex' || dc.display === 'grid' ||
      dc.display === 'table' ? words(d).length > 0 : false; });
  for (const el of all) {
    const c = cs(el);
    if (!WALLY.has(c.display) || !ownText(el) || !shown(el)) continue;
    if (el.closest('pre,code,textarea,kbd,samp,select,script,style,svg')) continue;
    const box = el.closest('tr,section');
    if (!box) continue;
    if (holdsBlock(el)) continue;
    const t = words(el);
    if (t.length < 120) continue;
    out.walls.push({sel: sel(el), chars: t.length, lines: textLines(el, c), w: Math.round(el.clientWidth),
                    inrow: box.tagName === 'TR', text: t.slice(0, 80)});
  }
  // crowding (review tools): how many lines a set of boxes sits on: boxes that overlap up and down share a line (an
  // inline-block pill beside text sits a few px higher, on the same line)
  const lineCount = rects => {
    const qs = [...rects].filter(q => q.width > 0.5 && q.height > 0.5).sort((a, b) => a.top - b.top);
    let n = 0, bottom = -Infinity;
    for (const q of qs) { if (q.top >= bottom - 2) { n++; bottom = q.bottom; } else bottom = Math.max(bottom, q.bottom); }
    return n;
  };
  const rng = document.createRange();
  // midword: a name-like token (MIDWORD_MIN_TOKEN+ characters with no space, holding a dot, dash or underscore) in a
  // table cell, broken onto two lines where neither side of the break is a space, '.', '-', '_' or '/'
  const NAMEY = /[^\s]{MIDWORD_MIN_TOKEN,}/g;
  for (const td of document.querySelectorAll('td,th')) {
    if (!shown(td)) continue;
    const tw = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n; n = tw.nextNode()) {
      const t = n.textContent;
      // the name-like tokens' spans: a break is looked at only inside one
      const spans = [...t.matchAll(NAMEY)].filter(x => /[._-]/.test(x[0])).map(x => [x.index, x.index + x[0].length]);
      if (!spans.length || !n.parentElement || !shown(n.parentElement)) continue;
      rng.selectNodeContents(n);
      if (lineCount(rng.getClientRects()) < 2) continue;
      let prev = null;
      for (const [s0, s1] of spans) for (let i = s0; i < s1; i++) {
        rng.setStart(n, i); rng.setEnd(n, i + 1);
        const q = [...rng.getClientRects()].find(q => q.width > 0.5 && q.height > 0.5);
        if (!q) continue;                       // collapsed white space has no box
        const top = Math.round(q.top);
        if (prev !== null && prev.i >= s0 && top > prev.top + 1) {
          // the characters on both sides of the break (and any collapsed between): none a space or a separator
          if (!/[\s./_\-\[\](){},:;"']/.test(t.slice(prev.i, i + 1)))
            out.midword.push({sel: sel(td), at: t.slice(Math.max(0, prev.i - 12), prev.i + 1) + ' / ' +
                              t.slice(i, i + 12), text: words(td).slice(0, 80)});
        }
        prev = {top, i};
      }
    }
  }
  // pill: a pill or chip whose words wrap onto a second line
  for (const el of document.querySelectorAll('.pill,.chip')) {
    if (!shown(el)) continue;
    rng.selectNodeContents(el);
    const n = Math.max(lineCount(el.getClientRects()), lineCount(rng.getClientRects()));
    if (n > 1) out.pills.push({sel: sel(el), lines: n, w: Math.round(el.getBoundingClientRect().width),
                               text: words(el).slice(0, 60)});
  }
  // tall: a table cell whose one text block wraps onto many lines (its line boxes, less the ones a <br> starts)
  if (VW >= TALL_MIN_VW) {
    for (const td of document.querySelectorAll('td')) {
      if (!shown(td)) continue;
      const r = td.getBoundingClientRect();
      if (r.height < 60) continue;
      let worst = null;
      for (const el of [td, ...td.querySelectorAll('*')]) {
        const c = cs(el);
        if (!WALLY.has(c.display) || !ownText(el) || !shown(el)) continue;
        if (el.closest('pre,code,textarea,select,svg')) continue;
        if (el.getBoundingClientRect().height < (TALL_MAX_LINES + 0.5) * lh(c)) continue;
        if (holdsBlock(el)) continue;
        rng.selectNodeContents(el);
        const lines = lineCount(rng.getClientRects()) - el.querySelectorAll('br').length;
        if (!worst || lines > worst.lines) worst = {lines, w: Math.round(el.clientWidth), el};
      }
      if (worst && worst.lines > TALL_MAX_LINES)
        out.tall.push({sel: sel(worst.el), cell: sel(td), lines: worst.lines, w: worst.w,
                       cw: Math.round(r.width), text: words(worst.el).slice(0, 80)});
    }
  }
  // level: a row's button beside the row's name; button: a label taller than its button
  const firstWord = el => {                     // the first drawn text in el: its parent element and its first line
    const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n; n = tw.nextNode()) {
      if (!n.textContent.trim() || !n.parentElement || !shown(n.parentElement) ||
          n.parentElement.closest('[aria-hidden=true]')) continue;      // a poster's initials are no name
      rng.selectNodeContents(n);
      const q = [...rng.getClientRects()].find(q => q.width > 0.5 && q.height > 0.5);
      if (q) return {el: n.parentElement, mid: (q.top + q.bottom) / 2};
    }
    return null;
  };
  for (const tr of document.querySelectorAll('tr')) {
    if (cs(tr).display !== 'table-row' || !shown(tr)) continue;
    const fixed = td => {
      if (cs(td).verticalAlign === 'top') return true;
      rng.selectNodeContents(td); return lineCount(rng.getClientRects()) <= 1; };
    let name = null;
    for (const td of tr.children) {
      if (td.tagName !== 'TD' || td.rowSpan > 1 || !fixed(td)) continue;
      const w = firstWord(td);
      if (!w) continue;
      const b = w.el.closest('button,a.btn');
      if (!b) { name = name || w; continue; }
      if (!name) continue;
      const q = b.getBoundingClientRect();
      out.level.push({sel: sel(b), off: Math.round(((q.top + q.bottom) / 2 - name.mid) * 10) / 10,
                      text: words(b).slice(0, 40), name: words(name.el).slice(0, 40)});
    }
  }
  for (const b of document.querySelectorAll('button,a.btn')) {
    if (!shown(b) || !words(b)) continue;
    const q = b.getBoundingClientRect();
    let past = 0;
    const tw = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n; n = tw.nextNode()) {
      if (!n.textContent.trim() || !shown(n.parentElement)) continue;
      rng.selectNodeContents(n);
      for (const t of rng.getClientRects()) if (t.width > 0.5) past = Math.max(past, q.top - t.top, t.bottom - q.bottom);
    }
    if (past > 0) out.buttons.push({sel: sel(b), past: Math.round(past * 10) / 10, h: Math.round(q.height),
                                    text: words(b).slice(0, 60)});
  }
  // table rows where some cell wraps a lot: every cell's width, lines and characters
  for (const tr of document.querySelectorAll('tr')) {
    const cells = [...tr.children].filter(c => c.tagName === 'TD' || c.tagName === 'TH');
    if (cells.length < 2) continue;
    const rw = tr.getBoundingClientRect().width;
    if (rw <= 1) continue;
    const info = cells.map(c => { const s = cs(c);
      return {sel: sel(c), w: Math.round(c.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)),
              lines: textLines(c, s), chars: words(c).length}; });
    if (info.some(i => i.lines >= 5)) out.cells.push({row: sel(tr), rw: Math.round(rw), cells: info});
  }
  // interactive elements: their line boxes, which interactive elements contain them, pinned or not
  if (!openAll) {
    const list = [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,summary')];
    const idx = new Map(list.map((e, i) => [e, i]));
    const pinned = new Map();
    const isPinned = el => {
      if (!el || el === D) return false;
      if (pinned.has(el)) return pinned.get(el);
      const p = cs(el).position;
      const v = p === 'fixed' || p === 'sticky' || isPinned(el.parentElement);
      pinned.set(el, v); return v;
    };
    // the part of an element its clipping ancestors (overflow other than visible) let through: text a Read more
    // clamp cuts off is not on screen, so it overlaps nothing. Only ancestors in the element's normal flow count:
    // an absolute or fixed box on the way may escape them, so the walk stops there (no cut is the strict reading)
    const clipOf = el => {
      let box = null;
      for (let e = el; e && e !== D && e !== document.body; e = e.parentElement) {
        const c = cs(e);
        if (e !== el && (c.overflowX !== 'visible' || c.overflowY !== 'visible')) {
          const r = e.getBoundingClientRect();
          box = box ? [Math.max(box[0], r.left), Math.max(box[1], r.top), Math.min(box[2], r.right),
                       Math.min(box[3], r.bottom)] : [r.left, r.top, r.right, r.bottom];
        }
        if (c.position === 'absolute' || c.position === 'fixed') break;
      }
      return box;
    };
    list.forEach((el, i) => {
      if (!shown(el) || parseFloat(cs(el).opacity) === 0) return;
      // the box a reader sees: padding with no background or border around it only widens the tap area
      const c = cs(el);
      const bare = c.backgroundColor === 'rgba(0, 0, 0, 0)' && c.backgroundImage === 'none' &&
        !parseFloat(c.borderTopWidth) && !parseFloat(c.borderBottomWidth) && !parseFloat(c.borderLeftWidth) &&
        !parseFloat(c.borderRightWidth);
      const pad = k => bare ? parseFloat(c['padding' + k]) || 0 : 0;
      const rs = [...el.getClientRects()].filter(r => r.width > 1 && r.height > 1);
      const cut = clipOf(el);
      const rects = rs.map((r, j) => [Math.round(r.left + (j === 0 ? pad('Left') : 0)), Math.round(r.top + pad('Top')),
                                      Math.round(r.right - (j === rs.length - 1 ? pad('Right') : 0)),
                                      Math.round(r.bottom - pad('Bottom'))])
        .map(b => cut ? [Math.max(b[0], cut[0]), Math.max(b[1], cut[1]), Math.min(b[2], cut[2]), Math.min(b[3], cut[3])]
                      : b)
        .filter(b => b[2] - b[0] > 1 && b[3] - b[1] > 1);
      if (!rects.length) return;
      const anc = [];
      for (let a = el.parentElement; a; a = a.parentElement) if (idx.has(a)) anc.push(idx.get(a));
      out.inter.push({i, sel: sel(el), rects, anc, pinned: isPinned(el)});
    });
    for (const a of document.querySelectorAll('a[href]')) {
      if (a.closest('form[method=post i]')) continue;
      out.links.push(a.href);
    }
  }
  return JSON.stringify(out);
})
"""


# the crowding rules' thresholds go into the script as numbers
MEASURE_JS = (MEASURE_JS_SRC.replace("MIDWORD_MIN_TOKEN", str(MIDWORD_MIN_TOKEN))
              .replace("TALL_MAX_LINES", str(TALL_MAX_LINES)).replace("TALL_MIN_VW", str(TALL_MIN_VW)))


# --- the rules (pure functions over the measurements, so the tests need no browser) -----------------------------------
def _outermost(items):
    """drop items whose selector sits inside another item's selector"""
    sels = sorted({i["sel"] for i in items}, key=len)
    keep = set()
    for s in sels:
        if not any(s.startswith(k + " > ") for k in keep):
            keep.add(s)
    return [i for i in items if i["sel"] in keep]


def rule_squeezed(m):
    out = []
    for b in m.get("squeezed", []):
        if b.get("fair") and b.get("ow", 0) >= SQUEEZE_FAIR_SHARE * b["fair"] and \
                b.get("sib", 0) < SQUEEZE_SIBLING_RATIO * b.get("ow", 0):
            continue                # a cell with its fair share of a crowded row (a side-by-side table on a phone)
        if b["w"] < SQUEEZE_MAX_W and b["chars"] > SQUEEZE_MIN_CHARS and b["lines"] >= SQUEEZE_MIN_LINES:
            out.append(dict(rule="squeezed", sel=b["sel"],
                            detail=f"{b['w']}px wide, {b['chars']} chars on {b['lines']} lines: {b['text']!r}"))
    for row in m.get("cells", []):
        cells, rw = row["cells"], max(1, row["rw"])
        for c in cells:
            if c["chars"] < COLUMN_MIN_CHARS or c["lines"] < COLUMN_MIN_LINES or c["w"] >= COLUMN_MAX_SHARE * rw:
                continue
            wide = [s for s in cells if s is not c and s["w"] >= COLUMN_RATIO * max(1, c["w"])
                    and s["lines"] <= COLUMN_SIBLING_LINES]
            if wide:
                out.append(dict(rule="squeezed", sel=c["sel"],
                                detail=f"{c['w']}px of a {rw}px row, {c['chars']} chars on {c['lines']} lines, "
                                       f"beside {wide[0]['sel'].rsplit(' > ', 1)[-1]} at {wide[0]['w']}px on "
                                       f"{wide[0]['lines']} line(s)"))
    # one finding per element; then only the outermost of a nest
    seen, uniq = set(), []
    for f in out:
        if f["sel"] not in seen:
            seen.add(f["sel"])
            uniq.append(f)
    return _outermost(uniq)


def rule_overflow(m):
    out = []
    vw, sw = m.get("vw", 0), m.get("sw", 0)
    if sw > vw + OVERFLOW_TOL:
        out.append(dict(rule="overflow", sel="html", detail=f"the page scrolls sideways: {sw}px wide in a {vw}px "
                                                            f"viewport"))
    for e in m.get("overflow", []):
        past = max(e["right"] - vw, -e["left"])
        if past > OVERFLOW_TOL:
            out.append(dict(rule="overflow", sel=e["sel"],
                            detail=f"box {e['left']}..{e['right']}px in a {vw}px viewport ({past}px past the edge): "
                                   f"{e['text']!r}"))
    return out


def _hit(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return (w, h) if w >= OVERLAP_MIN and h >= OVERLAP_MIN else None


def rule_overlap(m):
    items = m.get("inter", [])
    boxes = sorted(((r, it) for it in items for r in it["rects"]), key=lambda x: x[0][1])
    active, out, seen = [], [], set()
    for r, it in boxes:
        active = [(r2, it2) for r2, it2 in active if r2[3] > r[1]]
        for r2, it2 in active:
            if it2["i"] == it["i"] or it2["i"] in it["anc"] or it["i"] in it2["anc"]:
                continue
            if it["pinned"] != it2["pinned"]:
                continue
            hit = _hit(r, r2)
            key = tuple(sorted((it["i"], it2["i"])))
            if hit and key not in seen:
                seen.add(key)
                a, b = sorted((it2, it), key=lambda x: x["i"])
                out.append(dict(rule="overlap", sel=a["sel"],
                                detail=f"overlaps {b['sel']} by {hit[0]}x{hit[1]}px"))
        active.append((r, it))
    return out


def rule_clipped(m):
    out = []
    for c in m.get("clipped", []):
        over = c["sw"] - c["cw"]
        if c.get("ellipsis") or over <= CLIP_MIN_PX or over <= CLIP_MIN_SHARE * max(1, c["cw"]):
            continue
        out.append(dict(rule="clipped", sel=c["sel"],
                        detail=f"{c['sw']}px of content in a {c['cw']}px box, {over}px cut off: {c['text']!r}"))
    return _outermost(out)


def rule_http(status, error):
    if error:
        return [dict(rule="http", sel="-", detail=f"did not load: {error}")]
    if status is None:
        return [dict(rule="http", sel="-", detail="no HTTP answer")]
    if status >= HTTP_FAIL:
        return [dict(rule="http", sel="-", detail=f"HTTP {status}")]
    return []


def rule_spill(m):
    out = []
    for c in m.get("spill", []):
        over = c["sw"] - c["cw"]
        if over <= SPILL_MIN_PX:
            continue
        out.append(dict(rule="spill", sel=c["sel"],
                        detail=f"{c['sw']}px of content in a {c['cw']}px cell, {over}px into the next column: "
                               f"{c['text']!r}"))
    return _outermost(out)


def rule_sticky(m):
    out = []
    for c in m.get("sticky", []):
        if c["gap"] <= STICKY_TOL:
            continue
        out.append(dict(rule="sticky", sel=c["sel"],
                        detail=f"a sticky header {c['gap']}px below its table's top with the page at the top (its "
                               f"card scrolls, so it covers rows): {c['text']!r}"))
    seen, uniq = set(), []
    for f in out:                   # one finding per table: its first header cell
        k = f["sel"].rsplit(" > ", 2)[0]
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    return uniq


def rule_bar(m):
    out = []
    for b in m.get("bars", []):
        if b.get("past"):
            out.append(dict(rule="bar", sel=b["sel"], detail=f"its button {b.get('text')!r} runs {b['past']} px past the "
                            "bar's bottom edge, where the phone's bottom menu covers it"))
            continue
        if b.get("off"):
            out.append(dict(rule="bar", sel=b["sel"], detail=f"{b.get('text')!r} sits {abs(b['off'])} px "
                            f"{'above' if b['off'] < 0 else 'below'} the middle of the buttons in its row"))
            continue
        if b.get("pos") != "sticky":
            why = f"it is position: {b.get('pos')}, not sticky"
        else:
            why = f"{b['holder']} ({b['ov']}) holds it: it sticks to that box, not the window"
        out.append(dict(rule="bar", sel=b["sel"], detail=f"a sticky bulk bar that never stays in view: {why}"))
    return out


def rule_cut(m):
    out = []
    for c in m.get("cut", []):
        if max(c["cutw"], c["cuth"]) <= CUT_MIN_PX:
            continue
        out.append(dict(rule="cut", sel=c["sel"],
                        detail=f"a {c['w']}x{c['h']}px control cut by {c['cutw']}px across and {c['cuth']}px down by "
                               f"a box that hides its overflow: {c['text']!r}"))
    return _outermost(out)


def rule_wall(m):
    out = []
    phone = m.get("vw", 0) < WALL_PHONE_W
    for w in m.get("walls", []):
        long_ = w["chars"] > WALL_MAX_CHARS
        tall = not phone and w["lines"] > WALL_MAX_LINES
        if not (long_ or tall):
            continue
        why = " and ".join(x for x in (f"{w['chars']} chars" if long_ else "",
                                       f"{w['lines']} lines" if tall else "") if x)
        out.append(dict(rule="wall", sel=w["sel"],
                        detail=f"a wall of text in a {'table row' if w.get('inrow') else 'card'} ({why}; "
                               f"{w['chars']} chars on {w['lines']} lines, {w['w']}px wide): {w['text']!r}"))
    return out


# --- the page script's errors (pure functions over the DevTools events, so the tests need no browser) -----------------
# a CSP or Trusted Types violation, as Chrome words it in the console or the log
CSP_RX = re.compile(r"Content[- ]Security[- ]Policy|\bRefused to |Trusted ?Types?\b|"
                    r"\bTrusted(?:HTML|Script|ScriptURL)\b|securitypolicyviolation", re.I)
# Network.loadingFailed blockedReason values that are the page's own policy
CSP_BLOCKED = {"csp", "content-type", "coep-frame-resource-needs-coep-header", "corp-not-same-origin"}


def _path(url):
    """the path of url (its own text when it has none, e.g. a data: or an empty one)"""
    try:
        return urllib.parse.urlsplit(url or "").path or (url or "")
    except ValueError:
        return url or ""


def _where(url, line=None):
    """' at /path:line' for a source, '' when there is none"""
    if not url:
        return ""
    return f" at {_path(url)}" + (f":{line + 1}" if isinstance(line, int) else "")


def _remote(o):
    """a console argument (a DevTools RemoteObject) as text"""
    if not isinstance(o, dict):
        return str(o)
    if "value" in o:
        v = o["value"]
        return v if isinstance(v, str) else json.dumps(v)
    return o.get("description") or o.get("unserializableValue") or o.get("type", "")


def _message(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()[:MESSAGE_MAX] or "(no message)"


def script_findings(events):
    """console, csp and module findings for one page from the DevTools events seen since its navigation:
    Runtime.consoleAPICalled (error, assert), Runtime.exceptionThrown, Log.entryAdded (level error), and failed loads
    of the page script's files (Network.loadingFailed, or an HTTP 4xx/5xx answer, for a path under SCRIPT_DIR).
    One finding per rule and message, with how many times it came"""
    urls = {}
    for e in events:
        if e.get("method") == "Network.requestWillBeSent":
            p = e.get("params") or {}
            urls[p.get("requestId")] = (p.get("request") or {}).get("url", "")
    found = collections.OrderedDict()

    def add(rule, text, kind, url=None, line=None):
        msg = _message(text)
        if rule != "csp" and CSP_RX.search(msg):
            rule = "csp"
        k = (rule, msg)
        if k in found:
            found[k]["n"] += 1
        else:
            found[k] = {"rule": rule, "sel": msg, "kind": kind + _where(url, line), "n": 1}

    for e in events:
        m, p = e.get("method"), e.get("params") or {}
        if m == "Runtime.consoleAPICalled":
            kind = p.get("type")
            if kind not in ("error", "assert"):
                continue
            frames = (p.get("stackTrace") or {}).get("callFrames") or [{}]
            add("console", " ".join(_remote(a) for a in p.get("args") or []) or f"console.{kind}()",
                f"console.{kind}", frames[0].get("url"), frames[0].get("lineNumber"))
        elif m == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails") or {}
            desc = (d.get("exception") or {}).get("description") or ""
            # the description's first line is the error itself; the rest is its stack
            text = desc.split("\n", 1)[0] if desc else d.get("text", "")
            frames = (d.get("stackTrace") or {}).get("callFrames") or [{}]
            add("console", text, "uncaught exception", d.get("url") or frames[0].get("url"),
                d.get("lineNumber") if d.get("url") else frames[0].get("lineNumber"))
        elif m == "Log.entryAdded":
            en = p.get("entry") or {}
            if en.get("level") != "error":
                continue
            if en.get("source") == "network":
                # a failed resource: only the page script's own files count (a missing poster, a 404 page don't)
                if _path(en.get("url")).startswith(SCRIPT_DIR):
                    add("module", en.get("text"), "log network", en.get("url"))
                continue
            add("console", en.get("text"), f"log {en.get('source') or 'other'}", en.get("url"), en.get("lineNumber"))
        elif m == "Network.loadingFailed":
            if p.get("canceled"):
                continue                # a navigation away cancels what was still loading (a live stream)
            url = urls.get(p.get("requestId"), "")
            if p.get("blockedReason") in CSP_BLOCKED:
                add("csp", f"blocked ({p['blockedReason']}): {_path(url)}", "network", url)
            elif _path(url).startswith(SCRIPT_DIR):
                add("module", f"{_path(url)} did not load: {p.get('errorText') or 'failed'}", "network", url)
        elif m == "Network.responseReceived":
            r = p.get("response") or {}
            if _path(r.get("url")).startswith(SCRIPT_DIR) and (r.get("status") or 0) >= 400:
                add("module", f"{_path(r.get('url'))} answered HTTP {r['status']}", "network", r.get("url"))
    return [dict(rule=f["rule"], sel=f["sel"],
                 detail=f["kind"] + (f" ({f['n']} times)" if f["n"] > 1 else ""))
            for f in found.values()]


def rule_started(st, script_on=True):
    """a module finding when the page's script did not start (script on) or ran anyway (script off); st is
    Chrome.settle()'s last look"""
    st = st or {}
    if script_on and st.get("script") and not st.get("js"):
        why = ("the page did not finish loading" if st.get("ready") != "complete" else
               "<html> has no js class")
        return [dict(rule="module", sel="the page script did not start",
                     detail=f"{why} {SETTLE_MAX_S:g}s after load: a module failed or app.mjs threw before its end")]
    if not script_on and st.get("js"):
        return [dict(rule="module", sel="the page script ran in the script-off pass",
                     detail="<html> has the js class with script execution off: this pass did not measure the "
                            "page as a reader with JavaScript off sees it")]
    return []


# 1.1.3 (U5-01): a row the page takes off the list must leave the screen. For every list row of <main>: hide it as an
# in-place Hide does (hidden), then as the instant filter does (qk-off), and put it back. Nothing is sent. The answer:
# [{sel, text, how}] for each kind of row still on show, one row per table shape
HIDDEN_JS = r"""
(() => {
  const out = [], seen = new Set();
  for (const el of document.querySelectorAll('main tr, main li')) {
    const table = el.closest('table, ul, ol');
    const kind = el.tagName.toLowerCase() + ' of ' + (table ? table.tagName.toLowerCase() : '') +
                 (table && table.classList.length ? '.' + [...table.classList].join('.') : '');
    if (seen.has(kind) || !el.getClientRects().length) continue;
    const was = el.hidden, off = el.classList.contains('qk-off');
    const say = how => { if (el.getClientRects().length && !seen.has(kind)) {
      seen.add(kind); out.push({sel: kind, how, text: (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 80)});
    } };
    el.hidden = true; say('hidden'); el.hidden = was;
    if (el.tagName === 'TR') { el.classList.add('qk-off'); say('qk-off'); el.classList.toggle('qk-off', off); }
  }
  return out;
})()"""
HIDDEN_WIDTHS = (768,)          # looked at beside each phone width of the run (rule_hidden_rows)


def rule_hidden_rows(rows, width):
    """a row the page hid (Hide in place, the instant filter) that is still on show"""
    return [{"rule": "hidden", "sel": r["sel"], "text": r["text"],
             "detail": f"a row with {r['how']} is still on show at {width} px: Hide and the filter would seem to do "
                       "nothing"} for r in rows or []]


def rule_midword(m):
    """a name-like token broken mid-word in a table cell (one finding per cell)"""
    out, seen = [], set()
    for c in m.get("midword", []):
        if c["sel"] in seen:
            continue
        seen.add(c["sel"])
        out.append(dict(rule="midword", sel=c["sel"],
                        detail=f"a name broken mid-word across two lines ({c['at']!r}): {c['text']!r}"))
    return out


def rule_pill(m):
    out = []
    for p in m.get("pills", []):
        if p["lines"] > 1:
            out.append(dict(rule="pill", sel=p["sel"],
                            detail=f"a pill on {p['lines']} lines ({p['w']}px wide): {p['text']!r}"))
    return _outermost(out)


def rule_tall(m):
    out = []
    if m.get("vw", 0) < TALL_MIN_VW:
        return out
    for c in m.get("tall", []):
        if c["lines"] > TALL_MAX_LINES:
            out.append(dict(rule="tall", sel=c["sel"],
                            detail=f"a table cell's text on {c['lines']} lines ({c['w']}px wide, the cell "
                                   f"{c['cw']}px): {c['text']!r}"))
    return _outermost(out)


def rule_scroll(m):
    """round 7: a table that runs past the card that scrolls it, at desktop widths (a phone's wide tables scroll on
    purpose, and its cards are checked by the other rules)"""
    out = []
    if m.get("vw", 0) < TALL_MIN_VW:
        return out
    for c in m.get("scroll", []):
        over = c["sw"] - c["cw"]
        if over > SCROLL_MIN_PX:
            out.append(dict(rule="scroll", sel=c["sel"],
                            detail=f"a table {c['sw']}px wide in a {c['cw']}px box that scrolls sideways: {over}px "
                                   f"of its columns past the card's edge: {c['text']!r}"))
    return _outermost(out)


def rule_level(m):
    out = []
    for c in m.get("level", []):
        if LEVEL_TOL < abs(c["off"]) <= LEVEL_MAX:
            out.append(dict(rule="level", sel=c["sel"],
                            detail=f"{c['text']!r} sits {abs(c['off'])}px {'above' if c['off'] < 0 else 'below'} its "
                                   f"row's name {c['name']!r}"))
    return out


def rule_button(m):
    return [dict(rule="button", sel=b["sel"],
                 detail=f"its words run {b['past']}px past the edge of a {b['h']}px high button: {b['text']!r}")
            for b in m.get("buttons", []) if b["past"] > BUTTON_TOL]


RULES = (rule_squeezed, rule_overflow, rule_overlap, rule_clipped, rule_spill, rule_sticky, rule_bar, rule_cut,
         rule_wall, rule_midword, rule_pill, rule_tall, rule_scroll, rule_level, rule_button)


def check(m, overlap=True):
    """every finding for one measurement"""
    out = []
    for rule in RULES:
        if rule is rule_overlap and not overlap:
            continue
        out.extend(rule(m))
    return out


def allowed(f, allowlist=None):
    """the allowlist entry's reason when f is intentional, else None"""
    # the selector is matched as it is and without its :nth-of-type() places, so an entry names the structure only
    bare = re.sub(r":nth-of-type\(\d+\)", "", f["sel"])
    entries = ALLOWLIST if allowlist is None else allowlist
    # a tall block is first matched to its own entries, then to wall's: prose already allowed as a wall (fixed help,
    # a job's description) is the same text, and runs long in either measure
    for rules in ((f["rule"],), ("wall",) if f["rule"] == "tall" else ()):
        for rule, page, sel, reason in entries:
            if rule in rules and re.search(page, f["page"]) and (re.search(sel, f["sel"]) or re.search(sel, bare)):
                return reason
    return None


# --- crawling ------------------------------------------------------------------------------------------------------
def page_key(url, origin):
    """path?query for a same-origin GET page worth checking, else (None, why skipped)"""
    u = urllib.parse.urlsplit(url)
    if f"{u.scheme}://{u.netloc}" != origin:
        return None, "other origin"
    path = u.path or "/"
    if SKIP_PATH.search(path):
        return None, "action, download or helper"
    if SKIP_QUERY.search(u.query):
        return None, "download"
    q = urllib.parse.urlencode(sorted(urllib.parse.parse_qsl(u.query, keep_blank_values=True)))
    return (path + ("?" + q if q else "")), None


def shape(key):
    u = urllib.parse.urlsplit(key)
    return u.path + "?" + ",".join(sorted({k for k, _ in urllib.parse.parse_qsl(u.query, keep_blank_values=True)}))


# --- the demo ------------------------------------------------------------------------------------------------------
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Demo:
    """docs/screenshots/make.py of root, serving one variant on a free port, in its own process"""

    def __init__(self, variant, root=ROOT):
        self.port = free_port()
        self.log = tempfile.TemporaryFile()
        self.proc = subprocess.Popen([sys.executable, os.path.join(root, "docs", "screenshots", "make.py"),
                                      str(self.port)] + DEMOS[variant], cwd=root, stdout=self.log,
                                     stderr=subprocess.STDOUT)
        deadline = time.time() + 300
        while True:
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                break
            except OSError:
                if self.proc.poll() is not None or time.time() > deadline:
                    self.log.seek(0)
                    tail = self.log.read().decode(errors="replace")[-2000:]
                    self.close()
                    raise RuntimeError(f"the {variant} demo did not start:\n{tail}")
                time.sleep(0.3)
        self.origin = f"http://127.0.0.1:{self.port}"

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.log.close()


def measure(chrome, url, width, log, script_on=True):
    """findings for one page at one width, and its same-origin links. script_on: the page's script runs (wait for it
    to start, then measure what it added); off: Chrome runs none (Chrome.script(False) before), measured at once"""
    status, error = chrome.load(url)
    found = rule_http(status, error)
    if found:
        return found, [], status
    if status and status >= 400:
        log(f"  note: {url} answered HTTP {status}")
    found = rule_started(chrome.settle() if script_on else chrome.evaluate(SETTLE_JS), script_on)
    args = "" if script_on else ", true"
    m = json.loads(chrome.evaluate(MEASURE_JS + f"(false{args})"))
    found += check(m)
    links = m.get("links", [])
    m2 = json.loads(chrome.evaluate(MEASURE_JS + f"(true{args})"))    # every fold open (no reload: opens are kept)
    have = {(f["rule"], f["sel"]) for f in found}
    found += [dict(f, detail=f["detail"] + " (with every fold open)") for f in check(m2, overlap=False)
              if (f["rule"], f["sel"]) not in have]
    # what the page logged from its navigation to the end of both looks
    found += script_findings(list(chrome.events))
    return found, links, status


def hidden_rows(chrome, width):
    """rule_hidden_rows on the page that is open, at a phone width and at HIDDEN_WIDTHS beside it (the widths the card
    rules change a row's display at), and there rule_level and rule_button too (the narrow columns between a phone and
    a desktop are where a button's words wrap); the viewport goes back to width"""
    if width >= 768:
        return []
    found = []
    try:
        for w in (width, *HIDDEN_WIDTHS):
            if w != width:
                chrome.viewport(w)
            found += [dict(f, width=w) for f in rule_hidden_rows(chrome.evaluate(HIDDEN_JS), w)]
            if w != width:
                m = json.loads(chrome.evaluate(MEASURE_JS + "(false)"))
                found += [dict(f, width=w) for f in rule_level(m) + rule_button(m)]
    finally:
        chrome.viewport(width)
    return found


def confirm_html(lines, third, tick):
    """a confirm card as render_confirm writes it (tests/test_fix113b_phone.py compares the two)"""
    text = "<p class=dlg-does><b>What happens:</b> one made-up line of what this button does, long enough to wrap.</p>"
    return ("<section class='dlg dlg-bad' aria-labelledby=dlg-h><h2 class=dlg-h id=dlg-h>Replace this file?</h2>"
            f"<div class=dlg-b>{text * lines}</div><div class=dlg-f><a class=btn href='/'>Cancel, back to Status</a>"
            + ("<a class='btn dlg-alt' href='/'>Interactive Search instead</a>" if third else "")
            + "<form class=inline method=post action='/'>"
            + ("<label class=tick><input type=checkbox name=understood value=1 required> I understand that this can't be "
               "undone</label> " if tick else "")
            + "<button class=danger>Replace file</button></form></div></section>")


# (name, body lines, a third button, a tick box)
CONFIRM_SHAPES = (("short", 2, False, False), ("short, three buttons and a tick box", 2, True, True),
                  ("long", 40, False, False), ("long, three buttons and a tick box", 40, True, True))
CONFIRM_JS = r"""
(() => {
  const foot = document.querySelector('.dlg > .dlg-f'), out = {vh: innerHeight, foot: 0, stuck: false, looks: []};
  const look = when => {
    for (const el of foot.querySelectorAll('a.btn, button, input[type=checkbox]')) {
      const r = el.getBoundingClientRect(), x = [r.left + 3, r.right - 3], y = [r.top + 3, r.bottom - 3];
      const clear = y.every(b => x.every(a => { const e = document.elementFromPoint(a, b);
                                                 return e && (el.contains(e) || foot.contains(e)); }));
      out.looks.push({when, text: (el.textContent || 'the tick box').trim(), clear});
    }
  };
  scrollTo({top: 0, behavior: 'instant'});
  const r = foot.getBoundingClientRect(), end = foot.parentElement.getBoundingClientRect().bottom;
  out.stuck = getComputedStyle(foot).position === 'sticky' && r.bottom < end - 3;
  out.foot = Math.round(r.height);
  if (out.stuck) look('top');
  scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'});
  look('end');
  return out;
})"""


def rule_confirm(m, name):
    """a confirm card's buttons, as CONFIRM_JS measured them"""
    if not m:
        return []
    out = [dict(rule="confirm", sel="div.dlg-f", detail=f"{name} confirm: {x['text']!r} is covered or off screen with "
                f"the page at its {x['when']}") for x in m["looks"] if not x["clear"]]
    if m["stuck"] and m["foot"] > m["vh"] * CONFIRM_MAX_SHARE:
        out.append(dict(rule="confirm", sel="div.dlg-f", detail=f"{name} confirm: its stuck footer covers {m['foot']} of "
                                                                f"the window's {m['vh']} px"))
    return out


def put_card(chrome, card):
    """the page's content replaced by a confirm card, through DevTools: the page's CSP and Trusted Types stay on"""
    root = chrome.call("DOM.getDocument", session=True)["root"]["nodeId"]
    at = chrome.call("DOM.querySelector", {"nodeId": root, "selector": ".content"}, session=True)["nodeId"]
    chrome.call("DOM.setOuterHTML", {"nodeId": at, "outerHTML": f"<div class=content>{card}</div>"}, session=True)


def confirm_states(chrome, url, widths, script_off=True):
    """rule_confirm on each of CONFIRM_SHAPES, put in the page at url: at every width, then with script off"""
    found = []
    for width, on in [(w, True) for w in widths] + ([(script_off_width(widths), False)] if script_off else []):
        chrome.viewport(width)
        chrome.script(on)
        try:
            for name, *shape_ in CONFIRM_SHAPES:
                chrome.load(url)
                if on:
                    chrome.settle()
                put_card(chrome, confirm_html(*shape_))
                found += [dict(f, width=width, script="on" if on else "off")
                          for f in rule_confirm(chrome.evaluate(CONFIRM_JS + "()"), name)]
        finally:
            chrome.script(True)
    return found


def script_off_width(widths):
    """the one width of the script-off pass: SCRIPT_OFF_WIDTH when it is among widths, else the first"""
    return SCRIPT_OFF_WIDTH if SCRIPT_OFF_WIDTH in widths else widths[0]


def run_demo(chrome, demo, variant, widths, only, max_pages, log, script_off=True):
    """every page at every width with script on (crawled from / unless only), then, with script_off, every one of
    those pages again at script_off_width(widths) with script execution off"""
    findings, skipped, pages = [], collections.Counter(), []
    for width in widths:
        chrome.viewport(width)
        if only or pages:
            todo = list(only or pages)
            for key in todo:
                log(f"[{variant} {width}] {key}")
                for f in measure(chrome, demo.origin + key, width, log)[0]:
                    findings.append(dict(f, demo=variant, page=key, width=width, script="on"))
                findings += [dict(f, demo=variant, page=key, script="on") for f in hidden_rows(chrome, width)]
            continue
        queue, seen, per_shape = collections.deque(["/"]), {"/"}, collections.Counter({shape("/"): 1})
        while queue:
            key = queue.popleft()
            pages.append(key)
            log(f"[{variant} {width}] {key}")
            found, links, _ = measure(chrome, demo.origin + key, width, log)
            for f in found:
                findings.append(dict(f, demo=variant, page=key, width=width, script="on"))
            findings += [dict(f, demo=variant, page=key, script="on") for f in hidden_rows(chrome, width)]
            for link in links:
                k, why = page_key(link, demo.origin)
                if k is None:
                    skipped[why] += 1
                    continue
                if k in seen:
                    continue
                seen.add(k)
                if per_shape[shape(k)] >= PER_SHAPE:
                    skipped[f"more than {PER_SHAPE} of {shape(k)}"] += 1
                    continue
                if len(queue) + len(pages) >= max_pages:
                    skipped[f"past the {max_pages}-page cap"] += 1
                    continue
                per_shape[shape(k)] += 1
                queue.append(k)
    if script_off:
        width = script_off_width(widths)
        chrome.viewport(width)
        chrome.script(False)
        try:
            for key in list(only or pages):
                log(f"[{variant} {width} script off] {key}")
                for f in measure(chrome, demo.origin + key, width, log, script_on=False)[0]:
                    findings.append(dict(f, demo=variant, page=key, width=width, script="off"))
        finally:
            chrome.script(True)
    return findings, skipped, pages


def report(findings, skipped_all, pages_all, seconds, script_off_at=None):
    """the text report; script_off_at: the script-off pass's width (None: that pass was skipped)"""
    lines = []
    bad = [f for f in findings if not f.get("allowed")]
    ok = [f for f in findings if f.get("allowed")]
    for variant, pages in pages_all.items():
        lines.append(f"{variant} demo: {len(pages)} pages")
    lines.append(f"script off: every page again at {script_off_at}px" if script_off_at else
                 "script off: skipped (--no-script-off)")
    for variant, skipped in skipped_all.items():
        for why, n in sorted(skipped.items()):
            lines.append(f"  skipped ({variant}): {n} links, {why}")
    by = collections.defaultdict(list)
    for f in bad:
        by[(f["demo"], f["page"], f["width"], f.get("script", "on"))].append(f)
    for (variant, page, width, script), fs in sorted(by.items(), key=lambda x: x[0]):
        lines.append(f"\n{variant} {page} @ {width}px, script {script}")
        for f in fs:
            lines.append(f"  {f['rule']:9} {f['sel']}\n            {f['detail']}")
    if ok:
        lines.append(f"\n{len(ok)} allowlisted finding(s):")
        for f in ok:
            lines.append(f"  {f['rule']} {f['demo']} {f['page']} @ {f['width']}px, script {f.get('script', 'on')} "
                         f"{f['sel']}: {f['allowed']}")
    lines.append(f"\n{'LAYOUT CHECK FAILED' if bad else 'LAYOUT CHECK PASSED'}: {len(bad)} finding(s), "
                 f"{len(ok)} allowlisted, {sum(len(p) for p in pages_all.values())} pages, {seconds:.0f}s")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", metavar="PATH", help="just these pages (no crawl)")
    ap.add_argument("--width", type=int, action="append", help=f"viewport width (repeatable; default {WIDTHS})")
    ap.add_argument("--demo", choices=sorted(DEMOS), action="append",
                    help=f"which demo (repeatable; default {', '.join(DEFAULT_DEMOS)})")
    ap.add_argument("--max-pages", type=int, default=MAX_PAGES, help="pages per demo (default %(default)s)")
    ap.add_argument("--crawl", action="store_true",
                    help="crawl every demo from /, also the ones checked on a fixed page list "
                         f"({', '.join(DEMO_PAGES)})")
    ap.add_argument("--json", metavar="FILE", help="write the findings as JSON (- for stdout)")
    ap.add_argument("--root", default=ROOT, help="the checkout whose make.py and service.py to run")
    ap.add_argument("--quiet", action="store_true", help="no per-page progress")
    ap.add_argument("--no-script-off", action="store_true",
                    help="skip the script-off pass (a quick local run; the release check runs it)")
    a = ap.parse_args(argv)
    widths, variants = a.width or list(WIDTHS), a.demo or list(DEFAULT_DEMOS)
    only = [p if p.startswith("/") else "/" + p for p in a.only] if a.only else None
    log = (lambda s: None) if a.quiet else (lambda s: print(s, file=sys.stderr, flush=True))
    t0 = time.time()
    findings, skipped_all, pages_all = [], {}, {}
    chrome = Chrome()
    try:
        for variant in variants:
            demo = Demo(variant, os.path.abspath(a.root))
            try:
                pick = only or (None if a.crawl else DEMO_PAGES.get(variant))
                fs, skipped, pages = run_demo(chrome, demo, variant, widths, pick, a.max_pages, log,
                                              script_off=not a.no_script_off)
                if variant == variants[0]:           # one stylesheet for every demo: once is enough
                    log(f"[{variant}] confirm cards")
                    fs += [dict(f, demo=variant, page="/") for f in confirm_states(
                        chrome, demo.origin + "/", widths, not a.no_script_off)]
            finally:
                demo.close()
            findings += fs
            skipped_all[variant], pages_all[variant] = skipped, (pick or pages)
    finally:
        chrome.close()
    for f in findings:
        f["allowed"] = allowed(f)
    text = report(findings, skipped_all, pages_all, time.time() - t0,
                  None if a.no_script_off else script_off_width(widths))
    if a.json:
        data = json.dumps({"findings": findings, "pages": pages_all,
                           "script_off_width": None if a.no_script_off else script_off_width(widths),
                           "skipped": {k: dict(v) for k, v in skipped_all.items()}}, indent=1)
        if a.json == "-":
            print(data)
        else:
            with open(a.json, "w") as fh:
                fh.write(data)
    print(text, file=sys.stderr if a.json == "-" else sys.stdout)
    return 1 if any(not f["allowed"] for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
