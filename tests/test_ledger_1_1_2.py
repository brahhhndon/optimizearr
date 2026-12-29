"""1.1.2 (67-71): the upgrade ledger and To fix's Replaced with worse rows.

68: a drop under the profile's upgrade gap is no "Replaced with worse"; 69: a later import that put a downgrade right
clears it; 70: the new copy is scored as the file it became (file name and size), and the grab's own score is kept."""
import datetime, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")


def stamp(minutes):
    t = datetime.datetime.utcnow() - datetime.timedelta(days=3) + datetime.timedelta(minutes=minutes)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Cli:
    """an arr that answers history by event type and its quality profiles; nothing else"""
    def __init__(self, hist, profiles=None):
        self.hist, self.profiles, self.paths = hist, profiles, []

    def get(self, path):
        self.paths.append(path)
        if path.startswith("/qualityprofile"):
            if self.profiles is None:
                raise RuntimeError("not read")
            return self.profiles
        t = re.search(r"eventType=(\w+)", path).group(1)
        return [h for h in self.hist if h["eventType"] == t]


def ev(kind, minute, title, score=None, reason=None, mid=1, **kw):
    r = {"id": hash((kind, minute, title)) & 0xffffff, "eventType": kind, "movieId": mid, "date": stamp(minute),
         "sourceTitle": title, "movie": {"id": mid, "title": "Oak Tree", "qualityProfileId": 4}}
    if score is not None:
        r["customFormatScore"], r["customFormats"] = score, []
    if reason:
        r["data"] = {"reason": reason}
    r.update(kw)
    return r


def chain(*scores):
    """imports with the arr's own scores, each replacing the one before (its delete record carries the old score);
    the first score is the file the window starts with (only its delete record)"""
    h = []
    for i, sc in enumerate(scores):
        if i:
            h.append(ev("movieFileDeleted", i * 10 - 1, f"Oak.Tree.{i - 1}.mkv", scores[i - 1], "Upgrade"))
            h.append(ev("downloadFolderImported", i * 10, f"Oak.Tree.2020.1080p.x265-G{i}", sc))
    return h


class Ledger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def ledger(self, cli, inst="radarr-4k"):
        # radarr-4k is Read only: the arr's own scores only (no tool scorer), the gap from its live profile
        return T.upgrade_ledger(self.model, inst, cli, "radarr", 30)

    def test_drop_under_the_gap_is_not_worse(self):
        rows, items = self.ledger(Cli(chain(1035, 1000), [{"id": 4, "minUpgradeFormatScore": 100}]))
        self.assertEqual(rows[-1]["change"], "down")
        self.assertTrue(rows[-1].get("small_drop"))
        self.assertEqual(items, [])
        # the same drop over a smaller gap is listed
        rows, items = self.ledger(Cli(chain(1035, 1000), [{"id": 4, "minUpgradeFormatScore": 10}]))
        self.assertEqual([it["flags"] for it in items], [["score went down"]])

    def test_gap_defaults_to_100_when_the_profile_cant_be_read(self):
        _, items = self.ledger(Cli(chain(1099, 1000)))
        self.assertEqual(items, [])
        _, items = self.ledger(Cli(chain(1100, 1000)))
        self.assertEqual(len(items), 1)

    def test_later_import_that_fixed_it_clears_the_row(self):
        gaps = [{"id": 4, "minUpgradeFormatScore": 1}]
        _, items = self.ledger(Cli(chain(1400, -8595, 1405), gaps))
        self.assertEqual(items, [])
        # a later import that is better than the downgrade but still under the original keeps the row
        _, items = self.ledger(Cli(chain(1400, -8595, 900), gaps))
        self.assertEqual([it["flags"] for it in items], [["score went down"]])
        self.assertTrue(T.chain_fixed([{"change": "up", "score": 1, "old_score": 0},
                                       {"change": "down", "score": 0, "old_score": 500},
                                       {"change": "same", "score": 500, "old_score": 500}]))
        self.assertFalse(T.chain_fixed([{"change": "down", "score": 0, "old_score": 500}]))

    def test_grab_score_is_kept_beside_todays(self):
        h = chain(500, 1000, 2000)
        h[-1]["downloadId"] = "ABC"
        h.append(ev("grabbed", 15, "Oak.Tree.2020.1080p.x265-G2", 70, downloadId="ABC"))
        rows, _ = self.ledger(Cli(h, []))
        self.assertEqual(rows[-1]["grab_score"], 70)
        self.assertNotIn("grab_score", rows[0])
        self.assertEqual(len(rows), 2, "a grab is no import")

    def test_what_asked_for_the_release_is_kept(self):
        h = chain(500, 1000, 2000)
        h[-1]["downloadId"], h[1]["downloadId"] = "ABC", "DEF"
        h += [ev("grabbed", 15, "Oak.Tree.2020.1080p.x265-G2", downloadId="ABC", data={"releaseSource": "Rss"}),
              ev("grabbed", 5, "Oak.Tree.2020.1080p.x265-G1", 70, downloadId="DEF", data={"releaseSource": "Unknown"})]
        rows, _ = self.ledger(Cli(h, []))
        self.assertEqual(([r.get("source") for r in rows], rows[0]["grab_score"]), ([None, "Rss"], 70))

    def test_new_copy_scored_as_the_file_it_became(self):
        """a Managed library with no arr score: the new copy goes through evaluate with its file name and size"""
        seen = []
        real = T.evaluate

        def spy(cfs, t, app, filename=None, **kw):
            seen.append((t, filename, kw.get("size_gib")))
            return real(cfs, t, app, filename=filename, **kw)
        h = [ev("downloadFolderImported", 0, "The.Isolate.Thief.2015.1080p.AMZN.WEB-DL.DDP5.1.H.264-THD",
                data={"size": int(6.44 * 1024 ** 3),
                      "importedPath": "/movies/The Isolate Thief (2015)/The Isolate Thief (2015) "
                                      "[WEBDL-1080p][EAC3 5.1][h264]-THD.mkv"})]
        with mock.patch.object(T, "evaluate", spy):
            rows, _ = T.upgrade_ledger(self.model, "radarr", Cli(h, []), "radarr", 30)
        self.assertEqual(rows[0]["by"], "tool")
        t, fn, gib = seen[-1]
        self.assertEqual(fn, "The Isolate Thief (2015) [WEBDL-1080p][EAC3 5.1][h264]-THD.mkv")
        self.assertAlmostEqual(gib, 6.44, places=2)
        # no path recorded: the release title stands in as a file name
        self.assertEqual(T._imported_name({}, "Rel-GRP"), "Rel-GRP.mkv")


if __name__ == "__main__":
    unittest.main()
