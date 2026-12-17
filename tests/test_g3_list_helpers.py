"""1.0.8 test review M8: the sort and filter helpers of the new list pages, tested on their own with tables: empty
lists, one row, rows with None / NaN / text where a number belongs, equal keys (a stable order) and reversing.
Tasks (tasks_sort_rows, tasks_filter_ok), To fix (fix_tab_sort, fix_sort_bar), Interactive Search (release_sort),
Apps (apps_view and its row and pill helpers). Offline."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

NAN = float("nan")


def trow(rank, idx, name, job, kind="ok", pill=""):
    return (rank, idx, name, job, kind, pill)


class TasksSort(unittest.TestCase):
    def names(self, rows):
        return [r[2] for r in rows]

    def test_empty_and_one_row(self):
        for sort in ("", "job", "took", "last", "next", "result"):
            for d in ("asc", "desc"):
                self.assertEqual(S.tasks_sort_rows([], sort, d), [])
                one = [trow(0, 0, "verify", {})]
                self.assertEqual(S.tasks_sort_rows(one, sort, d), one)

    def test_took_orders_by_seconds_and_puts_missing_last_either_way(self):
        rows = [trow(0, 0, "a", {"duration": 90}), trow(0, 1, "b", {"duration": 12}),
                trow(0, 2, "c", {}), trow(0, 3, "d", {"duration": 300}), trow(0, 4, "e", {"duration": None})]
        self.assertEqual(self.names(S.tasks_sort_rows(rows, "took", "asc")), ["b", "a", "d", "c", "e"])
        self.assertEqual(self.names(S.tasks_sort_rows(rows, "took", "desc")), ["d", "a", "b", "c", "e"])

    def test_took_with_text_bool_and_nan_never_raises(self):
        rows = [trow(0, 0, "a", {"duration": "90"}), trow(0, 1, "b", {"duration": True}),
                trow(0, 2, "c", {"duration": 5}), trow(0, 3, "d", {"duration": [1]}), trow(0, 4, "e", {"duration": -3})]
        for d in ("asc", "desc"):
            out = S.tasks_sort_rows(rows, "took", d)
            self.assertEqual(sorted(self.names(out)), ["a", "b", "c", "d", "e"])           # every row kept once
        out = S.tasks_sort_rows(rows, "took", "asc")
        self.assertEqual(self.names(out)[:2], ["e", "c"])                                  # the numbers first
        # NaN: no exception, no row lost
        rows = [trow(0, 0, "a", {"duration": NAN}), trow(0, 1, "b", {"duration": 4}), trow(0, 2, "c", {"duration": 2})]
        self.assertEqual(sorted(self.names(S.tasks_sort_rows(rows, "took", "asc"))), ["a", "b", "c"])

    def test_equal_keys_keep_the_default_order(self):
        rows = [trow(0, 2, "c", {"duration": 5}), trow(0, 0, "a", {"duration": 5}), trow(0, 1, "b", {"duration": 5})]
        self.assertEqual(self.names(S.tasks_sort_rows(rows, "took", "asc")), ["a", "b", "c"])

    def test_times_with_junk_go_last(self):
        rows = [trow(0, 0, "a", {"last": "2026-12-15T09:00:00"}), trow(0, 1, "b", {"last": "garbage"}),
                trow(0, 2, "c", {"last": "2026-12-14T09:00:00"}), trow(0, 3, "d", {}),
                trow(0, 4, "e", {"last": "99999-99-99"})]
        asc = self.names(S.tasks_sort_rows(rows, "last", "asc"))
        desc = self.names(S.tasks_sort_rows(rows, "last", "desc"))
        self.assertEqual(asc[:2], ["c", "a"])
        self.assertEqual(desc[:2], ["a", "c"])
        self.assertEqual(sorted(asc), sorted(desc))

    def test_default_puts_failing_first(self):
        rows = [trow(1, 0, "ok", {}), trow(0, 1, "bad", {}), trow(1, 2, "ok2", {})]
        self.assertEqual(self.names(S.tasks_sort_rows(rows, "", "")), ["bad", "ok", "ok2"])

    def test_job_sorts_by_the_name_on_the_page_both_ways(self):
        rows = [trow(0, 0, "verify", {}), trow(0, 1, "audit", {})]                       # Config check, Library audit
        self.assertEqual(self.names(S.tasks_sort_rows(rows, "job", "asc")), ["verify", "audit"])
        self.assertEqual(self.names(S.tasks_sort_rows(rows, "job", "desc")), ["audit", "verify"])


class TasksFilter(unittest.TestCase):
    def x(self, kind="ok", name="verify"):
        return (0, 0, name, {}, kind, "")

    def test_each_filter(self):
        self.assertTrue(S.tasks_filter_ok("", self.x(), True))
        self.assertTrue(S.tasks_filter_ok(None, self.x(), False))
        self.assertTrue(S.tasks_filter_ok("findings", self.x("findings"), True))
        self.assertFalse(S.tasks_filter_ok("findings", self.x("ok"), True))
        self.assertTrue(S.tasks_filter_ok("failed", self.x("failed"), True))
        self.assertTrue(S.tasks_filter_ok("failed", self.x("setup"), True))
        self.assertFalse(S.tasks_filter_ok("failed", self.x("findings"), True))
        self.assertTrue(S.tasks_filter_ok("writers", self.x(name="sweep"), True))
        self.assertFalse(S.tasks_filter_ok("writers", self.x(name="verify"), True))
        self.assertTrue(S.tasks_filter_ok("off", self.x(), False))
        self.assertFalse(S.tasks_filter_ok("off", self.x(), True))

    def test_an_unknown_filter_value_is_the_off_filter_never_everything_hidden_by_surprise(self):
        # the page never passes one (tasks_view allow-lists it); the helper's own fallback is the Off list
        self.assertTrue(S.tasks_filter_ok("zzz", self.x(), False))
        self.assertFalse(S.tasks_filter_ok("zzz", self.x(), True))


class FixSort(unittest.TestCase):
    def rows(self, n=3, lib=("radarr", "sonarr", "radarr"), detail="3 files, 10.9 GB"):
        return [{"id": f"x:{i}", "library": lib[i % len(lib)], "detail": detail} for i in range(n)]

    def test_tab_sort_default_and_allow_list(self):
        self.assertEqual(S.fix_tab_sort("storage", None), "saving")
        self.assertEqual(S.fix_tab_sort("language", None), "suggested")
        for bad in ("", None, "x;drop", "SAVING", "saving\n", 5, "../x"):
            self.assertEqual(S.fix_tab_sort("storage", bad), "saving", bad)
            self.assertEqual(S.fix_tab_sort("language", bad), "suggested", bad)
        for k in S.FIX_TAB_SORTS:
            self.assertEqual(S.fix_tab_sort("storage", k), k)

    def test_the_bar_is_empty_for_nothing_to_sort(self):
        self.assertEqual(S.fix_sort_bar("language", "suggested", []), "")
        self.assertEqual(S.fix_sort_bar("language", "suggested", self.rows(1)), "")

    def test_biggest_saving_only_when_a_row_names_a_size(self):
        with_gb = S.fix_sort_bar("language", "suggested", self.rows(3))
        no_gb = S.fix_sort_bar("language", "suggested", self.rows(3, detail="nothing here"))
        self.assertIn(">Biggest saving<", with_gb)
        self.assertNotIn(">Biggest saving<", no_gb)

    def test_library_only_when_rows_come_from_more_than_one(self):
        self.assertIn(">Library<", S.fix_sort_bar("language", "suggested", self.rows(3)))
        self.assertNotIn(">Library<", S.fix_sort_bar("language", "suggested", self.rows(3, lib=("radarr",))))
        self.assertNotIn(">Library<", S.fix_sort_bar("language", "suggested", [{"id": "a"}, {"id": "b"}]))

    def test_the_current_choice_is_marked_and_the_default_is_left_out_of_its_link(self):
        h = S.fix_sort_bar("storage", "saving", self.rows(3))
        self.assertEqual(h.count("aria-current=page"), 1)
        self.assertIn("aria-current=page>Biggest saving<", h)
        self.assertIn("href='/fix?tab=storage'", h)                       # the tab's default: no sort in its URL
        self.assertIn("sort=what", h)

    def test_rows_with_junk_never_raise(self):
        junk = [{"id": None, "detail": None, "library": None}, {"detail": 5}, {}]
        S.fix_sort_bar("language", "suggested", junk)
        self.assertIsNone(S.fix_row_gb({"detail": None}))
        self.assertIsNone(S.fix_row_gb({}))
        self.assertEqual(S.fix_row_gb({"detail": "2 copies, 3.5 GB and 1.5 GB", "id": "a:b:dup"}), 1.5)
        self.assertEqual(S.fix_row_gb({"detail": "2 copies, 3.5 GB and 1.5 GB", "id": "a:b:other"}), 3.5)


def rel(guid, proto="torrent", seeders=None):
    return {"guid": guid, "protocol": proto, "seeders": seeders}


class ReleaseSort(unittest.TestCase):
    def guids(self, rows):
        return [r["guid"] for r in rows]

    def test_empty_and_one_row(self):
        for view in ({}, {"sort": "seeders"}, {"hide": "noseeds"}, {"sort": "seeders", "hide": "noseeds"}):
            self.assertEqual(S.release_sort([], view), [])
            self.assertEqual(self.guids(S.release_sort([rel("a", seeders=0)], dict(view))),
                             [] if view.get("hide") else ["a"])

    def test_default_keeps_the_arrs_order(self):
        rows = [rel("a", seeders=0), rel("b", seeders=9), rel("c", "usenet"), rel("d")]
        self.assertEqual(self.guids(S.release_sort(rows, {})), ["a", "b", "c", "d"])

    def test_most_seeders_first_with_zero_unknown_text_and_usenet(self):
        rows = [rel("zero", seeders=0), rel("unk", seeders=None), rel("q", seeders="?"), rel("nzb", "usenet", None),
                rel("nine", seeders=9), rel("two", seeders=2), rel("neg", seeders=-1), rel("flag", seeders=True),
                rel("nine2", seeders=9)]
        out = self.guids(S.release_sort(rows, {"sort": "seeders"}))
        self.assertEqual(out[:4], ["nine", "nine2", "two", "zero"])                      # known counts, most first, stable
        self.assertEqual(out[4:], ["unk", "q", "nzb", "neg", "flag"])                    # unknown ones keep the arr's order
        self.assertEqual(sorted(out), sorted(self.guids(rows)))                          # nothing lost

    def test_hide_no_seeds_drops_only_torrents_with_zero(self):
        rows = [rel("zero", seeders=0), rel("unk"), rel("nzb", "usenet", 0), rel("one", seeders=1), rel("neg", seeders=-1)]
        self.assertEqual(self.guids(S.release_sort(rows, {"hide": "noseeds"})), ["unk", "nzb", "one", "neg"])
        self.assertEqual(self.guids(S.release_sort(rows, {"hide": "other"})), self.guids(rows))   # not on the list: kept

    def test_seeds_classes(self):
        self.assertEqual([S.release_seeds(r) for r in (rel("a", seeders=0), rel("a", seeders=1), rel("a", seeders=2),
                                                       rel("a", seeders=3), rel("a"), rel("a", "usenet", 0),
                                                       {"protocol": None, "seeders": 5}, {"protocol": "Torrent",
                                                                                          "seeders": 0})],
                         ["none", "few", "few", "ok", "unknown", "usenet", "usenet", "none"])


def app_row(inst, app="radarr", version="5.1.0", errs=0, danger=0, warns=0, warn=0):
    return {"instance": inst, "app": app, "version": version, "health_errors": ["e"] * errs, "danger": danger,
            "health_warnings": warns, "warn": warn}


class AppsHelpers(unittest.TestCase):
    def test_view_only_ever_holds_allowed_values(self):
        for bad in ("x;drop", ";", "../x", "LIBRARY", "library\n", "", None, 5, "a" * 5000):
            v = S.apps_view({"sort": bad, "dir": bad, "sev": bad, "app": bad, "psev": bad})
            self.assertEqual(v, {"sort": None, "dir": "asc", "sev": "", "app": "", "psev": ""}, bad)
        for q in (None, [], "x", 5):
            self.assertEqual(S.apps_view(q)["sort"], None)
        self.assertEqual(S.apps_view({"sort": "state", "dir": "desc", "sev": "ok", "app": "sonarr", "psev": "warn"}),
                         {"sort": "state", "dir": "desc", "sev": "ok", "app": "sonarr", "psev": "warn"})
        self.assertEqual(S.apps_view({"dir": "desc"})["dir"], "asc")                      # a direction alone means nothing

    def test_href_drops_the_default_and_keeps_the_rest(self):
        v = S.apps_view({"sort": "library", "dir": "desc", "sev": "problems"})
        self.assertEqual(S.apps_href(v), "/apps?sort=library&dir=desc&sev=problems")
        self.assertEqual(S.apps_href(v, sort=None), "/apps?sev=problems")                  # no sort: no direction either
        self.assertEqual(S.apps_href(S.apps_view({})), "/apps")

    def test_lib_rows_filter_and_order(self):
        rows = [app_row("b-lib", errs=1), app_row("a-lib", "sonarr", "4.0.10"), app_row("c-lib", warn=1, version="5.10.0"),
                app_row("D-lib", version="5.2.0")]
        names = lambda **q: [r["instance"] for r in S.apps_lib_rows(rows, S.apps_view(q))]
        self.assertEqual(names(), ["b-lib", "a-lib", "c-lib", "D-lib"])                   # no sort: as given
        self.assertEqual(names(sort="library"), ["a-lib", "b-lib", "c-lib", "D-lib"])      # not case-sensitive
        self.assertEqual(names(sort="library", dir="desc"), ["D-lib", "c-lib", "b-lib", "a-lib"])
        self.assertEqual(names(sort="state"), ["b-lib", "c-lib", "a-lib", "D-lib"])        # problems, warnings, ok
        self.assertEqual(names(sort="version"), ["b-lib", "D-lib", "c-lib", "a-lib"])      # 5.2.0 before 5.10.0, per app
        self.assertEqual(names(sev="problems"), ["b-lib"])
        self.assertEqual(names(app="sonarr"), ["a-lib"])
        self.assertEqual(names(sev="ok", app="radarr"), ["D-lib"])
        self.assertEqual(names(sev="problems", app="sonarr"), [])
        self.assertEqual(S.apps_lib_rows([], S.apps_view({"sort": "state"})), [])

    def test_versions_with_junk_never_raise(self):
        rows = [app_row("a", version=None), app_row("b", version="x.y"), app_row("c", version="5"),
                app_row("d", version="5.1.0.beta"), app_row("e", version="")]
        self.assertEqual(len(S.apps_lib_rows(rows, S.apps_view({"sort": "version"}))), 5)

    def test_lib_filters_pills_and_the_hidden_note(self):
        rows = [app_row("a"), app_row("b", "sonarr", errs=1)]
        h = S.apps_lib_filters(S.apps_view({}), rows)
        self.assertIn(">All states<", h)
        self.assertIn(">All apps<", h)                                                     # both apps are there
        self.assertNotIn("shown.", h)
        h = S.apps_lib_filters(S.apps_view({"sev": "problems"}), rows)
        self.assertIn("1 of 2 libraries shown.", h)
        self.assertEqual(h.count("aria-current=page"), 2)                                  # the state pill and All apps
        one_app = S.apps_lib_filters(S.apps_view({}), [app_row("a")])
        self.assertNotIn("All apps", one_app)                                              # one app: no app pills
        self.assertIn("2 of 3 libraries shown.", S.apps_lib_filters(S.apps_view({"sev": "problems"}), rows, unread=["x"]))
        S.apps_lib_filters(S.apps_view({}), [])

    def test_prowlarr_rows_and_pills(self):
        pr = [{"sev": "info", "msg": "n"}, {"sev": "warn", "msg": "w"}, {"sev": "danger", "msg": "d"}, {"sev": None},
              {"sev": "weird"}]
        order = lambda **q: [f.get("msg") for f in S.apps_prowlarr_rows(pr, S.apps_view(q))]
        self.assertEqual(order()[:2], ["d", "w"])
        self.assertEqual(order(psev="warn"), ["d", "w"])
        self.assertNotIn("d", order(psev="info"))                                          # notes only: no danger
        self.assertEqual(S.apps_prowlarr_rows([], S.apps_view({})), [])
        self.assertEqual(S.apps_prowlarr_filters(S.apps_view({}), []), "")
        self.assertEqual(S.apps_prowlarr_filters(S.apps_view({}), [{"sev": "warn"}]), "")      # one kind: no pills
        self.assertIn("Every finding", S.apps_prowlarr_filters(S.apps_view({}), pr))
        self.assertIn("Every finding", S.apps_prowlarr_filters(S.apps_view({"psev": "warn"}), [{"sev": "warn"}]))

    def test_look_words(self):
        self.assertEqual(S.apps_look_words([], "#x"), "<span class=mut>-</span>")
        self.assertEqual(S.apps_look_words([None, 5], "#x"), "<span class=mut>-</span>")
        self.assertIn("2 notes", S.apps_look_words([{"sev": "info"}, {"sev": "info"}], "#x"))
        self.assertIn("<span class=mut>-</span>", S.apps_look_words([{"sev": "info"}], ""))   # notes but no link
        h = S.apps_look_words([{"sev": "warn", "msg": "second <b>"}, {"sev": "danger", "msg": "first <b>"}], "#f")
        self.assertIn("first &lt;b&gt;", h)                                                  # the worst, escaped
        self.assertIn("+1 more", h)
        self.assertNotIn("<b>", h)
        self.assertNotIn("<a ", S.apps_look_words([{"sev": "warn", "msg": "m"}], ""))


if __name__ == "__main__":
    unittest.main()
