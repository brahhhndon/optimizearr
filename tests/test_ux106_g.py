"""1.0.6 package G: To fix → Audio language ("the first audio track is Hindi (tracks: Hindi, English)", "no track in
English") and Encodes far smaller (a starved LEGACY265 file).

1. The advice leads with the no-download fix (the media server's preferred audio language, per user, naming the server
   the config sets up), MKVToolNix only as the Advanced fold.
2. relabel-replace (docs/write-gates.md, "Give files a low score from To fix"): legacy-labeled files of that kind get
   LEGACYREPLACE (data/tiers.json, scored 100), so the upgrade search replaces them: a dry run, --apply only with
   --understood, a cap in the service and in arrtool, each file read again right before its write, journaled first,
   protect / add-on libraries refused, an Undo (the journal-undo gate), and the plan must have put the format in the
   arr first. Offline (MemArr). Made-up titles only."""
import copy, glob, json, os, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_decisions as D  # noqa: E402

FMT, LABEL = "Legacy import (replace)", "LEGACYREPLACE"


def hin_eng(f, langs="hin/eng"):
    f["mediaInfo"] = dict(f.get("mediaInfo") or {}, audioLanguages=langs)
    return f


class Tiers(unittest.TestCase):
    """the label, its score and its format: under every ranked tier, above a group the tiers don't know"""

    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG)
        self.d = self.model.d

    def test_label_and_score(self):
        self.assertEqual(self.d["legacy_labels"]["legacyreplace"], [FMT, LABEL])
        sc, step = self.d["scores"], self.d["thresholds"]["minUpgradeFormatScore"]
        self.assertEqual(sc["legacyreplace"], 100)
        self.assertLess(sc["legacyreplace"], sc["legacy264lo"])
        # every ranked tier replaces it, even when the old file carries more small bonuses (all under 500 together)
        ranked = [sc[k] for k in ("compact", "compact2", "megusta", "fallback", "t3", "t2", "t1", "mid", "taoe")]
        self.assertGreaterEqual(min(ranked) - sc["legacyreplace"], step + 400)
        # a group the tiers don't know (0) is not an upgrade on its own, an LQ one never
        self.assertGreaterEqual(sc["legacyreplace"] - 0, step)
        self.assertLess(sc["lq_soft"], 0)
        self.assertEqual(T.replace_label(self.model), (FMT, LABEL))

    def test_the_plan_builds_its_format_and_the_guards_leave_it_alone(self):
        for app in ("radarr", "sonarr"):
            R = T.Builder(self.model, app).build()
            self.assertIn(FMT, R["cfs"])
            self.assertEqual(R["scores"][FMT], 100)
            specs = R["cfs"][FMT]["specifications"]
            self.assertTrue(any("LEGACYREPLACE" in json.dumps(sp) for sp in specs))
            for g in ("Dual audio (extra language)", "Not original language", "Dual audio (English title)"):
                self.assertIn("^(LEGACYREPLACE)$", json.dumps(R["cfs"][g]), (app, g))
            # never "Large x264 (other group)": a big LEGACYREPLACE x264 file would score 2450 and never be replaced
            other = json.dumps(R["cfs"]["Large x264 (other group)"])
            self.assertIn("LEGACYREPLACE", other)

    def test_relabel_hq_never_takes_a_legacyreplace_file(self):
        import inspect
        self.assertIn('"LEGACYREPLACE"', inspect.getsource(T.hq_candidates))

    def test_the_page_knows_the_label(self):
        self.assertTrue(S.is_legacy_group("LEGACYREPLACE"))
        self.assertTrue(S.LEGACY_RX.search("Movie-LEGACYREPLACE.mkv"))
        # package H: the legacy labels' words and their Score override group come from the rank data
        self.assertIn("legacyreplace", S.legacy_label_keys(S.tiers_data()))
        self.assertEqual(S.score_key_word("legacyreplace"), "Legacy import (replace, LEGACYREPLACE)")
        self.assertIn("<option value='legacyreplace'>", S.score_key_options(["legacyreplace"]))


