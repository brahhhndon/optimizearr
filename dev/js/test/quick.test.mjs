// node:test for the quick wins (ui/js/lib/quick-*.mjs, 1.1.0 PR 5): the parts that decide, without a page.
import assert from "node:assert/strict";
import { mock, test } from "node:test";
import {
  capOf,
  countWords,
  offLines,
  rangeBoxes,
  rangeOf,
  refusals,
  shownTicked,
  sizeWords,
  takesOf,
} from "../../../ui/js/lib/quick-bulk.mjs";
import { pressCounts } from "../../../ui/js/lib/ladder-edit.mjs";
import { COPYABLE, copyText } from "../../../ui/js/lib/quick-copy.mjs";
import {
  AUTO_GO,
  fieldFor,
  getUrl,
  guardsUnsaved,
  leftToSlow,
  restartTimer,
  selectChanged,
} from "../../../ui/js/lib/quick-forms.mjs";
import { nextWidth, WIDTH_PATH } from "../../../ui/js/lib/quick-header.mjs";
import { FLASH_FLAGS, withoutFlash } from "../../../ui/js/lib/quick-menus.mjs";
import {
  columnNumeric,
  compareKeys,
  filterNote,
  filterTerms,
  flipDir,
  hrefWithQ,
  linkDir,
  parseNumber,
  rowMatches,
  searchWithLib,
  searchWithQ,
  sortKey,
} from "../../../ui/js/lib/quick-table.mjs";
import { JS_POSTS } from "../../../ui/js/lib/net.mjs";

test("filter: every word, any order, any case", () => {
  assert.deepEqual(filterTerms("  Dune  SEV "), ["dune", "sev"]);
  assert.deepEqual(filterTerms(""), []);
  assert.ok(rowMatches("Dune (2021) radarr x265-SEV", ["sev", "dune"]));
  assert.ok(!rowMatches("Dune (2021) radarr x265-SEV", ["dune", "qxr"]));
  assert.ok(rowMatches("anything", []));
  assert.ok(rowMatches("<b>x</b>", ["<b>"])); // text, never markup
});

test("numbers as the tables write them", () => {
  assert.equal(parseNumber("1,369"), 1369);
  assert.equal(parseNumber("5.09 TB"), 5.09e12);
  assert.equal(parseNumber("368.9 GB"), 368.9e9);
  assert.equal(parseNumber("850 MB saved"), null); // the whole cell, never only its start (cr2 N1)
  assert.equal(parseNumber("+1,200"), 1200);
  assert.equal(parseNumber("−350"), -350);
  assert.equal(parseNumber("-2 GiB"), -2 * 1024 ** 3);
  assert.equal(parseNumber("12%"), 12);
  assert.equal(parseNumber("radarr"), null);
  assert.equal(parseNumber("x265"), null);
  assert.equal(parseNumber("2160p"), null); // a word, not a number: sorted as text (numeric-aware)
  assert.equal(parseNumber("4 bytes"), 4); // "b" must be a whole unit word, not the start of one
});

test("sort keys: blanks last, numbers by value, text by words", () => {
  const k = (/** @type {string} */ s) => sortKey(s);
  const nums = ["10 GB", "2 GB", "—", "1.5 TB"].map(k);
  nums.sort((a, b) => compareKeys(a, b, true, false));
  assert.deepEqual(
    nums.map((x) => x.s),
    ["2 gb", "10 gb", "1.5 tb", "—"],
  );
  nums.sort((a, b) => compareKeys(a, b, true, true));
  assert.deepEqual(
    nums.map((x) => x.s),
    ["1.5 tb", "10 gb", "2 gb", "—"],
  );
  const words = ["Heat", "arrival", "Dune 2", "Dune 10"].map(k);
  words.sort((a, b) => compareKeys(a, b, false, false));
  assert.deepEqual(
    words.map((x) => x.s),
    ["arrival", "dune 2", "dune 10", "heat"],
  );
  // a <time>'s exact value wins over "12 min ago", and is compared as text (ISO dates sort as text)
  const t = [sortKey("12 min ago", "2026-12-18 04:16"), sortKey("3 h ago", "2026-12-18 01:02")];
  t.sort((a, b) => compareKeys(a, b, false, false));
  assert.equal(t[0].s, "2026-12-18 01:02");
});

