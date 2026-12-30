"""1.0.4 UX, package P30: Integrations and Rules cards; placeholders everywhere.

6.2 a placeholder is only a format hint or an instruction, never an example that reads as a value (walked over every
Settings tab and wizard step of the big demo and the plain one); 5.18 Prowlarr read from appdata: Details, no key
note, its address folded; 6.F4 the lead uses the fields' own word; 6.F5 number fields say their unit and what they
change; 6.F13 every yes/no field's "default" says on or off; 6.F14 no "below" when nothing is below; 7.F11 torrent
cards in plain words; 7.F12 the Webhooks column says what it shows; 7.22 the Integrations intro; 7.7 the Rules cards
in plain words with Help links (no bare "docs/…" path on any page); 6.17 the queue cleaning card on the label |
field grid.
The placeholder rule covers Settings and the setup wizard, where a field holds something that is saved. A search box
on a tool page (What if, Find a release, Regex test, Leaving Soon's watch list) keeps its "e.g. …" hint on purpose:
nothing typed there is saved, so the hint can't be read as a setting.
Offline: the demo answers every lookup from memory; made-up names only."""
import html as _html
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402
from _csscheck import css_has_rule  # noqa: E402

# a placeholder may only be a format hint or an instruction: nothing a first-time owner could read as filled in
PLACEHOLDER_OK = (re.compile(r"^(paste|type|find|filter) ", re.I),   # an instruction: "paste the key", "type it to save"
                  re.compile(r"^Jump to a page or title\Z"),
                  re.compile(r"^HH:MM\Z"),                            # a time field's format
                  re.compile(r"^comma separated\Z"),                  # a list field's format
                  re.compile(r"^blank: ", re.I),                      # what a blank does, said as such
                  # 1.0.5 (owner's call): a field's default, said as the default ("3 (default)", "English (default)")
                  re.compile(r"^[^\n]{1,40} [(]default[)]\Z"))
WALK_SKIP_TABS = ()
DEMOS = {}


def setUpModule():
    DEMOS["big"] = big_demo()
    DEMOS["plain"] = big_demo(unraid=False, big=False)


def tearDownModule():
    for d in DEMOS.values():
        d.close()


def placeholders(page):
    """(field name, placeholder text) of every input and textarea on a page"""
    out = []
    for m in re.finditer(r"<(?:input|textarea)\b([^>]*)>", page):
        a = m.group(1)
        ph = re.search(r"placeholder=(?:'([^']*)'|\"([^\"]*)\"|([^\s>]+))", a)
        if ph:
            nm = re.search(r"name=(?:'([^']*)'|([^\s>]+))", a)
            out.append(((nm.group(1) or nm.group(2)) if nm else "?",
                        _html.unescape(next(g for g in ph.groups() if g is not None))))
    return out


def walk_paths():
    return ([f"/settings?tab={t}" for t, _l in S.SETTINGS_TABS if t not in WALK_SKIP_TABS]
            + [f"/settings?tab=integrations&open={b}" for b in S.INTEGRATION_ORDER if b not in S.RULE_CARDS]
            + [f"/wizard?step={i}" for i in range(1, len(S.WIZARD_STEPS) + 1)])


