// node:test for the header's theme switch (ui/js/lib/quick-theme.mjs, 1.1.0 decision 7): the parts that decide.
import assert from "node:assert/strict";
import { test } from "node:test";
import { JS_POSTS } from "../../../ui/js/lib/net.mjs";
import { isTheme, nextTheme, THEME_NEXT, THEME_PATH, themeWords } from "../../../ui/js/lib/quick-theme.mjs";

test("the switch posts only to its own route, which is in JS_POSTS", () => {
  assert.equal(THEME_PATH, "/ui/theme");
  assert.ok(JS_POSTS.includes(THEME_PATH));
});

test("dark, light, follow the browser, and round again", () => {
  assert.deepEqual({ ...THEME_NEXT }, { dark: "light", light: "auto", auto: "dark" });
  assert.equal(nextTheme("dark"), "light");
  assert.equal(nextTheme("light"), "auto");
  assert.equal(nextTheme("auto"), "dark");
  assert.equal(nextTheme("neon"), "light"); // unknown counts as dark, as on the server
  assert.ok(isTheme("auto"));
  assert.ok(!isTheme("Dark"));
  assert.ok(!isTheme(undefined));
});

test("the words match the server's", () => {
  assert.equal(themeWords("dark"), "Theme: dark. Switch to light (this browser only)");
  assert.equal(themeWords("light"), "Theme: light. Switch to follow your browser (this browser only)");
  assert.equal(themeWords("auto"), "Theme: follows your browser. Switch to dark (this browser only)");
});
