// node:test for ui/js/lib/power-calc.mjs: the arithmetic of PR 8's power features (no page needed).
import assert from "node:assert/strict";
import { mock, test } from "node:test";
import {
  andList,
  chartKey,
  chartRange,
  dayNumber,
  dayOf,
  gapAt,
  gapStep,
  hashId,
  holdsAll,
  keyIsOurs,
  keyRow,
  ladderPick,
  matchPages,
  midValue,
  movedWords,
  nearestAt,
  nearestIndex,
  oneTimer,
  parseVals,
  polyRuns,
  sameLines,
  selectedFlags,
  stepPick,
  valueText,
  visibleRange,
  WHATIF_BUSY,
  WHATIF_GAP_MS,
  whatIfFailWords,
  whatIfLine,
  whatIfWait,
  windowAt,
  words,
} from "../../../ui/js/lib/power-calc.mjs";

test("the Ladder: a drop takes a place between its neighbors, never past the drop", () => {
  // an x265 rank's list: top, level with each rank, its own place
  const opts = [
    { token: "top", score: 5700 },
    { token: "with:qxr", score: 3700 },
    { token: "with:mid", score: 2200 },
    { token: "default", score: 650 },
  ];
  // moving up between QxR (3,700) and Tier 7 (2,200): level with the row it passed, not past QxR
  assert.equal(ladderPick(opts, 3700, 2200, 650)?.token, "with:mid");
  // moving down between them from the top: level with the row above, not past Tier 7
  assert.equal(ladderPick(opts, 3700, 2200, 5700)?.token, "with:qxr");
  // above the first row: the top
  assert.equal(ladderPick(opts, null, 5200, 650)?.token, "top");
  // a place strictly between wins over a level one (a legacy label's "just above")
  const lab = [...opts, { token: "above:mid", score: 2300 }];
  assert.equal(ladderPick(lab, 3700, 2200, 650)?.token, "above:mid");
  // its own score is never a move; nothing fits: null
  assert.equal(ladderPick([{ token: "default", score: 650 }], 700, 600, 650), null);
});

test("the Ladder: a rank of a shared level is no move over its own open row, and a move just outside it", () => {
  // rows of 40, 260 (the shared level, its fold open), 40 and 40 px
  const boxes = [40, 260, 40, 40].reduce((/** @type {{ top: number, bottom: number }[]} */ out, h) => {
    const top = out.at(-1)?.bottom ?? 0;
    return [...out, { top, bottom: top + h }];
  }, []);
  for (const y of [40, 100, 170, 240, 241, 300]) {
    assert.equal(gapAt(boxes, y, 1), -1, `${y}`);
  }
  assert.equal(gapAt(boxes, 39, 1), 1); // just above its level
  assert.equal(gapAt(boxes, 301, 1), 2); // just below it
  assert.equal(gapAt(boxes, 10, 1), 0);
  assert.equal(gapAt(boxes, 330, 1), 3);
  assert.equal(gapAt(boxes, 999, 1), 4);
  // a row lifted whole is not among the rows: each row's middle parts two gaps
  assert.equal(gapAt(boxes, 169), 1);
  assert.equal(gapAt(boxes, 171), 2);
  // the level's row first or last on the table
  assert.equal(gapAt(boxes, -5, 0), 0);
  assert.equal(gapAt(boxes, 400, 3), 4);
});

test("the Ladder: the first arrow key takes a rank of a shared level just above or just below that level", () => {
  assert.equal(gapStep(-1, true, 4, 1), 1);
  assert.equal(gapStep(-1, false, 4, 1), 2);
  assert.equal(gapStep(1, false, 4, 1), 2); // from just above, down: just below, never back to "no gap"
  assert.equal(gapStep(1, true, 4), 0);
  assert.equal(gapStep(0, true, 4), 0);
  assert.equal(gapStep(4, false, 4), 4);
});

test("the window holds the rows on screen and keeps the rest's space", () => {
  const hs = Array(100).fill(10);
  assert.deepEqual(visibleRange(hs, 0, 50, 0), { start: 0, end: 5, padTop: 0, padBottom: 950 });
  assert.deepEqual(visibleRange(hs, 205, 50, 0), { start: 20, end: 26, padTop: 200, padBottom: 740 });
  assert.deepEqual(visibleRange(hs, 205, 50, 20), { start: 18, end: 28, padTop: 180, padBottom: 720 });
  // the list still below the view: its first rows
  assert.deepEqual(visibleRange(hs, -300, 350, 0), { start: 0, end: 5, padTop: 0, padBottom: 950 });
  // past its end: nothing drawn, all its space above
  assert.deepEqual(visibleRange(hs, 5000, 50, 0), { start: 100, end: 100, padTop: 1000, padBottom: 0 });
  assert.deepEqual(visibleRange([], 0, 50, 0), { start: 0, end: 0, padTop: 0, padBottom: 0 });
  const r = visibleRange([10, 300, 10, 10], 50, 20, 0);
  assert.deepEqual(r, { start: 1, end: 2, padTop: 10, padBottom: 20 });
});