class PlaceholderWalk(unittest.TestCase):
    """6.2: every placeholder on every Settings tab and wizard step, on the big demo and the plain one"""

    def test_no_placeholder_reads_as_a_value(self):
        seen, bad = 0, []
        for kind, demo in DEMOS.items():
            for path in walk_paths():
                st, page = get(demo.port, path)
                self.assertEqual(st, 200, (kind, path))
                for name, ph in placeholders(page):
                    seen += 1
                    if not any(rx.search(ph) for rx in PLACEHOLDER_OK):
                        bad.append((kind, path, name, ph))
        self.assertGreater(seen, 20)                     # the walk found fields (time fields, key fields, …)
        self.assertEqual(bad, [])

    def test_the_old_examples_are_lines_under_their_fields(self):
        st, page = get(DEMOS["big"].port, "/settings?tab=integrations")
        self.assertIn("e.g. http://192.168.1.10:8080", page)
        # 1.0.6 R3: the names, in the Advanced fold, are made for the owner
        self.assertIn("Blank: QBIT_USER, made for you when you paste one", page)
        self.assertIn("Blank: PROWLARR_API_KEY, made for you.", page)
        self.assertNotIn("placeholder='Movies", page)
        st, page = get(DEMOS["big"].port, "/settings?tab=schedule")
        self.assertIn("placeholder='5 (default)'", page)                 # 1.0.5: the default in the field, gray
        self.assertNotIn("5 titles a batch, 15 min between batches, no daily limit", page)
        st, page = get(DEMOS["big"].port, "/settings?tab=notifications")
        self.assertIn("Optimizearr makes the name (DISCORD_URL, NTFY_TOKEN, ...)", page)
        st, page = get(DEMOS["plain"].port, "/wizard?step=2")
        self.assertIn("<span class=fhelp>e.g. <bdi class=libn>radarr-4k</bdi></span>", page)                 # Round 26 J5

    def test_general_host_names_are_folded(self):
        h = S.render_config_tab("general", {"allowed_hosts": []}, True)
        self.assertIn("<details class='hmore flat hosts'><summary>Advanced: other web addresses for this page</summary>", h)
        self.assertNotIn("optimizearr.example.lan'", h)                    # not a gray value in the field
        h = S.render_config_tab("general", {"allowed_hosts": ["media.example.lan"]}, True)
        self.assertIn("<details class='hmore flat hosts' open><summary>Advanced: other web addresses for this page (1 set)", h)
        self.assertIn(">media.example.lan</textarea>", h)

    def test_plex_libraries_and_leaving_soon_rows_say_blank_in_words(self):
        card = S._integration_card("plex", {"url": "http://192.168.1.10:32400"}, None, None)
        # only the number fields' defaults (1.0.5), never a gray library name
        self.assertEqual(re.findall(r"placeholder='([^']*)'", card), ["24 (default)", "60 (default)"])
        self.assertIn("No library chosen yet", card)
        v = {"blocks": {"plex": {"url": "http://p:32400"}},
             "ls_libs": [{"instance": "radarr", "app": "radarr", "server": "plex", "own_server": False,
                          "section": "", "watched": None, "never": None, "more": []},
                         {"instance": "sonarr", "app": "sonarr", "server": "plex", "own_server": False,
                          "section": "Series", "watched": 30, "never": 60, "more": []}]}
        h = S.ls_libraries_html(v)
        self.assertNotIn("placeholder=", h)
        self.assertEqual(h.count("Not in Leaving Soon yet."), 1)          # only the blank row

    def test_connection_and_wizard_host_have_no_gray_example(self):
        self.assertNotIn("placeholder=", S.render_connection_form({"method": "local"}))
        self.assertNotIn("placeholder=", S._wiz_host_field({"host": "x"}, {"cfg": {}}))


class Prowlarr(unittest.TestCase):
    """5.18"""

    def test_read_from_appdata_is_details_with_the_address_folded(self):
        card = S._integration_card("prowlarr", None, None, None, local=True)
        self.assertIn("Read from appdata</span>", card)
        self.assertIn("<span class='btn small iact'>Details</span>", card)
        self.assertNotIn(">Set up<", card)
        self.assertIn("<details class='hmore flat'><summary>Use a different address</summary><form", card)
        self.assertNotIn("paste the secret", card.lower())
        self.assertIn("there is nothing to set", card)
        # with an address of its own it is an ordinary card again
        card = S._integration_card("prowlarr", {"url": "http://192.168.1.10:9696"}, None, None, local=True)
        self.assertIn(">Edit<", card)
        self.assertNotIn("Use a different address", card)

    def test_the_big_demo_shows_details(self):
        st, page = get(DEMOS["big"].port, "/settings?tab=integrations")
        card = page[page.index("id='int-prowlarr'"):]
        card = card[:card.index("</details>")]
        self.assertIn(">Details<", card)


