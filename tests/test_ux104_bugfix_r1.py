"""1.0.4 bug-test round 1: a regression test for each fix.

Codec and container title regexes written with \\b are read as codec / container; a refused Connection form comes
back only through an id this process handed out (never from the link's own query); removing a staged rank move can't
leave a later move unused; settings drift and the Apps matrix use the one 4K rule; the sidebar's Settings link keeps
its icon; no bare docs path in the torrent writers' Config file keys; the Rules tab only links Leaving Soon's steps
while it is off; a bare /settings opens the landing tab; an older "job failed" for a report that only found something
is counted nowhere; no Python None in a safety check's reading; docs name the renamed buttons and fields.
Offline; made-up names only. Run: python3 -m unittest discover -s tests -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings_config as SCF  # noqa: E402

ROOT = os.path.dirname(HERE)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


class TitleKinds(unittest.TestCase):
    def test_word_boundary_codec_and_container(self):
        self.assertEqual(T.cf_title_kind(r"\bAVC\b"), "codec")
        self.assertEqual(T.cf_title_kind(r"\b(MPEG-?2)\b"), "codec")
        self.assertEqual(T.cf_title_kind(r"\bmkv\b"), "container")
        self.assertEqual(T.cf_title_kind(r"[xh]\.?264"), "codec")
        self.assertEqual(T.cf_title_kind(r"h\.?265"), "codec")
        self.assertEqual(T.cf_title_kind(r"\b(Some Made Up Show)\b"), "title")

    def test_conditions_and_recommendation(self):
        kind, conds, _ = T.cf_conditions({"specifications": [T.spec("AVC", "ReleaseTitleSpecification", r"\bAVC\b")]})
        self.assertEqual((kind, conds), ("codec", ["codec x264"]))
        self.assertEqual(S.fmt_recommend({"kind": kind, "conds": conds})[0], "zero")
        _, conds, _ = T.cf_conditions({"specifications": [T.spec("MKV", "ReleaseTitleSpecification", r"\bmkv\b")]})
        self.assertEqual(conds, ["container mkv"])


class ConnectionKept(SCF.Base):
    def test_query_values_never_prefill_the_form(self):
        page = self.req("GET", "/settings?tab=general&conn_method=local&conn_host=elsewhere.example.net"
                               "&conn_appdata=/appdata#connection", self.ck)[1].decode()
        self.assertNotIn("elsewhere.example.net", page)
        self.assertNotIn("<option value=local selected>", page)
        # an id this process never handed out brings nothing back either
        page = self.req("GET", "/settings?tab=general&typed=0123456789ab&conn_host=elsewhere.example.net",
                        self.ck)[1].decode()
        self.assertNotIn("elsewhere.example.net", page)

    def test_refusal_keeps_values_under_an_id(self):
        code, _, h = self.save({"section": "connection", "conn_method": "local", "conn_host": "192.168.1.10",
                                "conn_appdata": ""})
        self.assertEqual(code, 303)
        self.assertRegex(h["Location"], r"&typed=[0-9a-f]{12}#connection\Z")
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        self.assertIn("value='192.168.1.10'", page)

    def test_kept_reads_only_its_argument(self):
        self.assertEqual(S.connection_kept(None, "x"), {})
        self.assertEqual(S.connection_kept({"conn_host": "a b"}), {})


class UnstageMoves(C.ServiceBase):
    def test_removing_a_move_cant_strand_a_later_one(self):
        svc = self.service({"drift": {"enabled": False}})
        svc.stage({"kind": "move", "group": "ZZNEW", "tier": "sartre"})
        svc.stage({"kind": "move", "group": "Sartre", "tier": "t1"})
        with self.assertRaisesRegex(ValueError, "without the staged change for ZZNEW, your move of Sartre could no "
                                                "longer be used.*Nothing was removed"):
            svc.unstage(0)
        self.assertEqual([(e["group"], e["tier"]) for e in svc.pending_edits()], [("ZZNEW", "sartre"), ("Sartre", "t1")])
        svc.unstage(1)                                     # the dependent move first: then both go
        svc.unstage(0)
        self.assertEqual(svc.pending_edits(), [])


class FourKRule(unittest.TestCase):
    class M:
        def __init__(self, conf):
            self.conf = conf

        def inst(self, n):
            return self.conf.get(n)

    def test_drift_groups_by_the_config_uhd_setting(self):
        insts = {"movies-uhd2": {"app": "radarr", "settings": {"x": 1}},
                 "radarr-a": {"app": "radarr", "settings": {"x": 1}},
                 "radarr-big": {"app": "radarr", "settings": {"x": 5}},
                 "radarr-uhd": {"app": "radarr", "settings": {"x": 5}}}
        m = self.M({"movies-uhd2": {"uhd": False}, "radarr-big": {"uhd": True}, "radarr-a": {}, "radarr-uhd": {}})
        self.assertEqual(T.sibling_drift(insts, None, m), [])     # 1080p with 1080p, 4K with 4K: all agree
        self.assertTrue(T.sibling_drift(insts))                   # by name only they don't

    def test_matrix_role_uses_the_config(self):
        self.assertEqual(S.matrix_role("radarr-big", "radarr", {"uhd": True}), "radarr 4K")
        self.assertEqual(S.matrix_role("movies-uhd2", "radarr", {"uhd": False}), "radarr")
        self.assertEqual(S.matrix_role("movies-uhd2", "radarr"), "radarr 4K")
        rep = {"instances": {n: {"app": "radarr", "matrix": {"rssSyncInterval": 60}} for n in ("a", "b")}}
        h = S.render_matrix(rep, None, {"instances": {"a": {"uhd": True}, "b": {}}})
        self.assertIn("Settings matrix", h)


class SidebarIcons(unittest.TestCase):
    def test_every_sidebar_link_has_an_icon_rule(self):
        h = S.page("Status", "<p>x</p>")
        links = h.split("<div class=links>", 1)[1].split("</nav>", 1)[0]
        hrefs = re.findall(r"<a href='([^']+)'", links)
        self.assertIn(S.SETTINGS_LANDING_HREF, hrefs)
        rules = re.findall(r"nav \.links a\[href(\^?)='([^']+)'\]\{--ic:", S.CSS)
        missing = [u for u in hrefs if not any(u == v or (pre and u.startswith(v)) for pre, v in rules)]
        self.assertEqual(missing, [])


class ScheduleKeys(unittest.TestCase):
    def test_no_docs_path_in_the_writer_keys(self):
        for n, v in S.PAUSE_JOB_KEYS.items():
            self.assertNotIn("docs/", v, n)


class RulesLeavingSoon(unittest.TestCase):
    def test_steps_link_only_while_off(self):
        on = S.render_integration_forms({"rules_on": {"leaving_soon": "on"}}, rules=True)
        self.assertNotIn("#ls-steps", on)
        self.assertIn("Leaving Soon is on. Turn off… is at the foot of its card.", on)        # B31 (1.0.8)
        off = S.render_integration_forms({"rules_on": {"leaving_soon": "off"}}, rules=True)
        self.assertIn("href='/leaving-soon#ls-steps'", off)
        self.assertNotIn("Leaving Soon is on;", off)


class BareSettings(SCF.Base):
    def test_bare_settings_is_the_landing_tab(self):
        page = self.req("GET", "/settings", self.ck)[1].decode()
        self.assertIn(f"<title>{dict(S.SETTINGS_TABS)[S.SETTINGS_LANDING]} · Settings", page)
        page = self.req("GET", "/settings?error=nope", self.ck)[1].decode()   # a refusal's row is on Keys
        self.assertIn("<title>Libraries · Settings", page)


class FoundSomethingNotCounted(C.ServiceBase):
    def test_old_job_failed_for_findings_is_not_a_to_fix_row(self):
        svc = self.service({"drift": {"enabled": False}})
        key = "job failed: hygiene-audit"
        with svc.lock:
            svc.problems[key] = {"since": "2026-12-01T00:00:00+00:00", "reminders": 0,
                                 "msg": "exited with code 1: 11 findings"}
            svc.jobs["hygiene-audit"] = {"rc": 1, "summary": "HYGIENE AUDIT: 11 findings", "fails": 1}
        self.assertFalse([i for i in svc.fix_items() if i["id"].endswith(key)])
        with svc.lock:
            svc.jobs["hygiene-audit"] = {"rc": 2, "summary": "Traceback", "fails": 1}
        self.assertTrue([i for i in svc.fix_items() if i["id"].endswith(key)])


class GuardWords(unittest.TestCase):
    def test_no_python_none_in_a_reading(self):
        for g in T.local_guards({}, {}):
            self.assertNotIn("None", g["detail"], g)
            self.assertIn("(no path set)", g["detail"], g)
        rx = dict(S._GUARD_UNREAD_RX)
        for g in T.local_guards({}, {}):
            self.assertTrue(rx[g["guard"]].search(g["detail"]), g)


class DocsWords(unittest.TestCase):
    def test_remove_from_client_button_name(self):
        for f in ("switching.md", "commands.md"):
            t = read("docs", f)
            self.assertIn("**Keep files in the client…**", t, f)
            self.assertNotRegex(t, r"Queue cleaning rules → \*\*Turn off…\*\*", f)
        self.assertEqual(S.REMOVE_FROM_CLIENT_OFF_BUTTON, "Keep files in the client…")

    def test_safety_checks_field_name(self):
        for t in (read("docs", "install.md"), read("unraid", "optimizearr.xml")):
            self.assertNotIn("Read it from", t)
            self.assertNotRegex(t, r"Read it\s+from")
            self.assertNotIn("General → Connection → Safety checks", t)
        self.assertIn("Check it, reading: /host/run/mover.pid", read("unraid", "optimizearr.xml"))


class TestRequestTimeout(unittest.TestCase):
    def test_served_page_requests_wait_long_enough(self):
        self.assertGreaterEqual(D.REQ_TIMEOUT, 60)


if __name__ == "__main__":
    unittest.main()
