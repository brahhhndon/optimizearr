"""watch_audit.variant_rules: the owner's own "when this, suggest that" rules. watch-audit lists the titles a rule
matches (read-only); To fix offers to stage them as Keep or Efficient (pending overlay.json, at most BULK_MAX a press),
never on a protected library and never a Keep title as Efficient.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_fixhub as FH  # noqa: E402
import test_title_page as TP  # noqa: E402
import test_watch_audit as WA  # noqa: E402

INST = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "arch": {"app": "radarr", "mode": "protect"}}


class Config(unittest.TestCase):
    def errs(self, rules):
        return T.variant_rules_errors(rules, INST)

    def test_good_rules_pass(self):
        self.assertEqual(self.errs(None), [])
        self.assertEqual(self.errs([
            {"name": "big and unwatched", "when": {"unwatched_days": 730, "min_gbh": 4}, "stage": "efficient"},
            {"when": {"plays_min": 5}, "stage": "keep", "libraries": ["sonarr"]},
            {"_comment": "x", "name": "small", "when": {"max_gbh": 1.5, "plays_max": 0, "min_gb": 2},
             "stage": "efficient"}]), [])

    def test_ended_codec_and_added_before(self):
        """1.3.0 (M2-4): three more conditions; what isn't known never matches"""
        self.assertEqual(self.errs([{"when": {"ended": True, "codec": "x264", "added_before": "2024-02-29"}, "stage": "efficient"},
                                    {"when": {"ended": False}, "stage": "keep"}, {"when": {"codec": "HEVC"}, "stage": "keep"}]), [])
        for k, bad in (("ended", ("yes", 1, None)), ("codec", ("betamax", "", 264, None, ["x264"])),
                       ("added_before", ("2024-02-30", "2024", 2024, None, "2024-01-31T10:00:00Z", "31-01-2024"))):
            for v in bad:
                with self.subTest(k, v=v):
                    self.assertEqual(len(self.errs([{"when": {k: v}, "stage": "keep"}])), 1)
        now, day = 1_800_000_000, T._iso_ts("2024-01-31T00:00:00Z")
        f = lambda c: {"mediaInfo": {"videoCodec": c}}                                                         # noqa: E731

        def match(when, app="sonarr", status="ended", files=("x264",), added=day - 1):
            return T.variant_rule_match({"when": when}, None, 5, 5, added, now,
                                        facts=T.variant_facts(app, {"status": status}, [f(c) for c in files]))
        self.assertEqual([match({"ended": True}, status=s) for s in ("ended", "continuing", "upcoming", "deleted", None)],
                         [True, False, False, False, False])
        self.assertEqual([match({"ended": False}, status=s) for s in ("ended", "continuing", "upcoming", "deleted", None)],
                         [False, True, True, False, False])
        self.assertFalse(match({"ended": True}, app="radarr") or match({"ended": False}, app="radarr"))
        self.assertEqual([match({"codec": "x264"}, files=c) for c in (("x264", "h264", "AVC"), ("x264", "x265"), ("x264", None), ())],
                         [True, False, False, False])
        self.assertEqual([match({"added_before": "2024-01-31"}, added=a) for a in (day - 1, day, None)], [True, False, False])
        self.assertFalse(T.variant_rule_match({"when": {"codec": "x264"}}, None, 5, 5, day, now))              # nothing known
        self.assertFalse(match({"ended": True, "min_gb": 9}))                                                 # every one must hold

    def test_bad_rules_are_refused(self):
        bad = [
            "nope", [1], [{"when": {"plays_min": 5}}],                                     # no stage
            [{"when": {"plays_min": 5}, "stage": "lossless"}],                             # not Keep/Efficient
            [{"when": {}, "stage": "keep"}], [{"stage": "keep"}],                         # no condition
            [{"when": {"plays": 5}, "stage": "keep"}],                                     # unknown condition
            [{"when": {"plays_min": 0}, "stage": "keep"}],                                 # below 1
            [{"when": {"plays_min": 2.5}, "stage": "keep"}],                               # not whole
            [{"when": {"plays_min": True}, "stage": "keep"}],
            [{"when": {"min_gbh": 0}, "stage": "efficient"}],                              # not above 0
            [{"when": {"min_gbh": "4"}, "stage": "efficient"}],
            [{"when": {"plays_min": 5, "plays_max": 2}, "stage": "keep"}],
            [{"when": {"plays_min": 1, "unwatched_days": 30}, "stage": "efficient"}],      # can't both hold
            [{"when": {"plays_min": 5}, "stage": "keep", "extra": 1}],
            [{"name": "a/b", "when": {"plays_min": 5}, "stage": "keep"}],
            [{"name": "x", "when": {"plays_min": 5}, "stage": "keep"},
             {"name": "x", "when": {"plays_min": 6}, "stage": "keep"}],                    # name twice
            [{"when": {"plays_min": 5}, "stage": "keep", "libraries": ["nope"]}],
            [{"when": {"plays_min": 5}, "stage": "keep", "libraries": ["arch"]}],          # protected
            [{"when": {"plays_min": 5}, "stage": "keep", "libraries": []}],
            [{"when": {"plays_min": 5}, "stage": "keep"}] * (T.VARIANT_RULES_MAX + 1)]
        for rules in bad:
            self.assertTrue(self.errs(rules), rules)

    def test_the_config_check_refuses_a_bad_rule(self):
        with open(WA.I.CONFIG) as fh:
            conf = json.load(fh)
        conf["watch_audit"] = {"variant_rules": [{"when": {"plays": 5}, "stage": "keep"}]}
        with self.assertRaises(T.Abort):
            self._load(conf)

    def _load(self, conf):
        import tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, "instances.json")
        with open(p, "w") as fh:
            json.dump(conf, fh)
        T.Model(config_path=p, overlay_path=os.path.join(d, "overlay.json"))

    def test_match(self):
        now = 1_000_000_000
        old = now - 1000 * 86400
        r = {"when": {"unwatched_days": 365, "min_gbh": 4}}
        self.assertTrue(T.variant_rule_match(r, None, 20, 5, old, now))
        self.assertFalse(T.variant_rule_match(r, None, 20, 3, old, now))                     # not big enough
        self.assertFalse(T.variant_rule_match(r, {"last": now - 10 * 86400}, 20, 5, old, now))  # watched lately
        self.assertFalse(T.variant_rule_match(r, None, 20, 5, now - 10 * 86400, now))         # added lately
        self.assertFalse(T.variant_rule_match(r, None, 20, 5, None, now))                     # added unknown
        k = {"when": {"plays_min": 3}}
        self.assertTrue(T.variant_rule_match(k, {"plays": 3}, 1, 1, None, now))
        self.assertFalse(T.variant_rule_match(k, {"plays": 2}, 1, 1, None, now))
        self.assertFalse(T.variant_rule_match({"when": {"plays_max": 0}}, {"plays": 1}, 1, 1, None, now))
        self.assertTrue(T.variant_rule_match({"when": {"max_gbh": 2, "min_gb": 1}}, None, 3, 1.5, None, now))