class CardWords(unittest.TestCase):
    def test_lead_uses_the_fields_word(self):                   # 6.F4
        h = S.render_integration_forms({"blocks": {}})
        self.assertNotIn("A <b>Name for its …</b> field", h)        # 1.0.6 R3: no name to pick in the lead
        self.assertIn("paste it on the next page", h)
        self.assertNotIn("<b>Variable</b>", h)
        self.assertIn(">Name for its password <input", h)
        self.assertNotIn("Variable field", h)

    def test_number_fields_say_unit_and_what_they_change(self):  # 6.F5
        taut = S._integration_card("tautulli", None, None, None)
        self.assertIn("Recently played: within (days) <input name='recent_days'", taut)
        self.assertIn("Sets the upgrade search's order", _html.unescape(taut))
        for b, srv in (("plex", "Plex"), ("jellyfin", "Jellyfin"), ("emby", "Emby")):
            card = S._integration_card(b, None, None, None)
            self.assertIn(f"Not-in-{srv} check: wait (hours) <input name='min_age_hours'", card)
            self.assertIn("Only that library check uses it.", card)
            self.assertIn("placeholder='24 (default)'", card)          # 1.0.5: the default, gray in the field

    def test_every_yes_no_default_says_on_or_off(self):          # 6.F13
        for b in S.INTEGRATION_ORDER:
            card = S._integration_card(b, None, None, None)
            self.assertNotIn(">default</option>", card, b)
        jf = S._integration_card("jellyfin", None, None, None)
        self.assertIn("<option value=default selected>default (on)</option>", jf)

    def test_no_below_when_nothing_is_below(self):              # 6.F14
        for b in S.DL_CARD_KINDS:
            card = S._integration_card(b, None, None, None, switches={})
            self.assertNotIn(" below", card, b)
            self.assertIn("Once it is saved with an address, a button to turn its torrent buttons on appears", card)
            self.assertNotIn("turn its buttons on below", card)
            set_up = S._integration_card(b, {"url": "http://192.168.1.10:9091"}, None, None, switches={})
            self.assertIn("turn its buttons on below", set_up)
            self.assertIn(f"id='sw-{b}-writes'", set_up)              # and the switch is below

    def test_torrent_cards_in_plain_words(self):                 # 7.F11
        for b in S.DL_CARD_KINDS:
            card = S._integration_card(b, {"url": "http://192.168.1.10:9091"}, None, None)
            self.assertNotIn("output can't hide", card)
            self.assertNotIn("walked for hardlinks", card)
            self.assertNotIn("docs/write-gates.md", card)
            self.assertIn("can't be kept out of the logs", _html.unescape(card))
            self.assertIn("share its disk space (hardlinks)", card)

    def test_webhooks_column_says_what_it_shows(self):           # 7.F12
        hooks = [{"source": "radarr", "label": "Radarr", "set": True, "created": "2026-01-02T03:04:05+00:00",
                  "count": 3}, {"source": "sonarr", "label": "Sonarr", "set": False, "count": 0}]
        h = S.render_webhooks(hooks, True)
        self.assertIn("<th>Secret URL</th>", h)
        self.assertNotIn("<th>URL</th>", h)
        self.assertIn("<span class=ok>made</span>", h)
        self.assertIn("<span class=mut>not made yet</span>", h)

    def test_integrations_intro(self):                           # 7.22
        lead = S.SETTINGS_TAB_LEAD["integrations"]
        self.assertNotIn("on on", lead)
        self.assertNotIn("Saving only reads", lead)
        self.assertIn("Saving a card changes only what is read", lead)

    def test_no_writer_switch_became_a_field(self):              # safety: labels only
        for b, (_t, fields) in S.INTEGRATION_EDITORS.items():
            for key, *_r in fields:
                self.assertNotIn((b, key), S.WRITER_SWITCH_KEYS)


class RulesCards(unittest.TestCase):
    def rules(self, **blocks):
        return S.render_integration_forms({"blocks": blocks or {"queue_clean": {}, "leaving_soon": {}},
                                           "switches": {"queue_clean.remove_from_client": True}}, rules=True)

    def test_rules_in_plain_words_with_help_links(self):         # 7.7
        h = self.rules()
        self.assertNotIn("plan → apply", h)
        self.assertNotIn("Check for edits finds", h)
        self.assertIn(">Efficient first <select name='efficient_first.enabled'", h)
        self.assertIn("href='/help#keep-this-copy-and-efficient'", h)
        self.assertIn("Unmonitor after the grace period <select", h)
        self.assertIn("apply the plan on <a href='/changes'>Changes</a>", h)
        self.assertNotIn("(Removing torrents from the client (with their files): on)", h)
        self.assertNotIn("with their files): ", h)
        ls = S.ls_libraries_html({"blocks": {"plex": {"url": "http://p:32400"}},
                                  "ls_libs": [{"instance": "radarr", "app": "radarr", "server": "plex",
                                               "own_server": False, "section": "", "watched": None,
                                               "never": None, "more": []}]})
        self.assertNotIn("(docs/leaving-soon.md)", ls)
        self.assertIn("<a href='/help#leaving-soon'>Help → Leaving Soon</a>", ls)
        self.assertIn("docs/leaving-soon.md#more-rules' target=_blank rel=noopener>Leaving Soon guide ↗</a>", ls)

    def test_queue_cleaning_on_the_grid_with_short_labels(self):  # 6.17
        h = self.rules(queue_clean={})
        for key, kind, label, _lim in S.INTEGRATION_EDITORS["queue_clean"][1]:
            if kind == "int":
                self.assertLessEqual(len(label), 30, label)
        self.assertIn("(0 = no extra wait)", h)
        self.assertIn("Stalled: idle for (days) <input name='stall_min_days'", h)
        sel = ("details.icard fieldset.qcg>label:has(>input:not([type=checkbox]):not([type=radio])"
               ":not([type=hidden]),>select,>textarea)")
        self.assertTrue(css_has_rule(sel, "grid-template-columns"))
        self.assertTrue(css_has_rule(sel + ">:is(.mut,.fhelp)", "grid-column"))
        self.assertTrue(css_has_rule(sel, "grid-template-columns", media="(max-width:47.5em)"))

    def test_the_big_demo_rules_page(self):
        st, page = get(DEMOS["big"].port, "/settings?tab=rules")
        self.assertEqual(st, 200)
        self.assertNotIn("plan → apply", page)
        self.assertIn("(0 = no extra wait)", page)
        self.assertNotIn(">default</option>", page)



