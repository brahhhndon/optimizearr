// @ts-check
// The header's theme switch (1.1.0, decision 7): the server puts it in every page's header as a plain form (one
// button, theme=<the next one>, back=<this page>), so with script off it posts to /ui/theme and comes back here.
// With script on, this sends the same choice in place (/ui/theme is in JS_POSTS: a cookie for this browser, nothing
// in the config) and changes <html data-theme> at once. The button's data-now is what this browser chose (dark,
// light, auto, or "settings": no cookie, Settings' theme); its icon follows data-now in the stylesheet.

import { postForm } from "./net.mjs";

export const THEME_PATH = "/ui/theme";

/** dark → light → follow the browser → Settings' theme → dark: service.py THEME_NEXT */
export const THEME_NEXT = Object.freeze({ dark: "light", light: "auto", auto: "settings", settings: "dark" });

/** @typedef {"dark" | "light" | "auto"} Theme */
/** @typedef {Theme | "settings"} Choice */

/**
 * Is this one of the three themes a page can show?
 * @param {unknown} t
 * @returns {t is Theme}
 */
export function isTheme(t) {
  return t === "dark" || t === "light" || t === "auto";
}

/**
 * Is this one of the switch's four states (a theme, or Settings' theme)?
 * @param {unknown} c
 * @returns {c is Choice}
 */
export function isChoice(c) {
  return isTheme(c) || c === "settings";
}

/**
 * The state a press goes to from the one now (anything unknown counts as Settings' theme, as the server does).
 * @param {unknown} now
 * @returns {Choice}
 */
export function nextTheme(now) {
  return isChoice(now) ? /** @type {Choice} */ (THEME_NEXT[now]) : "dark";
}

/**
 * The button's words for the state now: service.py theme_switch_html.
 * @param {Choice} now
 * @returns {string}
 */
export function themeWords(now) {
  /** @type {Record<Choice, string>} */
  const nowWords = { dark: "dark", light: "light", auto: "follows your browser", settings: "Settings' theme" };
  /** @type {Record<Choice, string>} */
  const toWords = { dark: "dark", light: "light", auto: "follow your browser", settings: "Settings' theme" };
  return `Theme: ${nowWords[now]}. Switch to ${toWords[nextTheme(now)]} (this browser only)`;
}

function init() {
  const form = document.querySelector("header.top form.thm");
  const btn = form?.querySelector("button.thm");
  if (!(form instanceof HTMLFormElement) || !(btn instanceof HTMLButtonElement)) {
    return;
  }
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const want = btn.value;
    if (!isChoice(want) || btn.disabled) {
      return;
    }
    btn.disabled = true;
    try {
      const r = await postForm(THEME_PATH, { theme: want });
      if (r.ok) {
        /** @type {unknown} */
        const a = await r.json();
        // the theme the page shows now: the one chosen, or Settings' own (the server says which)
        const shows = a && typeof a === "object" && "theme" in a ? a.theme : undefined;
        if (isTheme(shows)) {
          document.documentElement.dataset.theme = shows;
        }
        btn.dataset.now = want;
        btn.value = nextTheme(want);
        const words = themeWords(want);
        btn.title = words;
        btn.setAttribute("aria-label", words);
      }
    } catch {
      // no answer: the page stays as it was
    } finally {
      btn.disabled = false;
    }
  });
}

if (typeof document !== "undefined") {
  init();
}