test("the filter needs every word, accents and case aside", () => {
  assert.deepEqual(words("Amélie  (2001)!"), ["amelie", "2001"]);
  assert.ok(holdsAll("Amélie 2001 · radarr · x265", words("amelie RADARR")));
  assert.ok(!holdsAll("Amélie 2001 · radarr", words("amelie sonarr")));
  assert.ok(holdsAll("anything", []));
});

test("pages: a name that starts with it first, then a word, then anywhere; each page once", () => {
  const pages = [
    { label: "Status", href: "/" },
    { label: "To fix", href: "/fix" },
    { label: "Ladder → Organize", href: "/ladder?tab=own" },
    { label: "Find a title", href: "/find" },
    { label: "Settings → Notifications", href: "/settings?tab=notify" },
    { label: "Fix again", href: "/fix" },
  ];
  assert.deepEqual(
    matchPages(pages, "fi", 5).map((p) => p.href),
    ["/find", "/fix", "/settings?tab=notify"],
  );
  assert.deepEqual(
    matchPages(pages, "org", 5).map((p) => p.href),
    ["/ladder?tab=own"],
  );
  assert.deepEqual(
    matchPages(pages, "notif", 5).map((p) => p.href),
    ["/settings?tab=notify"],
  );
  assert.deepEqual(matchPages(pages, "  ", 5), []);
  assert.equal(matchPages(pages, "t", 2).length, 2);
});

test("the point under the pointer", () => {
  assert.equal(nearestIndex(0, 100, 50), -1);
  assert.equal(nearestIndex(1, 100, 99), 0);
  assert.equal(nearestIndex(5, 100, 0), 0);
  assert.equal(nearestIndex(5, 100, 100), 4);
  assert.equal(nearestIndex(5, 100, 60), 2);
  assert.equal(nearestIndex(5, 100, -20), 0);
  assert.equal(nearestIndex(5, 100, 400), 4);
});

test("a chart's points sit at their dates: a library that stopped early ends early, a missing day is a gap", () => {
  const d = (/** @type {string} */ s) => dayNumber(s);
  const [from, to] = [d("2026-12-11"), d("2026-12-21")];
  // two days, the first and the last of the chart: ten days apart, so no line between them
  assert.deepEqual(polyRuns([0, 10], [from, to], from, to, 0, 10, 100, 50), ["0.0,50.0 0.0,50.0", "100.0,0.0 100.0,0.0"]);
  assert.deepEqual(polyRuns([5, 5], [d("2026-12-15"), d("2026-12-16")], from, to, 0, 10, 100, 50), [
    "40.0,25.0 50.0,25.0",
  ]);
  assert.deepEqual(polyRuns([3], [from], from, from, 3, 3, 100, 50), ["50.0,25.0 50.0,25.0"]);
  assert.equal(d("2027-01-01") - d("2026-12-31"), 1);
  assert.equal(dayOf(to), "2026-12-21");
  assert.ok(Number.isNaN(d("21 Dec")));
  assert.equal(nearestAt([0, 10, 100], 40), 1);
  assert.equal(nearestAt([], 40), -1);
});

test("chart numbers: only numbers, in plain words", () => {
  assert.deepEqual(parseVals("1,2.5,x,,3"), [1, 2.5, 3]);
  assert.deepEqual(parseVals(null), []);
  assert.equal(valueText(1234, "misscored"), "1,234");
  assert.equal(valueText(2.5e12, "free"), "2.50 TB");
  assert.equal(valueText(5e9, "free"), "5.0 GB");
  assert.equal(valueText(43, "x265"), "43%");
  assert.equal(valueText(43.1, "x265"), "43.1%");
});

test("the x265 share's axis: its own values, at least 10 points, inside 0 to 100", () => {
  assert.deepEqual(chartRange([41, 42], "x265"), { lo: 37, hi: 47 });
  assert.deepEqual(chartRange([0, 0], "x265"), { lo: 0, hi: 10 });
  assert.deepEqual(chartRange([99, 100], "x265"), { lo: 90, hi: 100 });
  assert.deepEqual(chartRange([3, 97.2], "x265"), { lo: 3, hi: 98 });
  for (let a = 0; a <= 100; a += 0.7) {
    for (let b = a; b <= 100; b += 1.3) {
      const { lo, hi } = chartRange([a, b], "x265");
      assert.ok(lo >= 0 && hi <= 100 && lo <= a && hi >= b && hi - lo >= 10, `${a} to ${b}: ${lo} to ${hi}`);
    }
  }
});

