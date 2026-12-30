"""fix-resolution-label and To fix → 4K HDR's Set to 1080p… (docs/write-gates.md, "Set the quality label from To
fix"): a file the arr labels 2160p whose measured video is smaller gets the label of the same source at the measured
resolution, through the file editor's one exact shape (unchanged), repair-quality's library rule, a dry run, a confirm
with a tick box checked by the service and arrtool, a cap per press in both, a re-check right before each send, a
journal first (no full record) and its own undo. Offline (MemArr). Made-up titles only."""
import copy, glob, json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_decisions as D  # noqa: E402


def rq(i, name, src, res, mod="none"):
    return {"id": i, "name": name, "source": src, "resolution": res, "modifier": mod}


# Radarr's quality list (the shapes of its /qualitydefinition), a subset
BR4K, BR1080, BR720, BR480 = (rq(19, "Bluray-2160p", "bluray", 2160), rq(7, "Bluray-1080p", "bluray", 1080),
                              rq(6, "Bluray-720p", "bluray", 720), rq(20, "Bluray-480p", "bluray", 480))
WEB4K, WEB1080 = rq(18, "WEBDL-2160p", "webdl", 2160), rq(3, "WEBDL-1080p", "webdl", 1080)
RMX4K, RMX1080 = rq(31, "Remux-2160p", "bluray", 2160, "remux"), rq(30, "Remux-1080p", "bluray", 1080, "remux")
RADARR_Q = [BR4K, BR1080, BR720, BR480, WEB4K, WEB1080, RMX4K, RMX1080]
# Sonarr's: no modifier; a Remux is its own source
SON4K, SON1080 = ({"id": 19, "name": "Bluray-2160p", "source": "bluray", "resolution": 2160},
                  {"id": 7, "name": "Bluray-1080p", "source": "bluray", "resolution": 1080})
SONARR_Q = [SON4K, SON1080, {"id": 21, "name": "Bluray-2160p Remux", "source": "blurayRaw", "resolution": 2160},
            {"id": 20, "name": "Bluray-1080p Remux", "source": "blurayRaw", "resolution": 1080}]
REV = {"version": 2, "real": 0, "isRepack": False}


def qdefs(qs):
    return [{"id": k, "quality": dict(q), "title": q["name"]} for k, q in enumerate(qs, 1)]


def held(q, video, **kw):
    mi = {"videoCodec": "x264", "audioCodec": "DTS", "runTime": "1:50:00"}
    if video:
        mi["resolution"] = video
    return dict({"quality": {"quality": dict(q), "revision": dict(REV)}, "mediaInfo": mi}, **kw)


class Target(unittest.TestCase):
    """the label it becomes: the same source at measured_res's resolution, from Radarr/Sonarr's own list"""

    def to(self, q, video, quals=RADARR_Q):
        tgt, why = T.reslabel_target(held(q, video), quals)
        return (tgt or {}).get("name"), why

    def test_the_owners_examples_become_1080p(self):
        # Cowboys & Aliens 1920x800, Four Lions 1920x1040, Molly's Game 1920x808, She's Having a Baby 1920x1080,
        # St. Elmo's Fire 1920x800: all labeled Bluray-2160p
        for v in ("1920x800", "1920x1040", "1920x808", "1920x1080", "1920x800"):
            self.assertEqual(self.to(BR4K, v), ("Bluray-1080p", ""), v)

    def test_the_source_and_modifier_stay(self):
        self.assertEqual(self.to(WEB4K, "1920x800")[0], "WEBDL-1080p")
        self.assertEqual(self.to(RMX4K, "1920x1080")[0], "Remux-1080p")
        self.assertEqual(self.to(SON4K, "1920x1080", SONARR_Q)[0], "Bluray-1080p")
        self.assertEqual(self.to(SONARR_Q[2], "1920x1080", SONARR_Q)[0], "Bluray-1080p Remux")

    def test_smaller_frames(self):
        self.assertEqual(self.to(BR4K, "1280x536")[0], "Bluray-720p")
        self.assertEqual(self.to(BR4K, "640x272")[0], "Bluray-480p")

    def test_refusals(self):
        name, why = self.to(BR4K, "3840x1600")                     # a 4K frame: the label is right
        self.assertIsNone(name)
        self.assertIn("4K frame", why)
        name, why = self.to(BR4K, "")                              # no measured resolution
        self.assertIsNone(name)
        self.assertIn("no measured resolution", why)
        name, why = self.to(BR1080, "1280x536")                    # never from a label under 2160p (never upward)
        self.assertIsNone(name)
        self.assertIn("not labeled 2160p", why)
        name, why = self.to(RMX4K, "1280x536")                     # no Remux-720p: no guess
        self.assertIsNone(name)
        self.assertIn("has no Remux-2160p quality at 720p", why)
        two = RADARR_Q + [rq(40, "Bluray-1080p Other", "bluray", 1080)]
        name, why = self.to(BR4K, "1920x800", two)
        self.assertIsNone(name)
        self.assertIn("more than one", why)


