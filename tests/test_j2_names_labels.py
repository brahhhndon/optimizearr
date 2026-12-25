"""Names, headers, labels and empty states (round 18, package J2): a job is named by its label where a person reads
it; headers say their unit; a screen reader hears the job's name; an empty list says why and what fills it.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

SRC = _testenv.service_source()


def visible(h):
    """the text a person reads: no tags, and nothing inside <code>, <pre>, <script> or <style>"""
    h = re.sub(r"(?is)<(script|style|pre|code)\b.*?</\1>", " ", h)
    return re.sub(r"(?s)<[^>]*>", " ", h)


# ids that are also plain words, and ids that only appear dotted (service.jobs.x, fleet.pairs) or in a path
PLAIN_WORDS = {"backup", "audit", "verify", "sweep", "drift", "fleet", "scorecard"}
JOB_IDS = [j for j in S.JOB_ORDER if j not in PLAIN_WORDS]
ID_RX = re.compile(r"(?<![\w./-])(" + "|".join(re.escape(j) for j in sorted(JOB_IDS, key=len, reverse=True))
                   + r")(?![\w./-])")


def bare_ids(h):
    t = visible(h)
    return [t[max(0, m.start() - 30):m.end() + 30] for m in ID_RX.finditer(t)]


class Schedule(unittest.TestCase):
    VIEW = {"jobs": {"fleet": {}, "verify": {}, "mover-pause": {}, "plex-addedat": {"enabled": True},
                     "hdr-audit": {"every_hours": 6}}, "instances": {}, "modes": {}, "ladders": []}

    def html(self):
        return S.render_settings([], True, tab="schedule", view=self.VIEW)

    def test_the_time_controls_are_announced_by_the_job_name(self):
        h = self.html()
        for n in ("fleet", "verify", "plex-addedat", "hdr-audit"):
            name = S.job_label(n)[0]
            for what in ("time of day", "day of the week", "how long between runs", "hours or minutes",
                         "cron line"):
                self.assertIn(f"aria-label='{name}: {what}'", h, (n, what))
            self.assertNotIn(f"aria-label='{n} time'", h)
            self.assertNotIn(f"aria-label='{n} day'", h)
            self.assertNotIn(f"aria-label='{n} hours'", h)

    def test_the_id_is_on_hover_not_a_name(self):
        h = self.html()
        # the config key is on hover, out of the row's sentence (7.2)
        self.assertIn("title='Config file: service.jobs.fleet'", h)
        self.assertNotRegex(h, r"<code(?: class=jkey)?>service\.jobs\.fleet</code>")
        self.assertEqual(bare_ids(h), [])

    def test_the_pause_jobs_keep_their_keys_in_a_fold(self):
        h = self.html()
        self.assertIn("It needs: (1) a torrent client with its buttons on", h)
        self.assertIn("<summary>Config file keys</summary>", h)
        self.assertNotIn("in the config file, qbit_writes", h)


class Headers(unittest.TestCase):
    def test_matrix_columns_have_no_abbreviation_without_a_unit_word(self):
        for k, lab in S.MATRIX_COLS:
            self.assertIsNone(re.search(r"\bmin\b", lab), lab)
            self.assertNotIn("free MB", lab)
            self.assertNotIn("bin days", lab)
            if "MB" in lab:
                self.assertIn("space", lab)

    def test_no_table_header_is_a_file_name(self):
        for h in (S._qs_rows([], {}), S.render_indexers({}, {}) if hasattr(S, "render_indexers") else ""):
            for th in re.findall(r"<th[^>]*>(.*?)</th>", h, re.S):
                self.assertNotRegex(th, r"\.json\b")
        # the column shows when the config sets a size (2.F18: otherwise said once above the table)
        self.assertIn("Your config", S._qs_rows([], {"WEBDL-1080p": {"min": 5}}))

    def test_quality_sizes_say_their_unit_once_and_in_decimal_gb(self):
        h = S._qs_rows([{"quality": "WEBDL-1080p", "min": 50, "preferred": 100, "max": 200}], {})
        self.assertIn("Min (MB/min)", h)               # the unit in the header; the sentence is on the fold above
        self.assertIn("(3.0 GB per hour)", h)          # 50 MB/min = 3 GB an hour, decimal

    def test_file_sizes_are_decimal_words(self):
        self.assertEqual(S._size(1500), "1.5 KB")
        self.assertEqual(S._size(2500000), "2.5 MB")
        self.assertNotIn("MiB", S._size(5 * 1048576))

    def test_indexer_flags_are_words(self):
        h = S.indexer_flags_html(["SLOW", "ZERO-YIELD", "FAILING", "DISABLED"])
        for w in ("slow", "nothing grabbed", "failing", "backed off by Prowlarr"):
            self.assertIn(f">{w}</b>", h)
        self.assertNotIn("ZERO-YIELD", h)

    def test_action_columns_have_a_screen_reader_header(self):
        h = S.render_settings([], True, tab="schedule", view=Schedule.VIEW)
        self.assertNotIn("<th></th>", h)
        self.assertNotIn("<th></th>", S._qs_rows([], {}))


class Words(unittest.TestCase):
    def test_every_hours_in_words(self):
        self.assertEqual(S.every_hours_words(6), "every 6 hours")
        self.assertEqual(S.every_hours_words(1), "every hour")
        self.assertEqual(S.every_hours_words(0.25), "every 15 minutes")       # 6.20

    def test_queue_cleaning_labels_name_a_strike(self):
        v = {"jobs": {}, "instances": {}, "modes": {}, "ladders": [], "blocks": {"queue_clean": {}}}
        h = S.render_settings([], True, tab="rules", view=v)
        self.assertIn(">Strikes <input name='strikes'", h)                     # short label, help under it (6.17)
        self.assertIn("A stuck download gets one strike each run it is seen stuck", h)
        self.assertNotIn("Runs a stuck download must be seen in", h)

    def test_library_type_words_do_not_leak_the_config_value(self):
        src = SRC
        for old in ("is added Read only (protect)", "(not protected, and the variant is in its features)",
                    "'archived instance'"):
            self.assertNotIn(old, src)


class Empties(unittest.TestCase):
    def test_no_library_says_where_to_add_one(self):
        src = SRC
        self.assertNotIn("The config lists none.", src)
        self.assertEqual(src.count("Add one on <a href='/settings?tab=libraries'>Settings → Libraries</a>, or run "
                                   "the <a href='/wizard'>setup wizard</a>."), 2)

    def test_the_mis_scored_report_is_named_as_the_page_is(self):
        src = SRC
        self.assertNotIn('"No mismatch report yet"', src)
        self.assertIn("No mis-scored files report yet", src)

    def test_job_ids_are_not_headings(self):
        src = SRC
        for old in ("Last plex-addedat run", "Last media-addedat run", "Library check (media-check)",
                    "No plex-addedat journal", "No media-addedat journal", "No leaving-soon journal",
                    "<h2>Detect deletions"):
            self.assertNotIn(old, src)


class RemoveSaysWhat(unittest.TestCase):
    def test_every_remove_button_names_what_it_removes(self):
        """1.1.10: a screen reader heard "Remove…, Remove…, Remove…" on Settings"""
        import ast, glob
        seen = 0
        for path in glob.glob(os.path.join(os.path.dirname(S.__file__), "service_parts", "*.py")):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for c in ast.walk(tree):
                if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "post_form" and any(
                        isinstance(a, ast.Constant) and a.value == "Remove…" for a in c.args):
                    seen += 1
                    self.assertIn("aria", [k.arg for k in c.keywords], f"{os.path.basename(path)}:{c.lineno}")
        self.assertGreater(seen, 5)


if __name__ == "__main__":
    unittest.main()
