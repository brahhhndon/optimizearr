"""Import from other tools: `arrtool.py import --from TOOL FILE` reads Recyclarr, Configarr, the Huntarr family,
Rangarr, Upgradinatorr, Decluttarr, Cleanuparr, qbit_manage, Maintainerr and Janitorr settings and prints a proposal
(read-only). The restricted YAML reader (fuzzed here), the secret dropping (no key, password, user name or address
ever reaches the proposal), the writer switches it never proposes, and Settings → Import (upload, proposal, Stage
these through the pending config). Fixtures in tests/fixtures/import hold made-up values only.
Run: python3 -m unittest discover -s tests -v"""
import argparse, collections, contextlib, html, http.client, io, json, os, random, shutil, sqlite3, string, subprocess, sys, tempfile, unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_title_page as P3  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "import")
SECRET_BITS = ("made-up-0000", "made-up-1111", "made-up-key-0000", "made-up-pass", "radarr:7878", "sonarr:8989",
               "QBIT_PASS", "radarr_apikey", "example.invalid", "discord", "made-up-user", "localhost")


def slurp(path, binary=False):
    with open(path, "rb" if binary else "r", **({} if binary else {"encoding": "utf-8"})) as fh:
        return fh.read()


def model(config=None):
    return T.Model(config_path=config or os.path.join(os.path.dirname(HERE), "config", "instances.example.json"))


def run(source, name=None, data=None, config=None, **opts):
    if data is None:
        with open(os.path.join(FIX, name), "rb") as fh:
            data = fh.read()
    ns = argparse.Namespace(**opts)
    return T.import_run(model(config), source, data, None, ns).as_json()


class Yaml(unittest.TestCase):
    def load(self, text):
        dropped = []
        return T.yaml_load(text, dropped), dropped

    def test_shapes(self):
        v, _ = self.load("""
# a comment
a: 1
b: -2.5          # trailing comment
c: "quoted # not a comment"
d: 'it''s'
e: [1, two, "three", {x: 1, y: [a, b]}]
f:
  - plain item
  - k: v
    k2: [1, 2]
  -
    nested: true
g:
- same indent list
h: ~
i: null
j: True
k: |
  line one
  line two
l: >-
  folded
  text
m: 0x1F
n: 5 - demo
o: torrentleech|tleech:alt
p: ~share_limit
"q name": 3
""")
        self.assertEqual(v["a"], 1)
        self.assertEqual(v["b"], -2.5)
        self.assertEqual(v["c"], "quoted # not a comment")
        self.assertEqual(v["d"], "it's")
        self.assertEqual(v["e"], [1, "two", "three", {"x": 1, "y": ["a", "b"]}])
        self.assertEqual(v["f"], ["plain item", {"k": "v", "k2": [1, 2]}, {"nested": True}])
        self.assertEqual(v["g"], ["same indent list"])
        self.assertIsNone(v["h"])
        self.assertIsNone(v["i"])
        self.assertIs(v["j"], True)
        self.assertEqual(v["k"], "line one\nline two\n")
        self.assertEqual(v["l"], "folded text")
        self.assertEqual(v["m"], 31)
        self.assertEqual(v["n"], "5 - demo")
        self.assertEqual(v["o"], "torrentleech|tleech:alt")
        self.assertEqual(v["p"], "~share_limit")
        self.assertEqual(v["q name"], 3)

    def test_numeric_keys_and_nested_lists(self):
        v, _ = self.load('rules:\n  - "0":\n      - a: 1\n  - 1:\n      - - x\n        - y\n5: 15d\n')
        self.assertEqual(v["rules"], [{"0": [{"a": 1}]}, {"1": [["x", "y"]]}])
        self.assertEqual(v["5"], "15d")

    def test_refusals(self):
        for text, word in (("a: &x 1\nb: *x\n", "anchors"), ("a: *x\n", "anchors"), ("<<: {a: 1}\n", "merge"),
                           ("a: 1\n---\nb: 2\n", "several"), ("a:\n\tb: 1\n", "tab"), ("a: 1\na: 2\n", "twice"),
                           ("a: !custom 1\n", "tag"), ("a: [1, 2\n", "never closes"), ("a: 'open\n", "quote"),
                           ("a:\n  b: 1\n c: 2\n", "indent"), ("? complex\n", "complex"), ("a: \"\\q\"\n", "escape"),
                           ("- a\nb: 1\n", "unexpected")):
            with self.assertRaises(T.YamlError, msg=text) as cm:
                T.yaml_load(text, [])
            self.assertIn(word, str(cm.exception).lower(), text)
            self.assertRegex(str(cm.exception), r"^line \d+:")

    def test_secrets_are_dropped_while_reading(self):
        v, dropped = self.load("""
radarr:
  main:
    base_url: !secret radarr_url
    api_key: !secret radarr_key
    token: abc
    other: !env_var SOME_VAR
    also: !ENV OTHER
    link: http://user:pw@host/x
    keep: 3
    list: [http://a.example/x, ok]
qbt: {user: admin, pass: hunter2, host: "h:1"}
""")
        self.assertEqual(v, {"radarr": {"main": {"keep": 3, "list": ["ok"]}}, "qbt": {}})
        self.assertEqual(set(dropped), {"radarr.main.base_url", "radarr.main.api_key", "radarr.main.token",
                                        "radarr.main.other", "radarr.main.also", "radarr.main.link",
                                        "radarr.main.list.0", "qbt.user", "qbt.pass", "qbt.host"})
        self.assertNotIn("hunter2", json.dumps(v))

    def test_fuzz_round_trip(self):
        """random documents, written as JSON (flow YAML) and as block YAML, read back the same"""
        rnd = random.Random(1234)
        words = ["alpha", "beta", "Gamma 2", "x-y_z", "a.b", "1080p", "WEB 1080p", "-dash", "#hash", "q'uote",
                 'd"q', "colon: in", "tab\there", "ünïcode", "", "yes", "no", "on"]

        def scalar():
            k = rnd.randrange(6)
            return [lambda: rnd.randint(-10 ** 6, 10 ** 6), lambda: round(rnd.uniform(-1000, 1000), 3),
                    lambda: rnd.choice([True, False, None]), lambda: rnd.choice(words),
                    lambda: "".join(rnd.choice(string.ascii_letters) for _ in range(rnd.randint(1, 12))),
                    lambda: rnd.choice(words) + " " + rnd.choice(words)][k]()

        def value(d=0):
            r = rnd.random()
            if d > 4 or r < 0.5:
                return scalar()
            if r < 0.75:
                return [value(d + 1) for _ in range(rnd.randint(0, 4))]
            return collections.OrderedDict((f"k{rnd.randint(0, 999)}_{i}", value(d + 1))
                                           for i in range(rnd.randint(0, 4)))

        def block(v, ind=0):
            sp = " " * ind
            if isinstance(v, dict):
                if not v:
                    return " {}"
                return "".join(f"\n{sp}{json.dumps(k)}:" + block(x, ind + 2) for k, x in v.items())
            if isinstance(v, list):
                if not v:
                    return " []"
                return "".join(f"\n{sp}-" + block(x, ind + 2) for x in v)
            return " " + json.dumps(v, ensure_ascii=False)

        for n in range(300):
            doc = collections.OrderedDict((f"top{i}", value()) for i in range(rnd.randint(1, 5)))
            self.assertEqual(T.yaml_load(json.dumps(doc, ensure_ascii=False), []), doc, n)
            self.assertEqual(T.yaml_load(block(doc).lstrip("\n") + "\n", []), doc, n)

    def test_fuzz_garbage_never_crashes(self):
        """random bytes and mangled documents: a value or YamlError, never another exception"""
        rnd = random.Random(99)
        alphabet = "ab: -[]{},'\"#&*!|>\n\t  0123~%?@`\\"
        base = slurp(os.path.join(FIX, "recyclarr.yml"))
        for n in range(1500):
            if n % 2:
                text = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 120)))
            else:
                chars = list(base)
                for _ in range(rnd.randint(1, 8)):
                    chars[rnd.randrange(len(chars))] = rnd.choice(alphabet)
                text = "".join(chars)
            try:
                T.yaml_load(text, [])
            except T.YamlError:
                pass

    def test_errors_never_quote_the_file(self):
        """a malformed line can hold a key or password: the error names the line, never its text (it reaches stderr
        and the page's error box)"""
        for text in ("a: 1\npassword hunter2-secret\n", "a: [1, 2] hunter2-secret\n", "a: 'x' hunter2-secret\n",
                     "a: !!int hunter2-secret\n", "a: |hunter2-secret\n  b\n", "a: 1\n  hunter2-secret: 2\n",
                     "- x\nhunter2-secret: 1\n"):
            with self.assertRaises(T.YamlError, msg=text) as cm:
                T.yaml_load(text, [])
            self.assertNotIn("hunter2", str(cm.exception), text)
            with self.assertRaises(T.Abort) as cm:
                run("decluttarr", data=text.encode())
            self.assertNotIn("hunter2", str(cm.exception), text)

    def test_limits(self):
        with self.assertRaises(T.YamlError):
            T.yaml_load("a: " + "[" * 100 + "]" * 100 + "\n", [])
        with self.assertRaises(T.YamlError):
            T.yaml_load("a:\n" + "".join(f"  - {i}\n" for i in range(T.YAML_MAX_NODES + 5)), [])


