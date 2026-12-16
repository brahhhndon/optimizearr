"""1.0.7: To fix → 4K HDR → Set all N to 1080p… (and 720p, 480p): every fake-4K row of one size in one confirm,
through the Set to … gate (fix-resolution-label, unchanged: the same cap, dry run, tick box and undo). The rows come
from the service's own report (name=all carries only the size). Offline. Made-up titles only."""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_res_label as RL  # noqa: E402

HDR2 = json.loads(json.dumps(RL.HDR))
HDR2["instances"]["radarr"]["rows"].append(RL.hdr_row("Made Up Run", 16, item=11))


class All(RL.Page):
    def start(self, token=None, **service):
        super().start(token, **service)
        with open(os.path.join(self.svc.state_dir, S.REPORTS["hdr"]), "w") as fh:
            json.dump(HDR2, fh)

    def test_button_only_with_two_rows_of_a_size(self):
        self.start()
        items = [i for i in self.svc.fix_items() if i["area"] == "hdr"]
        S.PAGE_AUTH_FN = lambda: True
        b = S.reslabel_bulk_button(items)
        self.assertIn("name=all value=1080", b)
        self.assertIn("Set all 2 to 1080p…", b)
        self.assertNotIn("value=720", b)                       # one 720p row: its own button is enough
        h = S.render_fix(items, area="hdr")
        self.assertIn("Set all 2 to 1080p…</button>", h)
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("<button disabled", S.reslabel_bulk_button(items))

    def test_all_runs_one_confirm_of_every_row_of_that_size(self):
        self.start()
        ck = self.login()
        form = [("all", "1080"), ("id", "hdr:radarr:Made Up Walk|None|"), ("back", "/fix?area=hdr")]
        code, body, _ = self.req("POST", S.RESLABEL_POST, self.html(ck), form)
        self.assertEqual(code, 200, body)
        self.assertEqual(self.argv(0)[3:], ["--file=radarr:12:19:1920x800", "--file=radarr:16:19:1920x800"])
        body = body.decode()
        for rid in (self.ROW, "hdr:radarr:Made Up Run|None|"):        # the confirm carries the row ids, not "all"
            self.assertIn(f"name=id value='{S._e(rid)}'", body)
        self.assertNotIn("name=all", body)
        self.assertEqual(self.svc.reslabel_all_ids(720), ["hdr:radarr:Made Up Walk|None|"])

    def test_bad_size_and_the_cap(self):
        self.start()
        ck = self.login()
        for v in ("2160", "1080 --apply", ""):
            code, _, h = self.req("POST", S.RESLABEL_POST, self.html(ck), {"all": v})
            self.assertIn("error=", h["Location"], v)
        self.assertEqual(self.ran, [])
        with mock.patch.object(S, "RESLABEL_MAX", 1):
            argv, left, over = self.svc.reslabel_argv(self.svc.reslabel_all_ids(1080))
        self.assertEqual(([a for a in argv if a.startswith("--file=")], over), (["--file=radarr:12:19:1920x800"], 1))


if __name__ == "__main__":
    unittest.main()
