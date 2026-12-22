"""1.1.3 (G-01, G-02, G-04, G-05, I-04): what a To fix section's bar offers for a row is what the press accepts, a
button none of the ticked rows takes says why, and every refusal names the rows it left out. The big demo, and a small
library with every kind of Audio language, Dubbed and Foreign-language row.
Offline, made-up titles. Run: PYTHONPATH=tests python3 -m unittest test_r113_b_offers"""
import html
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402
from test_fixhub import wj  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo("applied")


def tearDownModule():
    DEMO.close()


def attr(tag, name):
    m = re.search(r"\b" + name + r"=(?:'([^']*)'|\"([^\"]*)\"|([^\s>]+))", tag)
    return html.unescape(next(x for x in m.groups() if x is not None)) if m else None


def bars(page):
    """[(form id, the bar's reasons, [button kinds], {row id: {kind: reason number}})] of a To fix page"""
    out = []
    for m in re.finditer(r"(<form id=(?:')?(bh-[a-z0-9_-]+)[^>]*>)(.*?)</form>", page, re.S):
        kinds = [attr(b, "data-kind") for b in re.findall(r"<button[^>]*>", m[3]) if attr(b, "data-kind")]
        rows = {}
        for box in re.findall(r"<input type=checkbox form=" + re.escape(m[2]) + r" name=id [^>]*>", page):
            no = (attr(box, "data-no") or "").split()
            rows[attr(box, "value")] = {x.rpartition(":")[0]: int(x.rpartition(":")[2]) for x in no}
        out.append((m[2], json.loads(attr(m[1], "data-whys") or "[]"), kinds, rows))
    return out


def server_takes(svc, kind, rid):
    """what the press's own code answers for one ticked row -> (does it act, the refusal's words)"""
    try:
        if kind.startswith("stage:"):
            picks, left = svc.fix_overlay_picks([rid], kind[6:].replace("%20", " "))
            return bool(picks), S.left_out_words(left)
        ids = svc.fix_group_members([rid])
        if kind in S.FIX_BULK_ACTS:
            p = svc.fix_bulk_plan(kind, [rid])
            return bool(p["cmds"]), "; ".join(w for _t, w in p["left"])
        argv = {"replabel": svc.replabel_argv, "realow": svc.realow_argv, "remuxlabel": svc.remuxlabel_argv,
                "reslabel": svc.reslabel_argv}[kind](ids)[0]
        return any(a.startswith("--file=") for a in argv), ""
    except ValueError as e:
        return False, str(e)


OLD_WORDS = ("Nothing here this button can act on", "that this can fix", "tick at least one title first")


class Offers(unittest.TestCase):
    def check(self, svc, page):
        """every tick box x bar button of a page: offered is what the press accepts, and a refusal says why"""
        pairs = refused = 0
        for fid, whys, kinds, rows in bars(page):
            for rid, no in rows.items():
                for kind in kinds:
                    takes, said = server_takes(svc, kind, rid)
                    self.assertEqual(kind not in no, takes, (fid, rid, kind, no, said))
                    pairs += 1
                    if not takes:
                        refused += 1
                        self.assertTrue(said, (rid, kind))
                        for old in OLD_WORDS:
                            self.assertNotIn(old, said)
                        why = whys[no[kind]]
                        self.assertIn(why.rstrip(".") if why else S.NO_BUTTON, said, (rid, kind))
        return pairs, refused


class BigDemoOffers(Offers):
    def test_every_section_every_row_every_button(self):
        pairs = refused = 0
        with mock.patch.object(DEMO.svc, "auth_on", lambda: True), mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            for area in dict.fromkeys(i["area"] for i in DEMO.svc.fix_items()):
                st, page = get(DEMO.port, f"/fix?area={area}")
                self.assertEqual(st, 200, area)
                p, r = self.check(DEMO.svc, page)
                pairs, refused = pairs + p, refused + r
        self.assertGreater(pairs, 100)
        self.assertGreater(refused, 10)


def lrow(fid, item, title, group, problem="first audio track is hin (hin/eng); players start with it", **kw):
    return dict({"title": title, "year": 1999, "item_id": item, "file_id": fid, "file": f"n{fid}.mkv", "orig": "English",
                 "group": group, "problems": [problem]}, **kw)


MISSING = "audio is hin; wanted English"


