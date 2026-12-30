"""Every command the page's buttons send (1.3.0, I7-5): each is either a row of WRITE_TABLE or a row of BY_HAND below, never
neither, and the lists that say how a command behaves agree with that row: confirm, danger, undo and what is checked again.
A new command without a row fails here, so nobody adds one and forgets a list. Offline.
Run: python3 -m unittest tests.test_page_commands -v"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

T = S.arrtool

# confirm: "press" (one click, no confirm page), "confirm" (a confirm page first), "red" (a red confirm, no fixed tick box) or
#   "tick" (a danger confirm: red, with a tick box the server asks for too).
# undo: the page command that takes it back; "undo" for a run's own Undo (QBIT_UNDOABLE); "app" where the owner takes it
#   back in the app itself; "bin" where only the app's Recycle Bin can; "self" for a command that is itself an undo; "none"
#   where nothing takes it back; "" where it changes nothing that needs one.
# again: the checks that run again after it; () where none does, and RECHECK_ACTS then says why.
BY_HAND = {
    # command:                 (confirm,   undo,              again)
    "search":                  ("press",   "none",            ()),
    "episode-search":          ("press",   "none",            ()),
    "refresh":                 ("press",   "",                ()),
    "releases":                ("press",   "",                ()),
    "episode-releases":        ("press",   "",                ()),
    "grab":                    ("press",   "queue-remove",    ()),         # asks first for some releases (grab_needs_confirm)
    "queue-grab":              ("press",   "queue-remove",    ()),
    "subs":                    ("press",   "none",            ()),
    "sab-resume":              ("press",   "app",             ()),
    "nzbget-resume":           ("press",   "app",             ()),
    "monitor":                 ("confirm", "unmonitor",       ()),
    "unmonitor":               ("confirm", "monitor",         ()),
    "add-title":               ("confirm", "app",             ()),
    "unblock":                 ("confirm", "none",            ()),
    "rename":                  ("confirm", "app",             ("audit",)),
    "delete-file":             ("red",     "bin",             ("audit", "storage-audit")),
    "replace-corrupt":         ("tick",    "bin",             ()),
    "remove-fake":             ("tick",    "bin",             ()),
    "queue-remove":            ("red",     "none",            ()),
    "queue-keep":              ("confirm", "",                ()),
    "import":                  ("confirm", "app",             ("import-check",)),
    "force-import":            ("tick",    "app",             ("import-check",)),
    "lidarr-edition":          ("tick",    "none",            ()),
    "plex-refresh":            ("press",   "",                ("plex-check",)),
    "plex-fix-date":           ("confirm", "undo-run",        ("plex-check",)),
    "ms-refresh":              ("press",   "",                ("media-check",)),
    "ms-fix-date":             ("confirm", "undo-run",        ("media-check",)),
    "ls-keep":                 ("press",   "app",             ()),
    "snooze":                  ("press",   "unsnooze",        ()),
    "unsnooze":                ("press",   "snooze",          ()),
    "snooze-series":           ("press",   "unsnooze-series", ()),
    "unsnooze-series":         ("press",   "snooze-series",   ()),
    "sweep-allow":             ("confirm", "sweep-hold",      ()),
    "sweep-hold":              ("press",   "sweep-allow",     ()),
    "qbit-remove-done":        ("confirm", "app",             ("torrent-audit",)),
    "qbit-remove-unreg":       ("confirm", "app",             ("torrent-audit",)),
    "qbit-remove-done-files":  ("tick",    "none",            ("torrent-audit",)),
    "qbit-remove-unreg-files": ("tick",    "none",            ("torrent-audit",)),
    "qbit-skip-files":         ("confirm", "undo",            ("torrent-audit",)),
    "qbit-tag-tracker":        ("confirm", "undo",            ("torrent-audit",)),
    "qbit-tag-obsolete":       ("confirm", "undo",            ("torrent-audit",)),
    "qbit-unlimit-seed":       ("confirm", "undo",            ("torrent-audit",)),
    "qbit-recheck":            ("confirm", "",                ("torrent-audit",)),
    "qbit-mover-resume":       ("confirm", "app",             ("torrent-audit",)),
    "qbit-space-resume":       ("confirm", "app",             ("torrent-audit",)),
    "qbit-undo":               ("confirm", "self",            ("torrent-audit",)),
    "quarantine":              ("tick",    "quarantine-undo", ("storage-audit", "torrent-audit")),
    "quarantine-undo":         ("confirm", "self",            ("storage-audit",)),
    "quarantine-expire":       ("tick",    "none",            ()),
}
UNDO_WORDS = {"", "none", "app", "bin", "self", "undo", "undo-run"}


def named(*confirms):
    return {do for do, row in BY_HAND.items() if row[0] in confirms}


class EveryPageCommand(unittest.TestCase):
    def outside_the_table(self, names):
        return set(names) - set(T.WRITE_TABLE)

    def test_every_command_has_one_row(self):
        table, hand, acts = set(T.WRITE_TABLE), set(BY_HAND), set(S.PAGE_ACTS)
        self.assertEqual(sorted(acts - table - hand), [], "no row says how it behaves: add it to WRITE_TABLE or BY_HAND")
        self.assertEqual(sorted((table | hand) - acts), [], "a row for a command the page doesn't send")
        self.assertEqual(sorted(table & hand), [], "one place only")
        self.assertEqual(len(S.PAGE_ACTS), len(acts), "a command listed twice")

    def test_confirm(self):
        self.assertEqual(self.outside_the_table(S.CONFIRM_ACTS), named("confirm", "red", "tick"))

    def test_danger(self):
        self.assertEqual(self.outside_the_table(T.DANGER_ACTIONS), named("tick"))
        self.assertEqual(self.outside_the_table(S.CLIENT_UNDERSTOOD), named("tick"), "the words of the tick box")
        self.assertTrue(all(S.CLIENT_UNDERSTOOD.values()))
        # every danger command, the table's too, asks first
        self.assertEqual(sorted(set(T.DANGER_ACTIONS) - set(S.CONFIRM_ACTS)), [])

    def test_undo(self):
        for do, (confirm, undo, _) in BY_HAND.items():
            with self.subTest(do=do):
                self.assertTrue(undo in UNDO_WORDS or undo in S.PAGE_ACTS, undo)
                self.assertEqual(undo == "undo", do in T.QBIT_UNDOABLE)
                self.assertFalse(confirm == "press" and undo == "bin")          # what deletes a file never is one press
        for a, b in (("monitor", "unmonitor"), ("snooze", "unsnooze"), ("snooze-series", "unsnooze-series"),
                     ("sweep-allow", "sweep-hold")):
            self.assertEqual((BY_HAND[a][1], BY_HAND[b][1]), (b, a))

    def test_recheck(self):
        for do in S.PAGE_ACTS:
            with self.subTest(do=do):
                self.assertIn(do, S.RECHECK_ACTS)
                jobs, why = S.RECHECK_ACTS[do]
                if do in BY_HAND:
                    self.assertEqual(tuple(jobs), BY_HAND[do][2])
                self.assertTrue(jobs or why, "nothing is checked again: say why")
                self.assertLessEqual(set(jobs), set(S.RUN_NOW), "only a check that only reads runs again by itself")


if __name__ == "__main__":
    unittest.main()
