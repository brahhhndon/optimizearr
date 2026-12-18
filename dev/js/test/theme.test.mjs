// node:test for the header's theme switch (ui/js/lib/quick-theme.mjs, 1.1.0 decision 7): the parts that decide.
import assert from "node:assert/strict";
import { test } from "node:test";
import { JS_POSTS } from "../../../ui/js/lib/net.mjs";
import {
  isChoice,
  isTheme,
  nextTheme,
  THEME_NEXT,
  THEME_PATH,
  THEME_SHORT,
  themeShort,
  themeWords,
} from "../../../ui/js/lib/quick-theme.mjs";

test("the switch posts only to its own route, which is in JS_POSTS", () => {
  assert.equal(THEME_PATH, "/ui/theme");
  assert.ok(JS_POSTS.includes(THEME_PATH));
});

test("dark, light, follow the browser, Settings' theme, and round again", () => {
  assert.deepEqual({ ...THEME_NEXT }, { dark: "light", light: "auto", auto: "settings", settings: "dark" });
  assert.equal(nextTheme("dark"), "light");
  assert.equal(nextTheme("light"), "auto");
  assert.equal(nextTheme("auto"), "settings");
  assert.equal(nextTheme("settings"), "dark");
  assert.equal(nextTheme("neon"), "dark"); // unknown counts as Settings' theme, as on the server
  assert.ok(isTheme("auto"));
  assert.ok(!isTheme("settings")); // not a theme a page shows
  assert.ok(isChoice("settings"));
  assert.ok(!isTheme("Dark"));
  assert.ok(!isChoice("Settings"));
  assert.ok(!isTheme(undefined));
});

test("the words match the server's", () => {
  assert.equal(themeWords("dark"), "Theme: dark. Switch to light (this browser only)");
  assert.equal(themeWords("light"), "Theme: light. Switch to follow your browser (this browser only)");
  assert.equal(themeWords("auto"), "Theme: follows your browser. Switch to Settings' theme (this browser only)");
  assert.equal(themeWords("settings"), "Theme: Settings' theme. Switch to dark (this browser only)");
});

test("a press skips a step that shows the same theme as now", () => {
  assert.equal(nextTheme("settings", "dark"), "light");
  assert.equal(nextTheme("settings", "light"), "dark");
  assert.equal(nextTheme("auto", "auto"), "dark");
  assert.equal(nextTheme("light", "light"), "auto");
  assert.equal(nextTheme("dark", "dark"), "light");
  assert.equal(nextTheme("settings"), "dark");
});

test("each state has its own short words beside the icon, naming a theme (service.py THEME_SHORT)", () => {
  assert.deepEqual(
    { ...THEME_SHORT },
    { dark: "Theme: Dark", light: "Theme: Light", auto: "Theme: Auto", settings: "Theme: from Settings" },
  );
  for (const w of Object.values(THEME_SHORT)) {
    assert.notEqual(w, "Settings"); // never a bare "Settings" beside the Settings gear (review 2, item 9)
  }
});

test("with no cookie the short words name Settings' theme (service.py theme_short)", () => {
  assert.equal(themeShort("settings", "dark"), "Theme: Dark (Settings)");
  assert.equal(themeShort("settings", "auto"), "Theme: Auto (Settings)");
  assert.equal(themeShort("settings"), "Theme: from Settings");
  assert.equal(themeShort("light", "dark"), "Theme: Light");
});