test("free space spans a tenth of the most free, so a small move stays small", () => {
  const small = chartRange([7.88e12, 7.9e12], "free");
  assert.ok(small.hi - small.lo >= 0.79e12, "at least a tenth");
  assert.ok(small.lo < 7.88e12 && small.hi > 7.9e12);
  assert.deepEqual(chartRange([1e12, 8e12], "free"), { lo: 1e12, hi: 8e12 }); // a real move keeps its own span
  assert.equal(chartRange([0, 1e8], "free").lo, 0); // never under 0
  assert.equal(chartRange([1400, 1412], "cutoff").lo, 0); // a count starts at 0
});

test("the chart says what moved, from libraries with both days only", () => {
  const line = (lib, vals, at = [1, 5]) => ({ lib, vals, at });
  const libs = [line("a", [66.9, 68.6]), line("b", [40, 46]), line("late", [1, 90], [3, 5]), line("c", [12, 11.8])];
  assert.equal(
    movedWords(libs, "x265", 1, 5, "Dec 23"),
    "Moved most since Dec 23: b, up 6.0 points. Least: c, down 0.2 points.",
  );
  assert.equal(
    movedWords([line("a", [1200, 1190]), line("b", [212, 212])], "cutoff", 1, 5, "Dec 23"),
    "In all 1,412 files on Dec 23, 1,402 now. Moved most since Dec 23: a, down 10. Least: b, no change.",
  );
  assert.equal(movedWords([line("a", [3, 3]), line("b", [0, 0])], "misscored", 1, 5, "Dec 23"), "Nothing moved since Dec 23.");
  assert.equal(movedWords([line("a", [1, 2])], "cutoff", 1, 5, "Dec 23"), ""); // one library: the line says it
  assert.equal(movedWords(libs, "x265", 5, 5, "Dec 23"), ""); // one day
});

test("a What if line in plain words, a missing count as 0", () => {
  assert.equal(
    whatIfLine("radarr", { files_up: 3, files_down: 1, files_checked: 1200, grabs_up: 2 }),
    "radarr: 3 files would score up and 1 down (of 1,200). Recent grabs: 2 up, 0 down.",
  );
  // 1.1.9: the files that cross the line where upgrades stop
  assert.equal(
    whatIfLine("radarr", { files_down: 1200, files_checked: 1200, files_start: 1100 }),
    "radarr: 0 files would score up and 1,200 down (of 1,200). 1,100 more can be replaced by better releases, " +
      "0 no longer. Recent grabs: 0 up, 0 down.",
  );
});

test("What if waits its turn: one every WHATIF_GAP_MS, the first at once", () => {
  assert.equal(whatIfWait(1000, Number.NEGATIVE_INFINITY), 0);
  assert.equal(whatIfWait(1000, 0), WHATIF_GAP_MS - 1000);
  assert.equal(whatIfWait(10000, 0), 0);
  assert.equal(whatIfWait(500, 0, 400), 0);
  // the server allows about 30 a minute: the preview stays under it
  assert.ok(60000 / WHATIF_GAP_MS < 30);
});

test("a What if the server turned away as busy says so in plain words", () => {
  assert.equal(whatIfFailWords(new Error("/api/what-if: HTTP 429")), "Busy, try again in a moment.");
  assert.equal(WHATIF_BUSY, "Busy, try again in a moment.");
  assert.equal(
    whatIfFailWords(new Error("/api/what-if: HTTP 400")),
    "Can't show this here (/api/what-if: HTTP 400). What if says why.",
  );
  assert.equal(whatIfFailWords("x"), "Can't show this here (the read failed). What if says why.");
});

test("the Trends chart's y axis: counts from 0, free space its own span, never one number twice", () => {
  assert.deepEqual(chartRange([3, 12, 7], "misscored"), { lo: 0, hi: 12 });
  assert.deepEqual(chartRange([0, 0], "cutoff"), { lo: 0, hi: 1 });
  assert.deepEqual(chartRange([5e12, 8e12], "free"), { lo: 5e12, hi: 8e12 });
  const flat = chartRange([5e12, 5e12], "free");
  assert.ok(flat.hi > flat.lo);
  assert.deepEqual(chartRange([], "misscored"), { lo: 0, hi: 1 });
});

