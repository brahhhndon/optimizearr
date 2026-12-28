"""1.1.3 live review, second round, the Apps group: Queue's filter and its removed downloads, Recommended setup's declined
rows, the jump box, every Settings card findable, Leaving Soon's blocker, and four small wordings. Offline fakes and the
big demo. Run: python3 -m unittest discover -s tests -v"""
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import _bigdemo  # noqa: E402
import service as S  # noqa: E402
import test_recommended_setup as RS  # noqa: E402
from _bigdemo import get, text  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = _bigdemo.big_demo()


def tearDownModule():
    DEMO.close()


NOW = datetime.datetime.now().replace(microsecond=0)
AT = NOW.isoformat()


def row(title, cat="stalled", **kw):
    return dict({"title": title, "instance": "radarr", "category": cat, "protocol": "torrent", "queue_id": hash(title) % 9999,
                 "downloadId": title.replace(" ", "").upper()}, **kw)


def rep(**kw):
    out = {"at": AT, "rows": [row("Paper Lantern (2021)"), row("Copper Tide (2019)")], "normal": [
        {"title": "Quiet Orchard (2020)", "instance": "radarr", "protocol": "usenet", "pct": 40},
        {"title": "Glass Meridian", "instance": "sonarr", "protocol": "torrent", "pct": 10}], "delayed": [],
        "grab_loops": [{"title": "Salt Harbor", "instance": "sonarr", "releases": ["Salt.Harbor.S01-GRP"], "count": 3}],
        "qb_only": [{"name": "Lone.Torrent-GRP", "category": "x"}], "arr_only": [], "tracker_errors": []}
    out.update(kw)
    return out


def flt(r, **q):
    return S.filter_queue(r, q)[0]


class QueueFilter(unittest.TestCase):
    """APPS-1: the filter narrows every list, and "nothing matches" is never said above rows"""
    def test_healthy_downloads_take_the_filter(self):
        self.assertEqual([x["title"] for x in flt(rep(), q="orchard")["normal"]], ["Quiet Orchard (2020)"])
        self.assertEqual([x["title"] for x in flt(rep(), lib="sonarr")["normal"]], ["Glass Meridian"])
        self.assertEqual([x["title"] for x in flt(rep(), proto="usenet")["normal"]], ["Quiet Orchard (2020)"])
        self.assertEqual(flt(rep(), kind="stalled")["normal"], [])

    def test_the_other_lists_take_it_or_are_left_out(self):
        f = flt(rep(), q="orchard")
        self.assertEqual((f["grab_loops"], f["qb_only"]), ([], []))
        self.assertEqual(len(flt(rep(), q="harbor")["grab_loops"]), 1)
        self.assertEqual(flt(rep(), lib="radarr")["grab_loops"], [])
        self.assertEqual(flt(rep(), lib="radarr")["qb_only"], [])          # no library is known for those
        self.assertEqual(len(flt(rep(), q="lone")["qb_only"]), 1)
        self.assertEqual(flt(rep())["qb_only"], rep()["qb_only"])          # no filter: every list as it was

    def summary(self, r, **q):
        f = flt(r, **q)
        by = {}
        for x in f["rows"]:
            by.setdefault(x["category"], []).append(x)
        return text(S.queue_summary_html(f, by, None, None, [], q or None))

    def test_the_answer_agrees_with_the_lists(self):
        self.assertNotIn("matches", self.summary(rep(), q="orchard"))
        self.assertIn("1 download", self.summary(rep(), q="orchard"))
        self.assertIn("No download in the queue matches", self.summary(rep(), q="harbor"))
        self.assertIn("listed below", self.summary(rep(), q="harbor"))
        self.assertIn("Nothing matches", self.summary(rep(), q="zzz"))

    def test_page(self):
        st, page = get(DEMO.port, "/queue?q=zzzznothing")
        self.assertEqual(st, 200)
        self.assertIn("Nothing matches", page)
        for gone in ("id=q-", "id='q-", "Removals you might regret", "Downloading normally"):
            self.assertNotIn(gone, page.split("<div class=content", 1)[1], gone)

    def test_reports_follow_the_filter(self):
        bl = {"instances": {"radarr": {"stalled_good_tier": [{"title": "Paper Lantern (2021)"}, {"title": "Other"}]},
                            "sonarr": {"stalled_good_tier": []}}}
        rg = {"removals": 5, "instances": {"radarr": {"rows": [1, 2]}, "sonarr": {"rows": [3]}}}
        good, by_reason, regret = S.filter_queue_reports(bl, rg, {"q": "lantern"})
        self.assertEqual(len(good["instances"]["radarr"]["stalled_good_tier"]), 1)
        self.assertEqual((by_reason, regret), (None, None))
        good, by_reason, regret = S.filter_queue_reports(bl, rg, {"lib": "radarr"})
        self.assertEqual((list(by_reason["instances"]), regret["removals"]), (["radarr"], 2))
        self.assertEqual(S.filter_queue_reports(bl, rg, {}), (bl, bl, rg))