class Command(unittest.TestCase):
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        I.Integration.setUp(self)
        self.radarr.qdefs = qdefs(RADARR_Q)
        self.sonarr.qdefs = qdefs(SONARR_Q)
        self.file(12).update(held(BR4K, "1920x800", relativePath="Made Up Ride (2011) [Bluray-2160p]-GRP.mkv"))
        self.file(13).update(held(BR4K, "1280x536", relativePath="Made Up Walk (2002) [Bluray-2160p]-GRP.mkv"))
        self.file(11).update(held(BR4K, "3840x1600", relativePath="Real Four K (2011) [Bluray-2160p]-GRP.mkv"))
        self.clients["radarr-4k"] = (T.MemArr("radarr", [], [], qdefs(RADARR_Q), version="6.4.4"), "radarr", "6.4.4")
        inner = T.connect

        def connect(model, only=None, **kw):
            out = inner(model, only, **kw)
            for k, (c, app, v) in out.items():       # what the real connect sets on a listed rename-only library
                if isinstance(c, I.Guarded):
                    c.rule.allow_quality_repair = bool(model.protected(k) and model.rename_ok(k) and
                                                       k in T.quality_repair_libraries(model))
            return out
        T.connect = connect

    def file(self, fid, mem=None):
        return next(x for x in (mem or self.radarr).files if x["id"] == fid)

    def args(self, **kw):
        return dict({"file": None, "max": T.RESLABEL_MAX, "page": True, "apply": False, "understood": False,
                     "undo": None, "only": None}, **kw)

    def last(self, out):
        return json.loads(out.strip().splitlines()[-1])

    def writes(self):
        return self.radarr.writes + self.sonarr.writes + self.disney.writes

    def test_dry_run_lists_old_to_new_and_writes_nothing(self):
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(only=["radarr"]))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        got = {r["file"]: (r["from"], r["to"], r["video"], r["library"]) for r in res["rows"]}
        self.assertEqual(got, {12: ("Bluray-2160p", "Bluray-1080p", "1920x800", "radarr"),
                               13: ("Bluray-2160p", "Bluray-720p", "1280x536", "radarr")})
        self.assertIsNone(res["journal"])
        self.assertEqual(self.writes(), [])
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(only=["radarr"], page=False))
        self.assertIn("Bluray-2160p -> Bluray-1080p", out)
        self.assertIn("dry run: nothing was sent", out)

    def test_apply_needs_understood(self):
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_fix_resolution_label, **self.args(apply=True, file=["radarr:12:19:1920x800"]))
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.writes(), [])

    def test_apply_sets_the_label_alone_through_the_editor_gate_and_journals_first(self):
        before = copy.deepcopy(self.file(12))
        sent = []
        orig = self.radarr.put

        def put(p, b):
            sent.append((p, copy.deepcopy(b)))
            return orig(p, b)
        self.radarr.put = put
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr:12:19:1920x800"]))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertEqual([r.get("result") for r in res["rows"]], ["set"])
        f = self.file(12)
        self.assertEqual(f["quality"]["quality"], BR1080)
        self.assertEqual(f["quality"]["revision"], REV)                    # revision kept
        for k in ("releaseGroup", "sceneName", "relativePath", "mediaInfo"):
            self.assertEqual(f.get(k), before.get(k), k)                   # nothing else changed
        self.assertEqual(self.file(13)["quality"]["quality"], BR4K)        # not pressed: untouched
        self.assertEqual(self.radarr.writes, [("PUT", "/moviefile/editor")])   # no rename, no search, no delete
        # the body is the editor's one shape, unchanged (quality_editor_refusal: the gate Client._req checks)
        self.assertEqual(T.QUALITY_EDITOR["radarr"], ("/moviefile/editor", "movieFileIds"))
        self.assertEqual([p for p, _ in sent], ["/moviefile/editor"])
        self.assertEqual(T.quality_editor_refusal("radarr", "PUT", *sent[0]), "")
        self.assertEqual(set(sent[0][1]), {"movieFileIds", "quality"})
        with open(os.path.join(self.model.state_dir, "journals", res["journal"])) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertTrue(res["journal"].startswith("res-label-"))
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        r = rows[0]
        self.assertEqual((r["instance"], r["file"], r["title"], r["kind"]),
                         ("radarr", 12, "Hacksaw Ridge (2016)", T.RESLABEL_KIND))
        self.assertEqual(r["old"]["quality"]["name"], "Bluray-2160p")
        self.assertEqual(r["body"]["quality"]["quality"]["name"], "Bluray-1080p")
        self.assertEqual(set(r["body"]), {"movieFileIds", "quality"})
        for word in ("mediaInfo", "relativePath", "releaseGroup", "sceneName", "movieId"):
            self.assertNotIn(word, json.dumps(rows))                       # never the record

    def test_the_real_client_lets_this_body_through_and_nothing_wider(self):
        cli = T.Client("http://fake", "k", "radarr", "radarr", False, retry_waits=[])
        got = []
        cli._send = lambda m, p, d: got.append((m, p)) or []
        body = {"movieFileIds": [12], "quality": {"quality": BR1080, "revision": REV}}
        cli.put("/moviefile/editor", body)
        self.assertEqual(got, [("PUT", "/moviefile/editor")])
        with self.assertRaises(T.Abort):
            cli.put("/moviefile/editor", dict(body, relativePath="x"))

    def test_undo_restores_and_leaves_a_label_changed_since(self):
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr:12:19:1920x800", "radarr:13:19:1280x536"]))
        j = os.path.join(self.model.state_dir, "journals", self.last(out)["journal"])
        self.assertEqual(self.file(13)["quality"]["quality"], BR720)
        self.file(13)["quality"]["quality"] = dict(BR1080)                 # changed by hand since
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(page=False, undo=j))
        self.assertIn("Bluray-1080p -> Bluray-2160p", out)
        self.assertIn("1 file(s) would be put back", out)
        self.assertEqual(len(self.radarr.writes), n)                       # the dry run writes nothing
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(page=False, undo=j, apply=True))
        self.assertIn("1 file(s) put back; 1 left alone (their label changed since)", out)
        self.assertEqual(self.file(12)["quality"]["quality"], BR4K)
        self.assertEqual(self.file(12)["quality"]["revision"], REV)
        self.assertEqual(self.file(13)["quality"]["quality"], BR1080)
        # repair-quality's undo leaves this journal alone; and the Activity log offers this command's own undo
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=j)
        self.assertIn("nothing to undo", out)
        name = os.path.basename(j)
        self.assertEqual(S.journal_undo(name, j), ["fix-resolution-label", "--undo", j])
        self.assertIsNone(S.journal_undo("res-label-undo-20261214-101010.jsonl", j))
        self.assertEqual(S.journal_words(name).split(",")[0], "Quality label set")

    def test_page_undo_lists_rows_and_needs_understood(self):
        # 1.0.5: the page's Undo this run… (the journal-undo gate): --page is the dry run's JSON, --page --apply
        # refuses without the tick box before anything is read
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr:12:19:1920x800"]))
        j = os.path.join(self.model.state_dir, "journals", self.last(out)["journal"])
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(undo=j))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertFalse(res["apply"])
        self.assertEqual(res["rows"], [{"title": "Hacksaw Ridge (2016)", "change": "quality label (radarr)",
                                        "from": "Bluray-1080p", "to": "Bluray-2160p"}])
        self.assertEqual(len(self.radarr.writes), n)
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_fix_resolution_label, **self.args(undo=j, apply=True))
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(len(self.radarr.writes), n)
        mv = next(m for m in self.radarr.items if m["id"] == self.file(12)["movieId"])        # 1.3.0 (C14-2): another title's now
        with mock.patch.dict(mv, title="Another Movie", tmdbId=999):
            rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(undo=j, apply=True, understood=True))
        self.assertEqual((self.last(out)["rows"], len(self.radarr.writes)), ([], n))
        self.assertIn("left alone: that number is Another Movie", out)
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(undo=j, apply=True, understood=True))
        res = self.last(out)
        self.assertTrue(res["ok"] and res["apply"])
        self.assertEqual(self.file(12)["quality"]["quality"], BR4K)
        self.assertTrue(glob.glob(os.path.join(self.model.state_dir, "journals", "res-label-undo-*.jsonl")))
        # the page names its journal by name only (undo_spec), and offers the button
        self.assertEqual(S.undo_spec(os.path.basename(j))["argv"], ["fix-resolution-label", "--undo"])

    def test_undo_stops_at_the_cap(self):
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr:12:19:1920x800", "radarr:13:19:1280x536"]))
        j = os.path.join(self.model.state_dir, "journals", self.last(out)["journal"])
        with mock.patch.object(T, "RESLABEL_MAX", 1):
            rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(undo=j, apply=True, understood=True))
        res = self.last(out)
        self.assertEqual(len(res["rows"]), 1)
        self.assertIn("1 more than this run's cap of 1: undo again for the rest", "; ".join(res["summary"]))
        self.assertEqual(sum(1 for f in (self.file(12), self.file(13)) if f["quality"]["quality"] == BR4K), 1)

    def test_a_file_changed_since_the_list_is_left_alone(self):
        # the 4K HDR check saw another label (or frame): never sent
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr:12:7:1920x800", "radarr:13:19:1920x800"]))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertEqual([r["why"][:13] for r in res["refused"]], ["changed since"] * 2)
        self.assertEqual(self.writes(), [])
        # changed between the list and the write (the re-read right before the send): left alone
        orig, calls = T._reslabel_read, []

        def read(cli, app, fid):
            calls.append(fid)
            if len(calls) == 2:
                self.file(fid)["quality"]["quality"] = dict(BR1080)       # an upgrade landed meanwhile
            return orig(cli, app, fid)
        with mock.patch.object(T, "_reslabel_read", read):
            rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
                apply=True, understood=True, file=["radarr:12:19:1920x800"]))
        res = self.last(out)
        self.assertEqual(res["rows"][0]["result"], "changed")
        self.assertIn("1 left alone (changed since the list)", "; ".join(res["summary"]))
        self.assertEqual(self.writes(), [])
        # gone (deleted, or replaced: a new id): counted, nothing sent
        self.radarr.files = [x for x in self.radarr.files if x["id"] != 12]
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(file=["radarr:12:19:1920x800"]))
        self.assertIn("1 no longer exist", "; ".join(self.last(out)["summary"]))

    def test_4k_frames_and_no_resolution_are_never_touched(self):
        self.file(13)["mediaInfo"].pop("resolution")
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr:11:19:3840x1600"]))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertIn("4K frame", res["refused"][0]["why"])
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(only=["radarr"]))
        self.assertEqual([r["file"] for r in self.last(out)["rows"]], [12])     # 13 has no measured frame now
        self.assertEqual(self.writes(), [])

    def test_the_cap(self):
        with self.assertRaises(T.Abort):                                   # more files than a press takes
            self.run_cmd(T.cmd_fix_resolution_label, **self.args(
                file=[f"radarr:{i}:19:1920x800" for i in range(1, T.RESLABEL_MAX + 2)]))
        with mock.patch.object(T, "RESLABEL_MAX", 1):
            rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
                apply=True, understood=True, max=10 ** 6, only=["radarr"]))
        res = self.last(out)
        self.assertEqual((len(res["rows"]), res["more"]), (1, 1))
        self.assertEqual(self.radarr.writes, [("PUT", "/moviefile/editor")])

    def test_bad_file_arguments_are_refused(self):
        for bad in ("radarr:12:19", "radarr:12:19:1920x800 --apply", "../x:12:19:1920x800", "radarr:0:19:1920x800",
                    "nope:12:19:1920x800"):
            with self.assertRaises(T.Abort, msg=bad):
                self.run_cmd(T.cmd_fix_resolution_label, **self.args(file=[bad]))

    def test_library_rule_is_repair_qualitys(self):
        four = self.clients["radarr-4k"][0]
        four.items = [{"id": 5, "title": "Made Up Ride", "year": 2011, "qualityProfileId": 1}]
        four.files = [dict(held(BR4K, "1920x800"), id=51, movieId=5, relativePath="Made Up Ride.mkv")]
        self.disney.qdefs = qdefs(RADARR_Q)
        self.disney.items = [{"id": 9, "title": "Made Up Walk", "year": 2002, "qualityProfileId": 1}]
        self.disney.files = [dict(held(BR4K, "1920x800"), id=91, movieId=9, relativePath="Made Up Walk.mkv")]
        # read-only (protect mode): refused, said why
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr-archive:91:19:1920x800"]))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertIn("report only", res["refused"][0]["why"])
        # rename-only, not listed: refused; listed in quality_repair.rename_only_libraries: set
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr-4k:51:19:1920x800"]))
        self.assertIn("rename_only_libraries", self.last(out)["refused"][0]["why"])
        self.assertEqual(self.disney.writes + four.writes, [])
        self.model.c["quality_repair"] = {"rename_only_libraries": ["radarr-4k"]}
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["radarr-4k:51:19:1920x800"]))
        self.assertEqual(rc, 0, out)
        self.assertEqual(four.files[0]["quality"]["quality"], BR1080)
        self.assertEqual(self.disney.writes, [])

    def test_sonarr_episode_files(self):
        f = self.file(21, self.sonarr)
        f.update(held(SON4K, "1920x1080"))
        rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
            apply=True, understood=True, file=["sonarr:21:19:1920x1080"]))
        res = self.last(out)
        self.assertEqual(res["rows"][0]["title"], "Example Keep Show (2002) S01")
        self.assertEqual(self.sonarr.writes, [("PUT", "/episodefile/editor")])
        self.assertEqual(f["quality"]["quality"], SON1080)