test("the Trends key: only libraries with a line get a swatch, the rest are named as no data yet", () => {
  const lines = [
    { lib: "every library", series: "free" },
    { lib: "radarr", series: "misscored" },
    { lib: "radarr", series: "cutoff" },
    { lib: "sonarr-4k", series: "cutoff" },
  ];
  const libs = ["radarr", "sonarr-4k"];
  assert.deepEqual(chartKey(lines, "misscored", libs), { drawn: ["radarr"], none: ["sonarr-4k"] });
  assert.deepEqual(chartKey(lines, "cutoff", libs), { drawn: ["radarr", "sonarr-4k"], none: [] });
  // the one-share free space line is drawn for free space only and covers every library
  assert.deepEqual(chartKey(lines, "free", libs), { drawn: ["every library"], none: [] });
  assert.deepEqual(chartKey(lines.slice(1), "free", libs), { drawn: [], none: ["radarr", "sonarr-4k"] });
});

test("the Trends chart's middle grid line is halfway", () => {
  assert.equal(midValue(0, 12), 6);
  assert.equal(midValue(0, 11), 5.5);
  assert.equal(midValue(5e12, 8e12), 6.5e12);
});

test("lines drawn on top of each other are named, in groups", () => {
  const lines = [
    { lib: "radarr", vals: [3, 2] },
    { lib: "anime", vals: [0, 0] },
    { lib: "4k", vals: [0, 0] },
    { lib: "sonarr", vals: [3, 1] },
  ];
  assert.deepEqual(sameLines(lines), [["anime", "4k"]]);
  assert.deepEqual(sameLines(lines.slice(0, 1)), []);
  assert.equal(andList(["a"]), "a");
  assert.equal(andList(["a", "b"]), "a and b");
  assert.equal(andList(["a", "b", "c"]), "a, b and c");
});

test("a long list's window: two draws at one scroll position pick the same rows", () => {
  const hs = new Array(1000).fill(50);
  const listTop = -20000; // the list's top, 20,000 px above the view
  const first = windowAt(hs, listTop, 800, 800);
  assert.equal(first.start, 384);
  // after the first draw the spacer above the drawn rows is padTop tall; its top edge is still the list's top
  const second = windowAt(hs, listTop, 800, 800);
  assert.deepEqual(second, first);
  // measured from the spacer's bottom edge (the old bug), the second draw jumped back to the list's start
  const wrong = windowAt(hs, listTop + first.padTop, 800, 800);
  assert.notEqual(wrong.start, first.start);
});

test("cr2 M12: a #fragment that isn't percent-encoding is taken as it is, never thrown", () => {
  assert.equal(hashId("#100%"), "100%");
  assert.equal(hashId("#r-fix-a%20b"), "r-fix-a b");
  assert.equal(hashId(""), "");
  assert.equal(hashId("#%E0%A4%A"), "%E0%A4%A");
});

test("cr2 H7: Jump to's list is drawn with nothing picked; the arrows pick from there", () => {
  assert.deepEqual(selectedFlags(-1, 3), ["false", "false", "false"]);
  assert.deepEqual(selectedFlags(1, 3), ["false", "true", "false"]);
  assert.equal(stepPick(-1, "ArrowDown", 3), 0);
  assert.equal(stepPick(-1, "ArrowUp", 3), 2);
  assert.equal(stepPick(2, "ArrowDown", 3), 0);
  assert.equal(stepPick(0, "ArrowUp", 3), 2);
  assert.equal(stepPick(-1, "ArrowDown", 0), -1);
});

test("cr2 H11: no key is the page's while a dialog is open, Escape included", () => {
  const free = { mods: false, composing: false, prevented: false, inField: false, dialogOpen: false };
  assert.equal(keyIsOurs(free), true);
  assert.equal(keyIsOurs({ ...free, dialogOpen: true }), false);
  assert.equal(keyIsOurs({ ...free, inField: true }), false);
  assert.equal(keyIsOurs({ ...free, mods: true }), false);
  assert.equal(keyIsOurs({ ...free, prevented: true }), false);
});

test("cr2 M11: the keys never act on a row that has left the list", () => {
  const shown = (/** @type {{ on: boolean }} */ r) => r.on;
  const gone = { on: false };
  const here = { on: true };
  assert.equal(keyRow(null, gone, shown), null);
  assert.equal(keyRow(null, here, shown), here);
  assert.equal(keyRow(here, gone, shown), here);
  assert.equal(keyRow(null, null, shown), null);
});

test("cr2 L6: Jump to's close after leaving the box is dropped when the focus comes back", () => {
  mock.timers.enable({ apis: ["setTimeout"] });
  try {
    let closed = 0;
    const t = oneTimer();
    t.set(() => {
      closed += 1;
    }, 150);
    mock.timers.tick(100);
    t.clear(); // focus back within 150 ms
    mock.timers.tick(200);
    assert.equal(closed, 0);
    t.set(() => {
      closed += 1;
    }, 150);
    t.set(() => {
      closed += 10;
    }, 150); // set again: only the latest runs
    mock.timers.tick(150);
    assert.equal(closed, 10);
  } finally {
    mock.timers.reset();
  }
});
