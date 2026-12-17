"""1.0.6 fix pass 2 (visual review 2, S1-S20): the key-paste confirm's layout and words, the digest preview's
bullets, plain words where file names and config keys were, the ladder's own names on Ranks and What if, the staged
place on Legacy labels, and the smaller layout and wording fixes. Offline: the test config (made-up names)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402

TIERS = os.path.join(os.path.dirname(HERE), "data", "tiers.json")
with open(os.path.join(os.path.dirname(HERE), "service.py"), encoding="utf-8") as _fh:
    SRC = _fh.read()            # the file itself (not inspect, whose line cache can be stale in a full run)


def ladder(lib="radarr"):
    return S.legacy_ladder(T.Model(data_path=TIERS, config_path=I.CONFIG), lib)


class PasteConfirm(unittest.TestCase):
    """S1, S13: the fields first, then Cancel and the button on one row; the words name Settings → Keys as a link"""

    def test_s1_fields_before_cancel_and_button(self):
        self.assertIn(".dlg-f:has(>form>fieldset.paste)>form{display:contents}", S.CSS)
        self.assertIn(".dlg-f:has(>form>fieldset.paste)>form>fieldset.paste{order:-1}", S.CSS)
        self.assertIn(".dlg-f:has(>form>fieldset.paste)>form>button{margin-left:auto}", S.CSS)

    def test_s13_keys_link_and_no_card_for_a_target(self):
        app = [{"label": "Bazarr API key", "field": "api_key_env", "kind": "bazarr", "app": "bazarr",
                "saved": False, "optional": False}]
        h = S.paste_fields_html(app)
        self.assertIn("later on its card or on <a href='/settings?tab=keys'>Settings → Keys</a>.", h)
        tgt = [{"label": "ntfy topic URL", "field": "url_env", "kind": "notify", "saved": False, "optional": False}]
        h = S.paste_fields_html(tgt)
        self.assertIn("paste it later on <a href='/settings?tab=keys'>Settings → Keys</a>.", h)
        self.assertNotIn("its card", h)

    def test_s13_name_made_says_will_be(self):
        h = S.made_name_words("Bazarr: Variable with its API key: not set → BAZARR_API_KEY")
        self.assertIn("API key: <span title='BAZARR_API_KEY'>will be kept under a name made for it</span>", h)

    def test_s13_roll_back_is_a_link_on_the_target_confirms(self):
        src = SRC
        self.assertNotIn('"Notifications</a>. Config backups → Roll back… works too."', src)
        self.assertIn('f"Notifications</a>. {CONFIG_BACKUPS_LINK} → Roll back… works too."', src)


class DigestPreview(unittest.TestCase):
    def test_s2_bullets_from_the_titles_list(self):
        body = "Still open: Tags, import lists and new seasons failed\n- one"
        out = S.preview_body_lines(body, ["Tags, import lists and new seasons failed"])
        self.assertEqual(out, "Still open:\n  · Tags, import lists and new seasons failed\n- one")
        h = S.render_notify_preview({"digest": {"title": "t", "body": body,
                                                "open": ["Tags, import lists and new seasons failed"]}})
        self.assertEqual(h.count("  · "), 1)


class Notes(unittest.TestCase):
    def test_s3_staged_note_is_a_note(self):
        h = S.staged_note_html("rules", 2)
        self.assertTrue(h.startswith("<section class=note id=staged-save>"))
        self.assertIn("section.note{", S.CSS)


class AdvancedFold(unittest.TestCase):
    def test_s4_fold_labels_on_the_form_grid(self):
        self.assertIn("form>details.lgadv>label:has(", S.CSS)
        m = re.search(r"form>details\.lgadv>label:has\([^{]*\{display:grid;grid-template-columns:var\(--lw,220px\)",
                      S.CSS)
        self.assertTrue(m)


class LadderNames(unittest.TestCase):
    """S5: the ladder's own names everywhere; a score that isn't a ladder row says so"""

    def test_s5_names(self):
        d = T.Model(data_path=TIERS, config_path=I.CONFIG).d
        self.assertEqual(S.rank_level_name(d, "prof"), "x265 Prof")
        self.assertEqual(S.rank_level_name(d, "midweb"), "x265 Tier 7 WEB (PiRaTeS, Sartre)")
        self.assertEqual(S.rank_level_name(d, "t2"), "x264 Tier 2")
        self.assertEqual(S.rank_level_name(d, "large264"), "Large x264 files (a size rule for files you own)")
        self.assertEqual(S.rank_level_name(d, "large264"), S.LARGE264_LEVEL_NAME)
        names = [lv["name"] for lv in ladder()["levels"]]
        self.assertIn("x265 Tier 7 (all three rows)", names)
        self.assertNotIn("Tier 7", names)
        self.assertFalse([n for n in names if n.startswith("Tier ")])

    def test_s5_what_if_note(self):
        h = S.whatif_form(["prof", "t1"], by_lib=[("radarr", ["prof", "t1"])])
        self.assertNotIn("trusted HEVC, HONE not-WEB-DL", h)
        self.assertIn("x265 Tier 7 (HEVC by trusted WEB/x264 groups) can't be picked here", h)
        self.assertIn("rows on the ladder (Large x264 files, a size rule for files you own;", h)


class StagedPlace(CH.Base):
    def test_s6_where_it_sits_after_staging(self):
        self.svc.stage_legacy("legacy264", "radarr", "above:mid")
        v = self.svc.legacy_view("radarr")
        row = next(r for r in v["labels"] if r["key"] == "legacy264")
        self.assertTrue(row["where"].startswith("staged: will sit above x265 Tier 7 (all three rows)"), row["where"])
        self.assertTrue(row["where"].endswith("once applied"))


class PlainWords(unittest.TestCase):
    """S7: no file names or config keys in running text; the exact names in title="""

    def test_s7_keys_tab_and_unused_keys(self):
        h = S.render_unused_keys([{"env": "OLD_KEY", "saved": None}])
        self.assertNotIn("No setting names these variables", h)
        self.assertNotIn("out of secrets.json", h)
        self.assertIn("title='secrets.json, next to the config file'", h)
        self.assertIn(">Saved as</th>", h)

    def test_s7_config_backups(self):
        h = S.render_config_backups([])
        self.assertNotIn("<code>instances.json</code>", h)
        self.assertNotIn("secrets.json is never", h)
        self.assertIn("title='instances.json, kept in state/config-backups'", h)

    def test_s7_writer_parts_and_transmission(self):
        p = S.writer_setup_parts({"qbit_writes": {"mover_pause": {"enabled": False}}})
        self.assertNotIn("<code>", p["mover-pause"][1][1])
        self.assertIn("title='qbit_writes.mover_pause.enabled'", p["mover-pause"][1][1])
        self.assertNotIn("settings.json", S.KEY_LOGIN_WHERE["transmission"])
        self.assertNotIn("qbit_writes", S.JOB_NOTES["mover-pause"] + S.JOB_NOTES["space-pause"])


class Layout(unittest.TestCase):
    def test_s8_phone_pill_not_indented(self):
        self.assertIn("details.icard>summary .pill{order:2;margin-left:0}", S.CSS)
        self.assertNotIn("details.icard>summary .pill{order:2;margin-left:20px}", S.CSS)

    def test_s14_pace_box_full_width_and_phone_labels_above(self):
        self.assertNotIn("max-width:900px;padding:10px 14px", S.CSS)
        self.assertIn("div.pacegrid label{display:flex;flex-direction:column-reverse", S.CSS)

    def test_s15_address_no_mid_url_breaks_on_desktop(self):
        self.assertIn("td.laddr code{white-space:nowrap", S.CSS)
        self.assertIn("td.laddr>details>summary{white-space:nowrap}", S.CSS)

    def test_s16_raw_json_chevron(self):
        self.assertIn("details.pfold>summary::before{flex:none;translate:0 calc(.75em - 4px)}", S.CSS)

    def test_s17_order_select_and_find_placeholder(self):
        self.assertIn("form.filters>select#fsort{flex:1 1 100%}", S.CSS)
        self.assertIn("form.find input{text-overflow:ellipsis}", S.CSS)

    def test_s20_spacing(self):
        self.assertIn("p.ixlead{margin-bottom:14px}", S.CSS)
        self.assertIn("td.took{white-space:nowrap;padding-right:22px}", S.CSS)
        self.assertIn("col.ls-a{width:12.5em}", S.CSS)


class TasksTimeout(unittest.TestCase):
    def test_s9_time_limit_advice_once(self):
        j = {"enabled": True, "rc": 124, "fails": 1,
             "summary": "TIMED OUT: trash-watch ran past its 30-minute limit and was stopped."}
        h = S.job_failed_html("trash-watch", j)
        self.assertEqual(h.count("time limit"), 2, h)        # "The time limit for this job …", "set its time limit"
        self.assertNotIn("A large library may need a longer time limit", h)
        self.assertIn("set its time limit on Settings → Schedule", h)


class IndexersAmber(unittest.TestCase):
    def test_s10_imported_ok_under_70_is_amber(self):
        rep = {"at": "2026-12-15T10:00:00", "days": 30, "indexers": [
            {"indexer": "Orbit NZB", "grabs": 58, "success": 61, "median_h": 1.4, "p90_h": 7.8, "x265": 49},
            {"indexer": "Prime", "grabs": 99, "success": 92, "median_h": 1, "p90_h": 2, "x265": 70},
            {"indexer": "Bad", "grabs": 9, "success": 20, "median_h": 1, "p90_h": 2, "x265": 70}]}
        h = S.render_scorecard(rep)
        self.assertIn("class='num warn'><div class=v>61%</div>", h)
        self.assertIn("class='num ok'><div class=v>92%</div>", h)
        self.assertIn("class='num bad'><div class=v>20%</div>", h)


class SaidOnce(unittest.TestCase):
    def test_s12_card_and_notification_words(self):
        h = S.render_integration_forms({"blocks": {"qbit": None, "nzbget": None}})
        self.assertNotIn("Press Save…: the next page asks for", h)
        self.assertIn("a login only if the app asks for one", h)
        n = S.render_config_tab("notifications", {}, "password")
        self.assertNotIn("Paste it on the page", n)
        self.assertIn("Its URL, token or key is asked for on the next page", n)


class MediaPage(unittest.TestCase):
    def test_s18_plex_empty_state_says_it_once(self):
        h = S.render_plex({"configured": True, "snapshot": None, "last_run": None, "undo": None, "jobs": {}},
                          lambda a: "arrtool " + " ".join(a))
        self.assertIn("Nothing has been written to Plex yet, so there is nothing to undo", h)
        self.assertNotIn("Undo: nothing has been written", h)


class SidebarBadge(unittest.TestCase):
    def test_s19_each_pill_has_its_title(self):
        h = S.fix_split_html((11, 230))
        self.assertIn("<span class='n bad' title='11 broken now'>11</span>", h)
        self.assertIn("<span class='n warn' title='230 more problems'>+230</span>", h)
        self.assertIn("title='1 more problem'>+1<", S.fix_split_html((4, 1)))
        self.assertIn("<span class='n warn'>11</span>", S.fix_split_html((0, 11)))   # alone: the badge's title


class Wording(unittest.TestCase):
    def test_s20_rules_link_and_leaving_soon_sentence(self):
        self.assertIn("<a href='/settings?tab=schedule'>Settings → Schedule</a>", S._igwhat("Files and checks"))
        self.assertEqual(S._igwhat("Media servers"), S._e(S.INTEGRATION_GROUP_WHAT["Media servers"]))
        src = SRC
        self.assertNotIn("Libraries the date fix may change when it isn't there", src)


if __name__ == "__main__":
    unittest.main()
