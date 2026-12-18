// node:test for the quick wins (ui/js/lib/quick-*.mjs, 1.1.0 PR 5): the parts that decide, without a page.
import assert from "node:assert/strict";
import { test } from "node:test";
import { capOf, countWords, rangeOf, sizeWords } from "../../../ui/js/lib/quick-bulk.mjs";
import { COPYABLE, copyText } from "../../../ui/js/lib/quick-copy.mjs";
import { AUTO_GO, fieldFor, getUrl, guardsUnsaved, selectChanged } from "../../../ui/js/lib/quick-forms.mjs";
import { nextWidth, WIDTH_PATH } from "../../../ui/js/lib/quick-header.mjs";
import { FLASH_FLAGS, withoutFlash } from "../../../ui/js/lib/quick-menus.mjs";
import {
  compareKeys,
  filterTerms,
  flipDir,
  linkDir,
  parseNumber,
  rowMatches,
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
  assert.equal(parseNumber("850 MB saved"), 850e6);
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
  assert.equal(countWords(3, 12.4e9, 200), "3 selected · 12.4 GB · cap 200");
  assert.equal(countWords(1, null, null), "1 selected");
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
