"""1.3.0, lane changes, part 1: the plan, Apply and the command line"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_format_owners as FO  # noqa: E402
import test_integration as I  # noqa: E402


class Help(unittest.TestCase):
    """U9-1"""

    def test_every_command_says_what_it_does(self):
        sub = next(a for a in T.cli_parser()._actions if isinstance(a, argparse._SubParsersAction))
        said = {a.dest: a.help or "" for a in sub._choices_actions}
        self.assertEqual([n for n in sub.choices if len(said.get(n, "").strip()) < 20], [])

    def test_help_opens_with_the_tool_not_with_one_part(self):
        self.assertTrue(T.__doc__.strip().startswith("arrtool.py - one fail-closed tool"), T.__doc__[:80])
        self.assertIn("arrtool.py - one fail-closed tool", T.cli_parser().format_help())


class Gateway(unittest.TestCase):
    """169d"""

    def test_a_proxys_page_is_not_another_app(self):
        for code in (502, 503, 504):
            err = f"GET /system/status: HTTP {code} <html><head><title>{code} Gateway</title></head></html>"
            self.assertEqual(T.connect_error_words(err), "the app is starting up, or a proxy in front of it can't reach it "
                                                         f"(HTTP {code}): wait a minute")
        self.assertIn("something else answers on that port (its page title: qBittorrent)",
                      T.connect_error_words("GET /system/status: HTTP 404 <title>qBittorrent</title>"))
        self.assertIn("something else answers", T.connect_error_words("GET /x: HTTP 200 <html>a 504 in its text</html>"))


class LeftOut(FO.Case):
    """168e"""

    def apply(self, **changes):
        path, plan, _out = self.plan()
        plan.update(changes)
        T.write_json_atomic(path, plan)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True, confirm_demotions=True)
        self.assertEqual(rc, 0, out)
        return next(x for x in out.splitlines() if x.startswith("APPLY OK"))

    def two(self):
        sonarr = self.clients["sonarr"]
        self.arr({"x265 Prof": 3000})
        self.clients["sonarr"] = sonarr
        T.setup_done_mark(self.model, ["sonarr"])

    def test_a_library_nothing_was_planned_for_is_named(self):
        self.two()
        line = self.apply()
        self.assertIn(" Left out: radarr (nothing planned: see the plan). Next: ", line)
        self.assertIn("Left out: radarr (nothing planned: see the plan).", S.apply_words(line))
        self.assertIn("Left out: radarr (nothing planned: see the plan).", S.summary_text(line))
        self.assertNotIn("nothing is left to apply", S.summary_text(line))

    def test_a_library_that_did_not_answer_the_plan_is_named(self):
        line = self.apply(unread=["tv"])
        self.assertIn(" Left out: tv (it didn't answer when the plan was made). Next: ", line)

    def test_the_plan_keeps_who_did_not_answer(self):
        real = T.connect

        def connect(model, *a, **kw):
            out = real(model, *a, **kw)
            model.unreachable = ["tv"]
            return out
        with mock.patch.object(T, "connect", connect):
            self.assertEqual(self.plan()[1]["unread"], ["tv"])

    def test_nothing_left_out_says_nothing(self):
        self.assertNotIn("unread", self.plan()[1])
        self.assertNotIn("Left out", self.apply())

    def test_the_two_other_endings(self):
        left = " Left out: tv (nothing planned: see the plan)."
        kept = ("APPLY OK: invariants hold, and a re-plan only deletes 'Old one' (radarr), which the app kept." + left
                + " Next: take it off the library's delete_profiles")
        self.assertIn("didn't delete 'Old one' (radarr). Until", S.apply_words(kept))
        self.assertTrue(S.apply_words(kept).endswith(left), S.apply_words(kept))
        self.assertTrue(S.apply_words("APPLY OK (part 1 of 2: radarr): invariants hold." + left + " Next: x").endswith(left))


class Secrets(unittest.TestCase):
    """I8-3"""

    def test_a_secret_that_starts_another_one_hides_all_of_it(self):
        words = {"madeup-topic", "madeup-topic-and-the-rest", "madeup-topic-and"}
        with mock.patch.object(T, "_KNOWN_SECRETS", words):
            self.assertEqual(T.redact("sent to madeup-topic-and-the-rest"), "sent to [redacted]")


class ShownCommands(FO.Case):
    """U9-2"""

    def test_the_plan_and_apply_repeat_the_files_they_were_given(self):
        given = {"config": "/a b/instances.json", "overlay": "/o.json", "data": None, "rank_moves": "/m.json", "secrets": "/s.json"}
        flags = "--config '/a b/instances.json' --overlay /o.json --rank-moves /m.json --secrets /s.json"
        _rc, out = self.run_cmd(T.cmd_plan, **given)
        path = out.split("plan file: ")[1].split()[0]
        self.assertIn(f"apply with:  python3 arrtool.py {flags} apply {path}", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True, **given)
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"Next: python3 arrtool\.py " + flags + " (verify|plan)")
        self.assertEqual(T.shown_command(object(), "verify"), "python3 arrtool.py verify")

    def test_the_pages_commands_are_whole(self):
        """a page's command to paste is the running service's: its docker exec, its config, its lists"""
        line = "docker exec -u 99:100 box sh -c 'python3 /app/arrtool.py --config /config/instances.json %s'"
        with mock.patch.object(S, "CLI_LINE_FN", lambda args: line % " ".join(args)):
            for html, cmd in (
                    (S.confirm_flat(S.render_remuxlabel_confirm({"rows": []})), "repair-quality --undo JOURNAL --apply"),
                    (S.confirm_flat(S.render_reslabel_confirm({"rows": []})), "fix-resolution-label --undo JOURNAL --apply"),
                    (S.confirm_flat(S.render_replabel_confirm({"rows": []})), "relabel-replace --undo JOURNAL --apply"),
                    (S.confirm_flat(S.render_realow_confirm({"rows": []})), "relabel-real --undo JOURNAL --apply"),
                    (S.confirm_flat(S.render_relabel_confirm({"rows": [], "library": "tv"})), "undo-labels JOURNAL --apply")):
                self.assertIn(f"<code>{S._e(line % cmd)}</code>", html, cmd)


class ServiceLine(C.ServiceBase):
    def test_the_service_gives_its_own_line(self):
        self.addCleanup(setattr, S, "CLI_LINE_FN", S.CLI_LINE_FN)
        self.cfg["service"] = dict(self.cfg.get("service") or {}, exec_prefix="docker exec box")
        svc = self.service()
        got = S.cli_code("undo-labels", "JOURNAL")
        self.assertEqual(got, f"<code>{S._e(svc.cli_line(['undo-labels', 'JOURNAL']))}</code>")
        self.assertIn("<code>docker exec box sh -c", got)
        self.assertIn("--config " + svc.config_path, got)


class ConfigTypes(unittest.TestCase):
    """C9-4"""

    def load(self, change):
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        change(c, c["instances"]["radarr"])
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        m = T.Model(config_path=p)
        return m, T.Builder(m, "radarr").build()

    def test_null_is_not_set(self):
        for k in ("features", "score_overrides", "delete_cfs"):
            def null(c, r, k=k):
                r[k] = None

            def out(c, r, k=k):
                r.pop(k, None)
            self.assertEqual(self.load(null)[1], self.load(out)[1], k)
        self.assertEqual(self.load(lambda c, r: c["decisions"].update(season_pack_release_types=None))[1],
                         self.load(lambda c, r: c["decisions"].pop("season_pack_release_types", None))[1])

    def test_another_type_is_refused_by_name(self):
        for change, name in (
                (lambda c, r: r.update(features=["file_marker"]), "instance radarr features must be an object"),
                (lambda c, r: r.update(features=False), "instance radarr features must be an object"),
                (lambda c, r: r.update(delete_cfs="LQ"), "instance radarr delete_cfs must be a list of format names"),
                (lambda c, r: r.update(delete_cfs=[3]), "instance radarr delete_cfs must be a list of format names"),
                (lambda c, r: r.update(score_overrides=["t1"]), "instance radarr score_overrides must be"),
                (lambda c, r: c["decisions"].update(season_pack_release_types=3), "decisions.season_pack_release_types must be"),
                (lambda c, r: c["decisions"].update(season_pack_release_types=["3"]), "decisions.season_pack_release_types must be"),
                (lambda c, r: c.update(notify=["x"]), '"notify" must be an object'),
                (lambda c, r: c.update(notify="x"), '"notify" must be an object')):
            with self.assertRaises(T.Abort, msg=name) as cm:
                self.load(change)
            self.assertIn(name, str(cm.exception))


class FailedAfterAnOldUpdate(C.ServiceBase):
    """S15-4"""
    FAIL = ["  FAIL  radarr: live differs from desired (25 change(s)); run plan + apply first",
            "VERIFY FAILED - the sweep is locked. Why: radarr: live differs from desired (25 change(s)); run plan + apply first"]
    SAID = f"Optimizearr was updated to {T.VERSION} since the last check that passed, so this may only be the update: read the plan"

    def check(self, lines=None, updated=True, record=None):
        svc = self.service({"sweep": {"enabled": True}, "queue-clean": {"enabled": True, "apply": True}})
        svc.run_job("verify")
        self.clock.advance(hours=1)
        if updated:
            svc.ver_changed_at = S.iso(self.clock())
        if record is not None:
            with open(os.path.join(svc.state_dir, T.LAST_MATCH_FILE), "w") as fh:
                json.dump(record, fh)
        self.runner.rcs["verify"], self.runner.lines = 1, {"verify": lines or self.FAIL}
        self.clock.advance(hours=1)
        svc.run_job("verify")
        self.assertTrue(svc.sweep["blocked"])
        self.assertIn("removals paused", svc.queue_apply_hold())
        return svc.problems["verify failed"]["msg"]

    def test_the_alert_names_the_update(self):
        self.assertIn(self.SAID, self.check())

    def test_only_where_the_update_can_be_the_reason(self):
        for kw in ({"updated": False}, {"record": {"libraries": {"radarr": {}}}},
                   {"lines": ["  FAIL  radarr: Made.Up.2020.1080p", "VERIFY FAILED - the sweep is locked. Why: radarr: Made.Up.2020.1080p"]}):
            with self.subTest(kw):
                self.tearDown()
                self.setUp()
                self.assertNotIn("may only be the update", self.check(**kw))
        self.tearDown()
        self.setUp()
        self.assertIn(self.SAID, self.check(record=[]))


if __name__ == "__main__":
    unittest.main()
