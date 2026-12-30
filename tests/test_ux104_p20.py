"""1.0.4 UX, package P20: Media servers and Leaving Soon.

- 1.5: Plex with no library picked: the card's pill is "Connected · libraries not picked" with a line over the field;
  the snapshot's run that read nothing is "needs setup" (never a green OK), linking the card, "probably fixed" once
  libraries are picked; Media servers says why no snapshot is saved. arrtool's line has no config example.
- 1.F8 / 2.F12: "–" (not checked) instead of 0 for libraries no server library covers, said once above the table
  when most rows share it (Plex, Jellyfin, Emby); a check that compared nothing doesn't say "they agree".
- 1.F55: the Jobs fold names only what is still off. 3.F5: "Date fix: off" links the date fix's own row once the
  snapshot is on, both steps when it isn't. 3.F23: the Plex check's Findings go to /fix?area=plex. 7.12+ext: the
  Plex check is "weekly" (as scheduled). 5.F8: the dry run is one fold that says where to paste it. 7.F26: one name
  for "several versions in Plex".
- 3.1, 1.F2, 1.F70, 5.F9: Leaving Soon while it is off: said once, three real steps (the config step folded, with no
  button), no Turn delete on…, no empty Undo, no paste command, one status ("never run"), no example with made-up
  library names, "listed to be unmonitored". The Rules card's pill from both switches; the Rules lead names no button
  that doesn't exist; Schedule's row links to the steps. Nothing sets leaving_soon.enabled."""
import contextlib
import io
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
import test_container as C  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None
NOSEC = ("plex.sections lists no library: tick the Plex libraries it may change on Plex's card (Settings → "
         "Integrations), or list them under plex.sections in the config file; nothing was read or saved")


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def model(cfg):
    return type("M", (), {"c": cfg})()


# ---------------------------------------------------------------- 1.5 no library picked
class NoLibraryPicked(unittest.TestCase):
    def test_arrtool_line_is_fixed_and_has_no_example(self):
        for kind, fn in (("plex", lambda m: T.plex_conf_or_none(m)), ("jellyfin", lambda m: T.ms_conf_or_none(m, "jellyfin"))):
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                self.assertIsNone(fn(model({kind: {"url": "http://x:1", "sections": []}})))
            line = buf.getvalue().strip()
            self.assertTrue(line.startswith(f"{kind}.sections lists no library: tick the"), line)
            self.assertNotIn("[", line)                                   # no JSON example
            self.assertNotIn("e.g.", line)
            self.assertTrue(S._NEEDS_SECTIONS_RX.match(line))

    def test_snapshot_run_needs_setup_not_ok(self):
        j = {"rc": 0, "summary": NOSEC}
        self.assertTrue(S.needs_setup(j))
        kind, pill = S.job_pill("plex-snapshot", j)
        self.assertEqual(kind, "setup")
        self.assertIn("needs setup", pill)
        self.assertNotIn("p-ok", pill)
        # the old line from 1.0.3 is read the same way
        self.assertTrue(S.needs_setup({"rc": 0, "summary": 'plex.sections lists no library: name the Plex sections '
                                                           'this may touch, e.g. ["Movies"]'}))
        # an ordinary OK stays OK
        self.assertEqual(S.job_pill("plex-snapshot", {"rc": 0, "summary": "PLEX SNAPSHOT: 12 item(s)"})[0], "ok")
        ew = S.last_run_words("plex-snapshot", j)
        self.assertIn("No Plex library is picked", ew.said)
        self.assertIn("open=plex#int-plex-libs", ew.fix)
        self.assertIn("Libraries the date fix may change", ew.fix)

    def test_probably_fixed_once_libraries_are_picked(self):
        svc = DEMO.svc
        j = {"rc": 0, "summary": NOSEC}
        old = svc.cfg
        try:
            svc.cfg = dict(old, plex=dict(old["plex"], sections=[]))
            self.assertFalse(svc.setup_saved_since(j))
            svc.cfg = dict(old, plex=dict(old["plex"], sections=["Movies"]))
            self.assertTrue(svc.setup_saved_since(j))
            self.assertEqual(S.job_pill("plex-snapshot", dict(j, setup_fixed=True))[0], "fixed")
        finally:
            svc.cfg = old

    def test_card_pill_and_empty_line(self):
        h = S._integration_card("plex", {"url": "http://p:32400"}, None, None)
        self.assertIn("pill p-find'>Connected · libraries not picked", h)
        self.assertIn("No library chosen yet, and Plex's libraries aren't read yet", h)
        h = S._integration_card("plex", {"url": "http://p:32400"}, None, None,
                                known={"plex": [("Films", "movie")]})
        self.assertIn("No library chosen yet: tick them below", h)
        h = S._integration_card("plex", {"url": "http://p:32400", "sections": ["Films"]}, None, None)
        self.assertIn("pill p-ok'>Configured", h)
        self.assertNotIn("No library chosen yet", h)
        self.assertIn("libraries not picked", S._integration_card("emby", {"url": "http://e:8096"}, None, None))

    def test_page_says_why_no_snapshot(self):
        d = {"configured": True, "sections_set": False, "jobs": {"plex-snapshot": {"enabled": True,
                                                                                 "rc": 0, "summary": NOSEC}}}
        h = S.render_plex(d)
        # round 26 H6: with the Plex date fix card, the card says it once, its link spelled out (not "the card")
        self.assertIn("No Plex library is picked yet", h)
        self.assertIn("href='/settings?tab=integrations&amp;open=plex#int-plex'>Settings → Integrations → Plex</a>", h)
        self.assertNotIn("No saved snapshot is listed yet", h)
        jobs = h.split("id=jobs>", 1)[1]
        self.assertIn("needs setup", jobs)
        self.assertNotIn("plex.sections", text(h))                       # the raw line stays out of running text

    def test_big_demo(self):
        st, h = get(DEMO.port, "/media?server=plex")
        self.assertEqual(st, 200)
        w = text(h)
        self.assertIn("No Plex library is picked yet", w)
        self.assertIn("needs setup", w)
        self.assertNotIn("plex.sections", w)
        self.assertNotIn("Plex, Radarr and Sonarr agree", w)                    # nothing was compared
        self.assertIn("Nothing compared yet", w)
        st, h = get(DEMO.port, "/settings?tab=integrations&open=plex")
        self.assertIn("Connected · libraries not picked", h)
        st, h = get(DEMO.port, "/system/tasks")
        row = h.split("id='job-plex-snapshot'", 1)[1].split("</tr>", 1)[0]
        self.assertIn("needs setup", row)
        self.assertNotIn("p-ok'>OK", row)