class Importers(unittest.TestCase):
    def no_secrets(self, out):
        text = json.dumps(out)
        for bit in SECRET_BITS:
            self.assertNotIn(bit, text, bit)

    def test_recyclarr(self):
        out = run("recyclarr", "recyclarr.yml")
        self.no_secrets(out)
        r = out["proposal"]["instances"]["radarr"]
        self.assertEqual(r["quality_profiles"]["HD-1080p"], {
            "qualities": ["Bluray-1080p", {"name": "WEB 1080p", "qualities": ["WEBDL-1080p", "WEBRip-1080p"]}],
            "cutoff": "Bluray-1080p", "upgrade_allowed": True})
        self.assertIn("Made Up Template Copy", r["quality_profiles"])      # a TRaSH trash_id, vendored
        self.assertIn("Bluray-1080p", r["quality_sizes"])                  # quality_definition type: movie
        s = out["proposal"]["instances"]["sonarr"]["quality_sizes"]
        self.assertEqual((s["Bluray-1080p"]["min"], s["Bluray-1080p"]["max"]), (4, None))
        self.assertIn("preferred", s["Bluray-1080p"])                      # what the file leaves out: the type's own
        self.assertIn("radarr.movies.api_key", out["dropped"])
        self.assertTrue(any("reset_unmatched_scores" in w for w in out["warnings"]))
        # 1.1.10: ours have names of their own, so the formats are no longer fought over; the scores still are
        self.assertEqual([w for w in out["warnings"] if "by name" in w and "Repack" in w], [])
        self.assertTrue(any("Repack/Proper" in w and "scores off for these profiles" in w for w in out["warnings"]))
        self.assertTrue(any("delete_old_custom_formats" in w for w in out["warnings"]))
        why = " ".join(u["from"] + u["why"] for u in out["unmapped"])
        for word in ("media_naming", "custom_format_groups", "not in the vendored", "score thresholds"):
            self.assertIn(word, why)
        self.assertEqual(out["proposal"]["blocks"], {})

    TWO = ("radarr:\n  movies:\n    quality_definition: {type: x, qualities: [{name: HDTV-1080p, max: 100}]}\n"
           "  %s:\n    quality_definition: {type: x, qualities: [{name: HDTV-1080p, max: 400}]}\n")

    def test_two_instances_for_one_library_are_never_merged(self):
        for name, opts, want in (("movies-4k", {}, None), ("movies-4k", {"radarr_library": "radarr"}, None),
                                 ("radarr", {}, 400)):                 # the one with the library's name is it
            out = run("recyclarr", data=(self.TWO % name).encode(), **opts)
            got = out["proposal"]["instances"].get("radarr")
            self.assertEqual(got and got["quality_sizes"]["HDTV-1080p"]["max"], want, name)
            self.assertTrue(any("movies" in u["from"] and "would all go to radarr" in u["why"] for u in out["unmapped"]))
            self.assertEqual(any("importing a copy" in w for w in out["warnings"]), want is None)

    def test_an_instance_or_app_that_is_off_is_skipped(self):
        for text in ("radarr:\n  a:\n    enabled: false\n    quality_definition: {type: movie}\n",
                     "radarrEnabled: false\nradarr:\n  a:\n    quality_definition: {type: movie}\n"):
            out = run("configarr", data=text.encode())
            self.assertEqual(out["proposal"]["instances"], {}, text)
            self.assertTrue(any("skipped" in u["why"] for u in out["unmapped"]), text)

    def test_size_overrides_are_laid_over_the_types_sizes(self):
        base = run("recyclarr", data=b"radarr:\n  a:\n    quality_definition: {type: movie}\n")
        base = base["proposal"]["instances"]["radarr"]["quality_sizes"]
        out = run("recyclarr", data=b"radarr:\n  a:\n    quality_definition:\n      type: movie\n      qualities:\n"
                  b"        - {name: Bluray-1080p, max: 2O0, min: 7}\n")
        got = out["proposal"]["instances"]["radarr"]["quality_sizes"]
        self.assertEqual(got, dict(base, **{"Bluray-1080p": dict(base["Bluray-1080p"], min=7)}))
        self.assertTrue(any(u["from"].endswith("Bluray-1080p.max") for u in out["unmapped"]))    # not "no limit"

    def test_recyclarr_keep_formats_and_protected(self):
        m = model()
        name = sorted(m.d["cleanup_delete"])[0]
        tid = next((k for k, v in T.import_trash_ids()["cf"]["radarr"].items() if v == name), None)
        if tid:
            text = f"radarr:\n  x:\n    custom_formats:\n      - trash_ids: [{tid}]\n".encode()
            out = run("recyclarr", data=text)
            self.assertIn(name, out["proposal"]["instances"]["radarr"]["keep_formats"])
        text = b"radarr:\n  radarr-4k:\n    quality_profiles:\n      - name: P\n        qualities: [{name: Bluray-2160p}]\n"
        out = run("recyclarr", data=text, config=P3.I.CONFIG, radarr_library="radarr-4k")
        self.assertEqual(out["proposal"]["instances"], {})
        self.assertTrue(any("protected" in u["why"] for u in out["unmapped"]))

    def test_configarr(self):
        out = run("configarr", "configarr.yml")
        self.no_secrets(out)
        self.assertEqual(out["proposal"]["instances"]["radarr"]["quality_profiles"]["Any"]["upgrade_allowed"], False)
        self.assertTrue(any(u["from"] == "lidarr" for u in out["unmapped"]))
        self.assertTrue(any(u["from"] == "customFormatDefinitions" for u in out["unmapped"]))

    def test_huntarr_family(self):
        out = run("huntarr", "huntarr-radarr.json")
        self.no_secrets(out)
        sw = out["proposal"]["blocks"]["sweep"]
        self.assertEqual(sw["pause"], 1800)
        self.assertEqual(sw["lanes"], {"missing": 96, "cutoff": 48})
        self.assertEqual(sw["max_queue"], 15)
        self.assertEqual(sw["root_free_margin_gb"], 50)
        self.assertEqual(sw["exclude_tags"], ["no-hunt"])
        self.assertEqual(sw["max_searches_per_hour"], 20)
        self.assertNotIn("needs_build", out)
        self.assertTrue(any("off in the file" in u["why"] for u in out["unmapped"]))
        out = run("newtarr", "newtarr-sonarr.json")
        self.assertEqual(out["proposal"]["blocks"]["sweep"]["lanes"], {"missing": 96, "cutoff": 0})
        self.assertNotIn("cutoff_season_search", out["proposal"]["blocks"]["sweep"])     # upgrade_mode: episodes
        out = run("neutarr", "neutarr.json")
        self.assertEqual(out["proposal"]["blocks"]["sweep"]["pause"], 600)
        self.assertTrue(any(u["from"] == "lidarr" for u in out["unmapped"]))
        with self.assertRaises(T.Abort):
            run("huntarr", data=b'{"nothing": 1}')

    def test_huntarr2_settings_json(self):
        """Huntarr2's settings JSON (camelCase, Go durations) through the Huntarr importer"""
        out = run("huntarr", "huntarr2-settings.json")
        self.no_secrets(out)
        sw = out["proposal"]["blocks"]["sweep"]
        self.assertEqual(sw["pause"], 3600)
        self.assertEqual(sw["max_searches_per_hour"], 40)
        self.assertEqual(sw["recheck_days"], 3)
        self.assertEqual(sw["quiet_hours"], "06:00-22:00")
        self.assertEqual(sw["lanes"], {"missing": 24, "cutoff": 24})      # 6 x 24 cycles x 8/24 h, split in half
        self.assertEqual(sw["batch"], 6)
        self.assertEqual({r["from"] for r in out["mapped"]} - {"search_limit", "search_interval", "batch_size",
                                                               "cooldown_period",
                                                               "search_window_start / search_window_end"}, set())
        # the shape its page sends, with a camelCase key and a password among the settings: dropped, never read
        body = {"settings": [{"key": "batch_size", "value": "2"}, {"key": "search_interval", "value": "15m"},
                             {"key": "search_limit", "value": "0"}, {"key": "authPassword", "value": "made-up-pass"}],
                "radarrApiKey": "made-up-0000", "baseUrl": "http://radarr:7878"}
        out = run("huntarr", data=json.dumps(body).encode())
        self.no_secrets(out)
        sw = out["proposal"]["blocks"]["sweep"]
        self.assertEqual(sw["pause"], 900)
        self.assertEqual(sw["lanes"], {"missing": 96, "cutoff": 96})
        self.assertNotIn("max_searches_per_hour", sw)                   # their 0 stops searching; ours is no cap
        self.assertTrue(any(u["from"] == "search_limit" for u in out["unmapped"]))
        # a Huntarr 6 file is still read as Huntarr's ("enabled" alone is not a Huntarr2 sign)
        self.assertEqual(run("huntarr", "huntarr-radarr.json")["proposal"]["blocks"]["sweep"]["pause"], 1800)

    def test_go_durations(self):
        for v, want in (("30m", 1800), ("1h30m", 5400), ("24h0m0s", 86400), ("90s", 90), ("1.5h", 5400),
                        (600, 600), ("600", 600)):
            self.assertEqual(T._imp_go_duration(v), want, v)
        for v in ("", "abc", "-5m", "5 m", "0s", None, True):
            self.assertIsNone(T._imp_go_duration(v), v)

    def test_rangarr_flips_the_window(self):
        out = run("rangarr", "rangarr.yaml")
        self.no_secrets(out)
        sw = out["proposal"]["blocks"]["sweep"]
        self.assertEqual(sw["quiet_hours"], "06:00-22:00")
        # 8 active hours of 24 (22:00-06:00): a third of a day's cycles; one batch is one of their cycles
        self.assertEqual(sw["lanes"], {"missing": 160, "cutoff": 80})
        self.assertEqual(sw["batch"], 30)
        self.assertEqual(sw["pause"], 3600)
        self.assertEqual(sw["recheck_days"], 30)
        self.assertTrue(T.QUIET_HOURS_RX.match(sw["quiet_hours"]))
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("off in the file", why["instances.sonarr-tv"])       # a disabled instance says so
        self.assertNotIn("instances.radarr", why)

    def test_upgradinatorr(self):
        out = run("upgradinatorr", "upgradinatorr.conf")
        self.no_secrets(out)
        # Count searches any monitored, untagged title for a custom-format upgrade: the cf_score lane, not cutoff
        self.assertEqual(out["proposal"]["blocks"]["sweep"], {"lanes": {"cf_score": 15},
                                                              "exclude_tags": ["no-upgrade"]})
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("every status", why["Sonarr.SeriesStatus"])          # no series-status filter here
        mapped = {m["from"]: m["to"] for m in out["mapped"]}
        self.assertEqual(mapped["Radarr.MovieStatus"], "(always)")
        self.assertNotIn("Sonarr.SeriesStatus", mapped)
        self.assertEqual(set(out["dropped"]), {"General.DiscordWebhook", "Radarr.ApiKey", "Radarr.Url",
                                               "Sonarr.ApiKey", "Sonarr.Url"})
        with self.assertRaises(T.Abort):
            run("upgradinatorr", data=b"just text\n")

    def test_decluttarr(self):
        out = run("decluttarr", "decluttarr.yaml")
        self.no_secrets(out)
        qc = out["proposal"]["blocks"]["queue_clean"]
        self.assertEqual(qc["strikes"], 3)
        # min_days_between_searches came from job_defaults: one mapped row from there, no duplicate unmapped row
        rows = [m for m in out["mapped"] if m["to"] == "sweep.recheck_days"]
        self.assertEqual([(m["from"], m["value"]) for m in rows], [("job_defaults.min_days_between_searches", 7)])
        self.assertIn("more often", rows[0]["note"])
        self.assertFalse(any("min_days_between_searches" in u["from"] for u in out["unmapped"]))
        self.assertTrue(qc["categories"]["stalled"] and qc["categories"]["metadata_stuck"])
        text = (b"general:\n  ignored_download_clients: [emulerr]\n  protected_tag: Keep\n  obsolete_tag: Old\n"
                b"jobs:\n  remove_slow:\n    min_speed: 100\n    max_strikes: 5\n  remove_stalled:\n"
                b"    min_days_stalled: 2\n  remove_bad_files:\n    min_days_low_availability: 3\n")
        out = run("decluttarr", data=text)
        b = out["proposal"]["blocks"]
        self.assertEqual(b["queue_clean"]["ignore"], {"tags": ["Keep"]})
        self.assertEqual(b["queue_clean"]["slow_min_kbps"], 100)
        self.assertEqual(b["queue_clean"]["stall_min_days"], 2)
        self.assertEqual(b["queue_clean"]["low_availability_hours"], 72)
        self.assertEqual(b["queue_clean"]["strikes"], {"slow": 5})
        self.assertNotIn("slow_blocklist", b["queue_clean"])          # said, never staged: one turned off here stays off
        self.assertEqual([m["value"] for m in out["mapped"] if m["to"] == "queue_clean.slow_blocklist"], [True])
        self.assertEqual(b["qbit_writes"], {"obsolete_tag": "Old"})
        self.assertEqual(b["queue_clean"]["ignore_clients"], ["emulerr"])

    def test_a_decluttarr_job_is_off_as_decluttarr_reads_it(self):
        text = (b"jobs:\n  remove_stalled: no\n  remove_slow: off\n  remove_orphans: 3\n  remove_unmonitored:\n"
                b"    enabled: no\n  remove_missing_files:\n  remove_metadata_missing: true\n  search_unmet_cutoff: false\n"
                b"job_defaults:\n  min_days_between_searches: 2\n")
        out = run("decluttarr", data=text)
        self.assertEqual(out["proposal"]["blocks"]["queue_clean"]["categories"], {
            "stalled": False, "slow": False, "orphan": False, "unmonitored": False, "missing_files": True,
            "metadata_stuck": True})
        self.assertNotIn("sweep", out["proposal"]["blocks"])
        self.assertTrue(any("remove_bad_files" in u["why"] for u in out["unmapped"]))        # left out: off there

    def test_decluttarrs_default_protected_tag_is_not_lost(self):
        out = run("decluttarr", "decluttarr.yaml")                    # its example names none
        self.assertEqual(out["proposal"]["blocks"]["queue_clean"]["ignore"], {"tags": ["Keep"]})
        self.assertTrue(any("Decluttarr's own default" in m["note"] for m in out["mapped"]))

    def test_a_block_that_is_not_a_map_is_named(self):
        for src, text, block in (("decluttarr", "general: [a]\n", "general"), ("decluttarr", "jobs:\n  - a\n", "jobs"),
                                 ("decluttarr", "job_defaults: 3\n", "job_defaults"),
                                 ("qbit_manage", "settings: [a]\n", "settings"), ("qbit_manage", "commands: 1\n", "commands")):
            with self.assertRaisesRegex(T.Abort, f"^{block}: is not a map"):
                run(src, data=text.encode())

    def test_a_lane_stays_inside_what_the_config_takes(self):
        out = run("huntarr", data=json.dumps({"radarr": {"hunt_missing_movies": 60, "hunt_upgrade_movies": 1,
                                                         "sleep_duration": 900}}).encode())
        self.assertEqual(out["proposal"]["blocks"]["sweep"]["lanes"], {"missing": T.SWEEP_LANE_MAX, "cutoff": 96})
        self.assertTrue(any(str(T.SWEEP_LANE_MAX) in m["note"] for m in out["mapped"] if m["to"] == "sweep.lanes"))

    def test_qbit_manage(self):
        out = run("qbit_manage", "qbit_manage.yml")
        self.no_secrets(out)
        b = out["proposal"]["blocks"]
        q = b["qbit_writes"]
        self.assertEqual(q["unregistered_wait_hours"], 1)
        self.assertEqual(q["signals"], {"tracker_error_tag": "issue", "nohl_tag": "noHL",
                                        "nohl_categories": ["movies-completed-4k", "series-completed-4k",
                                                            "movies-completed", "series-completed"],
                                        "nohl_exclude_tags": ["TrackerOne", "TrackerTwo"]})
        self.assertEqual(q["category_moves"], {"rules": [{"from": "CatA.cross-seed", "to": "CatA"},
                                                         {"from": "CatB.cross-seed", "to": "CatB", "min_hours": 1}]})
        self.assertNotIn("enabled", q["category_moves"])                     # the switch stays the owner's
        self.assertEqual(T.qbit_writes_conf_errors({"qbit_writes": q}), [])
        self.assertEqual(b["quarantine"], {"expire_days": 60})
        self.assertTrue({"qbt.user", "qbt.pass", "qbt.host", "notifiarr.apikey"} <= set(out["dropped"]))
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("never lowered", why["share_limits"])
        self.assertIn("passkeys", why["recyclebin.save_torrents"])

    def test_qbit_manage_rules_in_a_circle_are_left_out(self):
        """1.2.6: they would move the same torrents again at every run"""
        out = run("qbit_manage", data=b"commands:\n  dry_run: true\ncat_change:\n  radarr: seed\n  seed: radarr\n")
        self.assertNotIn("category_moves", out["proposal"]["blocks"].get("qbit_writes") or {})
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("the rules go in a circle (radarr → seed → radarr)", why["cat_change"])

    def test_maintainerr(self):
        out = run("maintainerr", "maintainerr.yaml")
        self.no_secrets(out)
        lib = out["proposal"]["blocks"]["leaving_soon"]["libraries"]["radarr"]
        self.assertEqual(lib["watched_more_than_days"], 365)
        self.assertEqual(lib["never_played_added_more_than_days"], 180)
        self.assertEqual(lib["keep_tags"], ["keep-forever"])
        self.assertIs(lib["skip_watchlisted"], True)
        self.assertEqual(lib["section"], "Movies")                          # from the example config
        self.assertNotIn("enabled", out["proposal"]["blocks"]["leaving_soon"])
        self.assertEqual((lib["rating_below"], lib["rating_source"]), (5, "imdb"))     # Plex's IMDb: Radarr's copy
        self.assertFalse(any("rating_imdb" in u["from"] for u in out["unmapped"]))
        self.assertTrue(any("OR" in w for w in out["warnings"]))
        self.assertFalse(any("left out" in w for w in out["warnings"]))
        out = run("maintainerr", "maintainerr.yaml", movies_section="Films")
        self.assertEqual(out["proposal"]["blocks"]["leaving_soon"]["libraries"]["radarr"]["section"], "Films")

    def test_janitorr(self):
        out = run("janitorr", "janitorr.yml")
        self.no_secrets(out)
        ls = out["proposal"]["blocks"]["leaving_soon"]
        self.assertEqual(ls["grace_days"], 14)
        # Janitorr's expiry acts only below a free-space step; Leaving Soon's disk_tiers only shorten day rules
        # that apply at any free space, so its rules would pick more titles: never proposed, listed as not mapped
        for k in ("disk_tiers", "watched_more_than_days", "never_played_added_more_than_days"):
            self.assertNotIn(k, ls["libraries"].get("radarr") or {})
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("disk_tiers only shorten day rules that apply at any free space",
                      why["application.media-deletion.movie-expiration"])
        self.assertNotIn("no free-space condition", why["application.media-deletion.movie-expiration"])
        # why disk_tiers can't stand in: a tier only tightens a day rule the library already has, at any free space
        self.assertNotIn("watched_more_than_days", T.ls_disk_tier_lib({"disk_tiers": [[10, 30]]}, 5.0, []))
        self.assertEqual(T.ls_disk_tier_lib({"disk_tiers": [[10, 30]], "watched_more_than_days": 90}, 50.0, [])
                         ["watched_more_than_days"], 90)
        # tag schedules too, unless they run at any free space (minimum-free-disk-percent 100, as in the fixture)
        gated = slurp(os.path.join(FIX, "janitorr.yml")).replace("minimum-free-disk-percent: 100",
                                                                  "minimum-free-disk-percent: 20")
        out2 = run("janitorr", data=gated.encode())
        self.assertNotIn("tag_schedules", out2["proposal"]["blocks"].get("leaving_soon", {}).get("libraries", {})
                         .get("radarr", {}))
        self.assertIn("tag_schedules apply at any free space",
                      {u["from"]: u["why"] for u in out2["unmapped"]}["application.tag-based-deletion"])
        self.assertEqual(ls["libraries"]["sonarr"]["keep_tags"], ["janitorr_keep", "janitorr_keep_too"])
        self.assertIs(ls["libraries"]["sonarr"]["per_season"], True)
        self.assertNotIn("delete", ls)
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertNotIn("clients.radarr.import-exclusions", why)          # false in the file
        text = slurp(os.path.join(FIX, "janitorr.yml")).replace(
            "import-exclusions: false", "import-exclusions: true")
        out = run("janitorr", data=text.encode())
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("writer", why["clients.radarr.import-exclusions"])
        son = out["proposal"]["blocks"]["leaving_soon"]["libraries"]["sonarr"]
        self.assertEqual(son["tag_schedules"], {"5 - demo": 30, "10 - demo": 7})
        self.assertEqual(son["keep_latest_episodes"], 10)
        self.assertIs(son["per_season"], True)                              # keep_latest_episodes needs it
        self.assertEqual(T.ls_prop_lib_errors(son, "x", "sonarr"), [])
        self.assertNotIn("favorites_users", son)                            # no allowlist in the file
        fav = text.replace("exclude-favorited: false",                     # the first one: Jellyfin's
                           "exclude-favorited: true\n    exclude-favorited-allowlist: [Alice, Bob]", 1)
        lib = run("janitorr", data=fav.encode())["proposal"]["blocks"]["leaving_soon"]["libraries"]["radarr"]
        self.assertEqual((lib["skip_favorites"], lib["favorites_users"]), (True, ["Alice", "Bob"]))
        self.assertEqual(T.ls_prop_lib_errors(lib, "x", "radarr"), [])
        off = text.replace("tag-based-deletion:\n    enabled: true", "tag-based-deletion:\n    enabled: false")
        out = run("janitorr", data=off.encode())
        self.assertNotIn("tag_schedules", (out["proposal"]["blocks"].get("leaving_soon") or {}).get(
            "libraries", {}).get("radarr", {}))
        self.assertTrue(any("off in the file" in u["why"] for u in out["unmapped"]))

    def test_season_search(self):
        text = slurp(os.path.join(FIX, "rangarr.yaml")).replace("  season_packs: false", "  season_packs: true")
        self.assertIs(run("rangarr", data=text.encode())["proposal"]["blocks"]["sweep"]["cutoff_season_search"], True)
        self.assertNotIn("cutoff_season_search", run("rangarr", "rangarr.yaml")["proposal"]["blocks"]["sweep"])
        row = [m for m in run("newtarr", "newtarr-sonarr.json")["mapped"] if m["to"] == "sweep.cutoff_season_search"]
        self.assertEqual([m["value"] for m in row], [False])                # the boolean, not their word
        self.assertIn("theirs: episodes", row[0]["note"])
        text = slurp(os.path.join(FIX, "newtarr-sonarr.json")).replace('"upgrade_mode": "episodes"',
                                                                         '"upgrade_mode": "seasons_packs"')
        self.assertIs(run("newtarr", data=text.encode())["proposal"]["blocks"]["sweep"]["cutoff_season_search"], True)

    def test_hourly_cap_is_clamped_and_numbers_stay_finite(self):
        data = json.dumps({"radarr": {"hunt_missing_movies": 1, "hourly_cap": 10 ** 9, "sleep_duration": "inf",
                                      "min_free_space_gb": "nan"}}).encode()
        sw = run("huntarr", data=data)["proposal"]["blocks"]["sweep"]
        self.assertEqual(sw["max_searches_per_hour"], T.SWEEP_HOURLY_MAX)
        self.assertNotIn("root_free_margin_gb", sw)
        for v in ("inf", "-inf", "nan", "1e999", float("inf"), float("nan"), True, None, "x"):
            self.assertIsNone(T._imp_num(v), v)
        self.assertEqual(T.yaml_load("a: " + "9" * 5000 + "\n", [])["a"], "9" * 5000)   # not int(): a string

    @staticmethod
    def maint(groups, media="MOVIES"):
        """a Maintainerr export: groups is a list of rule groups, each a list of (operator, firstValue, action, type,
        value)"""
        text = f"mediaType: {media}\nrules:\n"
        for gi, g in enumerate(groups):
            text += f"  - \"{gi}\":\n" + "".join(
                (f"      - operator: {op}\n        firstValue: {fv}\n" if op else f"      - firstValue: {fv}\n")
                + f"        action: {act}\n        customValue:\n          type: {t}\n"
                f"          value: {json.dumps(v)}\n" for op, fv, act, t, v in g)
        return run("maintainerr", data=text.encode())

    def test_maintainerr_properties(self):
        rules = [("Radarr.imdbRating", "SMALLER", "number", 6), ("Radarr.genres", "CONTAINS", "text", "Horror"),
                 ("Plex.genre", "NOT_CONTAINS", "text", "Documentary"), ("Plex.labels", "CONTAINS", "text", "old"),
                 ("Plex.fileVideoResolution", "EQUALS", "text", "4k"), ("Plex.fileVideoCodec", "EQUALS", "text", "x264"),
                 ("Plex.playlists", "EQUALS", "number", 0), ("Plex.collections", "SMALLER", "number", 1),
                 ("Plex.rating_imdb", "SMALLER", "number", 5), ("Plex.lastViewedAt", "BEFORE", "custom_days", "200")]
        out = self.maint([[(None if i == 0 else "AND",) + r for i, r in enumerate(rules)],
                          [("OR", "Radarr.studio", "EQUALS", "text", "X")]])
        lib = out["proposal"]["blocks"]["leaving_soon"]["libraries"]["radarr"]
        self.assertEqual((lib["rating_below"], lib["rating_source"]), (5, "imdb"))   # both held: the lower one
        self.assertEqual(lib["genres_in"], ["Horror"])
        self.assertEqual(lib["genres_not_in"], ["Documentary"])
        self.assertEqual(lib["labels_in"], ["old"])
        self.assertEqual(lib["resolution_in"], ["2160p"])
        self.assertEqual(lib["video_codec_in"], ["h264"])
        self.assertIs(lib["skip_in_playlists"], True)
        self.assertIs(lib["skip_in_collections"], True)
        self.assertEqual(T.ls_prop_lib_errors(lib, "x", "radarr"), [])
        um = " ".join(u["from"] for u in out["unmapped"])
        self.assertNotIn("rating_imdb", um)                                 # Plex's IMDb rating: Radarr's copy
        self.assertIn("studio", um)                                         # an OR group alone: leaving it out
        self.assertFalse(any("left out" in w for w in out["warnings"]))     # picks fewer, never more
        # Sonarr has one rating: a Plex IMDb rating doesn't map, and the reason names the nearest setting
        out = self.maint([[(None, "Plex.lastViewedAt", "BEFORE", "custom_days", "200")],
                          [("OR", "Plex.rating_imdb", "SMALLER", "number", 5)]], media="SHOWS")
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("Sonarr's one rating", why["rules.1.0 Plex.rating_imdb SMALLER"])

    def test_maintainerr_never_widens(self):
        """an AND condition that can't be mapped leaves its whole rule group out: the rest alone would make Leaving
        Soon pick more titles than Maintainerr did"""
        out = self.maint([[(None, "Plex.lastViewedAt", "BEFORE", "custom_days", "365")],
                          [("OR", "Plex.viewCount", "EQUALS", "number", 0),
                           ("AND", "Plex.addDate", "BEFORE", "custom_days", "180"),
                           ("AND", "Radarr.studio", "EQUALS", "text", "X"),
                           ("AND", "Radarr.genres", "CONTAINS", "text", "Horror")]])
        lib = out["proposal"]["blocks"]["leaving_soon"]["libraries"]["radarr"]
        self.assertEqual(lib["watched_more_than_days"], 365)                # group 0 stays
        for k in ("never_played_added_more_than_days", "min_age_days", "genres_in"):
            self.assertNotIn(k, lib)                                        # group 1 is out, whole
        self.assertFalse(any(m["from"].startswith("rules.1.") for m in out["mapped"]))
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        for frm in ("rules.1.0 Plex.viewCount EQUALS", "rules.1.1 Plex.addDate BEFORE",
                    "rules.1.3 Radarr.genres CONTAINS"):
            self.assertIn("left out with rule group 1", why[frm])
        self.assertIn("no Leaving Soon rule", why["rules.1.2 Radarr.studio EQUALS"])
        self.assertTrue(any("Rule group 1 was left out" in w and "more titles" in w for w in out["warnings"]))
        # a one-rule group joined with AND to the next one widens too; joined with OR on both sides it doesn't
        g = lambda op, fv: [{"operator": op, "firstValue": fv}]            # noqa: E731
        self.assertTrue(T._maint_and_joined([g(None, "a"), g("AND", "b")], 0))
        self.assertTrue(T._maint_and_joined([g(None, "a"), g("AND", "b")], 1))
        self.assertTrue(T._maint_and_joined([g(None, "a"), g(None, "b")], 1))     # no operator counts as AND
        self.assertFalse(T._maint_and_joined([g(None, "a"), g("OR", "b"), g("OR", "c")], 1))
        self.assertFalse(T._maint_and_joined([[{"firstValue": "a"}, {"operator": "OR", "firstValue": "b"}]], 0))
        self.assertTrue(T._maint_and_joined([[{"firstValue": "a"}, {"operator": "AND", "firstValue": "b"}]], 0))

    def test_never_a_writer_switch(self):
        res = T.ImportResult("decluttarr", model())
        for where, key in (("leaving_soon", "enabled"), ("qbit_writes", "enabled"), ("quarantine", "cleanup_enabled"),
                           ("queue_clean", "protected_libraries"), ("sweep", "repair_quality")):
            with self.assertRaises(AssertionError):
                res.put(where, key, True, "x")
        with self.assertRaises(AssertionError):
            res.put("sweep", "no_such_key", 1, "x")
        for name in os.listdir(FIX):
            src = {"recyclarr.yml": "recyclarr", "configarr.yml": "configarr", "huntarr-radarr.json": "huntarr",
                   "huntarr2-settings.json": "huntarr",
                   "newtarr-sonarr.json": "newtarr", "neutarr.json": "neutarr", "rangarr.yaml": "rangarr",
                   "upgradinatorr.conf": "upgradinatorr", "decluttarr.yaml": "decluttarr",
                   "qbit_manage.yml": "qbit_manage", "maintainerr.yaml": "maintainerr",
                   "janitorr.yml": "janitorr"}[name]
            out = run(src, name)

            def walk(o):
                if isinstance(o, dict):
                    for k, v in o.items():
                        self.assertNotIn(k, T.IMPORT_NEVER, name)
                        walk(v)
                elif isinstance(o, list):
                    for x in o:
                        walk(x)
            walk(out["proposal"])

    def test_wrong_format_and_size(self):
        with self.assertRaises(T.Abort):
            run("cleanuparr", data=b"a: 1\n")
        with self.assertRaises(T.Abort):
            run("recyclarr", data=T.SQLITE_MAGIC + b"x" * 100)
        with self.assertRaises(T.Abort):
            run("recyclarr", data=b"\xff\xfe bad")
        with self.assertRaises(T.Abort):
            run("recyclarr", data=b"- a list\n")