class Problem(unittest.TestCase):
    """the kind relabel-replace acts on: a wanted language in the file, behind the track players start with"""

    def f(self, langs):
        return {"mediaInfo": {"audioLanguages": langs}}

    def test_kinds(self):
        it = {"originalLanguage": {"name": "English"}}
        self.assertIn("first audio track is hin", T.audio_order_problem(self.f("hin/eng"), it))
        self.assertIsNone(T.audio_order_problem(self.f("eng/hin"), it))           # English first: fine
        self.assertIsNone(T.audio_order_problem(self.f("hin/rus"), it))           # no English: a new copy is a search
        self.assertIn("default audio track is rus",
                      T.audio_order_problem(self.f("eng/rus"), it, default_lang="rus"))
        # the original language behind another track and no wanted one: not this kind
        self.assertIsNone(T.audio_order_problem(self.f("rus/kor"), {"originalLanguage": {"name": "Korean"}}))

    def test_no_wanted_language(self):
        it = {"originalLanguage": {"name": "English"}}
        self.assertEqual(T.audio_missing_problem(self.f("hin"), it), "audio is hin; wanted English")
        self.assertIsNone(T.audio_missing_problem(self.f("hin/eng"), it))       # the other kind
        # the 1.0.5 exclusions stay: the original language in the file is fine
        self.assertIsNone(T.audio_missing_problem(self.f("kor"), {"originalLanguage": {"name": "Korean"}}))
        self.assertIsNone(T.replace_reason_problem("no-language", self.f("eng"), it, ["English"], None, {}))

    def test_small_uses_group_audits_own_rule(self):
        def f(i, gb, g="LEGACY265"):
            return ({"id": i, "runtime": 120, "title": f"T{i}"},
                    {"id": i, "releaseGroup": g, "size": int(gb * 1e9), "relativePath": f"t{i}.mkv",
                     "quality": {"quality": {"resolution": 1080}},
                     "mediaInfo": {"videoCodec": "x265", "runTime": "2:00:00"}})
        pairs = [f(i, 8) for i in range(1, 6)] + [f(6, 1.0), f(7, 1.0, "LEGACY264")]
        small = T.small_legacy265(pairs)
        self.assertEqual(set(small), {6})                     # under 0.4 x the LEGACY265 band's median, 5+ files
        self.assertIn("LEGACY265 files at 1080p", T.replace_reason_problem("small", pairs[5][1], {}, [], None, small))
        self.assertIsNone(T.replace_reason_problem("small", pairs[0][1], {}, [], None, small))
        self.assertIsNone(T.replace_reason_problem("small", pairs[6][1], {}, [], None, small))   # x264: relabel-lo


