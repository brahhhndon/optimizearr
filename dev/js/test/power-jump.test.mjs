// node:test for ui/js/lib/power-jump.mjs (1.1.2 batch H): the jump box's matching over the fixed index.
import assert from "node:assert/strict";
import { test } from "node:test";
import { bareLabel, firstPick, indexEntries, matchEntries } from "../../../ui/js/lib/power-jump.mjs";

const ix = {
  p: [
    ["Ranks › Organize", "/tiers/organize", "order"],
    ["Undo an apply", "/backups", "restore"],
    ["Settings › Quarantine", "/settings?tab=general#quarantine", "expire"],
  ],
  j: [["verify", "Config check"]],
  g: "Tigole QxR",
  r: ["x265 Tier 1"],
};

test("a page, a group and a Settings place are found by a few letters", () => {
  const e = indexEntries(ix);
  const one = matchEntries(e, "organ", 6);
  assert.deepEqual(one.map((x) => x.href), ["/tiers/organize"]);
  assert.equal(firstPick(one.length, 0), 0);
  const g = matchEntries(e, "tigole", 6);
  assert.ok(g.length && g[0].href.startsWith("/tiers?q=Tigole"), JSON.stringify(g));
  assert.equal(matchEntries(e, "quaran", 6)[0].href, "/settings?tab=general#quarantine");
});

test("a link's label without its badge count", () => {
  assert.equal(bareLabel("To fix 9"), "To fix");
});