def cleanuparr_db(path):
    con = sqlite3.connect(path)
    con.executescript("""
        create table arr_instances (id, api_key, url, name);
        insert into arr_instances values ('1', 'made-up-0000', 'http://radarr:7878', 'Radarr');
        create table download_clients (id, password, username, host);
        insert into download_clients values ('1', 'made-up-pass', 'made-up-user', 'localhost');
        create table queue_cleaner_configs (id, enabled, cron_expression, downloading_metadata_max_strikes,
            failed_import_max_strikes, failed_import_force_import, failed_import_delete_private, ignored_downloads,
            errored_max_strikes);
        insert into queue_cleaner_configs values ('1', 1, '0 */5 * * * ?', 3, 4, 1, 1,
            '["tracker.example.org","keep-me","0123456789abcdef0123456789abcdef01234567"]', 0);
        create table stall_rules (id, name, enabled, max_strikes, privacy_type, reset_strikes_on_progress,
            max_completion_percentage);
        insert into stall_rules values ('1', 'Public', 1, 5, 'Public', 1, 90);
        insert into stall_rules values ('2', 'Private', 1, 6, 'Private', 1, 100);
        create table slow_rules (id, name, enabled, max_strikes, min_speed, max_time_hours, ignore_above_size,
            ignore_while_alt_speed_active);
        insert into slow_rules values ('1', 'Slow', 1, 3, '100KB', 48, '50GB', 1);
        create table orphaned_files_configs (id, enabled, purge_after_hours, exclude_patterns);
        insert into orphaned_files_configs values ('1', 1, 24, '[]');
        create table seeker_configs (id, search_enabled, search_interval, quiet_hours_enabled, quiet_hours_start,
            quiet_hours_end, post_release_grace_hours, selection_strategy);
        insert into seeker_configs values ('1', 1, 15, 1, '23:00:00', '07:00:00', 6, 'BalancedWeighted');
        create table seeker_instance_configs (id, enabled, active_download_limit, min_cycle_time_days,
            recent_grab_window_hours, include_tags, skip_tags);
        insert into seeker_instance_configs values ('1', 1, 10, 7, 48, '[]', '["no-seek"]');
        create table general_configs (id, dry_run, ignored_downloads);
        insert into general_configs values ('1', 1, '[]');
    """)
    con.commit()
    con.close()