class Audit(WA.Base):
    def extra_conf(self):
        return {"watch_audit": {"variant_rules": [
            {"name": "huge", "when": {"min_gb": 5}, "stage": "efficient"},
            {"name": "loved", "when": {"plays_min": 3}, "stage": "keep"},
            {"name": "sonarr only", "when": {"min_gb": 0.5}, "stage": "keep", "libraries": ["sonarr"]},
            {"name": "nobody", "when": {"plays_max": 0, "min_gb": 1}, "stage": "efficient"},
            {"name": "over", "when": {"ended": True}, "stage": "keep"}]}}

    def test_a_series_that_has_ended(self):
        show = next(s for s in self.sonarr.items if s["title"] == "Big Show")
        for status, there in (("ended", True), ("continuing", False)):
            show["status"] = status
            self.assertEqual(("sonarr", "Big Show") in self.rule_rows(self.audit()[2], "over"), there)

    def rule_rows(self, rep, name):
        return sorted((r["instance"], r["title"]) for r in rep["rows"] if r["kind"] == "rule" and r["rule"] == name)

    def test_little_played_needs_plays_that_are_known(self):
        self.assertIn(("sonarr", "Big Show"), self.rule_rows(self.audit()[2], "nobody"))       # Tautulli alone: by name
        by_name = [r for r in self.audit()[2]["rows"] if r["kind"] == "rule" and r.get("by_name")]
        self.assertEqual({r["rule"] for r in by_name}, {"nobody"})
        for plays, said in (({"titles": {}, "servers": ["plex"], "why": "", "names": ""}, "left out of your own rules"),
                            ({"titles": {}, "servers": ["plex"], "why": "Plex's libraries couldn't be read", "names": ""},
                             "nobody: Plex's libraries couldn't be read")):
            with mock.patch.object(T, "server_plays", lambda _m, p=plays: p):
                rep = self.audit()[2]
            self.assertEqual(self.rule_rows(rep, "nobody"), [], said)
            self.assertIn(said, " ".join(rep["skipped"]))
            self.assertTrue(self.rule_rows(rep, "huge"))                      # a rule that asks nothing of the plays
            self.assertTrue(self.rule_rows(rep, "loved"))                     # enough plays were seen, whatever is missing

    def test_rules_list_matches_and_write_nothing(self):
        rc, out, rep = self.audit()
        huge = self.rule_rows(rep, "huge")
        self.assertIn(("sonarr", "Big Show"), huge)
        self.assertIn(("radarr", "Fast Five"), huge)
        # Keep titles are never suggested as Efficient: Silo (Keep profile), Example Keep Show (overlay's Keep list)
        self.assertNotIn(("sonarr", "Silo"), huge)
        self.assertNotIn("Example Keep Show", {t for _, t in huge})
        # protected libraries never get rule rows
        self.assertFalse([r for r in rep["rows"] if r["kind"] == "rule" and r["instance"] in ("radarr-archive",
                                                                                             "radarr-4k")])
        loved = self.rule_rows(rep, "loved")
        self.assertIn(("sonarr", "Loved Show"), loved)
        self.assertIn(("radarr", "Hacksaw Ridge"), loved)
        self.assertNotIn(("sonarr", "Silo"), loved)                     # already Keep
        self.assertTrue(all(i == "sonarr" for i, _ in self.rule_rows(rep, "sonarr only")))
        big = next(r for r in rep["rows"] if r["kind"] == "rule" and r["title"] == "Big Show")
        self.assertEqual((big["variant"], big["stageable"], big["rule_index"]), ("Efficient", True, 0))
        self.assertGreater(big["gb_reclaimable"], 0)
        self.assertEqual(rep["totals"]["rules"], sum(1 for r in rep["rows"] if r["kind"] == "rule"))
        self.assertIn("## RULE huge:", out)
        self.assertIn("nothing is staged until you press Stage", out)
        for mem in (self.radarr, self.sonarr, self.disney, self.uhd):
            self.assertEqual(mem.writes, [])


