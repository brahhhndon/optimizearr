"""1.0.7: once the date fix's library list is saved, a library an arr feeds that isn't ticked is offered on the media
server's card and as a To fix row ("fed by … but not ticked: add it?"), never ticked for the owner. Made-up names."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

KNOWN = {"libs": [{"title": "Films", "type": "movie", "key": "1", "feeds": ["radarr"]},
                  {"title": "Shows", "type": "show", "key": "2", "feeds": ["sonarr"]},
                  {"title": "Home videos", "type": "movie", "key": "3", "feeds": []}], "feeds_known": True}


class Unticked(unittest.TestCase):
    def test_only_after_a_list_is_saved(self):
        self.assertEqual(S.datefix_unticked({"plex": {"url": "u"}}, {"plex": KNOWN}), [])
        self.assertEqual(S.datefix_unticked({"plex": {"url": "u", "sections": ["Films"]}}, {"plex": KNOWN}),
                         [("plex", "Shows", ["sonarr"])])
        self.assertEqual(S.datefix_unticked({"plex": {"url": "u", "sections": ["films", "2"]}}, {"plex": KNOWN}), [])
        self.assertEqual(S.datefix_unticked({"plex": {"url": "u", "sections": ["Films"]}},
                                            {"plex": dict(KNOWN, feeds_known=False)}), [])

    def test_card_offers_it_unticked(self):
        h = S.ms_libraries_html("plex", {"url": "u", "sections": ["Films"]}, KNOWN, {}, {})
        self.assertIn("Shows is fed by sonarr but not ticked: add it?", h)
        self.assertIn("value='Shows'>", h)                 # its box, not checked
        self.assertNotIn("value='Shows' checked", h)
        self.assertIn("value='Films' checked", h)


class FixRow(C.ServiceBase):
    def test_to_fix_suggests_it(self):
        self.cfg["plex"] = {"url": "http://192.0.2.6:32400", "token_env": "PLEX_TOKEN", "sections": ["Films"]}
        svc = self.service()
        os.makedirs(svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(svc.state_dir, "plex-check.json"), {
            "at": "2026-12-15T03:00:00",
            "sections": [{"key": "1", "title": "Films", "type": "movie", "roots": ["/data/media/movies"]},
                         {"key": "2", "title": "Shows", "type": "show", "roots": ["/data/media/tv"]}],
            "instances": {"radarr": {"roots": ["/data/media/movies"]}, "sonarr": {"roots": ["/data/media/tv"]}}})
        rows = [x for x in svc.fix_items() if "datefix-unticked" in x["id"]]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["what"], "Shows is fed by sonarr but not ticked for Plex's date fix")
        self.assertEqual(rows[0]["area"], "plex")
        self.assertIn("#int-plex-libs", rows[0]["link"])


if __name__ == "__main__":
    unittest.main()