class Command(unittest.TestCase):
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        I.Integration.setUp(self)
        for mv in self.radarr.items:
            mv["originalLanguage"] = {"name": "English"}
        hin_eng(self.file(11))                                    # Fast Five: LEGACY264, Hindi first
        hin_eng(self.file(13), "rus/eng")                         # Barbershop: LEGACY264, Russian first
        hin_eng(self.file(12))                                    # Hacksaw Ridge: Silence, not a legacy label

    def file(self, fid, mem=None):
        return next(x for x in (mem or self.radarr).files if x["id"] == fid)

    def args(self, **kw):
        return dict({"file": None, "max": T.REPLABEL_MAX, "page": True, "apply": False, "understood": False,
                     "undo": None, "only": None, "reason": None}, **kw)

    def last(self, out):
        return json.loads(out.strip().splitlines()[-1])

    def writes(self):
        return self.radarr.writes + self.sonarr.writes + self.disney.writes

    def plan_apply(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=out.split("plan file: ")[1].split()[0])
        self.assertIn("APPLY OK", out)
        self.radarr.writes.clear()
        self.sonarr.writes.clear()

    def test_before_the_plan_it_says_apply_first_and_writes_nothing(self):
        # an arr the 1.0.6 plan hasn't been applied to: no LEGACYREPLACE format yet
        gone = {c["id"] for c in self.radarr.cfs if c["name"] == FMT}
        self.radarr.cfs = [c for c in self.radarr.cfs if c["id"] not in gone]
        for p in self.radarr.profiles:
            p["formatItems"] = [fi for fi in p.get("formatItems") or [] if fi.get("format") not in gone]
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:11:LEGACY264:first-track"]))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertEqual(res["needs_plan"], ["radarr"])
        self.assertIn("apply the plan first", " ".join(res["summary"]))
        self.assertIn("apply the plan first", res["refused"][0]["why"])
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:11:LEGACY264:first-track"], apply=True,
                                                                understood=True))
        self.assertEqual(rc, 1)
        self.assertEqual(self.file(11)["releaseGroup"], "LEGACY264")
        self.assertEqual(self.writes(), [])

    def test_dry_run_lists_the_legacy_files_only(self):
        self.plan_apply()
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(only=["radarr"]))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        got = {r["file"]: (r["from"], r["to"]) for r in res["rows"]}
        self.assertEqual(got, {11: ("LEGACY264", LABEL), 13: ("LEGACY264", LABEL)})   # 12 (Silence) is not legacy
        self.assertEqual({r["reason"] for r in res["rows"]}, {"first-track"})
        self.assertIn("first audio track is hin", res["rows"][0]["problem"] + res["rows"][1]["problem"])
        self.assertIsNone(res["journal"])
        self.assertEqual(self.writes(), [])
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(only=["radarr"], page=False))
        self.assertIn(f"LEGACY264 -> {LABEL}", out)
        self.assertIn("dry run: nothing was sent", out)

    def test_no_language_reason(self):
        self.plan_apply()
        hin_eng(self.file(13), "hin")                               # Barbershop: no English at all
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(only=["radarr"], reason=["no-language"]))
        res = self.last(out)
        self.assertEqual([(r["file"], r["reason"]) for r in res["rows"]], [(13, "no-language")])
        self.assertIn("audio is hin; wanted English", res["rows"][0]["problem"])
        # the page names the reason: one that no longer holds is left alone
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:13:LEGACY264:first-track"]))
        self.assertIn("no longer has this problem", self.last(out)["refused"][0]["why"])
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:13:LEGACY264:no-language"],
                                                                  apply=True, understood=True))
        self.assertEqual(self.last(out)["rows"][0]["result"], "set")
        self.assertEqual(self.file(13)["releaseGroup"], LABEL)

    def test_small_reason_and_group_audit_lists_legacy265(self):
        self.plan_apply()
        # five LEGACY265 movies of a usual size and one starved one, all English
        base = max(x["id"] for x in self.radarr.items)
        for i in range(6):
            mid, fid = base + 1 + i, 700 + i
            self.radarr.items.append({"id": mid, "title": f"Made Up {i}", "year": 2001, "qualityProfileId":
                                      self.radarr.items[0]["qualityProfileId"], "monitored": True, "runtime": 120,
                                      "hasFile": True, "movieFile": {"id": fid}, "originalLanguage": {"name": "English"}})
            self.radarr.files.append({"id": fid, "movieId": mid, "releaseGroup": "LEGACY265",
                                      "size": int((0.8 if i == 5 else 8) * 1e9), "relativePath": f"m{i}.mkv",
                                      "quality": {"quality": {"id": 7, "name": "Bluray-1080p", "source": "bluray",
                                                              "resolution": 1080}},
                                      "mediaInfo": {"videoCodec": "x265", "audioLanguages": "eng", "runTime": "2:00:00"}})
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(only=["radarr"], reason=["small"]))
        res = self.last(out)
        self.assertEqual([(r["file"], r["reason"]) for r in res["rows"]], [(705, "small")], out)
        rc, out = self.run_cmd(T.cmd_group_audit)
        with open(os.path.join(self.model.state_dir, "group-audit.json")) as fh:
            so = json.load(fh)["instances"]["radarr"]["size_outliers"]
        self.assertIn(705, [r["file_id"] for r in so])
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:705:LEGACY265:small"], apply=True,
                                                                  understood=True))
        self.assertEqual(self.last(out)["rows"][0]["result"], "set", out)
        # a not-starved LEGACY265 file named as small: left alone
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:700:LEGACY265:small"]))
        self.assertIn("no longer far smaller", self.last(out)["refused"][0]["why"])

    def test_apply_needs_understood(self):
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, file=["radarr:11:LEGACY264:first-track"]))
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.writes(), [])

    def test_apply_changes_the_group_alone_and_journals_first(self):
        self.plan_apply()
        before = copy.deepcopy(self.file(11))
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, understood=True,
                                                                file=["radarr:11:LEGACY264:first-track"]))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertEqual([r.get("result") for r in res["rows"]], ["set"])
        f = self.file(11)
        self.assertEqual(f["releaseGroup"], LABEL)
        for k in ("quality", "sceneName", "relativePath", "mediaInfo", "size"):
            self.assertEqual(f.get(k), before.get(k), k)
        self.assertEqual(self.file(13)["releaseGroup"], "LEGACY264")          # not pressed: untouched
        self.assertEqual(self.radarr.writes, [("PUT", "/moviefile/11")])      # no search, no delete, no rename
        self.assertTrue(res["journal"].startswith("replace-label-"))
        with open(os.path.join(self.model.state_dir, "journals", res["journal"])) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        r = rows[0]
        self.assertEqual((r["instance"], r["file"], r["kind"], r["body"], r["old"], r["reason"]),
                         ("radarr", 11, T.REPLABEL_KIND, {"releaseGroup": LABEL}, {"releaseGroup": "LEGACY264"},
                          "first-track"))
        for word in ("mediaInfo", "relativePath", "sceneName", "movieId", "quality"):
            self.assertNotIn(word, json.dumps(rows))                           # never the record
        # the arr now scores it as the low format (the plan built it)
        scored = self.radarr.get("/moviefile/11")
        self.assertIn(FMT, [c["name"] for c in scored["customFormats"]])
        self.assertNotIn("Legacy import x264", [c["name"] for c in scored["customFormats"]])

    def test_each_file_is_read_again_right_before_its_write(self):
        self.plan_apply()
        # the label the import check saw differs now: never sent
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, understood=True,
                                                                file=["radarr:11:LEGACY265:first-track"]))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertIn("changed since", res["refused"][0]["why"])
        self.assertEqual(self.writes(), [])
        # an upgrade lands between the list and the write: left alone
        orig, calls = T._reslabel_read, []

        def read(cli, app, fid):
            calls.append(fid)
            if len(calls) == 2:
                self.file(fid)["releaseGroup"] = "Silence"
            return orig(cli, app, fid)
        with mock.patch.object(T, "_reslabel_read", read):
            rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, understood=True,
                                                                    file=["radarr:11:LEGACY264:first-track"]))
        res = self.last(out)
        self.assertEqual(res["rows"][0]["result"], "changed")
        self.assertIn("1 left alone (changed since the list)", "; ".join(res["summary"]))
        self.assertEqual(self.writes(), [])
        # the audio was fixed meanwhile (English first now): left alone too
        self.file(11)["releaseGroup"] = "LEGACY264"
        hin_eng(self.file(11), "eng/hin")
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, understood=True,
                                                                file=["radarr:11:LEGACY264:first-track"]))
        self.assertIn("no longer has this problem", self.last(out)["refused"][0]["why"])
        # gone (replaced: a new id): counted, nothing sent
        self.radarr.files = [x for x in self.radarr.files if x["id"] != 11]
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:11:LEGACY264:first-track"]))
        self.assertIn("1 no longer exist", "; ".join(self.last(out)["summary"]))
        self.assertEqual(self.writes(), [])

    def test_remux_keep_and_unmonitored_are_left_as_they_are(self):
        self.plan_apply()
        self.file(11)["quality"] = {"quality": {"id": 30, "name": "Remux-1080p", "source": "bluray",
                                                "resolution": 1080, "modifier": "remux"}}
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:11:LEGACY264:first-track"]))
        self.assertIn("a remux", self.last(out)["refused"][0]["why"])
        self.file(11).pop("quality")
        mv = next(x for x in self.radarr.items if x["id"] == 3)
        mv["monitored"] = False
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:13:LEGACY264:first-track"]))
        self.assertIn("isn't monitored", self.last(out)["refused"][0]["why"])
        mv["monitored"] = True
        keep = next(p for p in self.radarr.profiles if p["name"].endswith("Keep")) if any(
            p["name"].endswith("Keep") for p in self.radarr.profiles) else None
        prof = keep or self.radarr.profiles[0]
        prof["upgradeAllowed"] = False
        mv["qualityProfileId"] = prof["id"]
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(file=["radarr:13:LEGACY264:first-track"]))
        self.assertIn("upgrades turned off", self.last(out)["refused"][0]["why"])
        self.assertEqual(self.writes(), [])

    def test_protected_and_unknown_libraries_are_refused(self):
        self.disney.items = [{"id": 9, "title": "Made Up Walk", "year": 2002, "qualityProfileId": 1,
                              "monitored": True, "originalLanguage": {"name": "English"}}]
        self.disney.files = [hin_eng({"id": 91, "movieId": 9, "releaseGroup": "LEGACY264", "relativePath": "x.mkv"})]
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, understood=True,
                                                          file=["radarr-archive:91:LEGACY264:first-track"]))
        self.assertIn("protected", str(e.exception))
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_relabel_replace, **self.args(file=["nope:91:LEGACY264:first-track"]))
        # the whole-library scan leaves the protected one out
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(only=["radarr-archive"]))
        self.assertEqual(self.last(out)["rows"], [])
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.file(91, self.disney)["releaseGroup"], "LEGACY264")

    def test_bad_file_arguments_and_the_cap(self):
        for bad in ("radarr:11", "radarr:11:FLUX:first-track", "radarr:11:LEGACY264:first-track --apply",
                    "../x:11:LEGACY264:first-track", "radarr:0:LEGACY264:first-track",
                    "radarr:11:LEGACYREPLACE:first-track", "radarr:11:LEGACY264", "radarr:11:LEGACY264:other"):
            with self.assertRaises(T.Abort, msg=bad):
                self.run_cmd(T.cmd_relabel_replace, **self.args(file=[bad]))
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_relabel_replace, **self.args(
                file=[f"radarr:{i}:LEGACY264:first-track" for i in range(1, T.REPLABEL_MAX + 2)]))
        self.plan_apply()
        with mock.patch.object(T, "REPLABEL_MAX", 1):
            rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(apply=True, understood=True, max=10 ** 6,
                                                                    only=["radarr"]))
        res = self.last(out)
        self.assertEqual((len(res["rows"]), res["more"]), (1, 1))
        self.assertEqual(len(self.radarr.writes), 1)

    def test_undo_puts_the_old_label_back_and_leaves_a_replaced_file(self):
        self.plan_apply()
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(
            apply=True, understood=True, file=["radarr:11:LEGACY264:first-track", "radarr:13:LEGACY264:first-track"]))
        j = os.path.join(self.model.state_dir, "journals", self.last(out)["journal"])
        self.assertEqual(self.file(13)["releaseGroup"], LABEL)
        self.file(13)["releaseGroup"] = "QxR"                                   # upgraded since
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(undo=j))     # the page's dry run
        res = self.last(out)
        self.assertFalse(res["apply"])
        self.assertEqual(res["rows"], [{"title": "Fast Five (2011)", "change": "release group (radarr; first-track)",
                                        "from": LABEL, "to": "LEGACY264"}])
        self.assertEqual(len(self.radarr.writes), n)
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_relabel_replace, **self.args(undo=j, apply=True))
        mv = next(m for m in self.radarr.items if m["id"] == self.file(11)["movieId"])        # 1.3.0 (C14-2): another title's now
        with mock.patch.dict(mv, title="Another Movie", tmdbId=999):
            rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(undo=j, apply=True, understood=True))
        self.assertEqual((self.last(out)["rows"], len(self.radarr.writes)), ([], n))
        self.assertIn("left alone: that number is Another Movie", out)
        self.assertIn("--understood", str(e.exception))
        rc, out = self.run_cmd(T.cmd_relabel_replace, **self.args(undo=j, apply=True, understood=True))
        res = self.last(out)
        self.assertTrue(res["ok"] and res["apply"])
        self.assertEqual(self.file(11)["releaseGroup"], "LEGACY264")
        self.assertEqual(self.file(13)["releaseGroup"], "QxR")
        self.assertIn("1 left alone (their label changed since)", " ".join(res["summary"]))
        self.assertTrue(glob.glob(os.path.join(self.model.state_dir, "journals", "replace-label-undo-*.jsonl")))
        # the page names its journal by name only and offers the button; an undo's own journal never
        name = os.path.basename(j)
        self.assertEqual(S.undo_spec(name)["argv"], ["relabel-replace", "--undo"])
        self.assertIsNone(S.undo_spec("replace-label-undo-20261215-101010.jsonl"))
        self.assertIsNone(S.undo_spec("../" + name))
        self.assertEqual(S.journal_undo(name, j), ["relabel-replace", "--undo", j])
        self.assertIsNone(S.journal_undo("replace-label-undo-20261215-101010.jsonl", j))
        self.assertEqual(S.journal_words(name).split(",")[0], "Low score for a new copy")

    def test_import_check_rows_carry_the_stored_group(self):
        rc, out = self.run_cmd(T.cmd_import_check, days=0)
        with open(os.path.join(self.model.state_dir, "import-check.json")) as fh:
            rows = {r["file_id"]: r for r in json.load(fh)["instances"]["radarr"]["rows"]}
        self.assertEqual(rows[11]["group"], "LEGACY264")
        self.assertIn("first audio track is hin", " ".join(rows[11]["problems"]))


