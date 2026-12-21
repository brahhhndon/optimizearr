"""Layout and readability: text inside a card fills its card, Integrations and Rules cards on one grid per group,
shared sentences said once, one Save style, examples in empty fields, page words instead of config keys, tables
whose columns line up, Queue cleaning's fields in groups, and the phone cards' labels."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # also for `python3 -m unittest tests.NAME`
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def integ_view(**kw):
    v = {"blocks": {"qbit": {"url": "http://192.168.1.10:8080"}}, "static": True}
    v.update(kw)
    return v


class TextWidth(unittest.TestCase):
    def test_text_in_a_card_fills_it_and_free_text_keeps_its_reading_width(self):
        self.assertIn("main .content section:not(.empty) :is(p,.help,details.hmore){max-width:none}", S.CSS)
        self.assertIn("footer,main .content p:not(.help),section>p{max-width:120ch}", S.CSS)


class IntegrationCards(unittest.TestCase):
    def test_each_group_is_one_grid_with_no_inline_block_cards(self):
        html = S.render_integration_forms(integ_view())
        self.assertEqual(html.count("<div class=igrid>"), 3)            # download clients, media servers, other apps
        self.assertIn("div.igrid{display:grid", S.CSS)
        self.assertIn("div.igrid>details.icard[open]{grid-column:1/-1}", S.CSS)
        self.assertNotIn("details.icard:nth-of-type(2n)", S.CSS)
        self.assertNotIn("details.icard{display:inline-block", S.CSS)
        rules = S.render_integration_forms(integ_view(), rules=True)
        # download rules, files and checks, then keep it fixed (no heading of its own: live review, system-21)
        self.assertEqual(rules.count("<div class='igrid rgrid'>") + rules.count("<div class='igrid rgrid kfgrid'>"), 3)

    def test_a_groups_shared_sentence_is_said_once(self):
        html = S.render_integration_forms(integ_view())
        self.assertEqual(html.count(S._e(S.INTEGRATION_GROUP_WHAT["Media servers"])), 1)
        self.assertEqual(html.count("cross-seed safety"), 1)
        whats = [S.INTEGRATION_WHAT[k] for k in ("transmission", "deluge", "rtorrent", "plex", "jellyfin", "emby")]
        self.assertEqual(len(set(whats)), len(whats))

    def test_the_variable_rule_is_in_the_lead_not_on_every_card(self):
        html = S.render_integration_forms(integ_view())
        # 1.0.6 R3: no name to pick; the lead says once where the secret goes (Save…'s next page)
        self.assertEqual(html.count("paste it on the next page"), 1)

    def test_empty_number_fields_show_their_default(self):
        html = S.render_integration_forms(integ_view())
        # 1.0.5 (owner's call, reversing 6.2): a number's default is its gray placeholder, and not said again
        self.assertIn("name='min_score' value='' size=20 type=number min=0 max=100 placeholder='80 (default)'>"
                      "<span class=fhelp>", html)
        for frag in ("placeholder='24 (default)'", "placeholder='365 (default)'", "placeholder='6 (default)'",
                     "Blank: the first administrator."):
            self.assertIn(frag, html)
        for frag in ("Blank: 80 (the default).", "Blank: 24 (the default).", "Blank: 365 (the default)."):
            self.assertNotIn(frag, html)
        rules = S.render_integration_forms(integ_view(), rules=True)
        self.assertIn("name='efficient_first.second_grace_days' value='' size=20 type=number min=1 max=365 "
                      "placeholder='30 (default)'>", rules)
        self.assertNotIn("Blank: 30 (the default).", rules)

    def test_queue_cleaning_fields_in_three_groups(self):
        rules = S.render_integration_forms(integ_view(blocks={"queue_clean": {}}), rules=True)
        for g in ("When a download counts as stuck", "Private trackers", "What may be removed"):
            self.assertIn(f"<fieldset class=qcg><legend>{g}</legend>", rules)
        self.assertIn(">Stalled <select name='categories.stalled'", rules)        # no "Remove: " under its heading
        self.assertIn("details.icard[open]{padding-bottom:12px}", S.CSS)

    def test_a_prowlarr_tick_box_shows_the_bare_name(self):
        rules = S.render_integration_forms(integ_view(blocks={"queue_clean": {}},
                                                      indexer_names=["NZBVault (Prowlarr)"]), rules=True)
        self.assertIn("value='NZBVault (Prowlarr)'> NZBVault</label>", rules)


class SettingsForms(unittest.TestCase):
    def test_settings_save_buttons_are_green_like_the_cards(self):
        self.assertIn("div.saverow:not(.wnav)>button:not([disabled]):not(.del){background:var(--pri)", S.CSS)

    def test_the_save_note_is_in_the_page_intro_once(self):
        self.assertIn("state/config-backups", S.PAGE_INTRO["Settings"][1])
        self.assertNotIn("the old copy goes to state/config-backups", S.render_connection_form({}))

    def test_a_confirm_keeps_an_apps_small_first_letter(self):
        self.assertIn('else f"{_e(sentence(what))}.")', _testenv.service_source())   # the save's What happens
        self.assertEqual(S.sentence("qBittorrent removed from the config"), "qBittorrent removed from the config")

    def test_static_note_names_the_method_select(self):
        # 1.0.6 V16: the connection type in plain words, its two choices as the select names them
        self.assertIn("connection type is Static (a fixed address per app)", S.CONN_STATIC_WHY)
        self.assertIn("switch it to Local (Unraid appdata folder)", S.CONN_STATIC_WHY)

    def test_schedule_writers_carry_no_pill_inside_their_group(self):
        self.assertEqual(S.schedule_group("plex-addedat"), S.SCHEDULE_WRITERS_GROUP)


class PageWords(unittest.TestCase):
    def test_profile_settings_in_page_words(self):
        self.assertEqual(S.profile_field_words("cutoff"), "Quality cutoff")
        self.assertEqual(S.profile_field_words("upgrade_allowed"), "Upgrades")
        self.assertEqual(S.profile_field_words("torrent_delay"), "Torrent delay")

    def test_leaving_soon_rules_show_no_config_keys(self):
        html = S.ls_rules_section({"radarr": {"watched_more_than_days": 730}})
        self.assertNotIn("<code class=mut>watched_more_than_days</code>", html)
        self.assertNotIn("leaving_soon.libraries", html)

    def test_storage_hogs_words(self):
        self.assertNotIn("“", S.hog_no_action({"lib": "radarr", "item": 1}, {"radarr": {"app": "radarr", "mode": "tiered"}}, {}))


class Fields(unittest.TestCase):
    def test_explain_and_why_not_fields_have_examples(self):
        html = S.render_explain(None, "", "", {"radarr": {}})
        self.assertIn(f"placeholder='{S.EXAMPLE_RELEASE}'", html)


class TablesAndPhones(unittest.TestCase):
    def test_per_group_tables_share_one_column_layout(self):
        self.assertIn("table.lsin,table.tfmt{table-layout:fixed;width:100%}", S.CSS)
        self.assertIn("table.pft{table-layout:fixed;width:100%}", S.CSS)

    def test_filter_button_sits_on_its_selects_line(self):
        self.assertIn("form.filters:has(label>select){align-items:flex-end}", S.CSS)
        self.assertNotIn("form.filters:has(label>select){align-items:center}", S.CSS)

    def test_phone_card_labels_keep_the_headers_capital(self):
        html = S.cardify("<table><tr><th>codec</th><th>size</th></tr><tr><td>x265</td><td>2 GB</td></tr></table>")
        self.assertIn("data-label='Codec'", html)
        self.assertIn("table.cards td.sc{grid-template-columns:5.5em minmax(0,1fr)}", S.CSS)
        self.assertIn("table.cards td.when{display:block}", S.CSS)

    def test_a_note_after_a_button_keeps_the_gap(self):
        self.assertIn(":is(button,a.btn,form.inline)+span.mut{margin-left:4px}", S.CSS)


if __name__ == "__main__":
    unittest.main()
