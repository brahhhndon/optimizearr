// node:test for the live-update modules' pure parts (ui/js/lib/live-*.mjs): pulse's shape check and back-off, the
// run time words as service.py fmt_secs writes them, and the log stream's lines.
import assert from "node:assert/strict";
import { test } from "node:test";
import { KEEP_LINES, lineClass, parseLines } from "../../../ui/js/lib/live-log.mjs";
import { asPulse, EVERY_MS, MAX_BACKOFF_MS, nextDelay } from "../../../ui/js/lib/live-pulse.mjs";
import { fmtSecs, rowTime } from "../../../ui/js/lib/live-tasks.mjs";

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