test("sort links: the direction they ask for, and the next press", () => {
  assert.equal(linkDir("/upgrades?sort=date&dir=asc#titles"), "asc");
  assert.equal(linkDir("/upgrades?sort=date&dir=desc"), "desc");
  assert.equal(linkDir("/upgrades?sort=date"), "asc");
  assert.equal(flipDir("/upgrades?sort=date&dir=asc#titles"), "/upgrades?sort=date&dir=desc#titles");
  assert.equal(flipDir("/x?dir=desc"), "/x?dir=asc");
  assert.equal(searchWithQ("?lib=radarr&q=old", "dune"), "?lib=radarr&q=dune");
  assert.equal(searchWithQ("?q=old", ""), "");
});

test("selects open a GET address, the form's fields as its query", () => {
  assert.equal(
    getUrl("/storage?x=1#top", [
      ["view", "hogs"],
      ["lib", "radarr"],
    ]),
    "/storage?view=hogs&lib=radarr",
  );
  assert.equal(getUrl("/wanted", []), "/wanted");
  assert.equal(getUrl("/fix", [["q", "a b&c"]]), "/fix?q=a+b%26c");
  assert.ok(AUTO_GO.includes("form.filters"));
});

test("unsaved changes: Settings and the wizard only", () => {
  for (const p of ["/settings", "/settings/", "/wizard"]) {
    assert.ok(guardsUnsaved(p), p);
  }
  for (const p of ["/", "/fix", "/settingsx", "/system/settings"]) {
    assert.ok(!guardsUnsaved(p), p);
  }
});

test("notification target fields: only the chosen type's", () => {
  assert.ok(fieldFor("telegram", "telegram"));
  assert.ok(!fieldFor("telegram", "discord"));
  assert.ok(fieldFor("ntfy gotify pushover telegram", "gotify"));
  assert.ok(fieldFor(null, "discord")); // no data-types: every type
  assert.ok(fieldFor("", "slack"));
});

test("bulk bar: caps, sizes and the count line", () => {
  assert.equal(capOf("25", "At most 200 rows a press"), 25);
  assert.equal(capOf(null, "At most 200 rows a press"), 200);
  assert.equal(capOf(null, "Lists them and asks first (at most 1,000 files a press)"), 1000);
  assert.equal(capOf(null, "Takes the rows off"), null);
  assert.equal(capOf("0", null), null);
  assert.equal(capOf("x", "at most 0 a press"), null);
  assert.equal(sizeWords(12.4e9), "12.4 GB");
  assert.equal(sizeWords(1.05e12), "1.05 TB");
  assert.equal(sizeWords(850e6), "850 MB");
  assert.equal(sizeWords(0), "0 GB");
  assert.equal(countWords(3, 12.4e9), "3 selected · 12.4 GB");
  assert.equal(countWords(1, null), "1 selected");
  assert.deepEqual(rangeOf(7, 2), [2, 7]);
  assert.deepEqual(rangeOf(2, 7), [2, 7]);
});

test("menus and messages: the banner's flags come off the address, nothing else", () => {
  assert.deepEqual([...FLASH_FLAGS], ["msg", "error", "note"]);
  assert.equal(withoutFlash("?tab=problems&msg=0123456789ab"), "?tab=problems");
  assert.equal(withoutFlash("?error=0123456789ab&note=0123456789ab"), "");
  assert.equal(withoutFlash(""), "");
});

test("page width posts only to its JS_POSTS route", () => {
  assert.ok(JS_POSTS.includes(WIDTH_PATH));
  assert.equal(nextWidth(true), "normal");
  assert.equal(nextWidth(false), "full");
});

test("copy: commands and paths, as one line", () => {
  assert.equal(copyText("  python3 /app/arrtool.py\n  plan "), "python3 /app/arrtool.py plan");
  assert.equal(copyText("/mnt/user/​media­/x.mkv"), "/mnt/user/media/x.mkv");
  assert.ok(COPYABLE.includes("code.cmd"));
});

test("a select showing its first option with none marked selected is not a change", () => {
  /** @param {boolean[]} sel @param {boolean[]} def @param {object} [more] */
  const s = (sel, def, more = {}) => ({
    multiple: false,
    ...more,
    options: sel.map((v, i) => ({ selected: v, defaultSelected: def[i] })),
  });
  assert.equal(selectChanged(s([true, false, false], [false, false, false])), false);
  assert.equal(selectChanged(s([false, true, false], [false, false, false])), true);
  assert.equal(selectChanged(s([false, true], [false, true])), false);
  assert.equal(selectChanged(s([true, false], [false, true])), true);
  assert.equal(selectChanged(s([false, false], [false, false], { size: 4 })), false);
  assert.equal(selectChanged(s([true, false], [false, false], { size: 4 })), true);
  assert.equal(selectChanged(s([true, true], [true, false], { multiple: true })), true);
  assert.equal(selectChanged(s([true, false], [true, false], { multiple: true })), false);
});

