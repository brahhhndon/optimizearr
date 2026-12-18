"""Backlog 35/36 (1.0.10): no new run-on lists on the page.

A list of libraries or items joined with "; " into one sentence is short in the demo and a wall of text on a server
with six or more libraries. Page text shows such a list one item a line (the summary card's chips, a <ul>, or Broken
now's vlist rows). This test reads service.py's syntax tree and finds every `"; ".join(...)`; each one must sit in a
function listed below, with the reason it isn't a page wall. A new join in a function not listed, or one more in a
listed function, fails: show the list one item a line instead, or, if it really is not page text (a log line, an
alert pushed to an outside service, a refusal of three items at most), add it here with its reason.
"""
import ast
import collections
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
SERVICE = os.path.join(HERE, "..", "service.py")

# why a join is not a page wall (one reason a kind)
REFUSAL = "a refusal (ValueError) said in one flash line, at most three items"
FLASH = "the one-line result of a press (a flash), a few items at most"
ALERT = "an alert's text, pushed to outside services as one line (400 characters); the page splits it again"
JOURNAL = "a config save's or journal's one-line 'what' (Activity log, backups list), not a page paragraph"
FIX_DETAIL = "a To fix row's detail: a few short flags of one file, also searched and exported as one field"
CELL = "a table cell or a short fact of one item (two or three values), not a list of libraries or items"
HOVER = "a hover title or screen-reader text, not shown as a paragraph"
PARSE = "an internal key or a value parsed back later, never shown as it is"
WORDS = "a short phrase of one setting or item (a few values), inside its own line"

ALLOWED = {
    "<module>": (1, WORDS + " (SWEEP_LANE_WORDS in the help text: four fixed lanes)"),
    "Handler._bulk_rename_post": (1, REFUSAL),
    "Handler._change_post": (3, FLASH),
    "Handler._fix_bulk_act_post": (1, REFUSAL),
    "Handler._settings_post": (6, FLASH),
    "Service._ctier_edit": (1, REFUSAL),
    "Service._import_fix_rows": (1, FIX_DETAIL),
    "Service._language_fix_row": (2, FIX_DETAIL),
    "Service._subscore_fix_items": (1, FIX_DETAIL),
    "Service._write_pending": (1, REFUSAL),
    "Service.app_recs": (1, PARSE + " (drift writers matched by rec_evidence)"),
    "Service.bulk_rename": (1, FLASH),
    "Service.checklist": (1, WORDS),
    "Service.custom_tier_request": (1, REFUSAL),
    "Service.disk_check": (1, ALERT + " (problem_lines)"),
    "Service.fix_bulk_send": (1, FLASH),
    "Service._fix_items_build": (3, FIX_DETAIL),
    "Service.fix_scan": (2, ALERT),
    "Service.keep_fixed_after": (1, ALERT),
    "Service.keep_fixed_date_fix": (2, JOURNAL),
    "Service.ls_delete_preview": (1, REFUSAL),
    "Service.queue_bulk": (3, FLASH),
    "Service.queue_bulk_preview": (1, FLASH),
    "Service.realow_apply": (1, FLASH),
    "Service.relabel_apply": (1, FLASH),
    "Service.remuxlabel_apply": (1, FLASH),
    "Service.replabel_apply": (1, FLASH),
    "Service.reslabel_apply": (1, FLASH),
    "Service.stage_bulk": (1, REFUSAL),
    "Service.stage_import": (1, REFUSAL),
    "Service.stage_template": (1, REFUSAL),
    "Service.stage_trash_formats": (2, REFUSAL),
    "Service.undo_apply": (1, FLASH),
    "_apply_checks_words": (1, ALERT + " (problem_lines and Broken now's apply row list the items)"),
    "_describe_edit": (1, WORDS),
    "_e": (1, PARSE + " (a list value escaped as text)"),
    "_qs_rows": (1, CELL),
    "_render_scorecard": (1, CELL),
    "act_error_words": (1, FLASH),
    "addon_writes_words": (1, WORDS),
    "copies_kept_html": (1, CELL),
    "fmt_scores_words": (1, HOVER),
    "folder_hint_html": (1, WORDS),
    "group_detail": (1, FIX_DETAIL),
    "hdr_fix_groups": (1, PARSE + " (a grouping key)"),
    "host_guards_mutation": (1, JOURNAL),
    "journal_change_words": (1, JOURNAL),
    "ladder_other_variants": (1, CELL),
    "lanes_recommended_words": (1, WORDS),
    "lang_form_words": (1, WORDS),
    "list_text": (1, CELL),
    "loop_verdict": (1, CELL),
    "ls_keep_servers": (1, JOURNAL),
    "ls_libraries_mutation": (2, JOURNAL),
    "naming_undo_html": (1, FLASH + " (inline=True; the page's own Undo block is a <ul>)"),
    "nav_group_spec": (1, HOVER + " (1.1.0: the group title is data, for pulse)"),
    "new_group_detail": (1, FIX_DETAIL),
    "nothing_to_undo_words": (1, FLASH),
    "own_replaced_html": (1, CELL),
    "plan_note_counts": (1, WORDS),
    "plan_rows": (3, CELL),
    "qp_want_text": (1, CELL),
    "queue_stop_words": (2, ALERT + " (problem_lines)"),
    "recommend_apply": (1, JOURNAL),
    "render_backup_check": (1, CELL),
    "render_changes": (1, WORDS),
    "render_fleet_indexers": (1, WORDS),
    "render_format_deletes": (1, CELL),
    "render_plan_summary": (1, CELL),
    "render_profiles": (1, CELL),
    "render_queue_bulk_confirm": (1, CELL),
    "render_search_caps": (1, CELL),
    "render_simulate": (2, WORDS),
    "render_templates": (2, CELL),
    "render_title": (1, CELL),
    "render_trash_formats": (1, CELL),
    "render_wizard_done": (1, WORDS),
    "ro_exceptions_mutation": (1, JOURNAL),
    "search_summary_html": (1, WORDS),
    "settings_change_plain": (2, JOURNAL),
    "storage_folders_mutation": (1, JOURNAL),
    "summary_of": (1, PARSE + " (a job's summary line, said again in words)"),
    "tiers_notes": (1, WORDS),
    "tool_sets_cell": (1, CELL),
    "variant_notes": (1, CELL),
    "verify_reason": (1, ALERT + " (verify_list_html and verify_lines split it on the page)"),
    "why_sentence": (1, WORDS),
    "why_words_html": (1, HOVER),
    "wiz_folder_note": (1, WORDS),
    "wizard_groups_summary": (1, WORDS),
    "wizard_word_items": (1, WORDS),
}