def huntarr_db(path):
    con = sqlite3.connect(path)
    con.execute("create table app_configs (app_type, config_data)")
    con.execute("insert into app_configs values (?, ?)", ("radarr", json.dumps({
        "instances": [{"name": "Default", "api_url": "http://radarr:7878", "api_key": "made-up-0000", "enabled": True,
                       "hunt_missing_movies": 1, "hunt_upgrade_movies": 1, "hourly_cap": 20}],
        "sleep_duration": 900})))
    con.execute("insert into app_configs values (?, ?)", ("sonarr", "not json"))
    con.commit()
    con.close()


def huntarr2_db(path):
    """the shape of Huntarr2's huntarr2.db (its migrations 001 and 002): instances with an address and an encrypted
    key, settings as key/value rows, global (instance_id NULL) or per instance"""
    con = sqlite3.connect(path)
    con.executescript("""
        create table instances (id text primary key, name text, app_type text, base_url text, api_key_enc text,
                                timeout_ms integer);
        create table settings (id text primary key, instance_id text, setting_key text, value text, updated_at text);
        create table search_cooldowns (instance_id text, item_id integer, searched_at text);
    """)
    con.executemany("insert into instances values (?, ?, ?, ?, ?, 30000)", [
        ("i-1", "Movies", "radarr", "http://radarr:7878", "made-up-key-0000"),
        ("i-2", "TV", "sonarr", "http://sonarr:8989", "made-up-key-0000"),
        ("i-3", "Music", "lidarr", "http://lidarr:8686", "made-up-key-0000"),
        ("i-4", "Old TV", "sonarr", "http://sonarr:8989", "made-up-key-0000"),
        ("i-5", "Adult", "whisparr-v3", "http://localhost:6969", "made-up-key-0000")])
    con.executemany("insert into settings values (?, ?, ?, ?, '2026-01-01T00:00:00.000Z')", [
        ("s1", None, "batch_size", "5"), ("s2", None, "search_interval", "30m"), ("s3", None, "search_limit", "60"),
        ("s4", None, "cooldown_period", "36h0m0s"), ("s5", None, "search_window_start", "01:00"),
        ("s6", None, "search_window_end", "07:00"),
        ("s7", "i-2", "search_missing", "false"), ("s8", "i-2", "batch_size", "10"),
        ("s9", "i-4", "enabled", "false"), ("s10", "i-2", "search_limit", "500")])
    con.commit()
    con.close()


