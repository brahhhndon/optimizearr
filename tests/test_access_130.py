"""1.3.0, logins and quicker buttons: the tests and the single media server refresh are one press; Stop skipping
for several.
Offline: a real page server on 127.0.0.1 and a fake arrtool. Run: python3 -m unittest discover -s tests -v"""
import gzip, html as html_, json, os, re, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_titles_by_style as TBS  # noqa: E402
import test_bulk_bar as BB  # noqa: E402
import test_ux104_p15 as P15  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402
import test_status_page as SP  # noqa: E402

ONE_PRESS = ("prowlarr-retest", "arr-retest", "ms-refresh")
RK = "a" * 32


class OnePress(VR.Base):
    """X11-5: Retest and Refresh in Jellyfin or Emby have no confirm page; Sync and every setting change keep theirs"""
    FORMS = ({"do": "prowlarr-retest", "target": "all"}, {"do": "prowlarr-retest", "target": "5"},
             {"do": "arr-retest", "instance": "radarr"}, {"do": "ms-refresh", "server": "emby", "rk": RK})

    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()
        self.svc.cfg["emby"] = {"url": "http://emby.invalid:8096", "sections": ["1"]}
        self.ran = []

        def run(args, limit, **kw):
            self.ran.append([a for a in args if a.startswith("--do=") or a == "--preview"])
            out = '{"ok": true, "preview": {"title": "Sync", "rows": []}}' if "--preview" in args else \
                '{"ok": true, "message": "done just now"}'
            return subprocess.CompletedProcess(args, 0, out + "\n", "")
        self.svc.act_runner = run

    def test_one_press_sends_it_and_says_so(self):
        for f in self.FORMS:
            with self.subTest(**f):
                self.ran.clear()
                self.clock.advance(seconds=200)
                code, _, h = self.req("POST", S.ACT_POST, self.html(self.ck), dict(f, back="/apps"))
                self.assertEqual(code, 303)
                self.assertIn("msg=", h["Location"])
                self.assertEqual(self.ran, [[f"--do={f['do']}"]])            # sent once, no preview read before it

    def test_the_other_checks_stay(self):
        f = dict(self.FORMS[0], back="/apps")
        self.assertEqual(self.req("POST", S.ACT_POST, {"Accept": "text/html"}, f)[0], 403)      # another origin
        vck = self.viewer_login(self.ck)
        self.assertEqual(self.req("POST", S.ACT_POST, self.html(vck), f)[0], 403)
        self.svc.cfg["report_only"] = {"enabled": True}
        self.assertEqual(self.req("POST", S.ACT_POST, self.html(self.ck), f)[0], 409)
        self.assertEqual(self.ran, [])
        self.assertNotIn(S.ACT_POST, S.JS_POSTS)

    def test_sync_still_asks(self):
        code, body, _ = self.req("POST", S.ACT_POST, self.html(self.ck), {"do": "prowlarr-sync", "back": "/apps"})
        self.assertEqual(code, 200)
        self.assertIn("name=confirmed value=1", body.decode())
        self.assertEqual(self.ran, [["--do=prowlarr-sync", "--preview"]])

    def test_only_these_three_left_the_confirm_list(self):
        for do in ONE_PRESS:
            self.assertNotIn(do, S.CONFIRM_ACTS)
        self.assertEqual([d for d, r in T.WRITE_TABLE.items() if r.confirm == "none"], ["prowlarr-retest", "arr-retest"])
        self.assertEqual(set(T.FIX_ACTIONS) - set(T.CONFIRM_ACTIONS), {"prowlarr-retest", "arr-retest"})
        # the button for up to 20 keeps its page and its tick box
        self.assertEqual(T.BULK_ACT_MAX["ms-refresh"], 20)
        self.assertNotIn("ms-refresh", T.BULK_ACT_NO_TICK)

    def test_a_label_without_a_question_has_no_dots(self):
        S.PAGE_AUTH_FN = lambda: True
        libs = {"radarr": {"app": "radarr"}}
        acts = S.fleet_acts("prowlarr", "", {"key": "IndexerStatusCheck"}) + \
            S.fleet_acts("prowlarr", "", {"key": "prowlarr-failing", "ref": {"indexer": 5}}) + \
            S.fleet_acts("arr", "radarr", {"key": "IndexerStatusCheck"}, libs) + S.ms_refresh_acts("emby", RK, "Heat")
        seen = set()
        for a in acts:
            seen.add(a["do"])
            with self.subTest(do=a["do"]):
                self.assertEqual(a["label"].endswith("…"), a["do"] in S.CONFIRM_ACTS, a["label"])
                self.assertIn("</form>", S.act_form(a, "/apps"))
                if a["do"] in ONE_PRESS:
                    self.assertNotIn("asks", S.ACT_HINT[a["do"]].lower())
        self.assertLessEqual(set(ONE_PRESS), seen)


