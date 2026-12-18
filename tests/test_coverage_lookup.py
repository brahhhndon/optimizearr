"""4K and 1080p coverage: a title the 1080p library holds under another entry (1.0.9 backlog item 8).

The fixture is the owner's live case, trimmed to the fields coverage() reads: binhex-radarr4k has X-Men (2000),
TMDb 36657, with a file. binhex-radarr has that film's 1080p file in the folder "X-Men (2000)", but its entry there
is "X-Men: The Mutant Watch" (2000), TMDb 447399: Radarr matched the folder to the wrong movie. Matched by TMDb id
alone, X-Men was listed as "4K file, no 1080p". The other six titles of that row really have no 1080p copy; Serenity
(2005) shares its name with Serenity (2019), a different film, and must stay listed."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T          # noqa: E402
import service as S          # noqa: E402

M4 = "/data/media/movies4k/"
M = "/data/media/movies/"


def mv(i, title, year, tmdb, imdb, folder, root, has=True):
    return {"id": i, "title": title, "year": year, "tmdbId": tmdb, "imdbId": imdb, "path": root + folder,
            "hasFile": has}


UHD = [mv(104, "Dory's Reef Cam", 2020, 777350, "tt13496400", "Dory's Reef Cam (2020)", M4),
       mv(116, "El Camino: A Breaking Bad Movie", 2019, 559969, "tt9243946",
          "El Camino - A Breaking Bad Movie (2019)", M4),
       mv(144, "Free Solo", 2018, 515042, "tt7775622", "Free Solo (2018)", M4),
       mv(368, "Serenity", 2005, 16320, "tt0379786", "Serenity (2005)", M4),
       mv(796, "South Park: Bigger, Longer & Uncut", 1999, 9473, "tt0158983",
          "South Park - Bigger, Longer & Uncut (1999)", M4),
       mv(521, "The SpongeBob Movie: Sponge on the Run", 2020, 400160, "tt4823776",
          "The SpongeBob Movie - Sponge on the Run (2020)", M4),
       mv(628, "X-Men", 2000, 36657, "tt0120903", "X-Men (2000)", M4),
       mv(700, "Heat", 1995, 949, "tt0113277", "Heat (1995)", M4)]
HD = [mv(8370, "X-Men: The Mutant Watch", 2000, 447399, "tt0262396", "X-Men (2000)", M),
      mv(6476, "Serenity", 2019, 452832, "tt6476140", "Serenity (2019)", M),
      mv(8668, "The SpongeBob Movie: Search for SquarePants", 2025, 991494, "tt23060698",
         "The SpongeBob Movie - Search for SquarePants (2025)", M),
      mv(8369, "X-Men: The Last Stand", 2006, 36668, "tt0376994", "X-Men - The Last Stand (2006)", M),
      mv(1, "Heat", 1995, 949, "tt0113277", "Heat (1995)", M)]
SIX = ["Dory's Reef Cam (2020)", "El Camino: A Breaking Bad Movie (2019)", "Free Solo (2018)", "Serenity (2005)",
       "South Park: Bigger, Longer & Uncut (1999)", "The SpongeBob Movie: Sponge on the Run (2020)"]


class LiveCase(unittest.TestCase):
    def test_x_men_is_not_no_1080p(self):
        c = T.coverage("radarr", UHD, HD)
        self.assertNotIn("X-Men (2000)", c["only_4k_titles"])
        self.assertEqual(c["only_4k_titles"], SIX)
        self.assertEqual(c["only_4k"], 6)

    def test_x_men_is_listed_with_the_other_entry(self):
        c = T.coverage("radarr", UHD, HD)
        self.assertEqual(c["elsewhere"], 1)
        e = c["elsewhere_titles"][0]
        self.assertEqual((e["uhd_title"], e["uhd_id"], e["uhd_key"], e["hd_title"], e["hd_id"], e["hd_key"]),
                         ("X-Men (2000)", 628, 36657, "X-Men: The Mutant Watch (2000)", 8370, 447399))
        self.assertEqual(e["how"], "TMDb 36657: none; IMDb: none; folder: X-Men: The Mutant Watch (2000), TMDb 447399")
        # the Mutant Watch entry is the same pair seen from the 1080p side: not a "1080p file, no 4K" title either
        self.assertNotIn("X-Men: The Mutant Watch (2000)", c["only_hd_titles"])

    def test_each_title_says_how_it_was_looked_up(self):
        c = T.coverage("radarr", UHD, HD)
        look = dict(zip(c["only_4k_titles"], c["only_4k_lookup"]))
        self.assertEqual(look["Free Solo (2018)"], "TMDb 515042: none; IMDb: none; folder: none; title and year: none")
        # a different film with the same name and another year is not a match
        self.assertEqual(look["Serenity (2005)"], "TMDb 16320: none; IMDb: none; folder: none; title and year: none")
        self.assertEqual(len(c["only_hd_lookup"]), len(c["only_hd_titles"]))
        self.assertEqual(c["matched_by"], "TMDb")


class Steps(unittest.TestCase):
    def test_same_id_without_a_file_says_so(self):
        c = T.coverage("radarr", [mv(1, "A", 2001, 5, "tt1", "A (2001)", M4)],
                       [mv(2, "A", 2001, 5, "tt1", "A (2001)", M, has=False)])
        self.assertEqual(c["only_4k_lookup"], ["TMDb 5: A (2001), no file; IMDb: none; folder: none; "
                                               "title and year: none"])

    def test_imdb_and_title_steps(self):
        u = [mv(1, "A", 2001, 5, "tt1", "A (2001)", M4), mv(3, "B: Cut", 2002, 6, "", "B (2002)", M4)]
        h = [mv(2, "A", 2001, 50, "tt1", "A Film (2001)", M), mv(4, "B Cut", 2002, 60, "", "B Cut (2002)", M)]
        c = T.coverage("radarr", u, h)
        self.assertEqual(c["only_4k"], 0)
        self.assertEqual([e["how"] for e in c["elsewhere_titles"]],
                         ["TMDb 5: none; IMDb: A (2001), TMDb 50",
                          "TMDb 6: none; folder: none; title and year: B Cut (2002), TMDb 60"])

    def test_sonarr_folder(self):
        u = [{"id": 1, "title": "Show", "year": 2010, "tvdbId": 7, "path": "/tv4k/Show",
              "statistics": {"episodeFileCount": 3}}]
        h = [{"id": 9, "title": "Show (UK)", "year": 2011, "tvdbId": 8, "path": "/tv/Show",
              "statistics": {"episodeFileCount": 1}}]
        c = T.coverage("sonarr", u, h)
        self.assertEqual((c["only_4k"], c["only_hd"], c["elsewhere"], c["matched_by"]), (0, 0, 1, "TVDb"))


class Page(unittest.TestCase):
    def test_row_shows_lookup_and_elsewhere(self):
        c = dict(T.coverage("radarr", UHD, HD), uhd="binhex-radarr4k", hd="binhex-radarr", app="radarr")
        h = S.render_coverage({"coverage": [c]})
        self.assertIn("Looked up in binhex-radarr by TMDb id, then IMDb id, folder name, title and year.", h)
        self.assertIn("X-Men (2000)", h)
        self.assertIn("X-Men: The Mutant Watch (2000)", h)
        # titles no way found: said once, then their names only (no "none; none; none; none" under each)
        self.assertIn("<p class=mut>Not found by TMDb id, IMDb id, folder name, or title and year:</p>", h)
        self.assertIn("<li>Free Solo (2018)</li>", h)
        self.assertNotIn("none; IMDb: none", h)
        # Found by: one way a line
        self.assertIn("<span class='mut ln'>Found by:</span><span class='mut ln'>TMDb 36657: none</span>", h)

    def test_a_title_found_one_way_shows_each_way(self):
        c = {"only_4k_titles": ["A (2000)", "B (2001)"], "app": "radarr",
             "only_4k_lookup": ["TMDb 1: none; IMDb: none; folder: none; title and year: none",
                                "TMDb 2: none; IMDb: tt9; folder: none; title and year: none"]}
        h = S.coverage_lookup_html(c, "4k", "radarr", 12)
        self.assertIn("<li>A (2000)</li>", h)
        self.assertIn("<li><span class=ln>B (2001)</span><span class='mut ln'>TMDb 2: none</span>"
                      "<span class='mut ln'>IMDb: tt9</span>", h)

    def test_no_titles_no_fold(self):
        c = dict(T.coverage("radarr", [], HD), uhd="binhex-radarr4k", hd="binhex-radarr", app="radarr")
        self.assertEqual(S.coverage_lookup_html(c, "4k", "binhex-radarr", 12), "")
        self.assertIn("Looked up in binhex-radarr4k", S.coverage_lookup_html(c, "hd", "binhex-radarr4k", 8))

    def test_old_report_without_lookup(self):
        h = S.render_coverage({"coverage": [{"uhd": "radarr-4k", "hd": "radarr", "only_4k": 1,
                                             "only_4k_titles": ["A"], "only_hd": 0}]})
        self.assertIn("Matched by TMDb (movies) or TVDb (series) id.", h)
        self.assertNotIn("Looked up in", h)


if __name__ == "__main__":
    unittest.main()