class Page(TP.Base):
    def setUp(self):
        super().setUp()
        TP.snap(self.sd, {"sonarr": [{"item": 42, "title": "Bluey", "year": 2018, "tvdbId": 353546},
                                     {"item": 43, "title": "Silo", "year": 2023, "tvdbId": 403245}] +
                          [{"item": 100 + k, "title": f"Show {k}", "year": 2000, "tvdbId": 9000 + k}
                           for k in range(60)]})

    def items(self, n, variant="Efficient", inst="sonarr"):
        return [{"area": "watch", "ignored": False, "rule": {"name": "huge", "variant": variant},
                 "overlay": {"instance": inst, "item": 100 + k}} for k in range(n)]

    def test_one_form_per_rule_capped(self):
        ov = self.svc.overlay_choices()
        self.assertIn("Efficient", ov.get("sonarr", []))
        html = S.rule_stage_forms(self.items(60), ov, "/fix?area=watch")
        self.assertEqual(html.count("<form"), 1)
        self.assertEqual(html.count("name=sel "), S.BULK_MAX)
        self.assertIn(f"Stage these {S.BULK_MAX} as Efficient", html)
        self.assertIn("name=from_rule value=1", html)
        self.assertIn("the first 50 of 60", html)
        assert_scripts_ok(self, html)
        # a library that doesn't take the variant, a hidden row, a bad id: no form
        self.assertEqual(S.rule_stage_forms(self.items(3, inst="radarr-4k"), ov, "/fix"), "")
        self.assertEqual(S.rule_stage_forms([dict(i, ignored=True) for i in self.items(3)], ov, "/fix"), "")
        self.assertEqual(S.rule_stage_forms([dict(i, overlay={"instance": "sonarr", "item": "1 or 1"})
                                             for i in self.items(1)], ov, "/fix"), "")

    def test_a_rule_never_moves_a_kept_title_to_efficient(self):
        n, _ = self.svc.stage_bulk("Keep", ["sonarr|42"])
        self.assertEqual(n, 1)
        n, skipped = self.svc.stage_bulk("Efficient", ["sonarr|42", "sonarr|43"], keep_guard=True)
        self.assertEqual(n, 1)
        self.assertTrue(any("is in Keep" in x for x in skipped), skipped)
        with open(os.path.join(self.svc.pending_dir, "overlay.json")) as fh:
            eff = json.load(fh)["instances"]["sonarr"]["variants"]["Efficient"]
        self.assertEqual({e.get("tvdbId") for e in eff if e.get("tvdbId")}, {403245})