CAMEL_SECRETS = ("radarrApiKey", "plexToken", "qbitPassword", "authToken", "accessToken", "clientSecret", "secretKey",
                 "loginPassword", "sessionCookie", "discordWebhookUrl", "privateKey")


class CamelCaseSecrets(unittest.TestCase):
    """a credential under a camelCase name is dropped, and no couldn't-map row carries a string value"""

    def assert_clean(self, out):
        text = json.dumps(out)
        for k in CAMEL_SECRETS:
            self.assertNotIn(f"LEAK-{k}", text, k)
        for u in out["unmapped"]:
            self.assertTrue(u["value"] is None or isinstance(u["value"], (bool, int, float)), u)

    def test_names(self):
        for k in CAMEL_SECRETS + ("RadarrAPIKey", "plex-token", "PLEX_TOKEN"):
            self.assertTrue(T.import_secret_key(k), k)
        for k in ("hunt_missing_movies", "bypass_if_highest_quality", "passthrough", "author", "strikes",
                  "keep_requested_by", "sleep_duration", "min_seed_ratio"):
            self.assertFalse(T.import_secret_key(k), k)

    def test_recyclarr(self):
        top = "".join(f"{k}: LEAK-{k}\n" for k in CAMEL_SECRETS)
        inst = "".join(f"    {k}: LEAK-{k}\n" for k in CAMEL_SECRETS)
        y = "radarr:\n  main:\n    base_url: http://radarr:7878\n" + inst + top
        self.assert_clean(run("recyclarr", data=y.encode()))

    def test_huntarr2(self):
        d = json.loads(slurp(os.path.join(FIX, "huntarr2-settings.json")))
        d.update({k: f"LEAK-{k}" for k in CAMEL_SECRETS})
        d["settings"] = [{"key": k, "value": f"LEAK-{k}"} for k in CAMEL_SECRETS]
        self.assert_clean(run("huntarr", data=json.dumps(d).encode()))

    def test_huntarr(self):
        d = json.loads(slurp(os.path.join(FIX, "huntarr-radarr.json")))
        d.update({k: f"LEAK-{k}" for k in CAMEL_SECRETS})
        d["instances"][0].update({k: f"LEAK-{k}" for k in CAMEL_SECRETS})
        self.assert_clean(run("huntarr", data=json.dumps(d).encode()))

    def test_janitorr(self):
        text = slurp(os.path.join(FIX, "janitorr.yml"))
        text += "".join(f"{k}: LEAK-{k}\n" for k in CAMEL_SECRETS)
        text = text.replace("application:\n", "application:\n" + "".join(f"  {k}: LEAK-{k}\n" for k in CAMEL_SECRETS), 1)
        self.assert_clean(run("janitorr", data=text.encode()))

    def test_unmapped_number_is_kept(self):
        res = T.ImportResult("recyclarr", model())
        res.miss("a.b", "w", 5)
        res.miss("a.c", "w", "some text")
        res.miss("a.d", "w", True)
        self.assertEqual([u["value"] for u in res.unmapped], [5, None, True])

    def test_an_old_proposal_is_scrubbed_on_load(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        rec = {"id": "a" * 16, "at": "2026-12-10T10:00:00", "source": "recyclarr", "result": {
            "proposal": {"blocks": {}, "instances": {}}, "mapped": [],
            "unmapped": [{"from": "radarr.main.plexToken", "value": "LEAK-plexToken", "why": "w"},
                         {"from": "radarr.main.plexToken2", "value": 77, "why": "w"},
                         {"from": "x.retries", "value": 3, "why": "w"}],
            "dropped": [], "warnings": [], "blockers": []}}
        path = os.path.join(tmp, S.IMPORT_PROPOSAL)
        with open(path, "w") as fh:
            json.dump(rec, fh)
        svc = S.Service.__new__(S.Service)
        svc.state_dir = tmp
        got = svc.import_last()
        self.assertEqual([u["value"] for u in got["result"]["unmapped"]], [None, None, 3])
        self.assertNotIn("LEAK", slurp(path))


class WriterSwitches(unittest.TestCase):
    def test_every_writer_switch_in_an_importable_block_is_never_imported(self):
        """for every WRITER_SWITCH_KEYS switch in a block an import may propose, some part of its key is in
        IMPORT_NEVER, so neither put() nor the stage check lets an importer turn it on"""
        for blk, key in sorted(S.WRITER_SWITCH_KEYS):
            if blk in T.IMPORT_BLOCKS:
                self.assertTrue(set(key.split(".")) & T.IMPORT_NEVER, (blk, key))
        res = T.ImportResult("decluttarr", model())
        with self.assertRaises(AssertionError):
            res.put("queue_clean", "change_category", True, "x")
        # the upgrade search's fix lanes are writers too: an importer never proposes one (missing and cutoff it may)
        for lane in ("language", "hdr", "badfile"):
            with self.assertRaises(AssertionError):
                T.ImportResult("huntarr", model()).put("sweep", "lanes", {"missing": 2, lane: 1}, "x")
        T.ImportResult("huntarr", model()).put("sweep", "lanes", {"missing": 2, "cutoff": 1}, "x")


class Databases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def check_cleanuparr(self, out):
        text = json.dumps(out)
        for bit in SECRET_BITS:
            self.assertNotIn(bit, text, bit)
        b = out["proposal"]["blocks"]
        qc = b["queue_clean"]
        self.assertEqual(qc["strikes"], {"failed_import": 4, "metadata_stuck": 3, "stalled": 5, "slow": 3})
        self.assertEqual(qc["slow_min_kbps"], 100)
        self.assertEqual(qc["slow_max_hours"], 48)
        self.assertEqual(qc["ignore_above_gb"], 50)
        self.assertEqual(qc["never_above_percent"], 90)
        self.assertEqual(qc["ignore"], {"trackers": ["tracker.example.org"], "tags": ["keep-me"]})
        self.assertEqual(b["quarantine"], {"expire_days": 7})
        self.assertEqual(b["sweep"]["quiet_hours"], "23:00-07:00")
        self.assertEqual(b["sweep"]["release_grace_days"], 1)
        self.assertEqual(b["sweep"]["exclude_tags"], ["no-seek"])
        self.assertEqual(b["sweep"]["max_queue"], 10)
        self.assertEqual(b["sweep"]["skip_recent_grab_days"], 2)
        self.assertEqual(qc["strike_rules"], [
            {"name": "stall: Private", "privacy": "private", "categories": ["stalled"], "strikes": 6},
            {"name": "stall: Public", "privacy": "public", "categories": ["stalled"], "strikes": 5},
            {"name": "slow: Slow", "privacy": "any", "categories": ["slow"], "strikes": 3}])
        self.assertNotIn("slow_blocklist", qc)
        self.assertEqual([m["value"] for m in out["mapped"] if m["to"] == "queue_clean.slow_blocklist"], [True])
        self.assertFalse(any("search after a removal" in u["from"] for u in out["unmapped"]))     # its search is on
        self.assertEqual(T.strike_rules_checked(qc["strike_rules"])[0]["privacy"], "private")
        self.assertTrue(any("Force import… on the Queue page is a button" in u["why"] for u in out["unmapped"]))
        self.assertFalse(any("not offered" in u["why"] or "internet check" in u["from"] or "seeding" in u["from"]
                             for u in out["unmapped"]))
        self.assertTrue(any("private torrents" in w for w in out["warnings"]))

    def test_cleanuparr_by_path_and_cli(self):
        p = os.path.join(self.tmp, "cleanuparr.db")
        cleanuparr_db(p)
        before = slurp(p, True)
        out = T.import_run(model(), "cleanuparr", None, p, argparse.Namespace()).as_json()
        self.check_cleanuparr(out)
        self.assertEqual(slurp(p, True), before)                     # opened read-only
        buf = io.StringIO()
        cfg = os.path.join(os.path.dirname(HERE), "config", "instances.example.json")
        with contextlib.redirect_stdout(buf):
            rc = T.main(["--config", cfg, "import", "--from", "cleanuparr", p, "--json"])
        self.assertEqual(rc, 0)
        self.check_cleanuparr(json.loads(buf.getvalue()))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            T.main(["--config", cfg, "import", "--from", "cleanuparr", p])
        self.assertIn("DROPPED", buf.getvalue())
        self.assertNotIn("made-up", buf.getvalue())

    def test_cleanuparr_says_what_is_left_out(self):
        """1.3.0: other clients' seeding rules, the malware blocker's ignore list and the internet check"""
        p = os.path.join(self.tmp, "cleanuparr.db")
        cleanuparr_db(p)
        con = sqlite3.connect(p)
        con.executescript("""
            create table content_blocker_configs (id, enabled, ignored_downloads);
            insert into content_blocker_configs values ('1', 1, '["mytag"]');
            create table deluge_seeding_rules (id, name, max_ratio);
            insert into deluge_seeding_rules values ('1', 'films', 2);
            create table transmission_seeding_rules (id, name, max_ratio);
            insert into transmission_seeding_rules values ('1', 'shows', 2);
            alter table general_configs add column connectivity_check_enabled;
            update general_configs set connectivity_check_enabled = 1;
        """)
        con.commit()
        con.close()
        out = T.import_run(model(), "cleanuparr", None, p, argparse.Namespace()).as_json()
        said = {u["from"]: u["why"] for u in out["unmapped"]}
        for k in ("malware blocker: ignored downloads", "general: internet check", "seeding rules for Deluge",
                  "seeding rules for Transmission"):
            self.assertIn("not copied", said.get(k, ""), k)

    def test_cleanuparr_from_bytes(self):
        p = os.path.join(self.tmp, "c.db")
        cleanuparr_db(p)
        with open(p, "rb") as fh:
            data = fh.read()
        self.check_cleanuparr(T.import_run(model(), "cleanuparr", data, None, argparse.Namespace()).as_json())

    def test_a_cleanuparr_that_never_searched_is_told_how_to_stop_it_here(self):
        """1.1.9 (backlog 86)"""
        p = os.path.join(self.tmp, "seek.db")
        cleanuparr_db(p)
        con = sqlite3.connect(p)
        con.execute("update seeker_configs set search_enabled = 0")
        con.commit()
        con.close()
        out = T.import_run(model(), "cleanuparr", None, p, argparse.Namespace()).as_json()
        why, = [u["why"] for u in out["unmapped"] if "search after a removal" in u["from"]]
        self.assertIn("Blocklisting slow torrents and searching again", why)

    def test_a_database_in_wal_mode(self):
        p = os.path.join(self.tmp, "wal.db")
        cleanuparr_db(p)
        con = sqlite3.connect(p)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        con.execute("PRAGMA user_version = 7")                         # a change that waits in the -wal file
        con.commit()
        data = slurp(p, True)
        self.assertEqual(data[18:20], b"\x02\x02")
        self.assertIn("Stop the app first", T.import_db_wal(data, None))
        out = T.import_run(model(), "cleanuparr", None, p, argparse.Namespace()).as_json()
        self.assertTrue(any("Stop the app first" in w for w in out["warnings"]))
        self.assertIsNone(T.import_db_wal(None, os.path.join(self.tmp, "none.db")))
        self.check_cleanuparr(T.import_run(model(), "cleanuparr", data, None, argparse.Namespace()).as_json())  # an upload

    def test_sqlite_opened_read_only(self):
        p = os.path.join(self.tmp, "cleanuparr.db")
        cleanuparr_db(p)
        seen, real = [], sqlite3.connect

        def spy(target, *a, **kw):
            seen.append((target, kw.get("uri")))
            return real(target, *a, **kw)
        sqlite3.connect = spy
        try:
            T.import_run(model(), "cleanuparr", None, p, argparse.Namespace())
        finally:
            sqlite3.connect = real
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0][0].startswith("file:") and seen[0][0].endswith("?mode=ro&immutable=1"), seen)
        self.assertIs(seen[0][1], True)
        rows = T.import_read_db(None, p, {"arr_instances": ("api_key",), "nope": ("x",)})   # only listed tables
        self.assertEqual(set(rows), {"arr_instances"})
        self.assertNotIn("arr_instances", T._CLEANUPARR_COLUMNS)              # never a table that holds keys
        self.assertNotIn("download_clients", T._CLEANUPARR_COLUMNS)

    def test_cli_stdin_is_capped(self):
        cfg = os.path.join(os.path.dirname(HERE), "config", "instances.example.json")
        for data in (b"a: 1\n" * (T.IMPORT_MAX_BYTES // 5 + 10), T.SQLITE_MAGIC + b"\0" * T.IMPORT_MAX_DB_BYTES):
            real = sys.stdin
            sys.stdin = io.TextIOWrapper(io.BytesIO(data))
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    rc = T.main(["--config", cfg, "import", "--from", "decluttarr", "-"])
            finally:
                sys.stdin = real
            self.assertNotEqual(rc, 0)

    def test_huntarr2_db(self):
        """the Huntarr importer reads Huntarr2's huntarr2.db: global settings, per-instance overrides, off
        instances skipped, Lidarr and Whisparr listed, never an address or key"""
        p = os.path.join(self.tmp, "huntarr2.db")
        huntarr2_db(p)
        out = T.import_run(model(), "huntarr", None, p, argparse.Namespace()).as_json()
        text = json.dumps(out)
        self.assertNotIn("made-up", text)
        self.assertNotIn("http", text)
        self.assertNotIn("localhost", text)
        self.assertIn("encrypted keys were not", " ".join(out["dropped"]))
        sw = out["proposal"]["blocks"]["sweep"]
        self.assertEqual(sw["max_searches_per_hour"], 60)            # one limit for all instances, not summed
        self.assertEqual(sw["pause"], 1800)
        self.assertEqual(sw["recheck_days"], 2)                      # 36 h, rounded up
        self.assertEqual(sw["quiet_hours"], "07:00-01:00")           # their 01:00-07:00 window, turned around
        # Movies: 5 a cycle x 48 cycles x 6/24 h = 60, half missing; TV: 10 x 48 x 6/24 = 120, upgrades only
        self.assertEqual(sw["lanes"], {"missing": 30, "cutoff": 150})
        why = {u["from"]: u["why"] for u in out["unmapped"]}
        self.assertIn("off in Huntarr2", why["instances.Old TV"])
        self.assertIn("only read", why["instances.Music"])
        self.assertIn("only read", why["instances.Adult"])
        self.assertIn("only the global", why["instances.TV.search_limit"])
        for k in T.IMPORT_NEVER:
            self.assertNotIn(k, sw)
        with self.assertRaises(T.Abort):
            T.import_run(model(), "newtarr", None, p, argparse.Namespace())    # only the Huntarr importer reads it

    def test_huntarr2_db_without_instances(self):
        p = os.path.join(self.tmp, "empty.db")
        con = sqlite3.connect(p)
        con.execute("create table settings (id, instance_id, setting_key, value)")
        con.commit()
        con.close()
        with self.assertRaises(T.Abort) as cm:
            T.import_run(model(), "huntarr", None, p, argparse.Namespace())
        self.assertIn("no instances", str(cm.exception))

    def test_huntarr9(self):
        p = os.path.join(self.tmp, "huntarr.db")
        huntarr_db(p)
        out = T.import_run(model(), "huntarr", None, p, argparse.Namespace()).as_json()
        self.assertNotIn("made-up", json.dumps(out))
        self.assertEqual(out["proposal"]["blocks"]["sweep"]["lanes"], {"missing": 96, "cutoff": 96})
        self.assertTrue(any("not JSON" in u["why"] for u in out["unmapped"]))
        with self.assertRaises(T.Abort):
            T.import_run(model(), "newtarr", None, p, argparse.Namespace())    # a database for a JSON-only tool


class Stage(P3.Base):
    def preview(self, source, name, **opts):
        with open(os.path.join(FIX, name), "rb") as fh:
            return self.svc.import_preview(source, fh.read(), opts)

    def pending(self):
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            return json.load(fh)

    def test_preview_runs_arrtool_and_keeps_only_the_proposal(self):
        seen = []
        real = S.Service._run_import

        def spy(args, data):
            seen.append((args, len(data)))
            return real(args, data)
        self.svc._run_import = spy
        rec = self.preview("decluttarr", "decluttarr.yaml")
        self.assertEqual(seen[0][0][-5:], ["import", "--from", "decluttarr", "-", "--json"])
        self.assertTrue(S.IMPORT_ID_RX.match(rec["id"]))
        stored = slurp(os.path.join(self.sd, S.IMPORT_PROPOSAL))
        self.assertNotIn("xxxx", stored)                       # the file's keys never reach the stored proposal
        self.assertNotIn("http://", stored)
        self.assertEqual(self.svc.import_last()["id"], rec["id"])
        self.assertFalse([f for f in os.listdir(self.sd) if f.endswith((".yaml", ".yml"))])

    def test_refusals_before_any_subprocess(self):
        self.svc._run_import = lambda *a: self.fail("ran arrtool")
        for src, data, opts in (("nope", b"a: 1", {}), ("decluttarr", b"", {}),
                                ("decluttarr", b"a" * (T.IMPORT_MAX_BYTES + 1), {}),
                                ("decluttarr", b"a: 1", {"radarr_library": "radarr-4k"}),
                                ("decluttarr", b"a: 1", {"radarr_library": "sonarr"}),
                                ("decluttarr", b"a: 1", {"movies_section": "<b>"})):
            with self.assertRaises(ValueError, msg=(src, opts)):
                self.svc.import_preview(src, data, opts)

    def test_stage_these(self):
        rec = self.preview("decluttarr", "decluttarr.yaml")
        with self.assertRaises(ValueError):
            self.svc.stage_import({"id": "0" * 16}, {"block:queue_clean"})        # not the last import
        with self.assertRaises(ValueError):
            self.svc.stage_import({"id": rec["id"]}, set())                      # nothing ticked
        what = self.svc.stage_import({"id": rec["id"]}, {"block:queue_clean"})
        self.assertEqual(what, "queue_clean")
        cfg = self.pending()
        self.assertTrue(cfg["queue_clean"]["categories"]["stalled"])
        self.assertEqual(cfg["sweep"]["recheck_days"], 30)                       # not ticked: unchanged
        with open(self.svc.config_path) as fh:
            self.assertNotIn("stalled", json.dumps(json.load(fh).get("queue_clean") or {}))   # live untouched
        edits = self.svc.pending_edits()
        self.assertEqual([e["kind"] for e in edits], ["import"])
        self.assertIn("Import from Decluttarr", S.describe_edit(edits[0]))
        self.svc.stage_import({"id": rec["id"]}, {"block:queue_clean", "block:sweep"})   # replaces, not adds
        self.assertEqual(len(self.svc.pending_edits()), 1)
        self.assertEqual(self.pending()["sweep"]["recheck_days"], 7)

    def test_every_fixture_stages_and_passes_the_model_check(self):
        """the keys main has (strike_rules, ignore_clients, signals, category_moves, tag_schedules,
        keep_latest_episodes, max_searches_per_hour, ...) stage whole: every part ticked, the model check passes"""
        for src, name in (("huntarr", "huntarr-radarr.json"), ("huntarr", "huntarr2-settings.json"),
                          ("rangarr", "rangarr.yaml"),
                          ("decluttarr", "decluttarr.yaml"), ("qbit_manage", "qbit_manage.yml"),
                          ("maintainerr", "maintainerr.yaml"), ("janitorr", "janitorr.yml"),
                          ("recyclarr", "recyclarr.yml"), ("upgradinatorr", "upgradinatorr.conf")):
            rec = self.preview(src, name, movies_section="Movies", tv_section="TV Shows")
            prop = rec["result"]["proposal"]
            picks = {f"block:{k}" for k in prop["blocks"]} | {f"lib:{k}" for k in prop["instances"]}
            self.svc.stage_import({"id": rec["id"]}, picks)
            self.assertEqual([e["source"] for e in self.svc.pending_edits() if e["kind"] == "import"][-1:], [src])
        cfg = self.pending()
        text = json.dumps([cfg.get(b) for b in T.IMPORT_BLOCKS])
        self.assertNotIn("http", text)
        self.assertNotIn("made-up", json.dumps(cfg))
        self.assertIs(cfg["leaving_soon"]["libraries"]["sonarr"]["per_season"], True)
        self.assertIn("rules", cfg["qbit_writes"]["category_moves"])

    def test_import_edit_refusals(self):
        bad = [{"blocks": {"sweep": {"batch": 1}}},                                     # no source
               {"source": "decluttarr", "blocks": {}},
               {"source": "decluttarr", "blocks": {"service": {"jobs": {}}}},
               {"source": "decluttarr", "blocks": {"leaving_soon": {"enabled": True}}},
               {"source": "decluttarr", "blocks": {"qbit_writes": {"mover_pause": {"enabled": True}}}},
               {"source": "decluttarr", "blocks": {"queue_clean": {"protected_libraries": ["radarr-4k"]}}},
               {"source": "decluttarr", "blocks": {"leaving_soon": {"delete": {"x": 1}}}},
               {"source": "recyclarr", "instances": {"radarr-4k": {"quality_sizes": {"Q": {"min": 1}}}}},
               {"source": "recyclarr", "instances": {"nope": {"quality_sizes": {"Q": {"min": 1}}}}},
               {"source": "recyclarr", "instances": {"radarr": {"score_overrides": {"t1": 1}}}},
               {"source": "recyclarr", "instances": {"radarr": {"keep_formats": "x"}}}] + [
            # a fix lane turns a writer on (AGENTS.md rule 8): never staged by an import
            {"source": "huntarr", "blocks": {"sweep": {"lanes": {"missing": 2, lane: 5}}}}
            for lane in ("language", "hdr", "badfile")]
        for e in bad:
            with self.assertRaises(ValueError, msg=e):
                self.svc.stage(dict(e, kind="import"))
        self.assertEqual(self.svc.pending_edits(), [])
        with self.assertRaises(ValueError):                    # the model check: a value the config refuses
            self.svc.stage({"kind": "import", "source": "decluttarr",
                            "blocks": {"quarantine": {"expire_days": 1}}})

    def test_materialize_merges(self):
        cfg = {"sweep": {"batch": 5, "lanes": {"x264": None, "missing": 2}},
               "instances": {"radarr": {"keep_formats": ["A"], "quality_sizes": {"Q": {"min": 1}}}}}
        S.materialize_import(cfg, {"blocks": {"sweep": {"lanes": {"missing": 9}}, "queue_clean": {"strikes": 4}},
                                   "instances": {"radarr": {"keep_formats": ["A", "B"],
                                                            "quality_sizes": {"R": {"max": 2}}}}})
        self.assertEqual(cfg["sweep"], {"batch": 5, "lanes": {"x264": None, "missing": 9}})
        self.assertEqual(cfg["queue_clean"], {"strikes": 4})
        self.assertEqual(cfg["instances"]["radarr"]["keep_formats"], ["A", "B"])
        self.assertEqual(cfg["instances"]["radarr"]["quality_sizes"], {"Q": {"min": 1}, "R": {"max": 2}})

    def test_page(self):
        empty = S.render_import_tab({"import_libs": self.svc.import_options()}, "password")
        self.assertIn("enctype='multipart/form-data'", empty)
        self.assertIn("<option value='radarr'>radarr</option>", empty)
        self.assertNotIn("radarr-4k", empty)                                   # protected: never a target
        assert_scripts_ok(self, empty)
        rec = {"id": "a" * 16, "at": "2026-12-10T10:00:00", "source": "decluttarr", "result": {
            "proposal": {"blocks": {"sweep": {"exclude_tags": ["<b>x</b>"]}}, "instances": {}},
            "mapped": [{"from": "<i>", "to": "sweep.exclude_tags", "value": ["<b>x</b>"], "note": "<u>"}],
            "unmapped": [{"from": "a<b", "value": "<s>", "why": "w>"}],
            "dropped": ["x.<api_key>"], "warnings": ["<script>alert(1)</script>"], "blockers": ["<y>"]}}
        html = S.render_import_tab({"import": rec, "import_libs": {}}, "password")
        self.assertNotIn("<b>x</b>", html)
        self.assertNotIn("&lt;time", html)                                     # when_text is HTML already
        self.assertIn("up to 1 MB (8 MB for a database)", empty)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("name=part value='block:sweep' checked", html)
        self.assertIn("name=id value='aaaaaaaaaaaaaaaa'", html)
        self.assertIn("Stage these", html)
        self.assertNotIn("<form", S.render_import_tab({}, None))
        self.assertIn(("import", "Import settings"), S.SETTINGS_TABS)

    def test_a_part_whose_writer_is_on_says_it_acts_at_once(self):
        """1.2.10 (J1-4): "queue cleaning only reports" isn't so for someone whose removals are on already"""
        off = {"service": {"jobs": {"sweep": {"enabled": False}}}}
        on = {"service": {"jobs": {"queue-clean": {"enabled": True, "apply": True}, "sweep": {"enabled": True}}}}
        self.assertEqual([S.import_writers_on(c) for c in (off, on)], [[], ["queue_clean", "sweep"]])
        rec = {"id": "a" * 16, "at": "2026-12-10T10:00:00", "source": "decluttarr", "result": {
            "proposal": {"blocks": {"sweep": {"max_queue": 4}, "queue_clean": {"strikes": 4}}, "instances": {}},
            "mapped": [], "unmapped": [], "dropped": [], "warnings": [], "blockers": []}}
        said = ("removals are on, so these rules act whenever it runs after Apply", "search is on, so these settings act at its next run")
        for staged in (False, True):
            for c, n in ((off, 0), (on, 1)):
                h = S.render_import_tab({"import": rec, "import_staged": staged, "import_on": S.import_writers_on(c)}, "password")
                self.assertEqual([h.count(w) for w in said], [n, n])
                self.assertEqual(h.count("the search itself stays off"), 1 - n)


# each tool's file (a fixture, a made-up database or lines of its own) and what the config has already -> what each list
# of what to leave alone holds after the import: the owner's names first, in their spelling, then the new ones
LS_LIB = {"section": "Movies", "min_age_days": 30, "watched_more_than_days": 90}
JOINS = (
    ("huntarr", "huntarr-radarr.json", {"sweep.exclude_tags": (["Mine", "NO-hunt"], ["Mine", "NO-hunt"])}),
    ("rangarr", "rangarr.yaml", {"sweep.exclude_tags": (["mine"], ["mine", "on-hold"])}),
    ("upgradinatorr", "upgradinatorr.conf", {"sweep.exclude_tags": (["mine"], ["mine", "no-upgrade"])}),
    ("decluttarr", "decluttarr.yaml", {"queue_clean.ignore.tags": (["seed"], ["seed", "Keep"])}),
    ("decluttarr", b"general:\n  protected_tag: hold\n  ignored_download_clients:\n    - Deluge\n    - QB\njobs:\n  remove_stalled:\n",
     {"queue_clean.ignore.tags": (["seed"], ["seed", "hold"]), "queue_clean.ignore_clients": (["qb", "sab"], ["qb", "sab", "Deluge"])}),
    ("cleanuparr", "cleanuparr_db", {"queue_clean.ignore.tags": (["seed"], ["seed", "keep-me"]),
                                     "queue_clean.ignore.trackers": (["mine.example"], ["mine.example", "tracker.example.org"]),
                                     "sweep.exclude_tags": (["mine"], ["mine", "no-seek"])}),
    ("qbit_manage", "qbit_manage.yml", {"qbit_writes.signals.nohl_exclude_tags": (["mine"], ["mine", "TrackerOne", "TrackerTwo"])}),
    ("maintainerr", "maintainerr.yaml", {"leaving_soon.libraries.radarr.keep_tags": (["mine"], ["mine", "keep-forever"])}),
    ("janitorr", "janitorr.yml", {
        "leaving_soon.libraries.radarr.keep_tags": (None, ["keep", "janitorr_keep", "janitorr_keep_too"]),       # its default
        "leaving_soon.libraries.sonarr.keep_tags": ([], ["janitorr_keep", "janitorr_keep_too"])}),               # turned off
)


def at_path(doc, path):
    for k in path.split("."):
        doc = (doc or {}).get(k)
    return doc


def tool_bytes(name):
    """a fixture's bytes, a made-up database's, or the bytes themselves"""
    if isinstance(name, bytes):
        return name
    if not name.endswith("_db"):
        return slurp(os.path.join(FIX, name), binary=True)
    d = tempfile.mkdtemp()
    try:
        globals()[name](os.path.join(d, "x.db"))
        return slurp(os.path.join(d, "x.db"), binary=True)
    finally:
        shutil.rmtree(d)


def seed(svc, lists):
    """the owner's own lists into the live config"""
    with open(svc.config_path) as fh:
        cfg = json.load(fh)
    cfg["leaving_soon"] = {"libraries": {"radarr": dict(LS_LIB), "sonarr": dict(LS_LIB, section="TV Shows")}}
    for path, (own, _) in lists.items():
        d, keys = cfg, path.split(".")
        for k in keys[:-1]:
            d[k] = d[k] if isinstance(d.get(k), dict) else {}
            d = d[k]
        if own is not None:
            d[keys[-1]] = own
    with open(svc.config_path, "w") as fh:
        json.dump(cfg, fh)


class NeverTouchLists(P3.Base):
    """an import adds to the owner's lists of what to leave alone and never replaces them"""

    def pending(self):
        return json.loads(slurp(os.path.join(self.svc.pending_dir, "instances.json")))

    def test_each_tool(self):
        first = slurp(self.svc.config_path)
        for src, name, lists in JOINS:
            with self.subTest(src=src, name=str(name)[:30]):
                self.svc._write_pending([])
                with open(self.svc.config_path, "w") as fh:
                    fh.write(first)
                seed(self.svc, lists)
                rec = self.svc.import_preview(src, tool_bytes(name), {"movies_section": "Movies", "tv_section": "TV Shows"})
                self.svc.stage_import({"id": rec["id"]}, {f"block:{b}" for b in rec["result"]["proposal"]["blocks"]})
                for path, (_, after) in lists.items():
                    self.assertEqual(at_path(self.pending(), path), after, path)

    def test_every_list_an_importer_sets_is_decided(self):
        """a new list has to be put on one side: added to (IMPORT_JOIN) or replaced (named here, and said on the page)"""
        replaced = {"queue_clean.strike_rules", "qbit_writes.signals.nohl_categories", "qbit_writes.category_moves.rules",
                    "sweep.include_tags", "leaving_soon.libraries.*.tag_schedules",
                    "leaving_soon.libraries.*.disk_tiers", "leaving_soon.libraries.*.genres_in", "leaving_soon.libraries.*.labels_in",
                    "leaving_soon.libraries.*.resolution_in", "leaving_soon.libraries.*.video_codec_in"}
        seen = set()
        files = [(s, n) for s, n, _ in JOINS] + [("newtarr", "newtarr-sonarr.json"), ("neutarr", "neutarr.json"),
                                                ("huntarr", "huntarr2-settings.json"), ("huntarr", "huntarr_db"),
                                                ("huntarr", "huntarr2_db"), ("recyclarr", "recyclarr.yml"), ("configarr", "configarr.yml")]

        def walk(d, path):
            for k, v in d.items():
                if isinstance(v, dict):
                    walk(v, path + (k,))
                elif isinstance(v, list):
                    at = path + (k,)
                    name = ".".join(at[:2] + ("*",) + at[3:] if at[:2] == ("leaving_soon", "libraries") else at)
                    seen.add(name)
                    self.assertNotEqual(T.import_joins(at), name in replaced, name)
        for src, name in files:
            out = run(src, data=tool_bytes(name), movies_section="Movies", tv_section="TV Shows")
            walk(out["proposal"]["blocks"], ())
        self.assertGreater(len(seen), 7)
        self.assertEqual([p for p in T.IMPORT_JOIN if not T.import_joins(p)], [])
        for never in replaced:
            self.assertFalse(T.import_joins(tuple(never.split("."))), never)

    def test_the_other_leave_alone_lists_and_the_ones_that_pick(self):
        cfg = {"leaving_soon": {"libraries": {"radarr": {"genres_not_in": ["Documentary "], "labels_not_in": ["mine"],
                                                         "genres_in": ["Horror"], "keep_tags": ["Keep"], "skip_favorites": True}}},
               "sweep": {"include_tags": ["a"]}, "queue_clean": {"strike_rules": [{"name": "x"}], "ignore": {"categories": ["tv"]}}}
        e = {"blocks": {"leaving_soon": {"libraries": {"radarr": {"genres_not_in": ["documentary", "Music"], "labels_not_in": ["gold"],
                                                                 "genres_in": ["Drama"], "keep_tags": ["KEEP"], "favorites_users": ["u"]},
                                                       "sonarr": {"keep_tags": ["b"]}}},
                        "sweep": {"include_tags": ["b"], "batch": 3},
                        "queue_clean": {"strike_rules": [{"name": "y"}, {"name": "z"}], "ignore": {"categories": ["TV", "4k"]}}},
             "instances": {}}
        said, seen = S.import_effects(cfg, e, names=True), S.import_effects(cfg, e)
        S.materialize_import(cfg, e)
        lib = cfg["leaving_soon"]["libraries"]["radarr"]
        self.assertEqual((lib["genres_not_in"], lib["labels_not_in"], lib["keep_tags"]), (["Documentary ", "Music"], ["mine", "gold"], ["Keep"]))
        self.assertEqual((lib["genres_in"], lib["favorites_users"]), (["Drama"], ["u"]))
        self.assertEqual(cfg["leaving_soon"]["libraries"]["sonarr"]["keep_tags"], ["keep", "b"])      # a library new to Leaving Soon
        self.assertEqual((cfg["sweep"]["include_tags"], len(cfg["queue_clean"]["strike_rules"])), (["b"], 2))
        self.assertEqual(cfg["queue_clean"]["ignore"]["categories"], ["tv", "4k"])
        r = "leaving_soon.libraries.radarr."
        self.assertEqual(said, {
            r + "genres_not_in": "added to yours, together: Documentary , Music", r + "labels_not_in": "added to yours, together: mine, gold",
            r + "genres_in": "replaces yours: Horror", r + "keep_tags": "yours has all of it already",
            r + "favorites_users": "replaces: everybody's favorites",
            "leaving_soon.libraries.sonarr.keep_tags": "added to yours, together: keep, b",
            "sweep.include_tags": "replaces yours: a", "queue_clean.strike_rules": "replaces yours: 1 rule",
            "queue_clean.ignore.categories": "added to yours, together: tv, 4k"})                      # batch only fills in: no line
        self.assertEqual(seen, dict(said, **{                                              # for anyone but the owner
            r + "genres_not_in": "added to yours, together: 2 names", r + "labels_not_in": "added to yours, together: 2 names",
            r + "genres_in": "replaces yours: 1 name", "leaving_soon.libraries.sonarr.keep_tags": "added to yours, together: 2 names",
            "sweep.include_tags": "replaces yours: 1 name", "queue_clean.ignore.categories": "added to yours, together: 2 names"}))

    def test_people_are_joined_counted_and_never_named(self):
        """a favorite of one of them keeps a title, so the owner's people stay; and Changes is read by others too"""
        def lib(d):
            return {"leaving_soon": {"libraries": {"radarr": d}}}
        at = "leaving_soon.libraries.radarr.favorites_users"
        for own, new, after, words in ((["ann"], ["Bo", "ANN"], ["ann", "Bo"], "added to yours, together: 2 people"),
                                       (["ann"], ["Ann"], ["ann"], "yours has all of it already"),
                                       ([], ["Bo"], ["Bo"], "replaces: everybody's favorites")):
            cfg, e = lib({"skip_favorites": True, "favorites_users": own}), {"blocks": lib({"favorites_users": new}), "instances": {}}
            self.assertEqual(S.import_effects(cfg, e), {at: words})
            S.materialize_import(cfg, e)
            self.assertEqual(at_path(cfg, at), after)

    def test_what_it_replaces_shows_one_level_up_or_down_too(self):
        def h(name, to, eff):
            return S.import_part_words(name, [{"to": to, "from": "x", "value": 1}], effects=eff)
        self.assertIn("<br><b>Cf score: replaces yours: 5</b><br><b>Cutoff: replaces yours: 9</b>", h("sweep", "sweep.lanes", {
            "sweep.lanes.cf_score": "replaces yours: 5", "sweep.lanes.cutoff": "replaces yours: 9", "sweep.lanes_x": "no", "sweep.batch": "no"}))
        self.assertIn("<b>Replaces yours: 3</b>", h("queue_clean", "queue_clean.strikes.default", {"queue_clean.strikes": "replaces yours: 3"}))
        self.assertNotIn("<b>Batch", h("sweep", "sweep", {"sweep.batch": "replaces yours: 3"}))      # a whole block's line
        many = [{"to": f"sweep.k{i}", "from": "x", "value": i} for i in range(25)] + [{"to": "sweep.lanes", "from": "y", "value": 1}]
        self.assertIn("Cf score: replaces", S.import_part_words("sweep", many, effects={"sweep.lanes.cf_score": "replaces yours: 5"}))

    def test_too_many_clients_together_are_refused_when_staged(self):
        """over 50 names queue cleaning stops, and removes nothing"""
        name = JOINS[4][1]
        for own, ok in ((48, True), (49, False)):
            seed(self.svc, {"queue_clean.ignore_clients": ([f"c{i}" for i in range(own)], None)})
            rec = self.svc.import_preview("decluttarr", tool_bytes(name), {})
            pick = lambda _r=rec: self.svc.stage_import({"id": _r["id"]}, {"block:queue_clean"})      # noqa: E731
            if ok:
                pick()
                self.assertEqual(len(self.pending()["queue_clean"]["ignore_clients"]), 50)
                self.svc._write_pending([])
            else:
                with self.assertRaisesRegex(ValueError, "51 download clients alone, and 50 is the most"):
                    pick()
                self.assertEqual(self.svc.pending_edits(), [])

    def test_two_imports_add_up(self):
        seed(self.svc, {"sweep.exclude_tags": (["mine"], None)})
        for src, name in (("rangarr", "rangarr.yaml"), ("upgradinatorr", "upgradinatorr.conf")):
            rec = self.svc.import_preview(src, tool_bytes(name), {})
            self.svc.stage_import({"id": rec["id"]}, {"block:sweep"})
        self.assertEqual(self.pending()["sweep"]["exclude_tags"], ["mine", "on-hold", "no-upgrade"])
        got = S.staged_import_effects(self.svc, names=True)
        self.assertEqual([v["sweep.exclude_tags"] for v in got.values()], ["added to yours, together: mine, on-hold",
                                                                           "added to yours, together: mine, on-hold, no-upgrade"])
        again = S.import_proposal_effects(self.svc, self.svc.import_last())                  # staged already: not against itself
        self.assertEqual(again["sweep.exclude_tags"], "added to yours, together: mine, on-hold, no-upgrade")
        with mock.patch.object(self.svc, "materialize", side_effect=ValueError("gone")):
            self.assertIn("worked out", S.import_effect_lines(self.svc, self.svc.pending_edits())["import:rangarr"])
            page = S.render_import_tab({"import": rec, "import_libs": {}, "import_effects": None}, "password")
            self.assertIn("worked out", page.replace("&#x27;", "'"))

    def test_by_hand(self):
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(HERE), "arrtool.py"), "--config",
                            os.path.join(os.path.dirname(HERE), "config", "instances.example.json"), "import", "--from", "rangarr",
                            os.path.join(FIX, "rangarr.yaml")], capture_output=True, text=True)
        self.assertIn("add these names to your list, don't replace it", " ".join(r.stdout.split()))