# ---------------------------------------------------------------- 1.F8 / 2.F12 not checked
class NotChecked(unittest.TestCase):
    def test_all_uncovered_said_once(self):
        ins = {f"lib{i}": {"files": 10, "missing": 0, "in_plex_roots": False} for i in range(5)}
        h = S.ms_check_table(ins, "Plex", "plex")
        self.assertEqual(h.count("(no Plex library covers"), 0)           # per-row notes gone
        self.assertEqual(h.count("No Plex library covers"), 1)            # one line above
        self.assertEqual(h.count("not checked</span></span>"), 5)
        self.assertIn("5 libraries, none compared", h)                    # 1.3.0 (F12-8): the table waits in a fold
        self.assertLess(h.index("none compared"), h.index("<details"))
        self.assertLess(h.index("<details"), h.index("<table>"))
        self.assertNotIn("<td class=num>0</td></tr>", h)

    def test_the_libraries_that_differ_come_first(self):
        """1.3.0 (F12-8)"""
        ins = {"off": {"files": 5, "missing": 0, "in_plex_roots": False}, "same": {"files": 9, "missing": 0},
               "few": {"files": 9, "missing": 2}, "many": {"files": 9, "missing": 7}, "same2": {"files": 9, "missing": 0}}
        h = S.ms_check_table(ins, "Plex", "plex")
        self.assertEqual(re.findall(r"<tr><td>(\w+)", h), ["many", "few", "same", "same2", "off"])
        self.assertNotIn("<details", h)

    def test_one_uncovered_keeps_its_row_note(self):
        ins = {"a": {"files": 10, "missing": 1, "in_plex_roots": True},
               "b": {"files": 10, "missing": 0, "in_plex_roots": True},
               "c": {"files": 5, "missing": 0, "in_plex_roots": False}}
        h = S.ms_check_table(ins, "Jellyfin", "jellyfin")
        self.assertIn("(no Jellyfin library covers its folders", h)
        self.assertIn("<td class=num>1</td>", h)
        self.assertEqual(h.count("not checked</span></span>"), 1)
        self.assertIn("open=jellyfin#int-jellyfin", h)

    def test_media_page_uses_it(self):
        d = {"configured": True, "server": "emby", "label": "Emby", "jobs": {},
             "check": {"at": "2026-12-10T10:00:00", "counts": {}, "watch_read": True,
                       "instances": {"radarr": {"files": 3, "missing": 0, "in_plex_roots": False},
                                     "sonarr": {"files": 4, "missing": 0, "in_plex_roots": False}}}}
        h = S.render_media(d)
        self.assertIn("No Emby library covers", h)
        self.assertNotIn("Clean: Emby, Radarr and Sonarr agree", h)
        self.assertIn("Nothing compared yet", h)