# ------------------------------------------------------------------ the page
def hdr_row(title, fid, video="1920x800", qid=19, item=7, **kw):
    return dict({"title": title, "year": 2010, "season": None, "range": "", "group": "GRP", "item_id": item,
                 "file_id": fid, "quality": "Bluray-2160p", "quality_id": qid, "video": video,
                 "file": f"{title} [Bluray-2160p]-GRP.mkv",
                 "problems": [f"labeled 2160p but the video is {video}: not a 4K file (under 3000 wide and under "
                              "1700 high)"]}, **kw)


HDR = {"at": "2026-12-14T10:00:00", "instances": {
    "radarr": {"app": "radarr", "rows": [
        hdr_row("Made Up Ride", 12), hdr_row("Made Up Walk", 13, "1280x536", item=8),
        dict(hdr_row("Made Up Old", 14, item=9), quality_id=None),           # an older report: no label recorded
        {"title": "Made Up Vision", "year": 2010, "season": None, "range": "DV", "group": "GRP", "item_id": 10,
         "file_id": 15, "problems": [T.HDR_FLAGS["DV"]]}]},
    "radarr-archive": {"app": "radarr", "rows": [hdr_row("Made Up Shelf", 91, item=9)]},
    "made-up-lib": {"app": "radarr", "rows": [hdr_row("Made Up Ghost", 5)]}}}