def skipped(n, on=True, **kw):
    return dict(BB.row(n), snooze=dict({"instance": "radarr", "item": n, "season": "", "title": f"Made Up {n}",
                                        "snoozed": on}, **kw))


class RemoveLibraryTone(VR.Base):
    """X11-4: Remove… is as amber as Stop checking (test_apps_buttons test_stop_then_undo), and says the jobs stop"""
    def test_amber_no_tick_and_no_job_reads_it(self):
        self.go()
        ck = self.set_password()
        n = sorted(self.cfg["instances"])[-1]
        page = self.req("POST", S.CONFIG_POST, self.html(ck), {"section": "instance_remove", "instance": n})[1].decode()
        self.assertIn(f"Remove the library {n} from Optimizearr?", page)
        self.assertIn("Every job stops reading it", page)
        h = S.render_confirm("Confirm", "<h2>Remove <b>radarr-old</b> now?</h2>", S.CONFIG_POST, {}, "Remove", "/")
        self.assertIn("<span>Remove <b>radarr-old</b> now?</span></h2>", h)      # one flex item: no gaps around the name
        self.assertNotIn("name=understood", page)
        self.assertRegex(page, "class='[^']*dlg-warn")
        with open(self.svc.config_path) as fh:
            self.assertIn(n, json.load(fh)["instances"])