# ---------------------------------------------------------------- 1.F55, 3.F5, 3.F23, 7.12, 5.F8, 7.F26
class PlexPage(unittest.TestCase):
    def jobs(self, snap, fix, check=True, cadence="weekly"):
        return {"plex-snapshot": {"enabled": snap}, "plex-addedat": {"enabled": fix},
                "plex-check": {"enabled": check, "cadence": cadence}}

    def test_jobs_fold_names_only_what_is_off(self):
        h = S.render_plex({"configured": True, "jobs": self.jobs(True, False)})
        fold = h.split("id=jobs>", 1)[1]
        self.assertIn("Still off:", fold)
        self.assertIn(">the date fix</a>", fold)
        self.assertNotIn(">the dates snapshot</a>", fold)
        self.assertNotIn("stay off until you turn them on", h)
        h = S.render_plex({"configured": True, "jobs": self.jobs(True, True)})
        self.assertNotIn("Still off", h)
        self.assertEqual(S.ms_jobs_note(self.jobs(False, False), "plex-snapshot", "plex-addedat", "plex-check",
                                        "Plex").count("<a "), 2)

    def test_date_fix_link(self):
        lead = S.plex_lead({}, self.jobs(True, False))
        self.assertIn(S.schedule_href("plex-addedat"), lead)
        self.assertNotIn(S.schedule_href("plex-snapshot"), lead)
        lead = S.plex_lead({}, self.jobs(False, False))
        self.assertIn(S.schedule_href("plex-snapshot"), lead)
        self.assertIn("turn on its dates snapshot, then the date fix", lead)

    def test_findings_link_goes_to_to_fix(self):
        self.assertEqual(S.FINDINGS_LINK["plex-check"], "/fix?area=plex")
        self.assertIn("href='/fix?area=plex'", S.job_pill("plex-check", {"rc": 1, "fails": 0,
                                                                    "summary": "PLEX CHECK: 2 titles missing"})[1])

    def test_weekly_not_nightly(self):
        h = S.render_plex({"configured": True, "jobs": self.jobs(True, False)})
        self.assertNotIn("nightly Plex check", h)
        self.assertIn("the weekly Plex check", h)
        # H6: the check's sentence says "Reads only" itself: the cadence alone after it
        self.assertIn("&nbsp;·&nbsp;weekly</div>", h)
        self.assertNotIn("only reads</div>", h)
        self.assertIn("the daily Plex check", S.plex_lead({}, self.jobs(True, False, cadence="daily")))
        self.assertEqual(S.job_cadence({"weekday": "sun", "at": "06:45"}), "weekly")
        self.assertEqual(S.job_cadence({"at": "05:10"}), "daily")
        self.assertEqual(S.job_cadence({"every_hours": 6}), "")

    def test_dry_run_is_one_fold_with_where(self):
        h = S.ms_dry_run_fold("python3 /app/arrtool.py plex-addedat --days 2")
        self.assertEqual(h.count("<details"), 1)
        self.assertIn("Console", h)
        self.assertIn("Terminal", S.ms_dry_run_fold("docker exec optimizearr python3 /app/arrtool.py x", True))
        page = S.render_plex({"configured": True, "jobs": self.jobs(False, False)},
                             cmd=lambda a: "python3 /app/arrtool.py " + " ".join(a))
        card = page.split("class=msempty>", 1)[1].split("</section>", 1)[0]
        self.assertEqual(card.count("<details"), 1)                         # no fold inside a fold

    def test_counts_use_to_fix_words(self):
        h = S.render_plex({"configured": True, "jobs": {},
                           "plex_check": {"at": "2026-12-10T10:00:00", "counts": {"duplicates": 2},
                                          "instances": {}}})
        self.assertIn("<b>2</b> several versions in Plex", h)
        self.assertNotIn(">2</b> duplicates", h)


