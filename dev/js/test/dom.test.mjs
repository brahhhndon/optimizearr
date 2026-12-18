// node:test for ui/js/lib/dom.mjs: text only, bidi controls made visible as service.py _e does.
import assert from "node:assert/strict";
import { test } from "node:test";
import { BIDI_CODES, showText } from "../../../ui/js/lib/dom.mjs";

test("bidi controls become visible markers", () => {
  assert.equal(showText("a‮b"), "a⟨U+202E⟩b");
  assert.equal(showText("‎"), "⟨U+200E⟩");
  assert.equal(showText("؜"), "⟨U+061C⟩");
  for (const c of BIDI_CODES) {
    assert.ok(!showText(String.fromCodePoint(c)).includes(String.fromCodePoint(c)));
  }
});

test("everything else is kept as it is, markup included (it is text)", () => {
  assert.equal(showText("<b>x</b> & 'y'"), "<b>x</b> & 'y'");
  assert.equal(showText("Dune.2021.1080p.x265-SEV"), "Dune.2021.1080p.x265-SEV");
  assert.equal(showText(null), "");
  assert.equal(showText(undefined), "");
  assert.equal(showText(5), "5");
  assert.equal(showText("\u{1F600}"), "\u{1F600}");
});
