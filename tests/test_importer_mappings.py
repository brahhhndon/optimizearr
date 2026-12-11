"""The Maintainerr rule mappings one by one (MB to GB included), the
Cleanuparr, Upgradinatorr and Decluttarr branches the main fixtures miss, the import CLI reading a text file by path,
import_target's choices, rank-moves limits and refusals, and TRaSH group staging with nothing stageable.
Read-only importers and pending-config staging only: nothing here writes to an arr.
Run: python3 -m unittest discover -s tests -v"""
import argparse, contextlib, io, json, os, shutil, sqlite3, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_import as TI  # noqa: E402
import test_rank_moves as RM  # noqa: E402
import test_trash_formats as TF  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(HERE), "config", "instances.example.json")
maint = TI.Importers.maint


def lib_of(out, name="radarr"):
    return ((out["proposal"]["blocks"].get("leaving_soon") or {}).get("libraries") or {}).get(name) or {}


def why_of(out):
    return {u["from"]: u["why"] for u in out["unmapped"]}


class Maintainerr(unittest.TestCase):
    def test_size_is_mb_to_gb(self):
        out = maint([[(None, "Radarr.fileSize", "BIGGER", "number", 2048)]])
        self.assertEqual(lib_of(out)["min_size_gb"], 2.0)
        m = next(r for r in out["mapped"] if r["to"].endswith("min_size_gb"))
        self.assertIn("MB to GB", m["note"])
        out = maint([[(None, "Sonarr.diskSizeEntireShow", "BIGGER", "number", 512)]], media="SHOWS")
        self.assertEqual(lib_of(out, "sonarr")["min_size_gb"], 0.5)

    def test_sonarr_status(self):
        out = maint([[(None, "Sonarr.status", "EQUALS", "text", "Ended")]], media="SHOWS")
        self.assertEqual(lib_of(out, "sonarr")["sonarr_status"], "ended")

    def test_played_within_days_and_arr_added_date(self):
        out = maint([[(None, "Plex.lastViewedAt", "IN_LAST", "custom_days", "30")]])
        self.assertEqual(lib_of(out)["exclude_played_within_days"], 30)
        out = maint([[(None, "Radarr.addDate", "BEFORE", "custom_days", "90")]])
        self.assertEqual(lib_of(out)["min_age_days"], 90)                   # the arr's added date: plain min age

    def test_seerr_rules(self):
        out = maint([[(None, "Overseerr.requestDate", "BEFORE", "custom_days", "60")]])
        self.assertEqual(lib_of(out)["not_requested_within_days"], 60)
        out = maint([[(None, "Overseerr.isRequested", "EQUALS", "bool", "false")]])
        row = next(r for r in out["mapped"] if r["from"].startswith("rules.0.0"))
        self.assertTrue(row["to"].endswith("not_requested_within_days"))
        self.assertIsNone(row["value"])
        self.assertIn("days a request keeps a title", row["note"])
        self.assertNotIn("not_requested_within_days", lib_of(out))          # a note, not a value

    def test_watchlist_both_ways(self):
        out = maint([[(None, "Plex.watchlist_isWatchlisted", "EQUALS", "bool", "false")]])
        self.assertIs(lib_of(out)["skip_watchlisted"], True)
        out = maint([[(None, "Plex.watchlist_isWatchlisted", "EQUALS", "bool", "true")]])
        self.assertNotIn("skip_watchlisted", lib_of(out))
        self.assertIn("the opposite of skip_watchlisted", why_of(out)["rules.0.0 Plex.watchlist_isWatchlisted EQUALS"])

    def test_never_played_needs_an_added_date(self):
        out = maint([[(None, "Plex.viewCount", "EQUALS", "number", 0)]])
        lib = lib_of(out)
        self.assertNotIn("never_played_added_more_than_days", lib)
        self.assertNotIn("min_age_days", lib)
        self.assertIn("needs an added-date rule", why_of(out)["rules.0 never played"])
        self.assertNotIn("_never_played", json.dumps(out["proposal"]))
        # SMALLER 1 is the same rule; with an added date the two join
        out = maint([[(None, "Plex.viewCount", "SMALLER", "number", 1),
                      ("AND", "Plex.addDate", "BEFORE", "custom_days", "120")]])
        self.assertEqual(lib_of(out)["never_played_added_more_than_days"], 120)
        self.assertNotIn("min_age_days", lib_of(out))

    def test_two_property_rule_is_not_mapped(self):
        text = ("mediaType: MOVIES\nrules:\n  - \"0\":\n      - firstValue: Plex.lastViewedAt\n"
                "        action: BEFORE\n        lastValue: Plex.addDate\n")
        out = TI.run("maintainerr", data=text.encode())
        self.assertIn("compare two properties", why_of(out)["rules.0.0 Plex.lastViewedAt BEFORE"])
        self.assertNotIn("watched_more_than_days", lib_of(out))

    def test_refusals(self):
        with self.assertRaisesRegex(T.Abort, "only MOVIES and SHOWS"):
            TI.run("maintainerr", data=b"mediaType: MUSIC\nrules:\n  - \"0\": []\n")
        with self.assertRaisesRegex(T.Abort, "not a Maintainerr rule export"):
            TI.run("maintainerr", data=b"mediaType: MOVIES\n")