# ---------------------------------------------------------------- 3.1, 1.F2, 1.F70, 5.F9 Leaving Soon
class LeavingSoonOff(unittest.TestCase):
    def off(self, **kw):
        d = {"enabled": False, "collection": "Leaving Soon", "grace_days": 14, "unmonitor": True,
             "libraries": ["radarr"], "job": {"enabled": False}, "last_run": None, "undo": None,
             "delete": {"enabled": False, "max_per_batch": 10}, "auth": True,
             "dry_run": "python3 arrtool.py leaving-soon"}
        d.update(kw)
        return S.render_leaving_soon(d)

    def test_off_page(self):
        h = self.off()
        w = text(h)
        self.assertEqual(w.count("Leaving Soon is off"), 1)
        self.assertIn("id=ls-steps", h)
        self.assertEqual(h.split("id=ls-steps", 1)[1].split("</ol>", 1)[0].count("<li>"), 3)
        # B31 (1.0.8): step 2 is a button with the usual red confirm, never a config file edit
        self.assertNotIn("This step has no button yet", w)
        self.assertNotIn("<summary>Config file</summary>", h)
        self.assertIn("<input type=hidden name='switch' value='leaving_soon.enabled'><input type=hidden "
                      "name='enabled' value='on'><input type=hidden name='from' value='leaving-soon'><button "
                      "class='small amber'>Turn Leaving Soon on…</button>", h)
        self.assertIn(S.schedule_href("leaving-soon"), h)
        self.assertIn("open=leaving_soon#int-leaving_soon", h)
        self.assertNotIn("no file to edit", w)
        self.assertNotIn("Turn delete on", w)
        self.assertNotIn("<h2>Undo</h2>", h)
        self.assertNotIn("<h2>Last run</h2>", h)
        self.assertNotIn("A dry run you can paste", w)
        self.assertNotIn("instances.example.json", h)                    # no example with made-up library names
        self.assertNotIn("UNMONITOR", h)
        self.assertIn("lists them to be unmonitored", w)
        self.assertIn("· never run", w)
        self.assertNotIn("not run yet", w)
        self.assertNotIn("never never", w)
        self.assertIn("Done: rules are set for 1 library", w)
        # 1.1.10: without the media server they name, those rules do nothing: step 1 isn't done
        w = self.off(needs_server="Leaving Soon needs a media server: add Plex.")
        self.assertNotIn("Done: rules are set", w)
        self.assertIn("needs a media server first", w)

    def test_off_keeps_a_real_undo_and_turn_delete_off(self):
        h = self.off(undo={"journal": "leaving-soon-20261201-100000.jsonl", "command": "x --undo y"},
                     delete={"enabled": True, "max_per_batch": 10})
        self.assertIn("<h2>Undo</h2>", h)
        self.assertIn("Turn delete off…", h)
        self.assertNotIn("Turn delete on…", h)
        self.assertNotIn("Delete ticked", h)

    def test_on_unchanged(self):
        h = self.off(enabled=True)
        self.assertNotIn("id=ls-steps", h)
        self.assertIn("<h2>Undo</h2>", h)
        self.assertIn("Turn delete on…", h)
        self.assertIn("Dry run command (changes nothing)", h)          # H12: one fold that says what it is

    def test_rules_pill_from_both_switches(self):
        self.assertEqual(S.ls_rule_state({}), "off")
        self.assertEqual(S.ls_rule_state({"leaving_soon": {"enabled": True}}), "on")
        self.assertEqual(S.ls_rule_state({"leaving_soon": {"enabled": True, "delete": {"enabled": True}}}), "delete")
        self.assertEqual(S.ls_rule_state({"leaving_soon": {"enabled": False, "delete": {"enabled": True}}}), "off")
        cur = {"libraries": {"radarr": {"section": "Movies"}}}
        card = lambda st, c=cur: S._integration_card("leaving_soon", c, None, None, rule_on=st)  # noqa: E731
        self.assertIn("pill p-mut'>Off<", card("off"))
        self.assertIn("pill p-mut'>Off: no library set<", card("off", {"grace_days": 9}))
        self.assertIn("pill p-ok'>On, deleting off<", card("on"))
        self.assertIn("pill p-ok'>On, deleting on<", card("delete"))
        self.assertNotIn("Set, deleting off", card("off") + card("on"))

    def test_rules_lead_and_schedule_link(self):
        st, h = get(DEMO.port, "/settings?tab=rules")
        self.assertEqual(st, 200)
        w = text(h)
        self.assertNotIn("Turning a writer on (queue removals, Leaving Soon) stays with its own button", w)
        # B31 (1.0.8): Leaving Soon has its own switch at the foot of its card, a red confirm
        self.assertIn("Leaving Soon itself is turned on with Turn Leaving Soon on…", w)
        self.assertIn("name='switch' value='leaving_soon.enabled'", h)
        self.assertIn("href='/leaving-soon#ls-steps'", h)
        self.assertIn("Leaving Soon rules</span><span class='pill p-mut'>Off<", h)
        st, h = get(DEMO.port, "/settings?tab=schedule")
        row = h.split("id='job-leaving-soon'", 1)[1].split("</tr>", 1)[0]
        self.assertIn("href='/leaving-soon#ls-steps'", row)

    def test_big_demo(self):
        st, h = get(DEMO.port, "/leaving-soon")
        self.assertEqual(st, 200)
        w = text(h)
        self.assertEqual(w.count("Leaving Soon is off"), 1)
        self.assertNotIn("Turn delete on", w)
        self.assertNotIn("<h2>Undo</h2>", h)
        # 1.2.0: the preview works while it is off, so its command is here, in its own section only
        before, sec = h.split("<section id=ls-preview", 1)
        self.assertNotIn("arrtool", text(before) + text(sec.split("</section>", 1)[1]))
        self.assertIn("never run", w)
        self.assertNotIn("UNMONITOR", h)
        # nothing turned Leaving Soon on
        self.assertIsNot((DEMO.svc.cfg.get("leaving_soon") or {}).get("enabled"), True)