/**
 * A column sorted as sortBy does: keys, the column's mode, then the page's order on a tie.
 * @param {(string | [string, string])[]} cells text, or [text, exact] (a data-sort or a time's title)
 * @param {boolean} desc
 * @param {boolean} [headNum]
 */
function sortColumn(cells, desc, headNum = false) {
  const keyed = cells.map((c, i) => ({ c, i, k: Array.isArray(c) ? sortKey(c[0], c[1]) : sortKey(c) }));
  const numeric = columnNumeric(
    keyed.map((x) => x.k),
    headNum,
  );
  keyed.sort((a, b) => compareKeys(a.k, b.k, numeric, desc) || a.i - b.i);
  return keyed.map((x) => (Array.isArray(x.c) ? x.c[0] : x.c));
}

test("cr2 N1: a relative time is not a number; its data-sort orders it", () => {
  for (const t of ["12 min ago", "27 h ago", "5 days ago", "in 42 min", "just now", "2026-01-05", "x265 10bit"]) {
    assert.equal(parseNumber(t), null, t);
  }
  assert.equal(parseNumber("4 bytes"), 4);
  assert.equal(parseNumber("12 %"), 12);
  // the server's epoch seconds (sort_at): newest is the largest
  const now = 1766000000;
  const cells = /** @type {[string, string][]} */ ([
    ["5 days ago", String(now - 5 * 86400)],
    ["12 min ago", String(now - 720)],
    ["27 h ago", String(now - 27 * 3600)],
    ["just now", String(now - 10)],
  ]);
  assert.deepEqual(sortColumn(cells, false), ["5 days ago", "27 h ago", "12 min ago", "just now"]);
  assert.deepEqual(sortColumn(cells, true), ["just now", "12 min ago", "27 h ago", "5 days ago"]);
});

test("cr2 M9: dates sort by the whole date, and span.when's exact time sorts as text", () => {
  assert.deepEqual(sortColumn(["2025-12-31", "2026-01-05", "2026-01-01"], false), [
    "2025-12-31",
    "2026-01-01",
    "2026-01-05",
  ]);
  const when = /** @type {[string, string][]} */ ([
    ["Dec 3", "2026-12-03 10:04"],
    ["09:12", "2026-12-18 09:12"],
    ["Nov 30", "2026-11-30 23:59"],
  ]);
  assert.deepEqual(sortColumn(when, false), ["Nov 30", "Dec 3", "09:12"]);
});

test("cr2 N2 and H10: numbers compare per pair, a word goes after them, data-sort numbers by value", () => {
  const score = ["+30", "new", "−100", "+250", "−500", "-"];
  assert.deepEqual(sortColumn(score, false, true), ["−500", "−100", "+30", "+250", "new", "-"]);
  assert.deepEqual(sortColumn(score, true, true), ["+250", "+30", "−100", "−500", "new", "-"]);
  // without the heading's num class: most cells are numbers, so the column still is one
  assert.deepEqual(sortColumn(["+30", "new", "−100", "+250"], false), ["−100", "+30", "+250", "new"]);
  // a data-sort with negatives and decimals
  const ds = /** @type {[string, string][]} */ ([
    ["a", "-1.5"],
    ["b", "10"],
    ["c", "-20"],
    ["d", "2.25"],
  ]);
  assert.deepEqual(sortColumn(ds, false), ["c", "a", "d", "b"]);
  // a title column with one number-like title stays a text sort, in both directions
  assert.deepEqual(sortColumn(["Heat", "1917", "Arrival", "Dune"], true), ["Heat", "Dune", "Arrival", "1917"]);
  assert.equal(columnNumeric([sortKey("-"), sortKey("")], true), false);
});

test("cr2 M10: a sort link keeps the words typed in the filter, not the ones the page loaded with", () => {
  assert.equal(
    hrefWithQ("/upgrades?q=old&sort=date&dir=desc", "?q=orchard&sort=title"),
    "/upgrades?q=orchard&sort=date&dir=desc",
  );
  assert.equal(hrefWithQ("/upgrades?q=old&sort=date&dir=asc", ""), "/upgrades?sort=date&dir=asc");
  assert.equal(hrefWithQ("/upgrades?sort=date#titles", "?q=a+b"), "/upgrades?sort=date&q=a+b#titles");
  assert.equal(hrefWithQ("/upgrades?q=x", ""), "/upgrades");
  // 1.3.0 (X9-2): and the library the address names, "every library" too; the link's own wins
  assert.equal(hrefWithQ("/upgrades?sort=date", "?lib=made-up"), "/upgrades?sort=date&lib=made-up");
  assert.equal(hrefWithQ("/upgrades?sort=date", "?lib="), "/upgrades?sort=date&lib=");
  assert.equal(hrefWithQ("/upgrades?lib=a&sort=date", "?lib=b"), "/upgrades?lib=a&sort=date");
  assert.equal(flipDir(hrefWithQ("/u?sort=size&dir=asc", "?q=dune")), "/u?sort=size&dir=desc&q=dune");
});

