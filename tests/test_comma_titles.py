"""1.0.10: a plan note's names are listed one a line exactly as arrtool wrote them (quoted), so a title or format with a
comma in its name ("Love, Death & Robots") is never split across two lines. An older plan's unquoted titles can't be
told apart, so that note stays one line. Offline."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402

GONE = ("3 overlay titles not found live (deleted or renamed): 'Love, Death & Robots', \"It's Always Sunny, Again\", "
        "'Crazy, Stupid, Love (2011)'")
SUPPRESSED = ("OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles, so no title leaves "
              "Efficient/Keep this run. Fix overlay.json (or run overlay-pin) and re-plan.")


def lis(h):
    import re
    return [S.html.unescape(x) for x in re.findall(r"<li>(.*?)</li>", h)]


class CommaTitles(unittest.TestCase):
    def test_repr_names_keeps_commas_and_quotes(self):
        self.assertEqual(S.repr_names("'Love, Death & Robots', \"It's Always Sunny\", 'B' ..."),
                         (["Love, Death & Robots", "It's Always Sunny", "B"], True))
        self.assertEqual(S.repr_names("A Film (1999), B Film (1965)"), (None, False))
        self.assertEqual(S.repr_names("'unclosed, b"), (None, False))

    def test_held_titles_with_commas_stay_whole(self):
        (kind, t), = [x for x in S.plan_note_items([GONE, SUPPRESSED]) if x[0] == "held"]
        h = S.plan_note_html(t)
        self.assertEqual(lis(h), ["Love, Death & Robots", "It's Always Sunny, Again", "Crazy, Stupid, Love (2011)"])
        self.assertIn("Until that is fixed", h)

    def test_cut_list_says_and_more(self):
        many = ", ".join(repr(f"T{i}, part {i}") for i in range(8)) + " ..."
        (_, t), = [x for x in S.plan_note_items([f"9 overlay titles not found live (deleted or renamed): {many}",
                                                 SUPPRESSED]) if x[0] == "held"]
        got = lis(S.plan_note_html(t))
        self.assertEqual(got[:8], [f"T{i}, part {i}" for i in range(8)])
        self.assertEqual(got[-1], "and more")

    def test_an_older_plans_unquoted_titles_stay_one_line(self):
        old = "3 overlay titles not found live (deleted or renamed): Love, Death & Robots, B Film (1965), C"
        (_, t), = [x for x in S.plan_note_items([old, SUPPRESSED]) if x[0] == "held"]
        h = S.plan_note_html(t)
        self.assertEqual(lis(h), [])
        self.assertIn("Love, Death &amp; Robots, B Film (1965), C", h)

    def test_format_names_with_commas_stay_whole(self):
        items = S.plan_note_items([
            "not deleted (decisions.delete_unmanaged_formats is off): 3 format(s) the tool doesn't use: "
            "'HDR, mine', 'Old One', 'x, y, z'",
            "kept (keep_formats): 'A, b', 'C', 'D'"])
        self.assertEqual(lis(S.plan_note_html(items[0][1])), ["HDR, mine", "Old One", "x, y, z"])
        self.assertEqual(lis(S.plan_note_html(items[1][1])), ["A, b", "C", "D"])

    def test_a_sentence_with_commas_stays_a_sentence(self):
        """1.1.10: the remux warning and an update's held note were cut into bullets at every comma"""
        for x in ("!! 'HD' allows Remux-1080p: for a title it still looks for, a remux wins over every x265 and x264 encode, and "
                  "no encode replaces it later. For small files, open Radarr, then Settings, and turn it off",
                  "rollout round 1 of 2: held until round 2: 69 format changes, 1 profile change, 2 other changes. Apply, then plan again"):
            (_, t), = S.plan_note_items([x])
            h = S.plan_note_html(t)
            self.assertEqual(lis(h), [], h)
            self.assertIn(", ", h)
        # a list of quoted names is still a list, one a line
        self.assertEqual(lis(S.plan_note_html("3 release profile(s) left as they are: ['A, b', 'C', 'D'].")), ["A, b", "C", "D"])

    def test_arrtool_quotes_the_titles_it_could_not_find(self):
        src = _testenv.arrtool_source()
        self.assertIn("', '.join(repr(t) for t in unresolved[:8])", src)


if __name__ == "__main__":
    unittest.main()
