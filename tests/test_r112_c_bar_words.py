"""1.1.2 fix batch C, items 4 and 7: the bulk bar (its first button, one line on a phone with More actions, the
forever Hide's words where it is tied to a copy) and the rows' words (Hide this loop, Keep this copy… shown off with
where to turn it on, an episode's button names its episode, the loop steps by kind). Offline; made-up rows only."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


class Bar(unittest.TestCase):
    def test_more_actions_switch(self):
        h = S.bulk_bar("bx1", S.BULK_HIDE_POST, "/fix?area=import", ["<button class=bfirst>Hide</button>"], "note",
                       more=["<button>Other</button>"])
        self.assertIn("bmbar", h)
        self.assertIn("<input type=checkbox class=bmt id='bmt-bx1' aria-label='More actions for the ticked rows'>", h)
        self.assertIn("<label class=bmtl for=bmt-bx1 aria-hidden=true>More<span class=bmw> actions</span></label>", h.replace("'", ""))
        self.assertIn("<span class=bmx><button>Other</button>", h)
        # without more: the bar as before (Styles uses it)
        self.assertNotIn("bmt", S.bulk_bar("bx2", S.BULK_HIDE_POST, "/fix", ["<button>Hide</button>"]))

    def test_hide_form_first_button(self):
        h = S.hide_form("/fix?area=import", "/fix?area=import&all=1", False, area="import")
        self.assertIn("<button name=days value=30 class=bfirst title='At most 200 rows a press'>Hide<span class=bxl> "
                      "selected for</span> 30 days</button>", h)
        self.assertIn("Hide selected for good", h)
        self.assertIn("Hide selected until a new import", S.hide_form("/fix?area=loops", "/fix?area=loops&all=1",
                                                                      False, area="loops"))

    def test_css_is_its_own_file(self):
        css = read("ui", "css", "45-r112-c.css")
        self.assertIn("input.bmt:checked", css)
        self.assertIn("tr.kfocus", css)
        self.assertIn("tr.bmorer:not(:target)~tr.bx", css)


class Words(unittest.TestCase):
    def test_hide_this_loop(self):
        h = S.fix_hide_row("loops:radarr:1", "", "Made Up", tied=True, loop=True)
        self.assertIn("Hide this loop:", h)
        self.assertIn("Hides this loop, not the title", h)
        self.assertIn("Hide this downgrade:", S.fix_hide_row("loops:radarr:1", "", "Made Up", tied=True))

    def test_keep_off_says_where(self):
        h = S.keep_off_html("radarr", "Made Up", S.keep_off_words("radarr", {"app": "radarr", "mode": "tiered"}))
        self.assertIn("disabled", h)
        self.assertIn("Keep this copy…", h)
        self.assertIn("/settings?tab=libraries#lib-radarr", h)
        self.assertIn("radarr has no Keep profile yet", h)

    def test_episode_button_names_its_episode(self):
        old = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True
        try:
            acts = S.upgrade_acts("sonarr", "sonarr", {"item": 7, "key": 70, "title": "Made Up S01E02", "flags": []},
                                  {"sonarr": {"app": "sonarr"}})
            self.assertEqual(acts[0]["sxe"], "S01E02")
            h = S.act_form(acts[0], "/fix?area=loops")
            self.assertIn("aria-label='Search episode: Made Up S01E02'", h)
            self.assertNotIn("name='sxe'", h)               # never sent: only the button's name
        finally:
            S.PAGE_AUTH_FN = old

    def test_loop_steps_by_kind(self):
        src = read("service_parts", "02_service.py")
        self.assertIn('kind_ = loop_kind(r.get("flags"), loop_chain_pick(r))', src)
        self.assertNotIn('" (More): the copy you have stops being replaced."', src)
        self.assertIn("a back-and-forth loop: a plain search would grab the same copies again",
                      read("service_parts", "06_status_fix.py"))          # 1.1.3: fix_row_refuses says it
        self.assertEqual(S.LOOP_STEP_ORDER[:2], ("Search", "Interactive Search"))


if __name__ == "__main__":
    unittest.main()
