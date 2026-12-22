// node:test for page parts that read a little of the page: the bulk bar's count, the log stream's stop note and the
// sidebar's links (ui/js/lib/quick-bulk.mjs, live-log.mjs, live-nav.mjs). The DOM is faked thinly where needed.
import assert from "node:assert/strict";
import { test } from "node:test";
import { stoppedWords } from "../../../ui/js/lib/live-log.mjs";
import { pageHref, runPillAt } from "../../../ui/js/lib/live-nav.mjs";
import { HttpError, LOGIN_WORDS } from "../../../ui/js/lib/net.mjs";
import { countWords } from "../../../ui/js/lib/quick-bulk.mjs";

test("the bulk bar counts the ticks the filter hides apart: a press leaves them out", () => {
  assert.equal(countWords(3, null), "3 selected");
  assert.equal(countWords(3, null, 2), "3 selected · 2 hidden by the filter, not sent");
  assert.equal(countWords(1, 2e9, 1), "1 selected · 2.0 GB · 1 hidden by the filter, not sent");
  // R2 S05-10: no bar-wide "cap N"; each button's cap is on the caps line
  assert.doesNotMatch(countWords(3, 12.4e9, 0), /cap/);
});

test("the log stream's stop note says to log in again after a 401, else to reload", () => {
  assert.equal(stoppedWords(new HttpError("/ui/api/pulse: HTTP 401", 401)), LOGIN_WORDS);
  assert.match(stoppedWords(null), /Reload the page/);
  assert.doesNotMatch(stoppedWords(null), /too many/);
  assert.match(stoppedWords(new Error("offline")), /Reload the page/);
});

test("the sidebar's links stay the page's own paths, under the url base", () => {
  const g = /** @type {any} */ (globalThis);
  try {
    g.document = { querySelector: () => ({ getAttribute: () => "/oa" }) };
    assert.equal(pageHref("/system/tasks#job-audit"), "/oa/system/tasks#job-audit");
    assert.equal(pageHref("//evil.example/x"), "/oa/");
    assert.equal(pageHref("/a\\b"), "/oa/");
    g.document = { querySelector: () => null };
    assert.equal(pageHref("/fix?tab=all"), "/fix?tab=all");
  } finally {
    delete g.document;
  }
});

test("the running pill goes before the held pill, as the server writes them (runpill, heldpill, div.hl)", () => {
  const hl = { id: "hl" };
  const held = { id: "held" };
  /** @param {Record<string, object>} nodes */
  const head = (nodes) => /** @type {any} */ ({ querySelector: (/** @type {string} */ s) => nodes[s] ?? null });
  assert.equal(runPillAt(head({ ":scope > div.hl": hl, ":scope > .heldpill": held })), held);
  assert.equal(runPillAt(head({ ":scope > div.hl": hl })), hl);
  assert.equal(runPillAt(head({})), null);
});
