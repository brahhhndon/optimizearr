"""1.3.0: To fix → Legacy files with a known group, and Legacy files that score lower after a fix
(docs/write-gates.md, "Give legacy files their real release group"): the rows from the legacy-groups report, the dry run,
the confirm with its tick boxes, one library a press, only the files the page listed. Offline. Made-up titles only."""
import json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402


def row(i, kind="safe", **kw):
    return dict({"file": i, "item": i, "title": f"Made Up <Title> {i}", "year": 2011, "size": 5_000_000_000,
                 "name": f"Made Up {i} [x265]-LEGACY265.mkv", "from": "LEGACY265", "to": "Vialle", "clue": "grab", "known": True,
                 "score": 1500, "after": 1700 if kind == "safe" else 1200, "until": 2000, "list": kind}, **kw)


def part(rows, app="radarr", **kw):
    seen = {str(r["file"]): ["m", "sure"] for r in rows}
    return dict({"app": app, "at": "2026-12-14T10:00:00", "files": 9, "todo": 4, "not_read": 0, "done": False, "stopped": "time",
                 "rows": rows, "seen": dict(seen, **{"901": ["m", "none"], "902": ["m", "differ"]})}, **kw)


class Page(D.HttpBase):
    PW = "correct horse battery"
    A, B, RISK = "legacy-group:radarr:12", "legacy-group:radarr:13", "legacy-risk:radarr:14"
    KEPT = "legacy-risk:radarr:17"             # a lower score that still reaches the until score

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(self.svc.state_dir, exist_ok=True)
        rows = [row(12), row(13), row(14, "lower"), row(17, "lower", after=1300, until=1250), row(15, list="unknown", after=None, why="no answer"), row(16, known=False)]
        with open(os.path.join(self.svc.state_dir, T.LEGACY_GROUPS_REPORT), "w") as fh:
            json.dump({"at": "2026-12-14T10:00:00", "instances": {
                "radarr": part(rows), "sonarr": part([row(21, season=1)], "sonarr"), "radarr-archive": part([row(91)]),
                "gone": part([row(92)])}}, fh)
        self.ran = []
        self.first = None

        def run(args, timeout):
            self.ran.append(args)
            ids = next((a[8:] for a in args if a.startswith("--files=")), "")
            out = {"ok": True, "more": 0, "refused": [], "first": self.first, "journal": None, "summary": ["done"], "rows": [
                dict(row(int(i), "lower" if "--list=lower" in args else "safe"), new="Made Up [x265]-Vialle.mkv", result="") for i in ids.split(",") if i]}
            if "--apply" in args:
                out["journal"] = "legacy-group-20261214-101010.jsonl"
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
        return self.ran[n][self.ran[n].index("legacy-relabel"):]

    def post(self, ck, *pairs):
        return self.req("POST", S.LEGACYGROUP_POST, self.html(ck), list(pairs))

    def test_the_two_lists(self):
        self.start()
        items = {i["id"]: i for i in self.svc.fix_items() if i["area"] in ("legacy-group", "legacy-risk")}
        self.assertEqual(set(items), {self.A, self.B, self.RISK, "legacy-group:radarr:15", "legacy-group:sonarr:21", self.KEPT})
        self.assertIn("1,500 → 1,200, can be replaced afterwards", items[self.RISK]["detail"])
        self.assertNotIn("replaced", items[self.KEPT]["detail"])
        self.assertIn("LEGACY265 → Vialle · score 1,500 → 1,700 · 5", items[self.A]["detail"])
        self.assertIn("new score unknown", items["legacy-group:radarr:15"]["detail"])
        self.assertNotIn("gate", items["legacy-group:radarr:15"])
        self.assertTrue(items["legacy-group:radarr:15"]["refuses"]["legacygroup"])
        self.assertEqual(items[self.A]["refuses"], {"legacygroup": ""})
        self.assertIn("2 more files with a legacy label or no group have no sure group", items[self.A]["cut_note"])
        self.assertIn("4 files not looked at yet", items[self.A]["cut_note"])
        self.assertIn("in all", items[self.RISK]["cut_note"])
        self.assertIn("Safest: leave these files", items[self.RISK]["fix"])
        # true of the library, nothing to do: no number counts them
        self.assertFalse(any(S.fix_row_live(i) for i in items.values()))
        S.PAGE_AUTH_FN = lambda: True
        for area in ("legacy-group", "legacy-risk"):
            h = S.render_fix([i for i in items.values() if i["area"] == area], area=area)
            self.assertIn(f"formaction='{S.LEGACYGROUP_POST}'", h)
            self.assertNotIn(" checked", re.sub(r"checked\s+\d", "", " ".join(re.findall(r"<input type=checkbox[^>]*>", h))))
            self.assertNotIn("<Title>", h)

    def test_a_dry_run_then_the_press_with_only_what_was_listed(self):
        self.start()
        ck = self.login()
        code, body, _ = self.post(ck, ("id", self.A), ("id", self.B))
        body = body.decode()
        self.assertEqual(code, 200, body)
        want = ["legacy-relabel", "--page", "--library=radarr", "--list=safe"]
        self.assertEqual(self.argv(0), want + ["--files=12,13"])
        self.assertEqual(re.findall(r"name=file value='([^']*)'", body), ["radarr:12", "radarr:13"])
        for w in ("Made Up &lt;Title&gt; 12", "1,500 → 1,700", "does one title only", "this tool can&#x27;t see them", "dlg-warn"):
            self.assertIn(w, body.replace("can't", "can&#x27;t"))
        ok = (("confirmed", "1"), ("understood", "1"))
        self.assertIn("error=", self.post(ck, ("id", self.A), ("confirmed", "1"), ("file", "radarr:12"))[2]["Location"])
        for files in ([], ["x"], ["radarr:12\nx"], ["radarr:99"], ["radarr:12 --apply"]):
            h = self.post(ck, ("id", self.A), *ok, *[("file", v) for v in files])[2]
            self.assertIn("error=", h["Location"], files)
        self.assertEqual(len(self.ran), 1)
        self.post(ck, ("id", self.A), ("id", self.B), *ok, ("file", "radarr:12"))
        self.assertEqual(self.argv(1), want + ["--files=12", "--apply", "--understood"])
        self.assertIn("Undo: Undo this run… on Activity log → Undo", list(self.svc.flash.values())[-1])

    def test_the_second_press_asks_for_a_look_at_the_first_title(self):
        self.start()
        self.first = {"title": "Made Up Pilot"}
        ck = self.login()
        body = self.post(ck, ("id", self.A))[1].decode()
        self.assertIn("name=checked value=1 required", body)
        self.assertIn("Made Up Pilot", body)
        self.post(ck, ("id", self.A), ("confirmed", "1"), ("understood", "1"), ("checked", "1"), ("file", "radarr:12"))
        self.assertEqual(self.argv(1)[-3:], ["--apply", "--understood", "--checked"])

    def test_files_that_score_lower_get_a_red_confirm_of_their_own(self):
        self.start()
        ck = self.login()
        body = self.post(ck, ("id", self.RISK))[1].decode()
        self.assertIn("--list=lower", self.argv(0))
        self.assertIn("dlg-bad", body)
        self.assertIn("This file scores lower afterwards.</b> It falls under", body)
        for rows, words in (([row(14, "lower"), row(17, "lower", after=1300, until=1250)], "1 of them falls under"),
                            ([row(14, "lower"), row(18, "lower")], "All of them fall under"),
                            ([row(17, "lower", after=1300, until=1250)], "It stays at or over the score where upgrades stop")):
            self.assertIn(words, S.render_legacygroup_confirm({"list": "lower", "library": "radarr", "rows": rows}))
        self.assertNotIn("lower afterwards", S.render_legacygroup_confirm({"list": "safe", "library": "radarr", "rows": [row(12)]}))
        self.assertIn("error=", self.post(ck, ("id", self.RISK), ("id", self.A))[2]["Location"])      # never with the safe ones
        self.assertEqual(len(self.ran), 1)

    def test_refusals(self):
        self.start()
        self.assertIn("error=", self.post({}, ("id", self.A))[2]["Location"])                          # no password yet
        ck = self.login()
        for ids in (["legacy-group:radarr:15"], ["legacy-group:radarr:16"], ["legacy-group:radarr-archive:91"], ["legacy-group:gone:92"],
                    ["legacy-group:radarr:14"], [self.A + " --apply"], [""], [self.A, "legacy-group:sonarr:21"]):
            self.assertIn("error=", self.post(ck, *[("id", i) for i in ids])[2]["Location"], ids)
        self.assertEqual(self.req("POST", S.LEGACYGROUP_POST, dict(ck, Accept="text/html"), {"id": self.A})[0], 403)
        self.assertEqual(self.ran, [])
        with mock.patch.object(S, "LEGACYGROUP_MAX", 1):
            argv, _w, _left, over = self.svc.legacygroup_argv([self.A, self.B])
        self.assertEqual((argv[-1], over), ("--files=12", 1))

    def test_a_run_that_was_cut_off_shows_until_it_is_finished(self):
        self.start()
        j = T.LegacyJournal(os.path.join(self.svc.state_dir, "journals", "legacy-group-20261214-101010.jsonl"))
        j.about = {"kind": T.LEGACY_RELABEL_KIND, "item": 12}
        j.write("radarr", "PLAN", "title/12", {"files": [{"file": 12}]}, title="Made Up Half")
        self.assertNotIn("legacy-group:-:finish", [i["id"] for i in self.svc.fix_items()])      # that run may still be at work
        os.utime(j.path, (1, 1))
        it = next(i for i in self.svc.fix_items() if i["id"] == "legacy-group:-:finish")
        self.assertIn("Made Up Half", it["what"])
        self.assertTrue(S.fix_row_live(it))                                # this one needs the owner
        ck = self.login()
        self.post(ck, ("id", it["id"]))
        self.assertEqual(self.argv(0), ["legacy-relabel", "--page", "--finish"])
        self.post(ck, ("id", it["id"]), ("confirmed", "1"), ("understood", "1"))
        self.assertEqual(self.argv(1), ["legacy-relabel", "--page", "--finish", "--apply", "--understood"])

    def test_a_damaged_journal_says_what_to_do_and_offers_no_finish(self):
        self.start()
        j = T.LegacyJournal(os.path.join(self.svc.state_dir, "journals", "legacy-group-20261214-101010.jsonl"))
        j.about = {"kind": T.LEGACY_RELABEL_KIND, "item": 12}
        j.write("radarr", "PLAN", "title/12", {"files": [{"file": 12}]}, title="Made Up Half")
        with open(j.path, "a") as fh:
            fh.write("\0\0\n")
        os.utime(j.path, (1, 1))
        rows = {i["id"]: i for i in self.svc.fix_items() if i["library"] is None and i["area"] == "legacy-group"}
        self.assertEqual(list(rows), ["legacy-group:-:legacy-group-20261214-101010.jsonl"])
        it = rows.popitem()[1]
        self.assertIn("(Made Up Half (radarr))", it["fix"])
        self.assertIn("move that journal out of the journals folder", it["fix"])
        self.assertNotIn("gate", it)
        self.assertTrue(S.fix_row_live(it))
        self.assertIn("move that journal", S.render_fix([it], area="legacy-group"))
        h = S.render_legacygroup_confirm({"list": "finish", "rows": [{"title": "legacy-group-20261214-101010.jsonl", "library": "", "files": 0}]})
        self.assertIn("can't be read whole", h)

    def test_run_now_takes_the_look_while_its_schedule_is_off(self):
        self.start()
        ck = self.login()
        body = self.req("GET", "/system/tasks", ck)[1].decode()
        row = body[body.index("id='job-legacy-groups'"):].split("</tr>")[0]
        self.assertIn("Run now: Real groups of legacy files", row)
        self.assertNotIn("Run now: ", body[body.index("id='job-lidarr-report'"):].split("</tr>")[0])      # any other job that is off
        self.assertIn("queued", self.svc.run_now("legacy-groups"))
        with self.assertRaises(ValueError):
            self.svc.run_now("lidarr-report")
        self.assertEqual(S.PRESS_ONLY_JOBS, {"legacy-groups"})

    def test_undo_this_run(self):
        name = "legacy-group-20261214-101010.jsonl"
        self.assertEqual(S.undo_spec(name)["argv"], ["legacy-relabel", "--undo"])
        for bad in ("legacy-group-undo-20261214-101010.jsonl", "../" + name, name + "\n", "legacy-group-20261214.jsonl"):
            self.assertIsNone(S.undo_spec(bad), bad)
        self.assertEqual(S.journal_undo(name, "J"), ["legacy-relabel", "--undo", "J"])
        self.assertIsNone(S.journal_undo("legacy-group-undo-20261214-101010.jsonl", "J"))
        self.start()
        ck = self.login()
        os.makedirs(os.path.join(self.svc.state_dir, "journals"), exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "journals", name), "w") as fh:
            fh.write("{}\n")
        rows = [{"title": "Made Up", "change": "radarr: Made Up [x265]-Vialle.mkv", "from": "Vialle", "to": "LEGACY265"}]

        def run(args, timeout):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "rows": rows, "more": 0, "summary": ["1 file(s)"]}), "")
        self.svc.act_runner = run
        body = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": name})[1].decode()
        self.assertIn("Vialle → LEGACY265", body)
        self.assertIn("renames the files back", body)
        self.assertNotIn("--apply", self.ran[0])
        self.req("POST", S.UNDO_POST, self.html(ck), {"journal": name, "confirmed": "1"})
        self.assertEqual(len(self.ran), 1)                                 # no tick, no undo
        self.req("POST", S.UNDO_POST, self.html(ck), {"journal": name, "confirmed": "1", "understood": "1"})
        self.assertEqual(self.argv(1)[:2] + self.argv(1)[3:], ["legacy-relabel", "--undo", "--page", "--apply", "--understood"])

    def test_only_a_press_ever_sends_it(self):
        self.assertNotIn("legacy-relabel", json.dumps(S.JOB_ARGS))
        self.assertNotIn(S.LEGACYGROUP_POST, S.JS_POSTS)
        self.assertIn(S.LEGACYGROUP_POST, S.REPORT_ONLY_POSTS)
        self.assertIs(S.DEFAULTS["jobs"]["legacy-groups"]["enabled"], False)
        self.assertIn("legacy-groups", S.RUN_NOW)
        self.assertFalse(S.recheck_ok_job("legacy-groups"))                # it looks only when the owner presses
        self.assertNotIn("legacy-groups", S.CATCH_UP_JOBS)
        self.assertNotIn("legacy-groups", S.WEBHOOK_JOBS)


if __name__ == "__main__":
    unittest.main()
