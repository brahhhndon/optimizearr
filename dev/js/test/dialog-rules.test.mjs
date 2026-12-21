// node:test for ui/js/lib/dialog-rules.mjs (1.1.0 PR 7): routes, links, quality size checks and a slow button's words.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  inplaceRoute,
  routeOf,
  safeLink,
  sizeProblem,
  sizeValue,
  slowWords,
  stagesChange,
} from "../../../ui/js/lib/dialog-rules.mjs";

test("a form's route, without the url base", () => {
  assert.equal(routeOf("/fix/ignore", ""), "/fix/ignore");
  assert.equal(routeOf("/oa/fix/ignore", "/oa"), "/fix/ignore");
  assert.equal(routeOf("/fix/ignore", "/oa"), "");
  assert.equal(routeOf("/oafix/ignore", "/oa"), "");
  for (const bad of [
    "//evil/fix/ignore",
    "https://x/fix/ignore",
    "fix/ignore",
    "/fix/ignore?x=1",
    "/a#b",
    "/a\\b",
    "",
  ]) {
    assert.equal(routeOf(bad, ""), "", bad);
  }
});

test("an in-place press: the button's formaction first, and /act only as Search now's own route", () => {
  const posts = ["/fix/ignore-bulk", "/changes/overlay-bulk", "/act/search-now"];
  const sn = "/act/search-now";
  assert.equal(inplaceRoute("/fix/ignore-bulk", null, "", posts, sn), "/fix/ignore-bulk");
  assert.equal(inplaceRoute("/fix/ignore-bulk", "/changes/overlay-bulk", "", posts, sn), "/changes/overlay-bulk");
  // a bar's other button (a command to the arrs, a confirm) posts as a page
  assert.equal(inplaceRoute("/fix/ignore-bulk", "/fix/bulk-act", "", posts, sn), "");
  assert.equal(inplaceRoute("/act", null, "", posts, sn), sn);
  assert.equal(inplaceRoute("/oa/act", undefined, "/oa", posts, sn), sn);
  assert.equal(inplaceRoute("/fix/ignore-bulk", "/act", "", posts, sn), "");
  assert.equal(inplaceRoute("/act", null, "", ["/fix/ignore-bulk"], sn), "");
  assert.equal(inplaceRoute("/act/search-now", null, "", posts, sn), sn);
  assert.equal(inplaceRoute("/settings/config", null, "", posts, sn), "");
  assert.equal(inplaceRoute("https://x/act", null, "", posts, sn), "");
});

test("a link from the server's answer is one of the page's own plain paths", () => {
  assert.equal(safeLink("/changes"), "/changes");
  assert.equal(safeLink("/changes?at=staged"), "/changes?at=staged");
  for (const bad of ["//evil", "https://evil/", "javascript:alert(1)", "/a b", "/a'b", 5, null, "changes"]) {
    assert.equal(safeLink(bad), "", String(bad));
  }
});

test("a size field as typed", () => {
  assert.deepEqual(sizeValue("", true), { kind: "blank" });
  assert.deepEqual(sizeValue(" none ", true), { kind: "none" });
  assert.deepEqual(sizeValue("none", false), { kind: "bad" });
  assert.deepEqual(sizeValue("12.5", false), { kind: "num", value: 12.5 });
  assert.deepEqual(sizeValue("-1", false), { kind: "bad" });
  assert.deepEqual(sizeValue("1e3", false), { kind: "bad" });
});

test("min ≤ preferred ≤ max", () => {
  assert.equal(sizeProblem("", "", ""), null);
  assert.equal(sizeProblem("5", "20", "none"), null);
  assert.equal(sizeProblem("5", "", "40"), null);
  assert.equal(sizeProblem("5", "5", "5"), null);
  assert.equal(sizeProblem("10", "5", "")?.field, "preferred");
  assert.equal(sizeProblem("", "30", "20")?.field, "max");
  assert.equal(sizeProblem("30", "", "20")?.field, "max");
  assert.equal(sizeProblem("none", "", "")?.field, "min");
  assert.equal(sizeProblem("", "x", "")?.field, "preferred");
  assert.match(sizeProblem("10", "5", "")?.text ?? "", /below Min/);
});

test("a slow button's words", () => {
  assert.equal(slowWords(0, "1–2 min"), "Working… 0 s (usually 1–2 min)");
  assert.equal(slowWords(75.4, ""), "Working… 1 min 15 s");
});

test("a press that stages a change refreshes the Changes count (1.1.2, item 54)", () => {
  for (const r of [
    "/changes/score",
    "/changes/decision",
    "/changes/move",
    "/changes/custom-tier",
    "/changes/legacy-step",
    "/changes/overlay-bulk",
    "/changes/format-choice",
  ]) {
    assert.equal(stagesChange(r), true, r);
  }
  for (const r of ["/changes/", "/changes", "/fix/ignore", "/jobs/run", "/ui/theme", "", "/act/search-now"]) {
    assert.equal(stagesChange(r), false, r);
  }
});
