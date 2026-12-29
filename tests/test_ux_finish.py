"""The UX review's finishing pass: Integrations status words, jobs waiting for an app, the plan in words, the update
check's tick box, stat tiles, safety-check pills, glossary links from About boxes, the sticky bulk bar and Save row,
and Leaving Soon's reason for a missing tick box. Offline.
Run: python3 -m unittest tests.test_ux_finish -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402


class IntegrationWords(unittest.TestCase):
    def test_apps_say_connected_rules_say_on(self):
        on = S._integration_card("plex", {"url": "http://p:32400", "sections": ["Movies"]}, None, None)
        off = S._integration_card("bazarr", None, None, None)
        rule = S._integration_card("queue_clean", {"stalled_strikes": 3}, None, None, rule_on=True)
        # a rules block with settings but its writer off says so, not "On"
        self.assertIn("Removals off · 1 rule changed", S._integration_card("queue_clean", {"stalled_strikes": 3}, None, None,
                                                               rule_on=False))
        # Leaving Soon's pill comes from both of its switches (ls_rule_state)
        # 1.3.0 (X4-2): saved, but no value differs: not custom
        for cur in ({"strikes": S.arrtool.QUEUE_CLEAN_DEFAULTS["strikes"]}, {"_note": "x", "apply": True}):
            self.assertIn("Removals on · default rules", S._integration_card("queue_clean", cur, None, None, rule_on=True))
        self.assertIn(">Default<", S._integration_card("quarantine", {"max_per_confirm": S.INTEGRATION_DEFAULTS["quarantine"][
            "max_per_confirm"], "enabled": True}, None, None))
        q = S._integration_card("quarantine", {"expire_days": 90}, None, None)
        self.assertIn(">Custom · 1 changed<", q)
        self.assertEqual(re.findall("<span class='mut dfl'>(.*?)</span>", q),
                         [f"Default: {S.INTEGRATION_DEFAULTS['quarantine']['expire_days']}"])
        self.assertIn("On, deleting off", S._integration_card("leaving_soon", {"grace_days": 9}, None, None,
                                                              rule_on="on"))
        rule_off = S._integration_card("leaving_soon", None, None, None)
        self.assertIn("pill p-ok'>Configured", on)  # set up in the config; Apps says whether it answers
        self.assertIn("pill p-mut'>Not set up", off)
        self.assertIn("pill p-ok'>Removals on · 1 rule changed<", rule)
        self.assertIn("pill p-mut'>Off<", rule_off)
        self.assertNotRegex(on + off, r"class='pill[^']*'>Set up<")   # Set up is the button's word, never a pill's
        self.assertIn("iact'>Set up</span>", off)


class JobsWaitingForAnApp(unittest.TestCase):
    JOBS = {"sub-audit": {"enabled": True}, "audit": {"enabled": True}, "plex-check": {"enabled": True}}

    def test_folded_with_a_link_and_no_run_now(self):
        html = S.render_jobs(self.JOBS, "2026-12-09T12:00:00", configured=["plex"])
        on, _, off = html.partition("<details class=toffs>")
        self.assertIn("job-audit", on)
        self.assertIn("job-plex-check", on)                 # Plex is set up
        self.assertNotIn("job-sub-audit", on)
        self.assertIn("1 waiting for an app", sentence(off))
        row = off[off.index("job-sub-audit"):]
        row = row[:row.index("</tr>")]
        self.assertIn("needs Bazarr:", row)
        self.assertIn("/settings?tab=integrations&amp;open=bazarr#int-bazarr", row)
        self.assertNotIn("Run now", row)

    def test_either_server_will_do(self):
        self.assertIsNone(S.job_missing_app("usenet-audit", ["nzbget"]))
        self.assertEqual(S.job_missing_app("usenet-audit", []), "sab")
        self.assertIsNone(S.job_missing_app("audit", []))
        self.assertIsNone(S.job_missing_app("sub-audit", None))     # unknown: say nothing

    def test_without_config_info_nothing_moves(self):
        html = S.render_jobs(self.JOBS, "2026-12-09T12:00:00")
        self.assertNotIn("waiting for an app", html)
        self.assertNotIn("needs Bazarr", html)


class PlanInWords(unittest.TestCase):
    def test_rows(self):
        ops = {"cf_create": [{"name": "x265 Prof"}], "cf_update": [{"old_name": "x264 Tier 2",
                                                                 "body": {"name": "x264 Tier 2"},
                                                                 "why": "PixelForge added to its names"}],
               "cf_delete": [{"name": "Old", "why": "not in the tiers"}],
               "profile_update": [{"name": "HD-1080p", "changes": ["x264 Tier 2: 600 -> 800"]}],
               "moves": [{"from": "a", "to": "b"}, {"from": "a", "to": "b"}], "mm_update": None, "notes": []}
        rows = S.plan_rows(ops)
        self.assertIn(("Format x265 Prof", "add it (new)"), rows)
        self.assertIn(("Format x264 Tier 2", "PixelForge added to its names"), rows)
        self.assertIn(("Format Old", "delete it (not in the tiers)"), rows)
        self.assertIn(("Quality profile HD-1080p", "x264 Tier 2: 600 -> 800"), rows)
        self.assertIn(("2 titles", "move from a to b"), rows)
        html = S.render_plan_rows({"rows": rows, "text": "UPDATE CF <x>"})
        self.assertIn("<th>What</th><th>Change</th>", html)
        self.assertIn("</p><pre>UPDATE CF &lt;x&gt;", html)

    def test_odd_input_never_raises(self):
        self.assertEqual(S.plan_rows({"cf_create": "nope", "moves": [1, None]}), [])
        self.assertEqual(S.plan_rows(None), [])
        self.assertIn("No changes", S.render_plan_rows({"rows": [], "text": ""}))


class SmallPieces(unittest.TestCase):
    def test_guard_pill(self):
        self.assertEqual(S.guard_pill("ok"), "<span class='pill p-ok'>OK</span>")
        self.assertIn("p-find'>says wait", S.guard_pill("wait"))         # this check is why the search waits
        self.assertIn("p-bad'>couldn&#x27;t check", S.guard_pill("error"))   # the reading failed
        self.assertIn("p-mut'>&lt;x&gt;", S.guard_pill("<x>"))

    def test_about_box_links_its_words(self):
        html = S.intro_html("Queue")
        self.assertIn("Words on this page:", html)
        self.assertIn("<a class=gl href='/help#strike'", html)
        self.assertIn("/help#cross-seed", html)
        for title, words in S.PAGE_GLOSS.items():
            for _, gid in words:
                self.assertIn(gid, S.GLOSSARY_IDS, f"{title}: {gid}")
        self.assertIn("a.gl{", S.CSS)

    def test_sticky_bars(self):
        # 1.1.2 (batch C): the sticky bar is also the one-line phone bulk bar (bmbar)
        self.assertIn("class='bulk inline stick bmbar'", S.hide_form("/fix?tab=problems", "/fix", False))
        self.assertIn("form.bulk.stick{position:sticky;bottom:0", S.CSS)
        self.assertIn("form .saverow{position:sticky;bottom:0", S.CSS)

    def test_plan_from_another_config_is_not_current(self):
        cs = {"edits": ["a"], "simulate": {"notes": ["the plan was made from another config: run plan again"]}}
        self.assertEqual(S.plan_freshness(cs, {"at": "x", "rc": 0})[0], "stale")
        self.assertEqual(S.plan_freshness({"edits": ["a"]}, {"at": "x", "rc": 0})[0], "current")

    def test_amber_and_tile_css(self):
        self.assertIn("form button.amber,button.amber{background:var(--amber)!important", S.CSS)
        # A4: a More fold has the leading chevron every fold has, not a tiny trailing triangle
        self.assertNotIn("details.hmore>summary::before{display:none}", S.CSS)
        self.assertNotIn("25B8", S.CSS)
        self.assertIn("details.hmore>summary::after{content:none}", S.CSS)

    def test_update_check_words(self):
        self.assertIn("Look for a new release once a day", S.update_html(False, None))
        self.assertNotIn("service.update_check", S.update_html(False, None))


if __name__ == "__main__":
    unittest.main()