test("X9-2: the library on show goes in the address, once", () => {
  assert.equal(searchWithLib("", "made-up"), "?lib=made-up");
  assert.equal(searchWithLib("?tab=problems&q=a+b", ""), "?lib=&tab=problems&q=a+b");
  assert.equal(searchWithLib("?tab=problems&lib=", "made-up"), null);
});

test("cr2 H8: ticks the filter hides take no room under the cap", () => {
  const list = [
    { checked: true, off: true },
    { checked: true, off: false },
    { checked: false, off: false },
    { checked: true, off: true },
  ];
  assert.equal(shownTicked(list, (b) => b.off).length, 1);
  assert.equal(shownTicked(list, () => false).length, 3);
});

test("cr2 H9: a shift-click range is read in the order the page shows now", () => {
  const [a, b, c, d, e] = ["a", "b", "c", "d", "e"];
  assert.deepEqual(rangeBoxes([a, b, c, d, e], b, d), [b, c, d]);
  // after a sort in the page moved the rows: d, a, e, b, c
  assert.deepEqual(rangeBoxes([d, a, e, b, c], a, b), [a, e, b]);
  assert.deepEqual(rangeBoxes([d, a, e, b, c], b, a), [a, e, b]);
  assert.deepEqual(rangeBoxes([a, b], a, "gone"), []);
});

test("cr2 L3: a slow button's form is left to dialog-slow's own count", () => {
  assert.equal(leftToSlow({ querySelector: (s) => (s === "button .wt" ? {} : null) }), true);
  assert.equal(leftToSlow({ querySelector: () => null }), false);
});

test("cr2 L4: a second press's busy time is never cut short by the first press's timer", () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  try {
    const timers = new Map();
    /** @type {string[]} */
    const fired = [];
    restartTimer(timers, "form", 8000, () => fired.push("first"));
    mock.timers.tick(5000);
    restartTimer(timers, "form", 8000, () => fired.push("second"));
    mock.timers.tick(4000); // 9 s after the first press: its timer was cleared
    assert.deepEqual(fired, []);
    mock.timers.tick(4000);
    assert.deepEqual(fired, ["second"]);
  } finally {
    mock.timers.reset();
  }
});

test("a bar button counts the ticked rows it takes, from each tick box's data-no (1.1.3, G-01)", () => {
  assert.deepEqual([...refusals("search:0 stage:Keep:2")], [["search", 0], ["stage:Keep", 2]]);
  assert.deepEqual([...refusals(null)], []);
  assert.deepEqual(takesOf("search", [null, "search:1", "search:2", "search:2"]), { takes: 1, whys: [2, 1] });
  assert.deepEqual(takesOf(undefined, ["search:1"]), { takes: 1, whys: [] }); // Hide takes every row
});

test("a button that is off says why, buttons with the same reason together", () => {
  const words = ["", "already marked", "Read only"];
  assert.deepEqual(
    offLines(
      [
        { name: "Replace…", whys: [1, 2] },
        { name: "Search the ticked…", whys: [0] },
        { name: "Unmonitor the ticked…", whys: [0] },
      ],
      words,
    ),
    [
      "“Replace” is off: already marked, or Read only.",
      "Not for the ticked rows: Search the ticked, Unmonitor the ticked.",
    ],
  );
});

test("an emptied filter box says the page doesn't hold the whole list", () => {
  assert.equal(filterNote("", "dune", 1, 1), "Press Enter to see the whole list.");
  assert.equal(filterNote("dune", "dune", 1, 1), "");
  assert.equal(filterNote("", "", 46, 46), "");
  assert.match(filterNote("du", "", 3, 46), /^Showing 3 of 46 rows/);
});

test("a held Alt+arrow stages one move, and none while the last is on its way", () => {
  assert.equal(pressCounts({ repeat: false }, { dataset: {} }), true);
  assert.equal(pressCounts({ repeat: true }, { dataset: {} }), false);
  assert.equal(pressCounts({ repeat: false }, { dataset: { busy: "1" } }), false);
});
