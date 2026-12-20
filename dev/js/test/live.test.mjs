// node:test for the live-update modules' pure parts (ui/js/lib/live-*.mjs): pulse's shape check and back-off, the
// run time words as service.py fmt_secs writes them, and the log stream's lines.
import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { KEEP_LINES, LIVE_WORDS, lineClass, mayReopen, parseLines, trimLines } from "../../../ui/js/lib/live-log.mjs";
import {
  asPulse,
  EVERY_MS,
  FREE_RELOADS,
  fieldChanged,
  MAX_BACKOFF_MS,
  MIN_AGE_MS,
  nextDelay,
  RESET_MS,
  reloadGap,
  stopped,
} from "../../../ui/js/lib/live-pulse.mjs";
import { fmtSecs, rowTime, workingPage } from "../../../ui/js/lib/live-tasks.mjs";
import { HttpError } from "../../../ui/js/lib/net.mjs";

const PULSE = {
  v: 1,
  gen: "g",
  state: "s",
  running: null,
  nav: { links: {}, groups: [], mfix: null },
  foot: [],
  queue: [],
};

test("a pulse is taken only in the shape the server sends", () => {
  assert.equal(asPulse(PULSE), PULSE);
  for (const bad of [null, "x", 5, [], {}, { ...PULSE, v: 2 }, { ...PULSE, gen: 1 }, { ...PULSE, nav: null }]) {
    assert.equal(asPulse(bad), null);
  }
  assert.equal(asPulse({ ...PULSE, queue: "x" }), null);
});

test("polls back off after errors, to a minute at most", () => {
  assert.equal(nextDelay(EVERY_MS, 0), EVERY_MS);
  assert.equal(nextDelay(EVERY_MS, 1), 2 * EVERY_MS);
  assert.equal(nextDelay(EVERY_MS, 2), 4 * EVERY_MS);
  assert.equal(nextDelay(EVERY_MS, 50), MAX_BACKOFF_MS);
});

test("run times read as fmt_secs writes them", () => {
  assert.equal(fmtSecs(0), "0s");
  assert.equal(fmtSecs(45), "45s");
  assert.equal(fmtSecs(134), "2m 14s");
  assert.equal(fmtSecs(65), "1m 05s");
  assert.equal(fmtSecs(3780), "1h 3m");
  assert.equal(fmtSecs(-5), "0s");
});

test("the running row counts up; the others keep the server's words", () => {
  const row = {
    pos: "",
    job: "audit",
    label: "Audit",
    chip: false,
    state: "running",
    src: "Run now",
    time: "x",
    log: false,
    since: "14:03",
    started: 1000,
    age: 120,
  };
  // the server's seconds so far, and the time since that pulse came in: no clock read against the server's
  assert.equal(rowTime(row, 14), "since 14:03, 2m 14s so far");
  assert.equal(rowTime(row, 0), "since 14:03, 2m 00s so far");
  assert.equal(rowTime(row, -30), "since 14:03, 2m 00s so far"); // never counts back
  // a pulse without age (an older server): the server's own words
  assert.equal(rowTime({ ...row, age: null }, 14), "x");
  assert.equal(
    rowTime({ ...row, state: "waiting", since: null, started: null, age: null, time: "about 3 minutes left" }, 5),
    "about 3 minutes left",
  );
});

test("log lines: classes as log_view marks them, and only the server's shape", () => {
  assert.equal(lineClass(0), "");
  assert.equal(lineClass(1), "lerr");
  assert.equal(lineClass(2), "lrun");
  assert.deepEqual(parseLines('{"lines":[["a",0],["b",1]],"skipped":false}'), {
    lines: [
      ["a", 0],
      ["b", 1],
    ],
    skipped: false,
  });
  assert.deepEqual(parseLines('{"lines":[["a",0],[1,1],"c",["d"]],"skipped":true}'), {
    lines: [["a", 0]],
    skipped: true,
  });
  assert.deepEqual(parseLines("not json"), { lines: [], skipped: false });
  assert.deepEqual(parseLines("null"), { lines: [], skipped: false });
  assert.ok(KEEP_LINES >= 400); // at least what the page shows (LOG_LINES)
});

/**
 * A <pre> as the log box holds it: spans (1) and the line breaks between them (3).
 * @param {number[]} kinds
 */
function fakePre(kinds) {
  const nodes = kinds.map((nodeType) => ({
    nodeType,
    remove() {
      nodes.splice(nodes.indexOf(this), 1);
    },
  }));
  return {
    nodes,
    get firstChild() {
      return nodes[0] ?? null;
    },
    querySelectorAll: () => ({ length: nodes.filter((n) => n.nodeType === 1).length }),
  };
}

test("cr2 L7: a trimmed log keeps its lines and never starts with an empty line", () => {
  const pre = fakePre([1, 3, 1, 3, 1, 3, 1]); // four lines
  trimLines(pre, 2);
  assert.deepEqual(
    pre.nodes.map((n) => n.nodeType),
    [1, 3, 1],
  );
  const same = fakePre([1, 3, 1]);
  trimLines(same, 4);
  assert.equal(same.nodes.length, 3);
});

test("cr2 M13: the log stream stays shut after the login ends, and may try again after a 503", () => {
  assert.equal(mayReopen(new HttpError("/ui/api/pulse: HTTP 401", 401)), false);
  assert.equal(mayReopen(null), true);
  assert.equal(mayReopen(new HttpError("/ui/api/log-stream: HTTP 503", 503)), true);
  assert.match(LIVE_WORDS, /New lines appear/);
});