def semicolon_joins(src):
    """{function qualname: how many `"; ".join(...)` calls it holds} ("<module>" for module level)"""
    found = collections.Counter()

    def walk(node, stack):
        for ch in ast.iter_child_nodes(node):
            st = stack
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                st = stack + [ch.name]
            if (isinstance(ch, ast.Call) and isinstance(ch.func, ast.Attribute) and ch.func.attr == "join"
                    and isinstance(ch.func.value, ast.Constant) and ch.func.value.value == "; "):
                found[".".join(stack) or "<module>"] += 1
            walk(ch, st)
    walk(ast.parse(src), [])
    return found


class NoSemicolonWalls(unittest.TestCase):
    def test_every_semicolon_join_is_allowed_with_a_reason(self):
        with open(SERVICE, encoding="utf-8") as fh:
            found = semicolon_joins(fh.read())
        new = {f: n for f, n in found.items() if n > ALLOWED.get(f, (0, ""))[0]}
        self.assertEqual(new, {}, "a list joined with '; ' in page text: show it one item a line (sc_chips, a <ul>, "
                                  "problem_lines), or add the function to ALLOWED with its reason")

    def test_allowlist_has_no_stale_entries(self):
        with open(SERVICE, encoding="utf-8") as fh:
            found = semicolon_joins(fh.read())
        stale = {f: (n, found.get(f, 0)) for f, (n, _) in ALLOWED.items() if found.get(f, 0) < n}
        self.assertEqual(stale, {}, "lower or remove these ALLOWED counts: the joins are gone")
        self.assertTrue(all(isinstance(r, str) and r for _, r in ALLOWED.values()))

    def test_the_scan_finds_a_join(self):
        self.assertEqual(semicolon_joins("def f(x):\n    return '; '.join(x)\n"), {"f": 1})
        self.assertEqual(semicolon_joins("class A:\n    def g(self):\n        return f\"{'; '.join(y)}\"\n"),
                         {"A.g": 1})


if __name__ == "__main__":
    unittest.main()
