// node:test for ui/js/lib/power-jump.mjs (1.1.2 batch H): the jump box's matching over the fixed index.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { bareLabel, enterOpens, firstPick, indexEntries, matchEntries } from "../../../ui/js/lib/power-jump.mjs";

const ix = {
  p: [
    ["Ladder › Organize", "/ladder?tab=own", "order"],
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
  assert.deepEqual(one.map((x) => x.href), ["/ladder?tab=own"]);
  assert.equal(firstPick(one.length, 0), 0);
  const g = matchEntries(e, "tigole", 6);
  assert.ok(g.length && g[0].href.startsWith("/ladder?tab=groups&q=Tigole"), JSON.stringify(g));
  assert.equal(matchEntries(e, "quaran", 6)[0].href, "/settings?tab=general#quarantine");
});

test("a link's label without its badge count", () => {
  assert.equal(bareLabel("To fix 9"), "To fix");
});

test("APPS-3: Enter opens the picked entry only while the list was made for the text in the box", () => {
  assert.equal(enterOpens(0, "queue", " queue "), true);
  assert.equal(enterOpens(0, "que", "queue"), false); // typed on since: Find for "queue"
  assert.equal(enterOpens(0, "queue", ""), false);
  assert.equal(enterOpens(-1, "queue", "queue"), false); // nothing picked: the box is sent as typed
});

const shared = JSON.parse(readFileSync(new URL("../../../tests/jump_words.json", import.meta.url), "utf8"));

test("1.2.10 (X4-1): the shared words open the same place as in Find", () => {
  const e = indexEntries(shared, shared.fields);
  for (const [q, href] of shared.first) {
    assert.equal(matchEntries(e, q, 6)[0]?.href, href, q);
  }
  const [hit] = matchEntries(e, "grace period", 6);
  assert.equal(hit.label, "Settings › Leaving Soon rules · Grace period (days)");
  assert.equal(matchEntries(e, "quarantine", 6)[0].label, "Settings › Quarantine"); // by its own name: as it was
  const stop = matchEntries(e, "stop", 6);
  assert.equal(new Set(stop.map((x) => x.href)).size, stop.length);
  assert.equal(stop[0].label, "Settings › Pause all changes");
});

test("U3-1: everyday phrases find their page, and a title finds none", () => {
  const e = indexEntries(shared, shared.fields);
  for (const [q, href] of shared.everyday) {
    assert.ok(matchEntries(e, q, 6).some((x) => x.href === href), q);
  }
  for (const q of shared.no_page) {
    assert.deepEqual(matchEntries(e, q, 6), [], q);
  }
});

test("U3-1: the word that found a page is shown, and a page without every word is never picked", () => {
  const e = indexEntries(shared, shared.fields);
  const [codec] = matchEntries(e, "codec", 6);
  assert.deepEqual([codec.label, codec.sub, codec.loose], ["Storage", "matches “codec”", undefined]);
  assert.equal(matchEntries(e, "storage", 6)[0].sub, undefined); // its name says it
  const [big] = matchEntries(e, "where are the biggest movie files", 6);
  assert.deepEqual([big.label, big.sub, big.loose], ["Storage", "matches “biggest”", true]);
  // a rank or group keeps its own words, and is found by its name only
  const g = indexEntries({ g: "Tigole" });
  assert.equal(matchEntries(g, "tigole", 6)[0].sub, "release group → Ladder");
  assert.deepEqual(matchEntries(g, "a group of movies", 6), []);
});

test("X4-1: a broken list of names is left out, and without one the box finds what it did", () => {
  const card = "/settings?tab=rules&open=leaving_soon#int-leaving_soon";
  const p = { p: [["Settings › Leaving Soon rules", card, ""]] };
  /** @type {unknown[]} */
  const broken = [
    null,
    "text",
    { a: 1 },
    [["https://evil.example/", [["", "Grace period"]]]],
    [[card, "Grace period"]],
    [[card, [["a b", "Grace period"], ["", 5], ["", ""], "Grace period", null]]],
  ];
  for (const x of broken) {
    const e = indexEntries(/** @type {any} */ (p), x);
    assert.deepEqual(matchEntries(e, "grace", 6), [], JSON.stringify(x));
    assert.equal(matchEntries(e, "leaving", 6)[0].href, card);
  }
  assert.equal(matchEntries(indexEntries(/** @type {any} */ (p), [[card, [["", "Grace period"]]]]), "grace", 6)[0].href, card);
});
