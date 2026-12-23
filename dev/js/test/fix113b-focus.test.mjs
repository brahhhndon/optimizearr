// 1.1.3 (RANKS-2): a field the page itself gave the focus back to doesn't hold the next reload; one the owner uses does.
import assert from "node:assert/strict";
import { test } from "node:test";
import { holdReason, pageFocus } from "../../../ui/js/lib/live-pulse.mjs";

function field() {
  const on = {};
  return {
    on,
    matches: () => true,
    focus() {
      globalThis.document.activeElement = this;
    },
    addEventListener(t, f) {
      on[t] = [...(on[t] ?? []), f];
    },
    fire(t) {
      for (const f of on[t] ?? []) {
        f();
      }
    },
  };
}

function page() {
  globalThis.document = {
    body: {},
    activeElement: null,
    hidden: false,
    forms: [],
    querySelector: () => null,
  };
  globalThis.location = { search: "" };
}

test("the page's own focus never holds a reload; the first key in it does", () => {
  page();
  const el = field();
  document.activeElement = el;
  assert.equal(holdReason(), "focus"); // the owner's own focus
  pageFocus(el);
  assert.notEqual(holdReason(), "focus");
  el.fire("keydown");
  assert.equal(holdReason(), "focus");
});

test("the control is forgotten once the focus moves on, not when the window loses it", () => {
  page();
  const el = field();
  let left = 0;
  pageFocus(el, () => {
    left += 1;
  });
  el.fire("blur"); // another tab: still the active element
  assert.equal(left, 0);
  document.activeElement = null;
  el.fire("blur");
  assert.equal(left, 1);
});