class QueueRemoved(unittest.TestCase):
    """APPS-5: what the check removed isn't counted as stalled"""
    def setUp(self):
        # the demo's helper sets the zone to UTC after this module read the clock: in the evening that was "yesterday"
        global NOW, AT
        NOW = datetime.datetime.now().replace(microsecond=0)
        AT = NOW.isoformat()

    def rows(self):
        return [row("Paper Lantern (2021)", removed=True, act=True, strikes={"count": 6, "limit": 6}),
                row("Copper Tide (2019)", strikes={"count": 2, "limit": 6})]

    def test_headline(self):
        r = rep(rows=self.rows())
        t = text(S.queue_summary_html(r, {"stalled": r["rows"]}, None, None, []))
        self.assertIn("3 downloads", t)
        self.assertIn("1 stalled", t)
        self.assertIn(f"1 was removed at {NOW:%H:%M}.", t)

    def test_nothing_left(self):
        r = rep(rows=self.rows()[:1], normal=[], grab_loops=[], qb_only=[])
        t = text(S.queue_summary_html(r, {"stalled": r["rows"]}, None, None, []))
        self.assertIn("Nothing is left in the queue", t)
        self.assertIn("was removed", t)

    def test_page_mark_counts_too(self):
        r = row("Copper Tide (2019)", queue_id=7)
        self.assertTrue(S.queue_gone(r, {"radarr:7": "removed just now"}))
        self.assertTrue(S.queue_gone(r, {"radarr:7": "taken off the queue just now (the torrent stays)"}))
        self.assertFalse(S.queue_gone(r, {"radarr:7": "grabbed just now"}))

    def test_removed_when_is_in_the_past(self):
        w = S.strike_when(self.rows()[0], None, AT)
        self.assertTrue(w.startswith("removed at "), w)