def empty_db(path, table="unrelated"):
    con = sqlite3.connect(path)
    con.execute(f"create table {table} (id)")
    con.commit()
    con.close()


class Cleanuparr(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.p = os.path.join(self.tmp, "cleanuparr.db")

    def imp(self):
        return T.import_run(TI.model(), "cleanuparr", None, self.p, argparse.Namespace()).as_json()

    def test_no_settings_table(self):
        empty_db(self.p)
        with self.assertRaisesRegex(T.Abort, "no Cleanuparr settings table"):
            self.imp()

    def test_queue_cleaner_off_is_warned(self):
        TI.cleanuparr_db(self.p)
        con = sqlite3.connect(self.p)
        con.execute("update queue_cleaner_configs set enabled = 0")
        con.commit()
        con.close()
        out = self.imp()
        self.assertTrue(any("queue cleaner is off" in w for w in out["warnings"]))
        self.assertEqual(out["proposal"]["blocks"]["queue_clean"]["strikes"]["failed_import"], 4)   # still imported

    def test_strike_rules_cap_and_unreadable_rule(self):
        TI.cleanuparr_db(self.p)
        con = sqlite3.connect(self.p)
        con.execute("delete from stall_rules")
        for i in range(T.STRIKE_RULES_MAX + 3):
            con.execute("insert into stall_rules values (?, ?, 1, 5, ?, 1, 90)",
                        (str(i), f"r{i}", "Private" if i % 2 else "Public"))
        con.execute("insert into stall_rules values ('x', 'odd', 1, 5, 'Weird', 1, 90)")
        con.commit()
        con.close()
        out = self.imp()
        rules = out["proposal"]["blocks"]["queue_clean"]["strike_rules"]
        self.assertEqual(len(rules), T.STRIKE_RULES_MAX)
        self.assertEqual(rules[0]["privacy"], "private")                    # private first, then public
        why = why_of(out)
        self.assertIn(f"the first {T.STRIKE_RULES_MAX} kept", why["stall and slow rules"])
        self.assertIn("can't read", why["stalled rule odd"])
        self.assertFalse(any(r["name"] == "stall: odd" for r in rules))


class Upgradinatorr(unittest.TestCase):
    def test_branches(self):
        text = ("[General]\nx=1\n[Radarr]\nMonitored=false\nTagName=searched\nQualityProfileName=HD\n"
                "MovieStatus=announced\nUnattended=true\nWhatever=1\nCount=3\n[Sonarr]\nCount=2\n"
                "SeriesStatus=ended\n[Lidarr]\nCount=9\n")
        out = TI.run("upgradinatorr", data=text.encode())
        self.assertEqual(out["proposal"]["blocks"]["sweep"]["lanes"], {"cf_score": 5})   # summed, Lidarr left out
        why = why_of(out)
        self.assertIn("monitored titles only", why["Radarr.Monitored"])
        self.assertIn("writes no tags", why["Radarr.TagName"])
        self.assertIn("every profile", why["Radarr.QualityProfileName"])
        self.assertIn("released movies in every status", why["Radarr.MovieStatus"])
        self.assertIn("no setting here", why["Radarr.Whatever"])
        self.assertIn("never searched", why["Lidarr.Count"])
        self.assertEqual({m["from"]: m["to"] for m in out["mapped"]}["Radarr.Unattended"], "(the schedule)")

    def test_refusals(self):
        with self.assertRaisesRegex(T.Abort, r"no \[Radarr\] or \[Sonarr\] section"):
            TI.run("upgradinatorr", data=b"[Lidarr]\nCount=1\n")
        with self.assertRaisesRegex(T.Abort, "line 1: not an upgradinatorr.conf line"):
            TI.run("upgradinatorr", data=b"Count=1\n")


class Decluttarr(unittest.TestCase):
    def test_branches(self):
        text = ("general:\n  private_tracker_handling: remove\n  public_tracker_handling: skip\n"
                "jobs:\n  remove_bad_files:\n    keep_archives: true\n  detect_deletions: {}\n")
        out = TI.run("decluttarr", data=text.encode())
        self.assertTrue(any("removes private-tracker torrents" in w for w in out["warnings"]))
        why = why_of(out)
        self.assertIn("Private trackers", why["general.public_tracker_handling"])
        self.assertIn("Unpackerr", why["jobs.remove_bad_files.keep_archives"])
        self.assertIn("detect-deletions job", why["jobs.detect_deletions"])

    def test_not_decluttarr(self):
        with self.assertRaisesRegex(T.Abort, "not a Decluttarr config"):
            TI.run("decluttarr", data=b"a: 1\n")


class Target(unittest.TestCase):
    def m(self, insts):
        return type("M", (), {"c": {"instances": insts}})()

    def test_choices(self):
        two = {"a": {"app": "radarr"}, "b": {"app": "radarr"}, "p": {"app": "radarr", "mode": "protect"}}
        self.assertEqual(T.import_target(self.m(two), "radarr"), (None, "several Radarr libraries (a, b): pick one"))
        self.assertEqual(T.import_target(self.m(two), "radarr", "b"), ("b", ""))
        lib, why = T.import_target(self.m(two), "radarr", "p")
        self.assertIsNone(lib)
        self.assertIn("p is protected", why)
        two["b"]["primary"] = True
        self.assertEqual(T.import_target(self.m(two), "radarr"), ("b", ""))
        self.assertEqual(T.import_target(self.m(two), "radarr", "nosuch"), ("b", ""))     # an unknown name: default
        lib, why = T.import_target(self.m({"p": {"app": "sonarr", "mode": "protect"}}), "sonarr")
        self.assertIsNone(lib)
        self.assertIn("no Sonarr library in this config that may be written", why)

    def test_maintainerr_with_no_library_to_write(self):
        cfg = os.path.join(tempfile.mkdtemp(), "instances.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(cfg), True)
        with open(EXAMPLE, encoding="utf-8") as fh:
            c = json.load(fh)
        c["instances"]["radarr2"] = dict(c["instances"]["radarr"])
        c["instances"]["radarr"].pop("primary", None)
        c["instances"]["radarr2"].pop("primary", None)
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        out = maint([[(None, "Plex.lastViewedAt", "BEFORE", "custom_days", "200")]])
        self.assertTrue(lib_of(out))                                        # the example config: one Radarr
        text = ("mediaType: MOVIES\nrules:\n  - \"0\":\n      - firstValue: Plex.lastViewedAt\n"
                "        action: BEFORE\n        customValue:\n          type: custom_days\n          value: 200\n")
        out = TI.run("maintainerr", data=text.encode(), config=cfg)
        self.assertNotIn("leaving_soon", out["proposal"]["blocks"])
        self.assertIn("pick one", why_of(out)["mediaType"])


class ImportCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = T.main(["--config", EXAMPLE, "import", "--from"] + list(argv))
        return rc, out.getvalue() + err.getvalue()

    def test_text_file_by_path(self):
        rc, out = self.cli("recyclarr", os.path.join(TI.FIX, "recyclarr.yml"))
        self.assertEqual(rc, 0)
        self.assertIn("IMPORT from", out)
        self.assertIn("PROPOSED SETTINGS (stage them", out)
        for bit in TI.SECRET_BITS:
            self.assertNotIn(bit, out, bit)

    def test_nothing_mappable(self):
        p = os.path.join(self.tmp, "r.yml")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("radarr: {}\n")
        rc, out = self.cli("recyclarr", p)
        self.assertEqual(rc, 0)
        self.assertIn("PROPOSED SETTINGS: none", out)

    def test_too_big_and_missing(self):
        p = os.path.join(self.tmp, "big.yml")
        with open(p, "wb") as fh:
            fh.write(b"a: 1\n" + b"#" * T.IMPORT_MAX_BYTES)
        rc, out = self.cli("recyclarr", p)
        self.assertNotEqual(rc, 0)
        self.assertIn(f"larger than {T.IMPORT_MAX_BYTES // 1024} KiB", out)
        rc, out = self.cli("recyclarr", os.path.join(self.tmp, "nope.yml"))
        self.assertNotEqual(rc, 0)
        self.assertIn("can't read", out)


class RankMoves(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.moves = os.path.join(self.tmp, "rank-moves.json")
        self.data = os.path.join(self.tmp, "tiers.json")
        RM.wjson(self.data, RM.shipped())

    def test_comment_keys_are_skipped(self):
        RM.wjson(self.moves, {"schema": 1, "moves": {"_note": "x", "NTb": {"to": "t3"}}})
        d, doc, _ = T.load_tier_data(self.data, self.moves)
        self.assertEqual(list(doc["moves"]), ["NTb"])
        self.assertEqual(T.group_position(d, "NTb"), ["x264 list br3"])

    def test_too_many_moves_stop(self):
        moves = {f"G{i}": {"to": "qxr"} for i in range(T.RANK_MOVES_MAX + 1)}
        RM.wjson(self.moves, {"schema": 1, "moves": moves})
        with self.assertRaisesRegex(T.Abort, f"more than {T.RANK_MOVES_MAX} moves"):
            T.load_tier_data(self.data, self.moves)

    def test_set_rank_move_refusals(self):
        doc, sh = T.new_rank_moves(), RM.shipped()
        with self.assertRaisesRegex(T.Abort, "not a release group name"):
            T.set_rank_move(doc, sh, "bad group!", "qxr")
        with self.assertRaisesRegex(T.Abort, "unknown rank 'nosuch'"):
            T.set_rank_move(doc, sh, "G", "nosuch")
        self.assertEqual(doc["moves"], {})


class RankMovesService(RM.CH.Base):
    def test_stage_refuses_an_unknown_rank(self):
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "move", "group": "G", "tier": "nosuch"})
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "move", "group": "bad group!", "tier": "qxr"})
        self.assertEqual(self.svc.pending_files(), {})