class Page(D.HttpBase):
    PW = "correct horse battery"
    ROW = "hdr:radarr:Made Up Ride|None|"

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, S.REPORTS["hdr"]), "w") as fh:
            json.dump(HDR, fh)
        self.ran = []
        self.out = {"ok": True, "rows": [{"library": "radarr", "file": 12, "title": "Made Up Ride (2010)",
                                          "name": "Made Up Ride [Bluray-2160p]-GRP.mkv", "from": "Bluray-2160p",
                                          "to": "Bluray-1080p", "video": "1920x800"}],
                    "refused": [], "more": 0, "summary": ["1 file(s) labeled 2160p whose video is smaller can be set"],
                    "journal": None}

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else dict(
                self.out, rows=[dict(self.out["rows"][0], result="set")], journal="res-label-20261214-101010.jsonl",
                summary=self.out["summary"] + ["1 set"])
            return subprocess.CompletedProcess(args, 0, "banner\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": self.PW, "again": self.PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def argv(self, n):
        a = self.ran[n]
        return a[a.index("fix-resolution-label"):]

    def test_rows_and_the_library_rule(self):
        self.start()
        rows = self.svc.reslabel_rows()
        r = rows[self.ROW]
        self.assertEqual((r["library"], r["res"], r["files"], r["ok"]), ("radarr", 1080, [(12, 19, "1920x800")], True))
        self.assertEqual(rows["hdr:radarr:Made Up Walk|None|"]["res"], 720)
        self.assertFalse(rows["hdr:radarr:Made Up Old|None|"]["ok"])                       # older report
        self.assertFalse(rows["hdr:radarr-archive:Made Up Shelf|None|"]["ok"])             # read only
        self.assertIn("Read only", rows["hdr:radarr-archive:Made Up Shelf|None|"]["why"])
        self.assertFalse(rows["hdr:made-up-lib:Made Up Ghost|None|"]["ok"])                # not in the config
        self.assertNotIn("hdr:radarr:Made Up Vision|None|DV", rows)                        # another kind of row

    def test_buttons_only_on_eligible_rows(self):
        self.start()
        items = {i["id"]: i for i in self.svc.fix_items() if i["area"] == "hdr"}
        S.PAGE_AUTH_FN = lambda: True
        acts = S.fix_actions(items[self.ROW], back="/fix?area=hdr")
        self.assertIn(f"action='{S.RESLABEL_POST}'", acts)
        self.assertIn("Set to 1080p…", acts)
        self.assertIn("Set to 720p…", S.fix_actions(items["hdr:radarr:Made Up Walk|None|"], back="/fix?area=hdr"))
        # 1.0.6 V5: one advice for every such row (the band is shared): the row's own button names the size
        self.assertTrue(items[self.ROW]["fix"].startswith("Press the row's Set to button: "))
        for rid in ("hdr:radarr-archive:Made Up Shelf|None|", "hdr:radarr:Made Up Old|None|",
                    "hdr:radarr:Made Up Vision|None|DV", "hdr:made-up-lib:Made Up Ghost|None|"):
            self.assertNotIn(S.RESLABEL_POST, S.fix_actions(items[rid], back="/fix?area=hdr"), rid)
        self.assertIn("isn't offered here: this library is Read only", items["hdr:radarr-archive:Made Up Shelf|None|"]["fix"])
        # the section's bar: Set the ticked to their real size…, sent with the ticked row ids
        h = S.render_fix(list(items.values()), area="hdr")
        self.assertIn(f"formaction='{S.RESLABEL_POST}'", h)
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("disabled", S.fix_actions(items[self.ROW], back="/fix?area=hdr"))

    def test_off_without_a_password(self):
        self.start()
        code, _, h = self.req("POST", S.RESLABEL_POST, self.html(), {"id": self.ROW})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_dry_run_then_confirmed_with_fixed_arguments(self):
        self.start()
        ck = self.login()
        code, body, _ = self.req("POST", S.RESLABEL_POST, self.html(ck), {"id": self.ROW})
        body = body.decode()
        self.assertEqual(code, 200, body)
        want = ["fix-resolution-label", "--page", f"--max={S.RESLABEL_MAX}", "--file=radarr:12:19:1920x800"]
        self.assertEqual(self.argv(0), want)
        self.assertIn("<span class=nw>Bluray-2160p</span> → <b class=nw>Bluray-1080p</b>", body)            # old → new, the library, the frame
        self.assertIn("<div class=v>radarr</div>", body)
        self.assertIn("<div class=v>1920x800</div>", body)
        self.assertIn(S._e(S.reslabel_check_words(1)), body)     # M14: one file
        self.assertIn("dlg-warn", body)
        self.assertIn("fix-resolution-label --undo", body)
        self.assertIn(f"name=id value='{S._e(self.ROW)}'", body)
        self.assertIn("name=file value='radarr:12:19:1920x800'", body)
        code, _, h = self.req("POST", S.RESLABEL_POST, self.html(ck), {"id": self.ROW, "confirmed": "1",
                                                                       "understood": "1", "file": "radarr:12:19:1920x800"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/fix?area=hdr&msg="), h["Location"])
        self.assertEqual(self.argv(1), want + ["--apply", "--understood"])
        msg = list(self.svc.flash.values())[-1]
        self.assertIn("Check again", msg)
        self.assertIn("Undo: Undo this run… on Activity log → Undo", msg)      # 1.0.5: the page's own Undo

    def test_confirmed_needs_the_tick_box(self):
        self.start()
        ck = self.login()
        code, _, h = self.req("POST", S.RESLABEL_POST, self.html(ck), {"id": self.ROW, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_from_the_page_to_the_change(self):
        """1.2.8 (confirms-3, -9): the confirm's own fields, posted to the real command. The file shown as left alone isn't
        set, though by the press its reason is gone"""
        self.start()
        ck = self.login()
        c = Command("test_the_cap")
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(c.tearDown)
        c.file(13)["quality"]["quality"] = dict(BR1080)

        def run(args, timeout):
            o = T.cli_parser().parse_args(args[args.index("fix-resolution-label"):])
            rc, out = c.run_cmd(T.cmd_fix_resolution_label, **vars(o))
            return subprocess.CompletedProcess(args, rc, out, "")
        self.svc.act_runner = run
        ids = [("id", self.ROW), ("id", "hdr:radarr:Made Up Walk|None|")]
        page = self.req("POST", S.RESLABEL_POST, self.html(ck), ids)[1].decode()
        self.assertIn("Left as they are", page)
        files = re.findall(r"name=file value='([^']*)'", page)
        self.assertEqual(files, ["radarr:12:19:1920x800"])
        c.file(13)["quality"]["quality"] = dict(BR4K)
        h = self.req("POST", S.RESLABEL_POST, self.html(ck), ids + [("file", v) for v in files] + [
            ("confirmed", "1"), ("understood", "1")])[2]
        self.assertIn("msg=", h["Location"])
        self.assertEqual((c.file(12)["quality"]["quality"], c.file(13)["quality"]["quality"]), (BR1080, BR4K))

    def test_a_press_without_the_pages_list_is_refused(self):
        self.start()
        ck = self.login()
        for files in ([], ["x"], ["radarr:12:19:1920x800\nx"], ["radarr:13:19:1280x536"],
                      [f"radarr:{i}:19:1920x800" for i in range(1, S.RESLABEL_MAX + 2)]):
            form = [("id", self.ROW), ("confirmed", "1"), ("understood", "1")] + [("file", v) for v in files]
            self.assertIn("error=", self.req("POST", S.RESLABEL_POST, self.html(ck), form)[2]["Location"], files[:2])
        self.assertEqual(self.ran, [])

    def test_ticked_rows_keep_only_what_can_be_set(self):
        self.start()
        ck = self.login()
        form = [("id", self.ROW), ("id", "hdr:radarr:Made Up Walk|None|"), ("id", "hdr:radarr:Made Up Vision|None|DV"),
                ("id", "hdr:radarr-archive:Made Up Shelf|None|"), ("back", "/fix?area=hdr"), ("days", "30")]
        code, body, _ = self.req("POST", S.RESLABEL_POST, self.html(ck), form)
        self.assertEqual(code, 200)
        self.assertEqual(self.argv(0)[3:], ["--file=radarr:12:19:1920x800", "--file=radarr:13:19:1280x536"])
        self.assertIn("2 ticked rows can", body.decode())

    def test_unknown_or_ineligible_rows_are_refused(self):
        self.start()
        ck = self.login()
        for row in ("hdr:radarr-archive:Made Up Shelf|None|", "hdr:made-up-lib:Made Up Ghost|None|",
                    "hdr:radarr:Made Up Old|None|", "hdr:radarr:Made Up Ride|None| --apply", ""):
            for extra in ({}, {"confirmed": "1", "understood": "1"}):
                code, _, h = self.req("POST", S.RESLABEL_POST, self.html(ck), dict(extra, id=row))
                self.assertEqual(code, 303, row)
                self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_the_service_holds_the_cap(self):
        self.start()
        ck = self.login()
        with mock.patch.object(S, "RESLABEL_MAX", 1):
            argv, left, over = self.svc.reslabel_argv([self.ROW, "hdr:radarr:Made Up Walk|None|"])
        self.assertEqual([a for a in argv if a.startswith("--file=")], ["--file=radarr:12:19:1920x800"])
        self.assertEqual((left, over), (0, 1))
        self.assertTrue(ck)

    def test_cross_origin_refused(self):
        self.start()
        ck = self.login()
        self.assertEqual(self.req("POST", S.RESLABEL_POST, dict(ck, Accept="text/html"), {"id": self.ROW})[0], 403)
        self.assertEqual(self.ran, [])

    def test_never_a_job(self):
        for k in list(S.RUN_NOW) + list(S.JOB_ARGS):
            self.assertNotIn("fix-resolution-label", str(k))
        self.assertNotIn("fix-resolution-label", json.dumps(S.JOB_ARGS))


if __name__ == "__main__":
    unittest.main()