class SmallWords(unittest.TestCase):
    """APPS-8"""
    def test_hours_never_round_up_to_the_limit(self):
        with open(os.path.join(os.path.dirname(HERE), "arrtool_parts", "queue_clean.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("{math.floor(hours)}/{min_h:g} h", src)
        self.assertNotIn("{hours:.0f}/{min_h:g} h", src)

    def test_regret_says_removals_are_on(self):
        r = {"at": AT, "removals": 0, "instances": {}}
        self.assertNotIn("after its removals are on", text(S.render_removal_regret(r, removing=True)))
        self.assertIn("Its removals are on", text(S.render_removal_regret(r, removing=True)))
        self.assertIn("after its removals are on", text(S.render_removal_regret(r)))

    def test_unblock_is_named_only_when_the_list_is_there(self):
        one = {"at": AT, "instances": {"radarr": {"total": 1, "reasons": {"stalled": 1}, "stalled_good_tier": []}}}
        self.assertNotIn("Good releases blocklisted", text(S.render_blocklist_report(one)))
        one["instances"]["radarr"]["stalled_good_tier"] = [{"title": "Paper Lantern (2021)"}]
        self.assertIn("Good releases blocklisted", text(S.render_blocklist_report(one)))

    def test_an_app_name_keeps_its_capital(self):
        self.assertEqual(S.after_colon("Radarr/Sonarr checks a torrent"), "Radarr/Sonarr checks a torrent")
        self.assertEqual(S.after_colon("Prowlarr stops"), "Prowlarr stops")
        self.assertEqual(S.after_colon("When two indexers"), "when two indexers")


class Declined(unittest.TestCase):
    """APPS-2: only a ticked row that was unticked is declined; a folded list offers one again"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = RS.Svc(self.tmp)

    def page(self):
        led, _ = S.decisions_read(self.tmp)
        return S.render_recommended(S.recommendations(self.svc), led, now=RS.NOW)

    def test_a_row_that_starts_unticked_is_not_sent_as_shown(self):
        recs = [r for r in S.recommendations(self.svc) if r["kind"] != "link" and not r.get("custom")]
        off = [recs[0]]
        off[0]["ticked"] = False                                          # a preference, or one set back since
        page = S.render_recommended(recs, S.decisions_read(self.tmp)[0], now=RS.NOW)
        for r in recs:
            shown = f"name=shown value='{r['id']}'"
            (self.assertIn if r["ticked"] else self.assertNotIn)(shown, page)
        for r in off:
            self.assertIn(f"name=quiet value='{r['id']}'", page)

    def test_offer_again(self):
        self.assertNotIn("rec-declined", self.page())
        rid = "apps:mm-propers"
        tick, dec, _ = S.recommend_pick(self.svc, [], [rid])
        S.recommend_apply(self.svc, tick, dec)
        page = self.page()
        self.assertIn("id='rec-declined'", page)
        self.assertNotIn(f"name=rec value='{rid}'", page)
        S.decisions_reoffer(self.tmp, rid, RS.NOW)
        page = self.page()
        self.assertNotIn("rec-declined", page)
        self.assertIn(f"name=rec value='{rid}'", page)
        self.assertEqual(S.decisions_recent(self.tmp)[0]["state"], "offered")
        with self.assertRaises(ValueError):
            S.decisions_reoffer(self.tmp, rid, RS.NOW)                    # not declined now: nothing to take out
        with self.assertRaises(ValueError):
            S.decisions_reoffer(self.tmp, "x\n", RS.NOW)

    def test_only_a_declined_row_can_go(self):
        S.decisions_record(self.tmp, [{"id": "apps:mm-propers", "state": "custom", "fp": "a", "what": "x"}], RS.NOW)
        with self.assertRaises(ValueError):
            S.decisions_reoffer(self.tmp, "apps:mm-propers", RS.NOW)
        with open(os.path.join(self.tmp, S.DECISIONS_FILE), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaises(ValueError):
            S.decisions_reoffer(self.tmp, "apps:mm-propers", RS.NOW)      # unreadable: never written over
        with open(os.path.join(self.tmp, S.DECISIONS_FILE), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{not json")


class JumpBox(unittest.TestCase):
    """APPS-3: the rule itself is unit-tested in dev/js/test/power-jump.test.mjs; here, that Enter and typing use it"""
    def test_script(self):
        with open(os.path.join(os.path.dirname(HERE), "ui", "js", "lib", "power-jump.mjs"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("enterOpens(active, drawnFor, box.value)", js)
        self.assertRegex(js, r'addEventListener\("input", \(\) => \{\s+clearTimeout\(timer\);\s+asked \+= 1;')


# folds and headings that are no place of their own: help, more of the same card, one row's own details
GENERIC = re.compile(
    r"\?? ?help|\?|More\b.*|Advanced: (?:a name of your own|the variable).*|Found · use a different address|Use a different address"
    r"|\+ add a profile name|As config \(JSON\)|What do these types do\?|Config file.*|\d+ more rules in the config file"
    r"|Dry run: .*|Add another.*|Libraries .* can't list.*|.*'s libraries|How does it log in\?|How each setting was mapped.*"
    r"|Couldn't map.*|Dropped while reading.*|What .* file maps to|\d+ Radarr and Sonarr keys.*|Report only (?:on|off).*"
    r"|Which libraries \(optional\)|When a download counts as stuck|What may be removed|Type the libraries.*|.* · Change|Show what .*", re.S)
SCHEDULE_FOLDS = re.compile(r"(?:Core checks|Writers|Media server|Downloads|Needs an app first|Library reports|.* reports|.* checks|.*jobs)\b.*", re.S | re.I)


class _Heads(HTMLParser):
    VOID = "input br hr img meta link col wbr area base source track embed param".split()

    def __init__(self):
        super().__init__()
        self.open, self.got, self.cap = [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.VOID:
            return
        self.open.append((tag, a.get("id")))
        if tag in ("h2", "h3", "legend", "summary") and "igrp" not in (a.get("class") or ""):
            self.cap = [tag, [], [i for _t, i in self.open if i], len(self.open)]
        elif self.cap is not None and tag in ("span", "a", "div", "p"):
            self.cap[1].append("\0")                                       # the name ends where its state pill starts

    def handle_endtag(self, tag):
        while self.open:
            t, _i = self.open.pop()
            if t == tag:
                break
        if self.cap and tag == self.cap[0]:
            self.got.append((tag, "".join(self.cap[1]), self.cap[2]))
            self.cap = None

    def handle_data(self, data):
        if self.cap:
            self.cap[1].append(data)


# 1.2.10 (X4-1): fields that aren't looked for by their label, each with its reason: (tab or None for any, the label, why)
NOT_BY_NAME = [(t, re.compile(rx, re.I), why) for t, rx, why in (
    (None, r"Name for its .*|.*\bvariable\b.*", "a variable's name: every app card has them"),
    (None, r"(?:An? )?(?:address|url|.* address)\b.*", "an address: every app card has one"),
    (None, r".*\b(?:password|token|key|user name|login)\b.*", "a secret or a login: the card's own name finds it"),
    ("integrations", r".* · no Radarr or Sonarr folder in it.*", "one tick for each Plex library, by the library's name"),
    ("notifications", r"Type", "a part of a target: Notification targets"),
    ("general", r"Check it, reading|This server has none", "an answer to a safety check: Safety checks finds its card"),
    ("libraries", r".*", "named after a library, a style or a folder: Settings › Libraries is one table"),
    ("import", r".*", "the import's own form"),
    ("keys", r".*", "key fields, each named after its app"),
    ("login", r".*", "the login's own forms: each card is found by its name"),
    ("schedule", r"(?:on|off|at|every|cron|unit|min|hours?|minutes?|days?|weekly|daily|apply|remove|custom|.*: score under|.*: hold files with (?:hdr|lossless sound)|time zone|quiet hours|"
                 r"searches a day)", "a row's time parts, or a word the pace card has already"),
)]


class _Labels(HTMLParser):
    """the words of each label that holds a field, up to its help or its first line break"""
    def __init__(self):
        super().__init__()
        self.got, self.lab, self.skip = [], None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "label":
            self.lab, self.skip = {"t": [], "field": False, "end": False}, []
        elif self.lab is not None:
            if tag in ("input", "select", "textarea"):
                self.lab["field"] = self.lab["field"] or a.get("type") != "hidden"
            if tag == "br" and "".join(self.lab["t"]).strip():
                self.lab["end"] = True
            if tag in ("select", "textarea", "details") or tag == "span" and {"fhelp", "sr", "pill"} & set((a.get("class") or "").split()):
                self.skip.append(tag)
            elif self.skip and tag == self.skip[-1]:
                self.skip.append(tag)

    def handle_endtag(self, tag):
        if self.skip and tag == self.skip[-1]:
            self.skip.pop()
        elif tag == "label" and self.lab is not None:
            if self.lab["field"]:
                self.got.append(" ".join("".join(self.lab["t"]).split()))
            self.lab = None

    def handle_data(self, data):
        if self.lab is not None and not self.skip and not self.lab["end"]:
            self.lab["t"].append(data)


def typed(label):
    """a label as someone types it: up to its bracket, whole words, no more than the box takes"""
    t = re.sub(r"\s+\(.*", "", label).strip(" .:")
    return t if len(t) <= 60 else t[:61].rsplit(" ", 1)[0]


class Findable(unittest.TestCase):
    """APPS-4: every Settings card and named fold is found by typing its name"""
    def test_every_card_of_every_tab(self):
        missing, seen = [], 0
        for tab, _t in S.SETTINGS_TABS:
            st, page = get(DEMO.port, f"/settings?tab={tab}")
            self.assertEqual(st, 200, tab)
            p = _Heads()
            p.feed(page[page.index("<div class=content"):])
            for _tag, raw, ids in p.got:
                name = next((" ".join(x.split()) for x in raw.split("\0") if x.strip()), "")
                name = re.sub(r"\s*\(\d[^)]*\)\Z", "", name).strip()
                if not name or GENERIC.fullmatch(name) or tab == "schedule" and (
                        SCHEDULE_FOLDS.fullmatch(name) or any(i.startswith("job-") for i in ids)):
                    continue
                seen += 1
                hits = S.jump_match(name[:60], 20)
                # the time zone card is the same one on two tabs
                if not any(u.startswith(f"/settings?tab={tab}") or "tz" in ids and u.endswith("#tz") for _n, u in hits):
                    missing.append((tab, name, ids[-1:]))
        self.assertGreater(seen, 40)
        self.assertEqual(missing, [], "add the card to JUMP_SETTINGS (05_nav_style_script.py)")

    def test_every_field_of_every_tab(self):
        """1.2.10 (X4-1): a setting is found by its own name, on the tab it is on"""
        missing, seen, drawn = [], 0, {}
        for tab, _t in S.SETTINGS_TABS:
            p = _Labels()
            p.feed(get(DEMO.port, f"/settings?tab={tab}")[1])
            drawn[tab] = p.got
            for label in dict.fromkeys(p.got):
                name = typed(label)
                if not name or any(t in (None, tab) and rx.fullmatch(name) for t, rx, _why in NOT_BY_NAME):
                    continue
                seen += 1
                if not any(u.startswith(f"/settings?tab={tab}") for _n, u in S.jump_match(name, 50)):
                    missing.append((tab, label))
        self.assertGreater(seen, 60)
        self.assertGreater(sum(len(set(x)) for x in drawn.values()), 150)
        self.assertEqual(missing, [], "add the label to JUMP_FIELDS (05_nav_style_script.py)")
        for u, labels in S.JUMP_FIELDS.items():                    # and no name of a field that was renamed or taken away
            tab = re.search(r"tab=(\w+)", u).group(1)
            for label in labels:
                self.assertTrue(any(x.startswith(label) for x in drawn[tab]), (tab, label))

    def test_every_field_anchor_is_on_its_tab_once(self):
        """1.2.10 (X4-1)"""
        pages, n = {}, 0
        for u, fields in S.jump_fields():
            tab = re.search(r"tab=(\w+)", u).group(1)
            pages[tab] = pages.get(tab) or get(DEMO.port, f"/settings?tab={tab}")[1]
            for anchor, _label in fields:
                if anchor:
                    n += 1
                    self.assertEqual(len(re.findall(rf"\bid=['\"]?{re.escape(anchor)}(?=['\"\s>])", pages[tab])), 1, anchor)
        self.assertGreater(n, 30)

    def test_strikes_set_for_each_kind_of_problem_have_their_place_too(self):
        """1.2.10 (X4-1): that card shows a line of text where the field would be"""
        for strikes in (3, {"default": 3, "stalled": 5}):
            h = S._integration_card("queue_clean", {"strikes": strikes}, None, None)
            self.assertEqual(h.count("id='queue_clean-strikes'"), 1, strikes)
        self.assertIn("set for each kind of problem in the config file (default 3, stalled 5)", h)

    def test_every_card_list_joins_on_its_own(self):
        hrefs = {h for _l, h, _w in S.jump_index()["p"]}
        for _g, blocks in S.INTEGRATION_GROUPS:
            for b in blocks:
                self.assertTrue(any(h.endswith(f"&open={b}#int-{b}") for h in hrefs), b)
        for b in S.RULES_PAGE_CARDS + (S.KEEP_FIXED_CARD,):
            self.assertTrue(any(f"&open={b}#" in h for h in hrefs), b)

    def test_generated_places_exist(self):
        pages = {}
        for _t, href, _w in S.jump_cards():
            tab, frag = re.search(r"tab=(\w+)", href).group(1), href.split("#")[1]
            pages[tab] = pages.get(tab) or get(DEMO.port, f"/settings?tab={tab}")[1]
            self.assertRegex(pages[tab], rf"\bid=['\"]?{re.escape(frag)}\b", href)

    def test_words_people_type(self):
        for q, frag in (("theme", "#theme"), ("telegram", "#notify-targets"), ("quiet hours", "#when-how"),
                        ("private trackers", "#queue_clean-keep_in_client_indexers"), ("password", "#password")):
            self.assertTrue(any(u.endswith(frag) for _n, u in S.jump_match(q)), q)
        self.assertEqual(S.jump_match("paper lantern"), [])
        self.assertEqual(S.jump_match("..."), [])

    def test_find_lists_them_above_the_titles(self):
        page = get(DEMO.port, "/find?q=theme")[1]
        self.assertIn("<h2>Pages and settings</h2>", page)
        self.assertLess(page.index("<h2>Pages and settings</h2>"), page.index("<h2>Looking for a title?</h2>"))
        self.assertIn("href='/settings?tab=general#theme'", page)
        self.assertNotIn("<h2>Pages and settings</h2>", get(DEMO.port, "/find?q=zzzznothing")[1])


class LeavingSoonBlocked(unittest.TestCase):
    """APPS-6: what stops Leaving Soon from being turned on comes first"""
    CFG = {"instances": {"movies": {"app": "radarr", "mode": "tiered"}, "kids": {"app": "radarr", "mode": "protect"}},
           "plex": {"url": "http://plex:32400", "sections": ["Films"]},
           "leaving_soon": {"libraries": {"movies": {"section": "Films"}, "old<b>": {"section": "Films"},
                                          "kids": {"section": "Kids"}}}}

    def off(self, **kw):
        return S.ls_off_steps(dict({"libraries": ["movies"], "auth": True}, **kw))

    def test_blocker_first_and_no_button(self):
        stray, ro = S.ls_blocking_libraries(self.CFG)
        self.assertEqual((stray, ro), (["old<b>"], ["kids"]))
        h = self.off(stray=stray, read_only_rules=ro)
        self.assertLess(h.index("id=ls-blocked"), h.index("<ol"))
        self.assertIn("old&lt;b&gt;", h)
        self.assertIn("#ls-libraries", h)
        self.assertNotIn("Turn Leaving Soon on…</button>", h)
        self.assertIn("Turn Leaving Soon on…</button>", self.off())
        self.assertNotIn("ls-blocked", self.off())

    def test_the_config_check_agrees(self):
        cfg = json.loads(json.dumps(self.CFG))
        cfg["leaving_soon"]["enabled"] = True
        errs = " ".join(S.arrtool.leaving_soon_conf_errors(cfg))
        for n in sum(S.ls_blocking_libraries(cfg), []):
            self.assertIn(repr(n), errs)

    def test_the_plex_card_leaves_them_out(self):
        self.assertEqual(
            S.ms_ls_used(self.CFG, "plex", leave_out=S.ls_stray_libraries(self.CFG))["films"], ["movies"])
        self.assertIn("old<b>", S.ms_ls_used(self.CFG, "plex")["films"])           # a save's check still counts it


if __name__ == "__main__":
    unittest.main()