test("cr2 L5: the Working… page's count stops when the result is in", () => {
  const g = /** @type {any} */ (globalThis);
  mock.timers.enable({ apis: ["setInterval", "Date"] });
  /** @type {((p: any) => void)[]} */
  const heard = [];
  const note = { className: "", textContent: "" };
  try {
    let reloads = 0;
    g.location = { reload: () => (reloads += 1) };
    g.document = {
      getElementById: () => ({
        dataset: { age: "3" },
        closest: () => ({ querySelector: () => ({ append() {} }) }),
      }),
      createElement: () => note,
    };
    workingPage((fn) => heard.push(fn));
    mock.timers.tick(2000);
    assert.match(note.textContent, /^Still working: /);
    heard[0]({ act: { done: true } });
    assert.equal(note.textContent, "Done: opening the result…");
    assert.equal(reloads, 1);
    mock.timers.tick(5000); // a reload slower than a second: the words stay
    assert.equal(note.textContent, "Done: opening the result…");
  } finally {
    mock.timers.reset();
    delete g.document;
    delete g.location;
  }
});

test("item 43: a page reloads itself soon after a change, slower when it keeps reloading", () => {
  const now = 1_000_000;
  // a page opened by hand (no record) or long after its last reload: the first of the count
  assert.deepEqual(reloadGap(null, now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap({ n: 9, at: now - RESET_MS }, now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap("odd", now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap({ n: 2, at: "x" }, now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap({ n: 2, at: now + 5000 }, now), { n: 1, gap: MIN_AGE_MS }); // a clock that went back
  // a few in a row are free; past those each waits twice as long, never over a minute
  assert.equal(reloadGap({ n: FREE_RELOADS - 1, at: now - 5000 }, now).gap, MIN_AGE_MS);
  assert.equal(reloadGap({ n: FREE_RELOADS, at: now - 5000 }, now).gap, 2 * MIN_AGE_MS);
  assert.equal(reloadGap({ n: FREE_RELOADS + 1, at: now - 5000 }, now).gap, 4 * MIN_AGE_MS);
  assert.equal(reloadGap({ n: 500, at: now - 5000 }, now).gap, MAX_BACKOFF_MS);
  assert.equal(reloadGap({ n: 4, at: now - 5000 }, now).n, 5);
});

test("item 43: ?norefresh=1 (Stop auto-refresh) stops the reload, nothing else does", () => {
  assert.equal(stopped("?norefresh=1"), true);
  assert.equal(stopped("?job=sweep&norefresh=1"), true);
  assert.equal(stopped("?norefresh=yes"), false);
  assert.equal(stopped("?at=plan"), false);
  assert.equal(stopped(""), false);
});

test("item 43: a field the owner changed holds the reload; the address may carry it", () => {
  const post = { method: "post" };
  const get = { method: "get" };
  const text = (value, defaultValue, form = post, name = "n") => ({ name, type: "text", value, defaultValue, form });
  assert.equal(fieldChanged(text("a", "a")), false);
  assert.equal(fieldChanged(text("ab", "a")), true);
  assert.equal(fieldChanged(text("ab", "a", post, "")), false); // unnamed: never sent
  assert.equal(fieldChanged({ name: "x", type: "hidden", value: "2", defaultValue: "1" }), false);
  assert.equal(fieldChanged({ name: "x", type: "submit", value: "2", defaultValue: "1" }), false);
  // a tick box or a radio, against how the page drew it
  assert.equal(fieldChanged({ name: "id", type: "checkbox", checked: true, defaultChecked: false }), true);
  assert.equal(fieldChanged({ name: "id", type: "checkbox", checked: true, defaultChecked: true }), false);
  assert.equal(fieldChanged({ name: "r", type: "radio", checked: false, defaultChecked: true }), true);
  // a GET form's field that the address already holds (a filter kept there) comes back with the reload
  const params = new URLSearchParams("?q=megusta");
  assert.equal(fieldChanged(text("megusta", "", get, "q"), params), false);
  assert.equal(fieldChanged(text("megus", "", get, "q"), params), true);
  assert.equal(fieldChanged(text("megusta", "", post, "q"), params), true); // a POST form's is the owner's input
  // a select: against its selected option, or the first when none is marked
  const opt = (selected, defaultSelected) => ({ selected, defaultSelected });
  const sel = (options, selectedIndex, multiple = false) => ({
    name: "s",
    type: "select-one",
    tagName: "SELECT",
    options,
    selectedIndex,
    multiple,
  });
  assert.equal(fieldChanged(sel([opt(true, false), opt(false, false)], 0)), false);
  assert.equal(fieldChanged(sel([opt(false, false), opt(true, false)], 1)), true);
  assert.equal(fieldChanged(sel([opt(false, false), opt(true, true)], 1)), false);
  assert.equal(fieldChanged(sel([opt(true, false), opt(false, true)], 0)), true);
  assert.equal(fieldChanged({ name: "f", type: "file", files: { length: 1 } }), true);
  assert.equal(fieldChanged({ name: "f", type: "file", files: { length: 0 } }), false);
  assert.equal(fieldChanged({ name: "t", type: "textarea", value: "x", defaultValue: "" }), true);
});
