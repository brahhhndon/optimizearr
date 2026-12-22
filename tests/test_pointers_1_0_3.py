"""Pointers that lead somewhere: Naming fix's Stop and login lines, Keys with nothing to show, the wizard's
hand-added library, Changes' heading when every format is decided, and buttons that open a confirm page ending in
"…". Made-up names only. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_library_pages as LP  # noqa: E402
import test_setup_wizard as W  # noqa: E402
import test_changes_summary as CS  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

SRC = _testenv.service_source()


class NamingFix(unittest.TestCase):
    def test_stop_points_at_the_upgrade_search(self):
        h = S.render_naming(LP.naming(sweep_busy=True))
        self.assertIn("<a href='/search#sweep'>Stop it on Upgrade search →</a>", h)
        self.assertNotIn("Stop it on Status", h)

    def test_login_line_links_the_login_tab(self):
        h = S.render_naming(LP.naming(auth_on=False))
        self.assertIn("set a page password on <a href='/settings?tab=login'>Settings → Login</a> first.", h)


class KeysEmpty(unittest.TestCase):
    def test_each_place_is_a_link(self):
        h = S.render_settings([], True, tab="keys", view={"static": True})
        p = h[h.index("Nothing needs a key yet"):]
        p = p[:p.index("</p>")]
        self.assertIn("<a href='/settings?tab=libraries'>Settings → Libraries</a>", p)
        self.assertIn("<a href='/settings?tab=integrations'>Settings → Integrations</a>", p)
        self.assertIn("<a href='/wizard'>setup wizard</a>", p)
        self.assertNotIn("set up on Settings → Libraries", p)


class WizardHandAdded(unittest.TestCase):
    def test_its_row_is_in_the_table_with_a_key_field(self):
        cfg = W.fixture()
        d = dict(S.wizard_draft_from_config(cfg), manual=[{"name": "radarr_4k", "app": "radarr",
                                                           "url": "http://10.0.0.9:7878", "env": "RADARR_4K_API_KEY"}])
        h = S._wiz_libraries(d, W.ctx(cfg, found=None, lib_keys={"radarr_4k": {"env": "RADARR_4K_API_KEY",
                                                                              "state": "unset"}}))
        self.assertIn("Once it is added, its row appears in the table above with a field for its API key: paste "
                      "the key there, then Save and test.", h)
        table = h[h.index("<table class='wlibs cards'>"):]
        self.assertIn("name='key~radarr_4k'", table[:table.index("</table>")])
        self.assertNotIn("its row appears after Save", h)


class ChangesHeading(unittest.TestCase):
    PD = dict(CS.PD, libraries=[CS.lib("binhex-radarr")])

    def render(self, edits):
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
        cs = changes_cs(plan=pl, plan_details=self.PD, simulate={"notes": [], "instances": {}},
                        apply_command="a", edits=edits, describe=[S.describe_edit(e) for e in edits])
        return S.render_changes(cs, CHOICES)

    @staticmethod
    def keep(name):
        return {"kind": "fmtkeep", "instance": "binhex-radarr", "key": name, "choice": "keep"}

    def test_all_decided_has_no_warning_heading(self):
        h = self.render([self.keep("PMTP - Example"), self.keep("MP4")])
        self.assertIn("<h3>Optional: your own formats (not made by Optimizearr)</h3>", h)
        self.assertNotIn("Look at these first", h)
        self.assertNotIn("marked ⚠", h)
        self.assertNotIn("to keep or stop scoring", h[:h.index("<h3>Optional")])  # nothing open: no line above

    def test_one_undecided_stays_optional_not_a_warning(self):
        h = self.render([self.keep("PMTP - Example")])
        self.assertIn("<h3>Optional: your own formats (not made by Optimizearr)</h3>", h)
        self.assertNotIn("Look at these first", h)
        self.assertNotIn("marked ⚠", h)                   # an optional choice is never counted as a ⚠
        self.assertIn("<div class=fkprog><p>1 of 2 decided</p>", h)        # staged after the plan: the choices lead

    def test_overlay_note_points_at_apply(self):
        self.assertIn("changes until you press Apply… under <a href='#summary'>What Apply changes</a>.", SRC)
        self.assertNotIn("Apply… in step 3", SRC)


class ConfirmButtonsEndInDots(unittest.TestCase):
    def test_turn_on_and_remove(self):
        self.assertIn("value=sweep_on><button>Turn on…</button>", SRC)
        self.assertRegex(SRC, r"<button[^>]*>Remove…</button></form></td></tr>")
        self.assertNotIn("<button>Turn on</button>", SRC)
        self.assertNotIn("<button>Remove</button>", SRC)


if __name__ == "__main__":
    unittest.main()