# ---------------------------------------------------------------- review fixes
class ReviewFixes(unittest.TestCase):
    def test_where_names_only_folders(self):
        ins = {f"lib{i}": {"files": 10, "missing": 0, "in_plex_roots": False} for i in range(3)}
        for sv, kind in (("Plex", "plex"), ("Jellyfin", "jellyfin"), ("Emby", "emby")):
            h = S.ms_check_table(ins, sv, kind)
            self.assertIn(f"set Folders on <a href='/settings?tab=integrations&amp;open={kind}#int-{kind}'>", h)
            self.assertIn(f"{sv}&#x27;s path = this machine&#x27;s path", h)
            self.assertIn(f"A library {sv} doesn&#x27;t hold needs nothing", h)
            self.assertNotIn("the libraries it may change", h)

    def test_dry_run_where_from_the_prefix_not_the_string(self):
        host = "Terminal button"
        self.assertIn(host, S.ms_dry_run_fold("sudo docker exec optimizearr sh -c 'x'", True))
        self.assertIn(host, S.ms_dry_run_fold("podman exec optimizearr sh -c 'x'", True))
        bare = S.ms_dry_run_fold("python3 /opt/optimizearr/arrtool.py plex-addedat --days 2", False)
        self.assertIn("where Optimizearr runs", bare)
        self.assertIn("In a container, that is its Console", bare)
        self.assertNotIn(host, bare)
        # the pages pass the service's own answer
        page = S.render_plex({"configured": True, "exec_prefix": True, "jobs": {}}, cmd=lambda a: "podman exec x")
        self.assertIn(host, page)
        page = S.render_media({"configured": True, "server": "jellyfin", "label": "Jellyfin", "jobs": {},
                               "exec_prefix": False, "dry_run": "python3 arrtool.py media-addedat"})
        self.assertIn("where Optimizearr runs", page)
        svc = DEMO.svc
        self.assertEqual(svc.plex_page()["exec_prefix"], bool(svc.exec_prefix()))
        self.assertEqual(svc.media_page("jellyfin")["exec_prefix"], bool(svc.exec_prefix()))

    def test_arrtool_headline_when_nothing_compared(self):
        self.assertTrue(S._NOTHING_COMPARED_RX.match("PLEX CHECK: " + T.NOTHING_COMPARED.format(s="Plex")))
        self.assertTrue(S._NOTHING_COMPARED_RX.match("MEDIA CHECK: " + T.NOTHING_COMPARED.format(s="Emby")))
        self.assertFalse(S._NOTHING_COMPARED_RX.match("PLEX CHECK: clean"))

    def test_nothing_compared_pill_not_ok(self):
        j = {"rc": 0, "summary": "PLEX CHECK: " + T.NOTHING_COMPARED.format(s="Plex"), "enabled": True}
        kind, pill = S.job_pill("plex-check", j)
        self.assertEqual(kind, "unchecked")
        self.assertIn("nothing compared", pill)
        self.assertNotIn("p-ok", pill)
        h = S.render_jobs({"plex-check": j}, "2026-12-04T12:00:00", log_links=True)
        row = h.split("id='job-plex-check'", 1)[1].split("</tr>", 1)[0]
        self.assertIn("nothing compared", row)
        self.assertNotIn("p-ok'>OK", row)
        self.assertIn("1 job on", text(h))
        self.assertIn("<li>1 with nothing compared: Plex check</li>", sentence(h))

    def test_jobs_fold_gray_for_an_older_clean_headline(self):
        pc = {"at": "2026-12-10T10:00:00", "counts": {},
              "instances": {"radarr": {"files": 3, "missing": 0, "in_plex_roots": False}}}
        jobs = {"plex-check": {"enabled": True, "rc": 0, "summary": "PLEX CHECK: clean"}}
        fold = S.render_plex({"configured": True, "jobs": jobs, "plex_check": pc}).split("id=jobs>", 1)[1]
        self.assertIn("nothing compared", fold)
        self.assertIn("No Plex library covers your libraries&#x27; folders", fold)
        self.assertNotIn("p-ok'>OK", fold)
        self.assertNotIn("Nothing wrong found", fold)
        # a covered library keeps its green OK
        pc["instances"]["radarr"]["in_plex_roots"] = True
        fold = S.render_plex({"configured": True, "jobs": jobs, "plex_check": pc}).split("id=jobs>", 1)[1]
        self.assertIn("p-ok'>OK", fold)
        d = {"configured": True, "server": "emby", "label": "Emby",
             "jobs": {"media-check": {"enabled": True, "rc": 0, "summary": "MEDIA CHECK: clean"}},
             "check": {"at": "2026-12-10T10:00:00", "counts": {}, "watch_read": True,
                       "instances": {"radarr": {"files": 3, "missing": 0, "in_plex_roots": False}}}}
        fold = S.render_media(d).split("id=jobs>", 1)[1]
        self.assertIn("nothing compared", fold)
        self.assertIn("No Emby library covers", fold)

    def test_big_demo_jobs_fold_and_tasks(self):
        st, h = get(DEMO.port, "/media?server=plex")
        fold = h.split("id=jobs>", 1)[1]
        row = fold.split("plex-check", 1)[1].split("</tr>", 1)[0]
        self.assertIn("nothing compared", row)
        self.assertNotIn("p-ok'>OK", row)
        st, h = get(DEMO.port, "/system/tasks")
        row = h.split("id='job-plex-check'", 1)[1].split("</tr>", 1)[0]
        self.assertIn("nothing compared", row)
        self.assertNotIn("p-ok'>OK", row)

    def media(self, kind="jellyfin", **kw):
        d = {"configured": True, "server": kind, "label": T.MS_LABEL[kind], "sections_set": False,
             "jobs": {"media-snapshot": {"enabled": True}}}
        d.update(kw)
        return S.render_media(d)

    def test_jellyfin_emby_page_says_why_no_snapshot(self):
        for kind in ("jellyfin", "emby"):
            h = self.media(kind)
            sv = T.MS_LABEL[kind]
            lead = h.split("class=pans>", 1)[1].split("</p>", 1)[0]
            # round 26 H6: nothing saved yet, so the date fix card holds the picking step and the Schedule step;
            # the lead only points to it
            self.assertNotIn("is picked yet", lead)
            self.assertNotIn("settings?tab=schedule", lead)
            self.assertIn(f"How to turn it on is under {sv} date fix, below", lead)
            card = h.split("<section class=msempty>", 1)[1].split("</section>", 1)[0]
            self.assertIn(f"open={kind}#int-{kind}'>Settings → Integrations → {sv}</a>", card)
            # the library step comes before the Schedule step
            self.assertLess(card.index("is picked yet"), card.index("open=media-addedat"))
            self.assertEqual(text(h).count("is picked yet"), 1)              # said once
            self.assertNotIn(">Run now<", h.split("id=jobs>", 1)[0])           # no snapshot Run now that saves nothing
        h = self.media(sections_set=True)
        self.assertNotIn("is picked yet", h)

    def test_media_page_sections_set(self):
        svc = DEMO.svc
        old = svc.cfg
        try:
            svc.cfg = dict(old, jellyfin={"url": "http://j:8096", "sections": []})
            self.assertIs(svc.media_page("jellyfin")["sections_set"], False)
            svc.cfg = dict(old, jellyfin={"url": "http://j:8096", "sections": ["Films"]})
            self.assertIs(svc.media_page("jellyfin")["sections_set"], True)
        finally:
            svc.cfg = old

    def test_plex_said_once_and_library_step_first(self):
        d = {"configured": True, "sections_set": False, "jobs": {"plex-snapshot": {"enabled": False}}}
        h = S.render_plex(d)
        self.assertEqual(text(h).count("is picked yet"), 1)
        # with no card (plex_lead's default): the lead says it, before the Schedule step
        lead = S.plex_lead(d, d["jobs"])
        self.assertLess(lead.index("is picked yet"), lead.index("Date fix:"))
        # with the card: the card says it, then its Schedule step; the lead neither
        page_lead = h.split("class=pans>", 1)[1].split("</p>", 1)[0]
        self.assertNotIn("is picked yet", page_lead)
        card = h.split("<section class=msempty>", 1)[1].split("</section>", 1)[0]
        self.assertLess(card.index("is picked yet"), card.index("open=plex-snapshot"))

    def test_card_line_only_when_set_up(self):
        h = S._integration_card("jellyfin", {}, None, None)
        self.assertNotIn("No library chosen yet", h)
        h = S._integration_card("jellyfin", None, None, None)
        self.assertNotIn("No library chosen yet", h)
        self.assertIn("No library chosen yet", S._integration_card("jellyfin", {"url": "http://j:8096"}, None, None))

    def test_card_pill_not_connected_after_a_failed_check(self):
        bad = {"ok": False, "at": "2026-12-10T10:00:00", "why": "refused"}
        h = S._integration_card("plex", {"url": "http://p:32400"}, None, None, check=bad)
        self.assertIn("Set up · libraries not picked", h)
        self.assertNotIn("Connected · libraries not picked", h)
        h = S._integration_card("plex", {"url": "http://p:32400"}, None, None,
                                check={"ok": True, "at": "2026-12-10T10:00:00"})
        self.assertIn("Connected · libraries not picked", h)

    def test_past_grace_off_without_enabled_key(self):
        d = {"last_run": {"past_grace": [{"title": "Example", "instance": "radarr", "id": 1}]},
             "delete": {"enabled": False, "max_per_batch": 10}, "auth": True}
        self.assertNotIn("Turn delete on", S.render_ls_past_grace(d))

    def test_media_cadence_words(self):
        jobs = {"media-check": {"enabled": True, "cadence": "daily"}}
        h = S.render_media({"configured": True, "server": "jellyfin", "label": "Jellyfin", "jobs": jobs})
        self.assertNotIn("weekly Jellyfin check", h)
        self.assertIn("the daily Jellyfin check compares", h)
        self.assertIn("the daily Jellyfin check fills this", h)

    def test_failed_lead_says_compared_nothing(self):
        d = {"server": "emby", "label": "Emby",
             "check": {"at": "2026-12-10T10:00:00", "counts": {}, "error": None,
                       "instances": {"radarr": {"files": 3, "missing": 0, "in_plex_roots": False}}}}
        lead = S.media_lead(d, {}, failed=True)
        self.assertNotIn("they agree", lead)
        self.assertIn("found nothing to compare", lead)

    def test_media_lead_date_fix_links(self):
        lead = S.media_lead({"server": "emby", "label": "Emby"}, {"media-snapshot": {"enabled": True},
                                                                   "media-addedat": {"enabled": False}})
        self.assertIn(S.schedule_href("media-addedat"), lead)
        self.assertNotIn(S.schedule_href("media-snapshot"), lead)
        lead = S.media_lead({"server": "emby", "label": "Emby"}, {})
        self.assertIn(S.schedule_href("media-snapshot"), lead)
        self.assertIn("turn on its dates snapshot, then the date fix", lead)

    def test_probably_fixed_jellyfin_emby(self):
        svc = DEMO.svc
        old = svc.cfg
        try:
            for kind in ("jellyfin", "emby"):
                j = {"rc": 0, "summary": f"{kind}.sections lists no library: tick the libraries"}
                svc.cfg = dict(old, **{kind: {"url": "http://m:8096", "sections": []}})
                self.assertFalse(svc.setup_saved_since(j))
                svc.cfg = dict(old, **{kind: {"url": "http://m:8096", "sections": ["Films"]}})
                self.assertTrue(svc.setup_saved_since(j))
                # the other server's card doesn't count
                other = "emby" if kind == "jellyfin" else "jellyfin"
                svc.cfg = dict(old, **{other: {"url": "http://m:8096", "sections": ["Films"]}})
                svc.cfg.pop(kind, None)
                self.assertFalse(svc.setup_saved_since(j))
        finally:
            svc.cfg = old