def visible_text(page):
    """a page's text as the owner reads it: no tags or attributes (an href or a title= hover may name a file), and no
    "Config file …" fold (config keys and their guide are allowed there)"""
    page = re.sub(r"<details\b[^>]*>\s*<summary>Config file[^<]*</summary>.*?</details>", " ", page, flags=re.S)
    return _html.unescape(re.sub(r"<[^>]*>", " ", page))


def every_page():
    paths = {p for p, _l in S.NAV_MAIN + S.NAV_END}
    paths |= {p for _g, items in S.NAV_MORE for p, _l in items}
    paths |= {p for _h, _n, tabs in S.HUB_TABS for p, _l in tabs}
    paths |= {f"/settings?tab={t}" for t, _l in S.SETTINGS_TABS if t not in WALK_SKIP_TABS}
    paths |= {f"/settings?tab=rules&open={b}" for b in S.RULE_CARDS} | {"/help"}
    return sorted(paths)


class NoBareDocsPath(unittest.TestCase):
    """7.7: a "docs/…" path is a Help link or a guide link, never plain text an owner can't open"""

    def test_leaving_soon_rules_per_library_links_the_guide(self):
        h = S.ls_rules_section({"radarr": {"watched_days": 30}})
        self.assertNotIn("docs/leaving-soon.md)", h)
        self.assertIn("<a href='/help#leaving-soon'>Help → Leaving Soon</a>", h)
        self.assertIn(f"<a href='{S.REPO_URL}/blob/main/docs/leaving-soon.md#more-rules' target=_blank "
                      "rel=noopener>Leaving Soon guide ↗</a>", h)
        self.assertNotRegex(visible_text(h), r"docs/")

    def test_no_page_shows_a_bare_docs_path(self):
        bad = []
        for kind, demo in DEMOS.items():
            for path in every_page():
                st, page = get(demo.port, path)
                self.assertEqual(st, 200, (kind, path))
                for m in re.finditer(r"docs/\S+", visible_text(page)):
                    bad.append((kind, path, m.group(0)))
        self.assertEqual(bad, [])


class LibrariesTab(unittest.TestCase):
    """6.2 and 7.7 on Settings → Libraries (P29's form, merged after P30): the walks above cover it; these name it"""

    def test_libraries_tab_has_no_gray_example(self):
        bad = [(kind, name, ph) for kind, demo in DEMOS.items()
               for name, ph in placeholders(get(demo.port, "/settings?tab=libraries")[1])
               if not any(rx.search(ph) for rx in PLACEHOLDER_OK)]
        self.assertEqual(bad, [])

    def test_libraries_tab_has_no_bare_docs_path(self):
        bad = [(kind, m.group(0)) for kind, demo in DEMOS.items()
               for m in re.finditer(r"docs/\S+", visible_text(get(demo.port, "/settings?tab=libraries")[1]))]
        self.assertEqual(bad, [])

    def test_examples_are_lines_under_the_field(self):
        for demo in DEMOS.values():
            page = get(demo.port, "/settings?tab=libraries")[1]
            self.assertIn("<span class=fhelp>e.g. <bdi class=libn>radarr-4k</bdi></span>", page)
            self.assertNotIn("placeholder='other names'", page)
            self.assertNotIn("placeholder='http://host:port'", page)


if __name__ == "__main__":
    unittest.main()