class LanguageRows(B1.Base, Offers):
    def rows(self):
        wj(self.state, "import-check.json", {"instances": {
            "radarr": {"app": "radarr", "rows": [
                lrow(11, 1, "Made Up Legacy", "LEGACY264"), lrow(12, 2, "Made Up Real", "FLUX"),
                lrow(13, 3, "Made Up Marked", "LEGACYREPLACE"), lrow(14, 4, "Made Up Bare", ""),
                lrow(15, 5, "Made Up Gone", "FLUX", MISSING), lrow(16, 6, "Made Up Gone Marked", "LEGACYREPLACE", MISSING),
                lrow(17, 7, "Made Up Gone Legacy", "LEGACY265", MISSING)]},
            "radarr-archive": {"app": "radarr", "rows": [lrow(21, 8, "Made Up Kept", "FLUX")]}}})
        svc = self.service(jobs={})
        svc.auth_on = lambda: True
        return svc

    def test_offered_equals_accepted(self):
        svc = self.rows()
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            page = S.render_fix(svc.fix_items(), area="language", ov=svc.safe_overlay_choices(), libs=svc.libs())
        pairs, refused = self.check(svc, page)
        self.assertGreaterEqual(pairs, 15)
        self.assertGreater(refused, 8)
        # with script off the bar says how many rows each button takes
        self.assertRegex(html.unescape(page), r"Of these \d+ rows: [^<]*\d+ to replace")

    def test_a_marked_row_says_what_it_waits_for(self):
        """G-05"""
        svc = self.rows()
        by = {i["id"]: i for i in svc.fix_items()}
        for k in ("language:radarr:t:3:first", "language:radarr:t:6:audio"):
            self.assertIn("Marked for replacement", by[k]["fix"])
            self.assertIn("Waiting for the upgrade search, which is off", by[k]["fix"])
            self.assertNotIn("score normally", by[k]["fix"])
            self.assertEqual(set(by[k]["refuses"].values()), {S.MARKED_WHY})
        with mock.patch.object(type(svc), "sweep_job_on", lambda self: True):
            by2 = {i["id"]: i for i in svc._fix_items_build()}
        self.assertIn("looks for a new copy at its normal pace", by2["language:radarr:t:3:first"]["fix"])
        tip = next(i for i in by.values() if i["id"].startswith("language:-:first-tip:"))
        self.assertIn("1 of them already marked for replacement", tip["detail"])

    def test_the_refusal_names_each_row_and_why(self):
        """G-04, I-04"""
        svc = self.rows()
        for fn in (svc.realow_argv, svc.replabel_argv):
            with self.assertRaises(ValueError) as e:
                fn(["language:radarr:t:3:first", "language:radarr:t:6:audio", "language:radarr:t:5:audio"])
            msg = str(e.exception)
            self.assertIn("2 rows of radarr (", msg)
            self.assertIn("Made Up Marked", msg)
            self.assertIn(S.MARKED_WHY, msg)
            self.assertIn("Made Up Gone", msg)
            self.assertRegex(msg, "use Search on the row|use its own button on the row")
            self.assertNotIn("Read only", msg)
        for fn in (svc.remuxlabel_argv, svc.reslabel_argv):
            with self.assertRaises(ValueError) as e:
                fn(["mislabeled-remux:radarr:1", "hdr:radarr:1"])
            self.assertIn(S.ROW_GONE_WORDS.rstrip("."), str(e.exception))

    def test_no_bulk_handler_has_a_fixed_refusal(self):
        for part in ("02_service.py", "20_handler.py"):
            with open(os.path.join(HERE, "..", "service_parts", part), encoding="utf-8") as fh:
                src = fh.read()
            self.assertNotIn("Nothing here this button can act on", src)
            self.assertNotIn("No rows ticked that this can", src)


class StagePress(unittest.TestCase):
    """G-02: Stage selected on rows with no suggestion says which rows and why, never "tick at least one title" """
    ROWS = [{"id": f"held:radarr:{k}:", "area": "held", "library": "radarr", "what": f"Made Up {k}", "ignored": False,
             "overlay": o} for k, o in ((1, None), (2, None), (3, {"instance": "radarr", "item": 3, "only": "Efficient"}),
                                        (4, {"instance": "radarr", "item": 4, "only": "Keep"}))]

    def svc(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}
        for k, v in (("fix_items", lambda: [dict(r) for r in self.ROWS]),
                     ("safe_overlay_choices", lambda: {"radarr": ["Keep", "Efficient"]}), ("libs", lambda: {})):
            setattr(svc, k, v)
        return svc

    def test_picks_and_reasons(self):
        ids = [r["id"] for r in self.ROWS]
        picks, left = self.svc().fix_overlay_picks(ids, "Keep")
        self.assertEqual(picks, ["radarr|4"])
        said = S.left_out_words(left)
        self.assertIn("2 rows of radarr (Made Up 1, Made Up 2): no Keep this copy suggestion (", said)
        self.assertIn("Made Up 3): only Efficient is suggested for it", said)

    def press(self, ids):
        sent = {}
        svc = self.svc()
        svc.stage_bulk = lambda v, picks, keep_guard=False: (sent.setdefault("picks", picks) and len(picks), [])
        svc.flash_error = lambda msg, *a, **k: sent.setdefault("said", msg) and "x"
        h = S.Handler.__new__(S.Handler)
        h.service, h.headers = svc, {"Accept": "text/html"}
        h._form = lambda *a, **k: [("variant", "Keep"), ("back", "/fix?area=held")] + [("id", i) for i in ids]
        h._send = lambda *a, **k: None
        h._change_post(S.BULK_POST)
        return sent

    def test_the_press(self):
        sent = self.press(["held:radarr:1:", "held:radarr:2:"])
        self.assertNotIn("picks", sent)                       # an empty list never reaches stage_bulk
        self.assertIn("nothing staged: 2 rows of radarr (Made Up 1, Made Up 2)", sent["said"])
        self.assertIn("use Allow upgrades", sent["said"])
        sent = self.press(["held:radarr:1:", "held:radarr:4:"])
        self.assertEqual(sent["picks"], ["radarr|4"])
        self.assertIn("1 title will stay", sent["said"])
        self.assertIn("Left out: 1 row of radarr (Made Up 1)", sent["said"])


if __name__ == "__main__":
    unittest.main()