class SetupRunRecorded(C.ServiceBase):
    """an exit-0 "sections lists no library" run is a setup run: amber dot, no alert"""

    def test_setup_kind_and_no_alert(self):
        self.cfg["plex"] = {"url": "http://p.invalid:32400", "token_env": "PLEX_TOKEN", "sections": []}
        svc = self.service()
        svc.runner.lines = {"plex-snapshot": [NOSEC], "plex-check": ["PLEX CHECK: " +
                                                                    T.NOTHING_COMPARED.format(s="Plex")]}
        svc.run_job("plex-snapshot")
        j = svc.jobs["plex-snapshot"]
        self.assertEqual(j["runs"][-1]["kind"], "setup")
        self.assertEqual(j["fails"], 0)
        self.assertNotIn("job failed: plex-snapshot", svc.problems)
        svc.run_job("plex-check")
        self.assertEqual(svc.jobs["plex-check"]["fails"], 0)
        self.assertNotIn("job failed: plex-check", svc.problems)
        self.assertEqual(self.sent, [])


class CheckHeadline(unittest.TestCase):
    """arrtool's own headline for a check that compared no library (the pill reads it)"""

    def run_check(self, fn, covered, kind=None):
        rep = {"at": "2026-12-10T10:00:00", "instances": {"radarr": {"files": 3, "missing": 0,
                                                                     "in_plex_roots": covered}},
               "counts": {"missing": 0, "stale": 0, "duplicates": 0, "unmatched": 0, "watched_lost": 0},
               "missing": [], "stale": [], "duplicates": [], "unmatched": [], "watched_lost": []}
        mc = type("MC", (), {"label": T.MS_LABEL.get(kind, "Plex"), "played_ok": False, "shared_ids": []})()
        cfg = {kind or "plex": {"url": "http://m.invalid:1"}}
        m = model(cfg)
        args = type("A", (), {"only": None, "server": kind})()
        with mock.patch.object(T, "banner", lambda *a: None), mock.patch.object(T, "connect", lambda *a, **k: {}), \
                mock.patch.object(T, "plex_check", lambda *a, **k: (dict(rep), [])), \
                mock.patch.object(T, "PlexClient", lambda c: mc), \
                mock.patch.object(T, "MediaServerClient", lambda k, c: mc), \
                mock.patch.object(T, "ms_pick", lambda m, a: [kind]), \
                mock.patch.object(T, "state_path", lambda m, *p: "/nonexistent/x"), \
                mock.patch.object(T, "read_json_quiet", lambda p: None), \
                mock.patch.object(T, "write_json_atomic", lambda *a, **k: None), \
                contextlib.redirect_stdout(io.StringIO()) as buf:
            rc = fn(m, args)
        return rc, buf.getvalue().strip().splitlines()[-1]

    def test_plex(self):
        rc, line = self.run_check(T.cmd_plex_check, False)
        self.assertEqual(rc, 0)
        self.assertEqual(line, "PLEX CHECK: nothing compared: no Plex library covers your libraries' folders")
        self.assertEqual(S.job_pill("plex-check", {"rc": rc, "summary": line})[0], "unchecked")
        self.assertEqual(self.run_check(T.cmd_plex_check, True)[1], "PLEX CHECK: clean")

    def test_media(self):
        rc, line = self.run_check(T.cmd_media_check, False, "emby")
        self.assertEqual(rc, 0)
        self.assertEqual(line, "MEDIA CHECK: nothing compared: no Emby library covers your libraries' folders")
        self.assertEqual(self.run_check(T.cmd_media_check, True, "emby")[1], "MEDIA CHECK: clean")


if __name__ == "__main__":
    unittest.main()