class Http(P3.Http):
    def multipart(self, ck, fields, files):
        b = "----optimizearrtest"
        body = b""
        for k, v in fields.items():
            body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, (fn, data) in files.items():
            body += (f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
        body += f"--{b}--\r\n".encode()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = dict(self.html(ck), **{"Content-Type": f"multipart/form-data; boundary={b}"})
        c.request("POST", S.IMPORT_POST, body=body, headers=h)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status, r.getheader("Location") or ""

    def test_each_tool_through_the_form(self):
        """the file goes in on the page, the page and Changes say what is added to and what is replaced, and the config
        that Apply writes has the owner's names still"""
        self.start()
        ck, first = self.set_password(), slurp(self.svc.config_path)
        for src, name, lists in JOINS:
            with self.subTest(src=src, name=str(name)[:30]):
                self.svc._write_pending([])
                with open(self.svc.config_path, "w") as fh:
                    fh.write(first)
                seed(self.svc, dict(lists, **{"sweep.batch": (77, None), "queue_clean.stall_min_days": (77, None)}))
                code, loc = self.multipart(ck, {"source": src, "movies_section": "Movies", "tv_section": "TV Shows"},
                                           {"file": ("x", tool_bytes(name))})
                self.assertTrue(loc.startswith("/settings?tab=import&msg="), loc)
                page = html.unescape(self.req("GET", "/settings?tab=import", ck)[1].decode())
                rec = self.svc.import_last()
                body = urllib.parse.urlencode([("id", rec["id"])] + [("part", f"block:{b}") for b in rec["result"]["proposal"]["blocks"]])
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
                c.request("POST", S.IMPORT_STAGE_POST, body=body, headers=dict(self.html(ck), **{"Content-Type": "application/x-www-form-urlencoded"}))
                self.assertTrue(c.getresponse().getheader("Location").startswith("/changes?msg="))
                c.close()
                changes = html.unescape(self.req("GET", "/changes", ck)[1].decode())
                pend = json.loads(slurp(os.path.join(self.svc.pending_dir, "instances.json")))
                for path, (own, after) in lists.items():
                    self.assertEqual(at_path(pend, path), after, path)
                    own = ["keep"] if own is None else own
                    if own:
                        line = "ours has all of it already" if len(own) == len(after) else f"dded to yours, together: {', '.join(after)}"
                        self.assertIn(line, page, path)
                        self.assertIn(line, changes, path)
                if at_path(rec["result"]["proposal"]["blocks"], "sweep.batch"):
                    self.assertIn("eplaces yours: 77", page)
                    self.assertIn("eplaces yours: 77", changes)

    def test_upload_and_stage(self):
        self.start()
        ck = self.set_password()
        with open(os.path.join(FIX, "decluttarr.yaml"), "rb") as fh:
            data = fh.read()
        code, loc = self.multipart(ck, {"source": "decluttarr"}, {"file": ("config.yaml", data)})
        self.assertEqual(code, 303)
        self.assertTrue(loc.startswith("/settings?tab=import&msg="), loc)
        rec = self.svc.import_last()
        self.assertEqual(rec["source"], "decluttarr")
        code, body, _ = self.req("GET", "/settings?tab=import", ck)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Stage these", page)
        self.assertNotIn("xxxx", page)
        code, _, h = self.req("POST", S.IMPORT_STAGE_POST, self.html(ck),
                              {"id": rec["id"], "part": "block:queue_clean"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/changes?msg="), h["Location"])
        self.assertIn("instances.json", self.svc.pending_files())
        marker = [ln for ln in data.decode().splitlines() if "xxxx" in ln][0].split(":", 1)[1].strip().encode()
        for root in {self.svc.state_dir, os.path.dirname(self.svc.config_path), self.svc.pending_dir}:
            for d, _, files in os.walk(root):
                for fn in files:
                    with open(os.path.join(d, fn), "rb") as fh:
                        self.assertNotIn(marker, fh.read(), fn)            # the upload is never on disk
        code, loc = self.multipart(ck, {"source": "nope"}, {"file": ("x", b"a: 1")})
        self.assertTrue(loc.startswith("/settings?tab=import&error="), loc)
        code, loc = self.multipart(ck, {"source": "decluttarr"}, {"file": ("x", b"a: [1\n")})
        self.assertTrue(loc.startswith("/settings?tab=import&error="), loc)
        # cross-origin and not logged in: refused
        self.assertEqual(self.req("POST", S.IMPORT_STAGE_POST, {"Accept": "text/html"},
                                  {"id": rec["id"], "part": "block:sweep"})[0], 403)
        # a urlencoded body to the upload: refused
        code, _, h = self.req("POST", S.IMPORT_POST, self.html(ck), {"source": "decluttarr"})
        self.assertTrue(h["Location"].startswith("/settings?tab=import&error="), h["Location"])


if __name__ == "__main__":
    unittest.main()