class RenameTick(VR.Base):
    """X11-1: both rename confirms are amber and say what can go wrong; many files need a tick box"""
    def setUp(self):
        super().setUp()
        self.go()
        self.ck, self.n, self.ran = self.set_password(), 21, []

        def run(args, limit, **kw):
            self.ran.append(args)
            fs = [{"file": i, "old": f"a{i}.mkv", "new": f"b{i}.mkv"} for i in range(1, self.n + 1)]
            out = {"ok": True, "preview": {"files": fs, "held": [], "key": T.rename_key(fs)}} if "--preview" in args else \
                {"ok": True, "message": "renaming"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def press(self, path, form):
        self.clock.advance(seconds=200)
        return self.req("POST", path, self.html(self.ck), form)

    def applied(self):
        return [a for a in self.ran if "--preview" not in a]

    def fields(self, page):
        return {k: html_.unescape(v) for k, v in re.findall(r"<input type=hidden name='([^']+)' value='([^']*)'", page)}

    def test_one_title(self):
        f = {"do": "rename", "instance": "radarr", "item": "7", "title": "CleanTree Film", "back": "/mismatches"}
        page = self.press(S.ACT_POST, f)[1].decode()
        self.assertRegex(page, "class='[^']*dlg-warn")
        self.assertIn("a media server may treat a renamed file as new", page)
        self.assertIn("You haven't checked a renamed title of radarr", page)
        self.assertIn("href='/naming'", page)
        self.assertIn(S.RENAME_CHECK, page)
        form = dict(self.fields(page), confirmed="1")
        self.assertIn("error=", self.press(S.ACT_POST, form)[2]["Location"])
        self.assertEqual(self.applied(), [])                                  # unticked: nothing goes out
        self.assertIn("msg=", self.press(S.ACT_POST, dict(form, understood="1"))[2]["Location"])
        self.assertEqual([("--understood" in a) for a in self.applied()], [True])
        self.n = T.RENAME_TICK_FILES                                       # 20 files: the same page without a tick
        page = self.press(S.ACT_POST, f)[1].decode()
        self.assertRegex(page, "class='[^']*dlg-warn")
        self.assertNotIn("name=understood", page)

    def test_a_checked_pilot_is_not_asked_for(self):
        self.svc.naming_state = lambda: {"pilot_ok": ["radarr"], "plan": None}
        page = self.press(S.ACT_POST, {"do": "rename", "instance": "radarr", "item": "7", "title": "X"})[1].decode()
        self.assertIn("a media server may treat", page)
        self.assertNotIn("You haven't checked", page)

    def test_rename_selected_always_has_the_tick(self):
        self.n = 1
        page = self.press(S.BULK_RENAME_POST, {"sel": "radarr|7|"})[1].decode()
        self.assertRegex(page, "class='[^']*dlg-warn")
        self.assertIn(S.RENAME_CHECK, page)
        self.assertIn("You haven't checked a renamed title of radarr", page)
        form = dict(self.fields(page), confirmed="1")
        self.assertIn("error=", self.press(S.BULK_RENAME_POST, form)[2]["Location"])
        self.assertEqual(self.applied(), [])
        self.assertIn("msg=", self.press(S.BULK_RENAME_POST, dict(form, understood="1"))[2]["Location"])
        self.assertEqual([[a for a in args if a.startswith("--bulk") or a == "--understood"] for args in self.applied()],
                         [["--understood", "--bulk=1"]])
        self.assertIn("at most 10", T.bulk_act_refusal("rename", 11))


class BrokenDay(unittest.TestCase):
    """X1-3: three Broken now rows whole, the others by name in one fold; every app that can't be read is one row"""
    def test_three_rows_then_a_fold(self):
        jobs = {n: {"enabled": True, "rc": 2, "summary": f"ABORT: {n} broke in its own way"} for n in
                ("audit", "plex-check", "backup", "storage-audit", "cf-sync")}
        s = SP.st(jobs=jobs)
        red = S.broken_red_amber(S.status_lists(s)[0])[0]
        self.assertGreater(len(red), S.BROKEN_WHOLE)
        h = S.needs_you_html(s)
        whole, fold = h.split("<details id=broken-rest>")
        self.assertEqual(whole.count("<li class='bad'"), S.BROKEN_WHOLE)
        self.assertIn(f"<em>{len(red)}</em> broken now", h)                 # the verdict still counts every row
        self.assertIn(f"<b>{len(red) - S.BROKEN_WHOLE} more broken now</b>", fold)
        names, rows = fold.split("</summary>", 1)
        for r in red[S.BROKEN_WHOLE:]:
            self.assertIn(r, rows)
            self.assertIn(re.sub("<[^>]*>", "", re.search("<b>(.*?)</b>", r).group(1)), names)
        self.assertNotIn("broken-rest", S.broken_rows_html(red[:3]))
        # the apps' one row in the fold: every app by name, not only how many
        apps = S.apps_down_row([(n, "<b>x</b>", []) for n in ("one", "two")], {})
        h = S.broken_rows_html(red[:3] + [f"<li class='bad'>{apps}</li>"])
        self.assertIn("2 apps can't be read: one, two</summary>", h)

    def test_every_app_that_cant_be_read_is_one_row(self):
        fl = SP.fleet(unreachable=["one", "two"], connect_errors={"one": "HTTP Error 401: Unauthorized", "two": SP.DOWN},
                      clients_down=[{"client": "qBittorrent", "error": SP.DOWN}])
        rows = S.status_lists(SP.st(fleet=fl))[0]
        self.assertEqual(len(rows), 1)
        self.assertIn("<b>3 apps can't be read</b>: one, two, qBittorrent", rows[0])
        self.assertIn("one refused its key", rows[0])
        self.assertEqual(rows[0].count("The exact error"), 3)
        self.assertEqual(rows[0].count(f"value='{S.RECHECK_APPS}'"), 1)
        one = S.status_lists(SP.st(fleet=SP.fleet(unreachable=["one"], connect_errors={"one": SP.DOWN})))[0][0]
        self.assertNotIn("appsaid", one)


class IndexerWords(unittest.TestCase):
    def test_the_line_under_the_table_says_which_button_asks(self):
        h = S.render_fleet_indexers(P15.fleet([dict(P15.ON, name="Slowpoke", id=4, flags=["FAILING"])]))
        self.assertIn(">Retest<", h)
        line = re.search(r"<p class=mut>(Retest[^<]*)", h).group(1)
        self.assertIn("Retest on a row tests the indexer at once", line)
        self.assertNotRegex(line, "Retest( and |, )")


class StopSkippingSeveral(BB.Http):
    """X11-3: Stop skipping for several rows, as Skip: a page, a tick box and at most 40 a press"""

    def setUp(self):
        super().setUp()
        self.svc.cfg["instances"]["tv"] = {"app": "sonarr", "url": "http://s"}

    def test_the_bar_offers_it_on_skipped_rows_only(self):
        S.PAGE_AUTH_FN = lambda: True
        self.assertIn("Stop skipping the ticked…", S.fix_bulk_act_buttons([skipped(1), skipped(2, False)]))
        self.assertNotIn("Stop skipping the ticked…", S.fix_bulk_act_buttons([skipped(2, False)]))
        self.assertEqual(S.fix_row_refuses(skipped(2, False), "unsnooze"), "the upgrade search isn't skipping it")
        self.assertEqual(S.fix_row_bulk_fs(dict(skipped(1), ignored=True), "unsnooze"), [])

    def test_a_page_and_a_tick_then_each_row_its_own_command(self):
        self.rows = [skipped(1), skipped(2, False), skipped(3, instance="tv", season=2),
                     skipped(4, instance="tv", season="*", series=True)]
        ids = [("id", r["id"]) for r in self.rows]
        ck = self.login()
        code, body, _ = self.post(ck, [("kind", "unsnooze")] + ids)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("I checked the list: stop skipping these 3 titles or seasons in the upgrade search", page)
        self.assertIn("the upgrade search isn&#x27;t skipping it", page)
        self.assertIn("Stop skipping the whole series", page)
        keys = [("cmd", k) for k in re.findall(r"name=cmd value='([^']+)'", page)]
        self.assertEqual([k for _c, k in keys], ["unsnooze|radarr|1||||", "unsnooze|tv|3|2|||", "unsnooze-series|tv|4||||"])
        sure = [("kind", "unsnooze"), ("confirmed", "1")] + ids + keys
        self.assertEqual(self.post(ck, sure)[0], 200)                       # unticked: the page again
        self.assertEqual(self.ran, [])
        self.assertEqual(self.post(ck, sure + [("understood", "1")])[0], 303)
        self.assertEqual([[a for a in args if a.startswith(("--do=", "--item=", "--season=", "--bulk="))]
                          for args in self.ran],
                         [["--do=unsnooze", "--item=1", "--bulk=3"], ["--do=unsnooze", "--item=3", "--season=2", "--bulk=3"],
                          ["--do=unsnooze-series", "--item=4", "--bulk=3"]])
        self.assertTrue(all("--understood" in a for a in self.ran))

    def test_the_cap_is_arrtools_and_report_only_still_refuses_it(self):
        for do in ("unsnooze", "unsnooze-series"):
            self.assertIsNone(T.bulk_act_refusal(do, 40))
            self.assertIn("at most 40", T.bulk_act_refusal(do, 41))
            self.assertNotIn(do, T.BULK_ACT_NO_TICK + T.BULK_REPORT_ONLY_OK)
        self.assertEqual(S.FIX_BULK_ACTS["unsnooze"]["max"], S.ACT_BURST[0])


class ViewerTokenLastUsed(VR.Base):
    """M4-4: Settings says when the viewer token was last used"""

    def shown(self, ck):
        page = self.req("GET", "/settings?tab=login", self.html(ck))[1].decode()
        cell = re.search(r"<th>Viewer token</th><td>(.*?)<form", page).group(1)
        self.assertEqual(cell.count("<span class=nw>"), 2)                      # a date never breaks in two on a phone
        return re.search(r"\((made [^)]*)\)", re.sub(r"<[^>]*>", "", cell)).group(1)

    def state(self):
        with open(self.svc.state_path) as fh:
            return json.load(fh)["viewer_used"]

    def test_the_day_is_noted_once_a_day_and_a_new_token_starts_without_one(self):
        self.go(token_for="all")
        ck = self.set_password()
        tok = self.make_token(ck)
        bearer = {"Authorization": f"Bearer {tok}"}
        day0 = S.iso(self.clock())[:10]
        self.assertEqual(self.shown(ck), f"made {day0}, no use seen yet")
        self.assertEqual(self.req("GET", "/api/status", {"Authorization": "Bearer wrong"})[0], 401)
        self.assertEqual(self.shown(ck), f"made {day0}, no use seen yet")       # a wrong token is no use
        self.clock.advance(days=3)
        day3 = S.iso(self.clock())[:10]
        saves = []
        real = self.svc.save
        self.svc.save = lambda: (saves.append(1), real())[1]
        for _ in range(3):
            self.assertEqual(self.req("GET", "/api/status", bearer)[0], 200)
        self.assertEqual(len(saves), 1)                                         # one write a day, not one a request
        self.assertEqual(self.shown(ck), f"made {day0}, last used {day3}")
        self.assertEqual(self.state()["day"], day3)                             # kept over a restart
        self.assertEqual(set(self.state()), {"day", "made"})                    # the day alone: no address, no page
        self.clock.advance(days=1)
        self.make_token(ck, "token-rotate")
        self.assertIn("no use seen yet", self.shown(ck))

    def test_an_odd_state_shows_no_day(self):
        self.go()
        ck = self.set_password()
        self.make_token(ck)
        self.svc.viewer_used = {"day": "2026-12-01", "made": "another token"}
        self.assertIn("no use seen yet", self.shown(ck))


LISTS = "overlay-20261201-010203.json"


def film(t, y, i):
    return {"title": t, "year": y, "tmdbId": i}


def lists_doc(**lists):
    return {"schema": 1, "instances": {"radarr": {"variants": lists}}}


class ListsRollback(VR.Base):
    """C14-4: the copies Apply keeps of the Keep, Efficient and style lists: a Diff, and a Roll back… that only stages"""
    HEAT, HOUSE, GONE = film("Heat", 1995, 949), film("Smart House", 1999, 26229), film("Left Long Ago", 2001, 77)

    def setUp(self):
        super().setUp()
        self.cfg["instances"]["radarr"]["features"]["variants"] = ["Lossless", "Keep", "Efficient"]
        self.go()
        self.ck = self.set_password()
        sd = self.svc.state_dir
        os.makedirs(os.path.join(sd, "config-backups"), exist_ok=True)
        with gzip.open(os.path.join(sd, "snapshot-files.json.gz"), "wt", encoding="utf-8") as fh:
            json.dump({"at": "2026-12-19T04:00:00", "instances": {"radarr": {"app": "radarr", "files": [
                dict(self.HEAT, item=5, name="a.mkv"), dict(self.HOUSE, item=6, name="b.mkv"),
                dict(film("Alien", 1979, 348), item=7, name="c.mkv")]}}}, fh)
        # live: Heat in Efficient, Alien in Keep. The copy: Heat in Keep, Smart House in Lossless, and one that left
        self.write(self.svc.overlay_path, lists_doc(Efficient=[self.HEAT], Keep=[film("Alien", 1979, 348)]))
        self.copy = os.path.join(sd, "config-backups", LISTS)
        self.write(self.copy, lists_doc(Keep=[{"title": "heat", "year": 1995, "since": "2026-10-02", "note": "why"}, self.GONE],
                                        Lossless=[self.HOUSE]))
        with open(self.svc.overlay_path) as fh:
            self.before = fh.read()

    def write(self, p, d):
        with open(p, "w") as fh:
            json.dump(d, fh)

    def staged(self):
        return {e["title"]: e["variant"] for e in self.svc.pending_edits() if e["kind"] == "overlay"}

    def test_listed_with_a_diff(self):
        page = self.req("GET", "/settings?tab=general", self.html(self.ck))[1].decode()
        self.assertIn("Copies of the Keep, Efficient and style lists", page)
        self.assertIn(LISTS, page)
        self.assertIn(f"action='{S.LISTS_ROLLBACK_POST}'", page)
        page = self.req("GET", f"/settings?tab=general&diff={LISTS}", self.html(self.ck))[1].decode()
        cell = r"<td[^>]*><div class=v>(.*?)</div></td>"
        rows = [(t, a, b) for t, lib, a, b in re.findall("<tr[^>]*>" + cell * 4 + "</tr>", page[page.index("id=diff"):])
                if lib == "radarr"]
        none = "<span class=mut>on no list</span>"
        self.assertEqual(rows, [("Alien (1979)", S.variant_words("Keep"), none),
                                ("heat (1995)", S.variant_words("Efficient"), S.variant_words("Keep")),
                                ("Left Long Ago (2001)", none, S.variant_words("Keep")),
                                ("Smart House (1999)", none, S.variant_words("Lossless"))])

    def test_a_long_diff_is_cut_and_the_backups_are_cards_on_a_phone(self):
        rs = [{"instance": "radarr", "title": f"T{i}", "year": 2000, "id": i, "now": "Keep", "then": None} for i in range(305)]
        h = S.render_lists_backups([{"name": LISTS}], diff={"name": LISTS, "lists": rs})
        self.assertIn("and 5 more", h)
        self.assertNotIn("T300 ", h)
        page = S.page("x", S.render_config_backups([{"name": "instances-20261201-010203.json"}]))
        self.assertRegex(page, r"<table class='cards cfgbk'")
        with open(os.path.join(os.path.dirname(S.__file__), "ui", "css", "07-layout-a11y.css")) as fh:
            self.assertIn("table.cards:not(.setupt) tr.cur{padding-left:10px", fh.read())   # the mark isn't on the name

    def test_confirm_then_staged_and_the_live_lists_stay(self):
        code, body, _ = self.req("POST", S.LISTS_ROLLBACK_POST, self.html(self.ck), {"backup": LISTS})
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("name=confirmed value=1", page)
        self.assertIn("Stage 3 titles", page)
        self.assertIn("Left out (1)", page)
        self.assertEqual(self.staged(), {})                                     # nothing yet
        code, _, h = self.req("POST", S.LISTS_ROLLBACK_POST, self.html(self.ck), {"backup": LISTS, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertRegex(h["Location"], r"^/changes\?msg=")
        self.assertEqual(self.staged(), {"Heat": "Keep", "Smart House": "Lossless", "Alien": "Standard"})
        with open(self.svc.overlay_path) as fh:
            self.assertEqual(fh.read(), self.before)                             # only an Apply writes the live file
        with open(self.svc.pending_files()["overlay.json"]) as fh:
            new = json.load(fh)["instances"]["radarr"]["variants"]
        self.assertEqual((new["Keep"], new["Efficient"], new["Lossless"]), ([dict(self.HEAT, since="2026-10-02", note="why")], [], [self.HOUSE]))
        # 1.3.0 (M2-6): the day and the reason are the copy's own, and one without a day gets none
        # staged now: worked out against the live lists, so a second one waits, and its button is off
        code, _, h = self.req("POST", S.LISTS_ROLLBACK_POST, self.html(self.ck), {"backup": LISTS, "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        page = self.req("GET", "/settings?tab=general", self.html(self.ck))[1].decode()
        self.assertNotIn(f"action='{S.LISTS_ROLLBACK_POST}'", page)

    def test_a_title_on_standard_is_on_no_list(self):
        self.write(self.copy, lists_doc(Efficient=[self.HEAT]))
        self.write(self.svc.overlay_path, lists_doc(Efficient=[self.HEAT], Standard=[self.HOUSE]))
        self.assertEqual(self.svc.lists_backup_diff(LISTS), [])
        self.assertIn("Nothing to stage", self.svc.stage_lists_rollback(LISTS))

    def test_other_staged_changes_stay(self):
        self.svc.stage({"kind": "move", "group": "0bsidian", "tier": "sev"})
        self.svc.stage_lists_rollback(LISTS)
        self.assertEqual([e["kind"] for e in self.svc.pending_edits()], ["move"] + ["overlay"] * 3)

    def test_refusals(self):
        for bad in ("../overlay.json", "overlay.json", "instances-20261201-010203.json", "overlay-20261201-010204.json", ""):
            code, _, h = self.req("POST", S.LISTS_ROLLBACK_POST, self.html(self.ck), {"backup": bad, "confirmed": "1"})
            self.assertEqual(code, 303)
            self.assertIn("error=", h["Location"])
        with open(self.copy, "w") as fh:
            fh.write("[1]")
        code, _, h = self.req("POST", S.LISTS_ROLLBACK_POST, self.html(self.ck), {"backup": LISTS, "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        code, _, h = self.req("POST", S.LISTS_ROLLBACK_POST, self.html(), {"backup": LISTS, "confirmed": "1"})
        self.assertNotIn("msg=", h.get("Location", ""))                       # no login
        self.assertNotIn(S.LISTS_ROLLBACK_POST, S.JS_POSTS)
        self.assertEqual(self.staged(), {})


class StorageTicks(TBS.Base):
    """X9-6: Space hogs' tick boxes and bar: the row's own Stage: Efficient, for several, only staged"""
    def page(self, n=3, q=None, ov=None, libs=None, replaced=None, rows=None):
        rows = rows or [{"lib": "sonarr", "app": "sonarr", "item": 42 + i, "title": f"Show {i}", "season": 1, "episode": 1,
                         "path": f"/m/show{i}/a.mkv", "size": (900 - i) * 10**7, "codec": "x264", "runtime": 3000} for i in range(n)]
        d = {"view": "hogs", "files": {"at": "2026-12-20T04:00:00", "files": rows}, "replaced": replaced or {},
             "libs": libs or {"sonarr": {"app": "sonarr", "mode": "tiered"}, "ro": {"app": "sonarr", "mode": "protect"}},
             "ov": {"sonarr": ["Efficient"]} if ov is None else ov}
        return S._storage_hogs(d, dict(q or {}))

    def boxes(self, html):
        return re.findall(r"<input type=checkbox form=bulk-hogs name=sel value='([^']+)'[^>]*?( checked)?>", html)

    def test_ticks_and_the_bar(self):
        h = self.page()
        self.assertEqual(self.boxes(h), [("sonarr|42", ""), ("sonarr|43", ""), ("sonarr|44", "")])
        bar = h[h.index("<form id=bulk-hogs"):]
        bar = bar[:bar.index("</form>")]
        self.assertIn(f"action='{S.BULK_POST}'", bar)
        self.assertEqual(re.findall("name=variant value='([^']+)'", bar), ["Efficient"])       # what a row offers, no more
        self.assertIn("50 to stage", bar)
        self.assertLess(h.index("<section id=files>"), h.index("<form id=bulk-hogs"))
        self.assertLess(h.index("<form id=bulk-hogs"), h.index("</section>", h.index("<section id=files>")))

    def test_select_all_ticks_a_title_once(self):
        rows = [{"lib": "sonarr", "app": "sonarr", "item": 42, "title": "Show", "season": 1, "episode": e, "path": f"/m/{e}.mkv",
                 "size": 10**9, "codec": "x264", "runtime": 3000} for e in (1, 2)]
        h = self.page(rows=rows, q={"select_all": "1"})
        self.assertEqual(sorted(c for _v, c in self.boxes(h)), ["", " checked"])
        self.assertIn("Clear the ticks", h)

    def test_no_ticks_on_a_longer_page_or_where_a_row_has_no_button(self):
        for per in ("50", "100", "all"):                   # power-virt.mjs may keep such a list's rows off the page
            h = self.page(n=130, q={"per": per})
            self.assertEqual((self.boxes(h), "bulk-hogs" in h), ([], False), per)
            self.assertIn("Stage: Efficient", h)
        self.assertEqual(len(self.boxes(self.page(n=130))), S.STORAGE_PAGE)
        self.assertNotIn("bulk-hogs", self.page(ov={}))
        small = {"sonarr": {"app": "sonarr", "mode": "tiered", "small_files": True}}
        self.assertNotIn("bulk-hogs", self.page(libs=small))
        self.assertEqual([v for v, _c in self.boxes(self.page(replaced={"sonarr|43": "2026-12-21T04:00:00"}))],
                         ["sonarr|42", "sonarr|44"])

    def test_the_bar_comes_back_to_the_list_as_it_was(self):
        h = self.page(n=60, q={"page": "2", "q": "show", "sort": "size", "dir": "desc"})
        back = html_.unescape(re.search("<form id=bulk-hogs.*?name=back value='([^']*)'", h).group(1))
        self.assertTrue(S.HOGS_BACK_RX.match(back), back)
        for w in ("view=hogs", "q=show", "page=2", "sort=size"):
            self.assertIn(w, back)
        for bad in ("/storage?view=hogs\n", "/storage?view=hogs&x=\r\nSet-Cookie:a", "//evil/storage?view=hogs", "/storage?view=hogsx",
                    "/storage?view=hogs&q=<b>", "https://evil/storage?view=hogs", "/storage?view=hogs#x"):
            self.assertFalse(S.HOGS_BACK_RX.match(bad), bad)


class StorageStagePress(D.HttpBase):
    def test_the_press_only_stages_and_comes_back(self):
        self.start()
        got = []
        self.svc.stage_bulk = lambda v, picks, keep_guard=False: (got.append((v, picks)), (len(picks), []))[1]
        for back, want in (("/storage?view=hogs&lib=sonarr&page=2", "/storage?view=hogs&lib=sonarr&page=2&"),
                           ("https://evil/", "/changes?")):
            code, _b, h = self.req("POST", S.BULK_POST, dict(self.origin, Accept="text/html"),
                                   {"variant": "Efficient", "sel": "sonarr|42", "back": back})
            self.assertEqual(code, 303)
            self.assertTrue(h["Location"].startswith(want), h["Location"])
        self.assertEqual(got, [("Efficient", ["sonarr|42"])] * 2)


if __name__ == "__main__":
    unittest.main()