class FixRows(FH.C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_an_idea_that_goes_by_name_only_says_so(self):
        svc = self.service(jobs={})
        base = {"instance": "radarr", "year": 2015, "plays": 0, "gb": 30.0, "gbh": 9.0, "gb_reclaimable": 20.0, "last_watched": None}
        FH.wj(self.state, "watch-audit.json", {"rows": [
            dict(base, kind="efficient", id=1, title="Film A", by_name=True), dict(base, kind="efficient", id=2, title="Film B"),
            dict(base, kind="rule", id=3, title="Film C", by_name=True, rule="old", rule_index=0, variant="Efficient")]})
        said = {i["what"].split(" (")[0]: "matched by name only: connect Plex to be sure" in i["detail"]
                for i in svc.fix_items() if i["area"] == "watch"}
        self.assertEqual(said, {"Film A": True, "Film B": False, "Film C": True})

    def test_rule_rows_on_to_fix(self):
        svc = self.service(jobs={})
        FH.wj(self.state, "watch-audit.json", {"totals": {"rules": 2}, "rows": [
            {"kind": "rule", "instance": "sonarr", "id": 9, "title": "Fav Show", "year": 2015, "plays": 5,
             "gb": 4.0, "gbh": 1.0, "last_watched": "2026-11-01", "variant": "Keep", "rule": "loved", "rule_index": 1,
             "stageable": True},
            {"kind": "rule", "instance": "radarr", "id": 2, "title": "Big Film", "year": 2010, "plays": 0,
             "gb": 30.0, "gbh": 9.0, "last_watched": None, "variant": "Efficient", "rule": "huge", "rule_index": 0,
             "stageable": False},
            {"kind": "rule", "instance": "radarr", "id": 3, "title": "Bad", "variant": "Lossless", "rule": "x"}]})
        wa = [i for i in svc.fix_items() if i["area"] == "watch"]
        self.assertEqual(len(wa), 2)                              # a variant other than Keep/Efficient is dropped
        fav = next(i for i in wa if "Fav Show" in i["what"])
        self.assertEqual(fav["rule"], {"name": "loved", "variant": "Keep"})
        self.assertEqual(fav["overlay"]["item"], 9)
        self.assertIn("your rule loved", fav["detail"])
        self.assertNotIn("rule", next(i for i in wa if "Big Film" in i["what"]))   # not stageable: no Stage these


if __name__ == "__main__":
    unittest.main()