def ic_row(fid, item, title, problem, group, season=None):
    return {"title": title, "year": 2011, "season": season, "item_id": item, "file_id": fid, "group": group,
            "file": f"{title}.2011.1080p.BluRay.x264-{group}.mkv", "problems": [problem]}


HIN = "first audio track is hin (hin/eng); players start with it"


class Page(D.HttpBase):
    """To fix → Audio language: the advice, the row's button and the gate (service side, and over HTTP)"""
    PW = "correct horse battery"
    ROW = "language:radarr:t:11:first"

    def setUp(self):
        super().setUp()
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.report = {"at": "2026-12-15T10:00:00", "instances": {
            "radarr": {"app": "radarr", "rows": [
                ic_row(1011, 11, "Made Up Ride", HIN, "LEGACY265"),
                ic_row(1012, 12, "Made Up Walk", HIN, "FLUX"),
                ic_row(1013, 13, "Made Up Run", "audio is rus; wanted English", "LEGACY264")]},
            "radarr-archive": {"app": "radarr", "rows": [ic_row(2011, 21, "Made Up Swim", HIN, "LEGACY264")]}}}
        self.write_report()
        self.ran = []
        self.out = {"ok": True, "rows": [{"library": "radarr", "file": 1011, "title": "Made Up Ride (2011)",
                                          "name": "Made Up Ride.mkv", "from": "LEGACY265", "to": LABEL,
                                          "problem": HIN, "reason": "first-track"}],
                    "refused": [], "more": 0, "needs_plan": [], "format": FMT, "label": LABEL,
                    "summary": ["1 legacy-labeled file(s) whose audio starts with an unwanted language can get "
                                "LEGACYREPLACE"], "journal": None}

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else dict(
                self.out, rows=[dict(self.out["rows"][0], result="set")], journal="replace-label-20261215-101010.jsonl",
                summary=self.out["summary"] + ["1 relabeled"])
            return subprocess.CompletedProcess(args, 0, "banner\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def write_report(self):
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, S.REPORTS["import-check"]), "w") as fh:
            json.dump(self.report, fh)

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": self.PW, "again": self.PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def lang_items(self):
        return {i["id"]: i for i in self.svc.fix_items() if i["area"] == "language"}

    def test_advice_leads_with_the_media_server_and_names_the_one_set_up(self):
        self.svc.cfg["plex"] = {"url": "http://plex"}
        it = self.lang_items()
        a = it["language:radarr:t:12:first"]["fix"]
        # 1.1.3 (FIX-9): the setting first, then why; a note says how this block differs from the legacy one (V5)
        self.assertTrue(a.startswith("In Plex, set each user's preferred audio language to English"), a)
        self.assertIn("nothing to download", a)
        self.assertIn(S.LANG_FIRST_PLAIN_NOTE, a)
        self.assertIn("Settings → Account → Languages", a)
        self.assertNotIn("Jellyfin", a)
        self.assertLess(a.index("Plex"), a.index("MKVToolNix"))
        self.assertIn("Advanced (below)", a)                       # MKVToolNix stays only as the fold
        self.assertTrue(S.fix_area_cmd("language", a))
        self.assertNotIn("Let the upgrade search replace", a)      # FLUX: not a legacy label, no legacy button
        # 1.1.2 (74): a real group in a Managed library gets relabel-real's own button instead (tests/test_not_first_real)
        self.assertEqual(it["language:radarr:t:12:first"]["gate"]["action"], S.REALLOW_POST)
        self.svc.cfg.pop("plex")
        self.svc.cfg["jellyfin"] = {"url": "http://jf"}
        a = self.lang_items()["language:radarr:t:12:first"]["fix"]
        self.assertIn("In Jellyfin", a)
        self.assertIn("Playback", a)
        self.svc.cfg.pop("jellyfin")
        a = self.lang_items()["language:radarr:t:12:first"]["fix"]
        self.assertIn("in your media server", a)                   # none set up: all three named

    def test_the_legacy_row_offers_the_button_and_says_what_it_does(self):
        it = self.lang_items()
        r = it["language:radarr:t:11:first"]
        self.assertEqual(r["gate"]["action"], S.REPLABEL_POST)
        self.assertEqual(r["gate"]["fields"], {"id": "language:radarr:t:11:first"})
        self.assertEqual(r["gate"]["label"], "Let the upgrade search replace it…")
        self.assertIn("To get a new copy instead, Let the upgrade search replace…", r["fix"])
        self.assertLess(r["fix"].index("nothing to download"), r["fix"].index("new copy"))
        g = it["language:radarr:t:13:audio"]["gate"]                     # no English in the file, a legacy label
        self.assertEqual(g["fields"], {"id": "language:radarr:t:13:audio"})
        self.assertTrue(it["language:radarr:t:13:audio"]["fix"].startswith(
            "Press Let the upgrade search replace…"))
        self.assertNotIn("gate", it["language:radarr-archive:t:21:first"])   # read-only library
        S.PAGE_AUTH_FN = lambda: True
        html_ = S.fix_actions(r, back="/fix?area=language")
        self.assertIn(f"action='{S.REPLABEL_POST}'", html_)
        self.assertIn("Let the upgrade search replace it…", html_)
        self.assertNotIn("class='del'", html_.split(S.REPLABEL_POST)[1][:300])   # not a red button
        bar = S.replabel_bulk_button(list(it.values()))
        self.assertIn(f"formaction='{S.REPLABEL_POST}'", bar)
        self.assertEqual(S.replabel_bulk_button([it["language:radarr:t:12:first"]]), "")

    def test_rows_map_to_files_from_the_report_only(self):
        rows = self.svc.replabel_rows()
        self.assertEqual(rows["language:radarr:t:11:first"]["files"], [(1011, "LEGACY265", "first-track")])
        self.assertEqual(rows["language:radarr:t:13:audio"]["files"], [(1013, "LEGACY264", "no-language")])
        self.assertTrue(rows["language:radarr:t:11:first"]["ok"])
        self.assertFalse(rows["language:radarr-archive:t:21:first"]["ok"])
        self.assertIn("Read only", rows["language:radarr-archive:t:21:first"]["why"])
        self.assertNotIn("language:radarr:t:12:first", rows)                # FLUX
        with self.assertRaises(ValueError) as e:            # no page password yet: off
            self.svc.replabel_argv([self.ROW])
        self.assertIn("page password", str(e.exception))
        self.login()
        argv, left, over = self.svc.replabel_argv([self.ROW, "language:radarr-archive:t:21:first", "x;rm"])
        self.assertEqual(self.svc.replabel_argv(["language:radarr:t:13:audio"])[0][-1],
                         "--file=radarr:1013:LEGACY264:no-language")
        self.assertEqual(argv, ["relabel-replace", "--page", f"--max={S.REPLABEL_MAX}",
                                "--file=radarr:1011:LEGACY265:first-track"])
        self.assertEqual((left, over), (2, 0))
        with self.assertRaises(ValueError):
            self.svc.replabel_argv(["language:radarr:t:12:first"])

    def test_size_rows_of_legacy265_files(self):
        ga = {"at": "2026-12-15T10:00:00", "instances": {"radarr": {"app": "radarr", "rows": [], "size_outliers": [
            {"title": "Made Up Hop", "year": 2003, "group": "legacy265", "group_name": "LEGACY265", "res": 1080,
             "codec": "x265", "gbh": 0.4, "median": 4.1, "n": 9, "file": "Made Up Hop.mkv", "item_id": 31,
             "file_id": 3101},
            {"title": "Made Up Skip", "year": 2004, "group": "flux", "group_name": "FLUX", "res": 1080,
             "codec": "x265", "gbh": 0.4, "median": 4.1, "n": 9, "file": "Made Up Skip.mkv", "item_id": 32,
             "file_id": 3201}]}}}
        with open(os.path.join(self.svc.state_dir, S.REPORTS["group-audit"]), "w") as fh:
            json.dump(ga, fh)
        rows = self.svc.replabel_rows()
        self.assertEqual(rows["size:radarr:3101"]["files"], [(3101, "LEGACY265", "small")])
        self.assertNotIn("size:radarr:3201", rows)                 # a real group: Replace file… only
        it = {i["id"]: i for i in self.svc.fix_items() if i["area"] == "size"}
        self.assertEqual(it["size:radarr:3101"]["gate"]["fields"], {"id": "size:radarr:3101"})
        self.assertIn("legacy import label scores it so high", it["size:radarr:3101"]["fix"])
        self.assertNotIn("gate", it["size:radarr:3201"])
        ck = self.login()
        code, body, _ = self.req("POST", S.REPLABEL_POST, self.html(ck), {"id": "size:radarr:3101"})
        self.assertEqual(code, 200)
        self.assertEqual(self.argv(0)[-1], "--file=radarr:3101:LEGACY265:small")
        self.assertIn("href='/fix?area=size'", body.decode())

    def test_the_service_caps_a_press(self):
        self.report["instances"]["radarr"]["rows"] = [ic_row(5000 + i, 500 + i, f"Made Up {i}", HIN, "LEGACY264")
                                                      for i in range(S.REPLABEL_MAX + 5)]
        self.write_report()
        self.login()
        ids = list(self.svc.replabel_rows())
        argv, left, over = self.svc.replabel_argv(ids)
        self.assertEqual(len([a for a in argv if a.startswith("--file=")]), S.REPLABEL_MAX)
        self.assertEqual(over, 5)

    def argv(self, n):
        a = self.ran[n]
        return a[a.index("relabel-replace"):]

    def test_off_without_a_password(self):
        code, _, h = self.req("POST", S.REPLABEL_POST, self.html(), {"id": self.ROW})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_dry_run_then_confirmed_with_fixed_arguments(self):
        ck = self.login()
        code, body, _ = self.req("POST", S.REPLABEL_POST, self.html(ck), {"id": self.ROW})
        body = body.decode()
        self.assertEqual(code, 200, body)
        want = ["relabel-replace", "--page", f"--max={S.REPLABEL_MAX}", "--file=radarr:1011:LEGACY265:first-track"]
        self.assertEqual(self.argv(0), want)
        self.assertIn("dlg-warn", body)
        self.assertIn(S._e(S.low_score_check(S.REPLABEL_UNDERSTOOD, 1, 0)), body)
        self.assertIn(f"name=id value='{S._e(self.ROW)}'", body)
        # without the tick box: refused, nothing more runs
        code, _, h = self.req("POST", S.REPLABEL_POST, self.html(ck), {"id": self.ROW, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(self.ran), 1)
        self.assertIn("name=file value='radarr:1011:LEGACY265:first-track'", body)   # the list shown goes back
        code, _, h = self.req("POST", S.REPLABEL_POST, self.html(ck), {"id": self.ROW, "confirmed": "1",
                                                                         "understood": "1",
                                                                         "file": "radarr:1011:LEGACY265:first-track"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/fix?area=language&msg="), h["Location"])
        self.assertEqual(self.argv(1), want + ["--apply", "--understood"])
        msg = list(self.svc.flash.values())[-1]
        self.assertIn("normal pace", msg)
        self.assertIn("Undo this run… on Activity log → Undo", msg)
        # cross-origin: refused before anything runs
        code, _, _ = self.req("POST", S.REPLABEL_POST, dict(ck, Accept="text/html",
                                                              Origin="http://evil.example"), {"id": self.ROW})
        self.assertEqual(code, 403)
        self.assertEqual(len(self.ran), 2)

    def test_confirm_page(self):
        p = {"ids": ["language:radarr:t:11:first"], "rows": [{"title": "Made Up Ride (2011)", "name": "x.mkv",
                                                        "library": "radarr", "from": "LEGACY265", "to": LABEL,
                                                        "problem": HIN, "reason": "first-track"}],
             "refused": [], "left": 0, "more": 0, "needs_plan": [], "format": FMT, "label": LABEL, "summary": []}
        h = S.render_replabel_confirm(p)
        self.assertIn("Let the upgrade search replace 1 file?", h)
        self.assertIn("dlg-warn", h)                                   # amber: the label can be put back
        self.assertIn(S.low_score_check(S.REPLABEL_UNDERSTOOD, 1, 0), h)  # the tick box
        self.assertIn("Give 1 file the low score", h)
        self.assertIn("deletes, moves, renames and searches nothing", h)   # what stays
        self.assertIn("downloads a new copy", h)                         # what happens later
        self.assertIn("Undo this run…", h)
        self.assertIn("Recycle Bin", h)
        self.assertIn("the first audio track is Hindi", h)
        self.assertIn("a wanted language is in it, but not first", h)
        self.assertIn("value='language:radarr:t:11:first'", h)
        # the format isn't in the arr yet: says the order, no button
        h = S.render_replabel_confirm(dict(p, rows=[], needs_plan=["radarr"]))
        self.assertIn("Apply the plan first", h)
        self.assertIn("href='/changes#plan'", h)
        self.assertNotIn(S.low_score_check(S.REPLABEL_UNDERSTOOD, 1, 0), h)
        self.assertNotIn("the low score</button>", h)

    def test_gate_is_a_fixed_shape_and_never_a_job(self):
        self.assertEqual(S.REPLABEL_POST, "/fix/replace-label")
        self.assertIn(S.REPLABEL_POST, S.FIX_GATES)
        self.assertNotIn("relabel-replace", S.RUN_NOW)
        self.assertIn("replabel-preview", S.ACT_READS)
        self.assertNotIn("replabel", S.ACT_READS)
        self.assertEqual(S.REPLABEL_MAX, T.REPLABEL_MAX)
        self.assertEqual(S.REPLABEL_UNDERSTOOD, T.REPLABEL_UNDERSTOOD)
        self.assertTrue(S.REPLABEL_JOURNAL_RX.pattern.endswith("\\Z"))
        with open(os.path.join(os.path.dirname(HERE), "docs", "write-gates.md"), encoding="utf-8") as fh:
            wg = fh.read()
        for want in ("`/fix/replace-label`", "relabel-replace", "replace-label-", "Let the upgrade search replace"):
            self.assertIn(want, wg)


if __name__ == "__main__":
    unittest.main()