class TrashGroup(TF.P3.Base):
    def group_cat(self, **member):
        g = TF.gid("radarr", "[Optional] Language Profiles")
        cat = json.loads(json.dumps(TF.CAT))
        grp = next(x for x in cat["radarr"]["groups"] if x["id"] == g)
        for m in grp["formats"]:
            m.update(member)
        return g, grp, cat

    def test_group_with_nothing_required_or_default(self):
        g, grp, cat = self.group_cat(default=False, required=False)
        with mock.patch.object(T, "trash_catalog", lambda: cat):
            with self.assertRaisesRegex(ValueError, "stage its formats one by one"):
                self.svc.stage_trash_formats({"app": "radarr", "instance": "radarr", "group": g})
        self.assertEqual(self.svc.pending_files(), {})

    def test_group_where_every_format_is_unusable(self):
        g, grp, cat = self.group_cat(default=True)
        for m in grp["formats"]:
            cat["radarr"]["formats"][m["id"]]["unusable"] = ["a regex the arr can't run"]
        with mock.patch.object(T, "trash_catalog", lambda: cat):
            with self.assertRaisesRegex(ValueError, "none of the group's formats can be staged"):
                self.svc.stage_trash_formats({"app": "radarr", "instance": "radarr", "group": g})
        self.assertEqual(self.svc.pending_files(), {})


if __name__ == "__main__":
    unittest.main()
