"""Group 3 small reports: anime-looking Sonarr series set to Standard, the 4K / 1080p pairing report,
queue_clean.extra_malware_patterns (local regexes, never fetched) and opt-in Discord embeds. Read-only. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402


class Cli:
    def __init__(self, d):
        self.d = d

    def get(self, path):
        return self.d[path]


def prof(pid, *res):
    return {"id": pid, "items": [{"quality": {"resolution": r}, "allowed": True} for r in res] +
            [{"quality": {"resolution": 2160}, "allowed": False}]}


class Anime(unittest.TestCase):
    def test_flags_genre_and_tag(self):
        cli = Cli({"/tag": [{"id": 1, "label": "anime"}, {"id": 2, "label": "animated-kids"}],
                   "/series": [{"id": 1, "title": "Show A", "genres": ["Anime", "Action"], "seriesType": "standard"},
                               {"id": 2, "title": "Show B", "tags": [1], "seriesType": "daily"},
                               {"id": 3, "title": "Show C", "genres": ["Anime"], "seriesType": "anime"},
                               {"id": 4, "title": "Show D", "tags": [2], "seriesType": "standard"},
                               {"id": 5, "title": "Show E", "genres": ["Animation"]}]})
        got = T.anime_type_check(cli)
        self.assertEqual([(x["title"], x["why"]) for x in got], [("Show A", "genre Anime"), ("Show B", "tag anime")])


class Pairs(unittest.TestCase):
    def test_pairs_by_uhd_flag(self):
        m = type("M", (), {})()
        m.c = {"instances": {"radarr": {"app": "radarr"}, "radarr-4k": {"app": "radarr", "uhd": True},
                             "sonarr": {"app": "sonarr"}, "sonarr-anime": {"app": "sonarr"},
                             "sonarr-4k": {"app": "sonarr", "uhd": True}}}
        pairs, notes = T.uhd_pairs(m)
        self.assertEqual(pairs, [("radarr-4k", "radarr")])
        self.assertIn("none marked primary", notes[0])
        m.c["instances"]["sonarr"]["primary"] = True
        self.assertIn(("sonarr-4k", "sonarr"), T.uhd_pairs(m)[0])

    def test_a_4k_library_is_known_by_its_name_or_pack(self):
        m = type("M", (), {})()
        m.c = {"instances": {"radarr": {"app": "radarr"}, "radarr4k": {"app": "radarr"},
                             "films": {"app": "sonarr", "pack": "uhd"}}}
        pairs, notes = T.uhd_pairs(m)
        self.assertEqual(pairs, [("radarr4k", "radarr")])
        self.assertEqual(notes, ["films: no 1080p sonarr library to compare it with"])

    def test_report(self):
        uhd = Cli({"/qualityprofile": [prof(1, 2160, 1080), prof(2, 1080)],
                   "/movie": [{"tmdbId": 1, "title": "Both", "qualityProfileId": 1},
                              {"tmdbId": 2, "title": "Wrong 4K", "qualityProfileId": 2},
                              {"tmdbId": 3, "title": "4K only", "qualityProfileId": 1}]})
        hd = Cli({"/qualityprofile": [prof(7, 1080, 720), prof(8, 2160)],
                  "/movie": [{"tmdbId": 1, "title": "Both", "qualityProfileId": 8},
                             {"tmdbId": 2, "title": "Wrong 4K", "qualityProfileId": 7},
                             {"tmdbId": 4, "title": "HD only", "qualityProfileId": 7}]})
        r = T.pair_report(uhd, hd, "radarr")
        self.assertEqual([x["title"] for x in r["uhd_only"]], ["4K only"])
        self.assertEqual([x["title"] for x in r["hd_only"]], ["HD only"])
        why = {x["title"]: x["why"] for x in r["profile"]}
        self.assertIn("allows 2160p", why["Both"])
        self.assertIn("stops at 1080p", why["Wrong 4K"])
        self.assertEqual(r["counts"]["both"], 2)

    def test_grouped_qualities(self):
        p = {"items": [{"allowed": True, "items": [{"quality": {"resolution": 2160}, "allowed": False}]}]}
        self.assertEqual(T._profile_top_res(p), 2160)
        self.assertEqual(T._profile_top_res({}), 0)


class PageRows(SC.Page):
    def test_setup_rows_escaped(self):
        self.start()
        svc = self.svc
        os.makedirs(svc.state_dir, exist_ok=True)
        rep = {"instances": {"sonarr": {"app": "sonarr", "unused_tags": [], "lists": [], "notes": [],
                                        "anime_type": [{"id": 1, "title": "Show <b>", "type": "standard",
                                                        "why": "genre Anime"}]}},
               "pairs": [{"uhd": "radarr-4k", "hd": "radarr", "app": "radarr",
                          "counts": {"both": 2, "uhd_only": 1, "hd_only": 0, "profile": 1},
                          "uhd_only": [{"title": "4K only"}], "hd_only": [],
                          "profile": [{"title": "Both", "why": "the 1080p library's profile allows 2160p"}]}]}
        I.wjson(os.path.join(svc.state_dir, T.HYGIENE_REPORT), rep)
        items = {i["id"]: i for i in svc.fix_items() if i["area"] == "setup"}
        self.assertEqual(set(items), {"setup:sonarr:anime-type", "setup:radarr-4k:pair:radarr:profile",
                                      "setup:radarr-4k:pair:radarr:uhd_only"})
        self.assertEqual(S.FIX_TAB_OF["setup"], "suggestions")
        self.assertIn("hygiene-audit", [k for k, v in S.FIX_SOURCES.items() if "setup" in v])
        code, body, _ = self.req("GET", "/fix?area=setup", self.html())
        self.assertEqual(code, 200)
        self.assertIn("Library setup", body.decode())
        self.assertNotIn("Show <b>", body.decode())                      # escaped


class ExtraMalware(unittest.TestCase):
    def test_validated(self):
        self.assertEqual(T.extra_malware_errors([r".*\.scr", r"setup[0-9]*\.exe"]), [])
        self.assertTrue(T.extra_malware_errors("x"))
        self.assertTrue(T.extra_malware_errors(["("]))
        self.assertTrue(T.extra_malware_errors(["a" * 201]))
        self.assertTrue(T.extra_malware_errors(["x"] * (T.EXTRA_MALWARE_MAX + 1)))

    def test_whole_name_match(self):
        g = T.malware_patterns() + T.extra_malware_rx([r"free.*\.mkv"])
        self.assertEqual(T.malware_pattern_hit("Movie/FREE-codec.mkv", g), r"re:free.*\.mkv")
        self.assertEqual(T.malware_pattern_hit("Movie/free.mkv.txt", g), "")         # \Z: the whole name
        self.assertEqual(T.malware_pattern_hit("Movie/Movie.2020.mkv.lnk", g), "*.lnk")

    def test_in_settings(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["queue_clean"] = dict(m.c.get("queue_clean") or {}, extra_malware_patterns=[r"bad\.mkv"])
        globs = T.queue_clean_settings(m)["malware_globs"]
        self.assertEqual(T.malware_pattern_hit("x/BAD.mkv", globs), r"re:bad\.mkv")
        self.assertEqual(T.malware_pattern_hit("x/bad.mkv", T.content_rules(m)["malware_globs"]), r"re:bad\.mkv")
        m.c["queue_clean"]["extra_malware_patterns"] = ["("]
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(m)
        r = T.classify_download(m, "radarr", [{"title": "x", "statusMessages": [{"title": "x/bad.mkv"}]}],
                                dict(T.queue_clean_settings(type("M", (), {"c": {}, "data_path": m.data_path})()),
                                     malware_globs=T.extra_malware_rx([r"bad\.mkv"])))
        self.assertEqual(r[0], "malware")
        self.assertIn("queue_clean.extra_malware_patterns", r[1])


class DiscordEmbeds(unittest.TestCase):
    def body(self, t, **kw):
        req = S.target_request(t, "https://discord.invalid/x", "New group [x](http://e)", "release *a* @everyone",
                               kw.get("level", "high"), base_url=kw.get("base"))
        return json.loads(req.data)

    def test_off_by_default(self):
        d = self.body({"type": "discord"})
        self.assertIn("content", d)
        self.assertEqual(d["flags"], 4)

    def test_embed(self):
        d = self.body({"type": "discord", "embeds": True}, base="https://opt.example/")
        e = d["embeds"][0]
        self.assertEqual(d["allowed_mentions"], {"parse": []})
        self.assertNotIn("content", d)
        self.assertEqual(e["color"], S.DISCORD_COLOR["high"])
        self.assertEqual(e["url"], "https://opt.example/")
        self.assertIn(r"\*a\*", e["description"])
        for k in ("thumbnail", "image", "author", "footer"):
            self.assertNotIn(k, e)                     # nothing for Discord to fetch
        self.assertNotIn("url", self.body({"type": "discord", "embeds": True})["embeds"][0])
        self.assertEqual(self.body({"type": "discord", "embeds": True}, level="resolved")["embeds"][0]["color"],
                         S.DISCORD_COLOR["resolved"])


if __name__ == "__main__":
    unittest.main()
