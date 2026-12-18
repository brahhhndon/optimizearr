// @ts-check
// The header's theme switch (1.1.0, decision 7): the server puts it in every page's header as a plain form (one
// button, theme=<the next one>, back=<this page>), so with script off it posts to /ui/theme and comes back here.
// With script on, this sends the same choice in place (/ui/theme is in JS_POSTS: a cookie for this browser, nothing
// in the config) and changes <html data-theme> at once. The button's icon follows data-theme in the stylesheet.

import { postForm } from "./net.mjs";

export const THEME_PATH = "/ui/theme";

/** dark → light → follow the browser → dark: service.py THEME_NEXT */
export const THEME_NEXT = Object.freeze({ dark: "light", light: "auto", auto: "dark" });

/** @typedef {"dark" | "light" | "auto"} Theme */

/**
 * Is this one of the three themes?
 * @param {unknown} t
 * @returns {t is Theme}
 */
export function isTheme(t) {
  return t === "dark" || t === "light" || t === "auto";
}

/**
 * The theme a press goes to from the one shown now (anything unknown counts as dark, as the server does).
 * @param {unknown} now
 * @returns {Theme}
 */
export function nextTheme(now) {
  return isTheme(now) ? /** @type {Theme} */ (THEME_NEXT[now]) : "light";
}

/**
 * The button's words for the theme shown now: service.py theme_switch_html.
 * @param {Theme} now
 * @returns {string}
 */
export function themeWords(now) {
  /** @type {Record<Theme, string>} */
  const nowWords = { dark: "dark", light: "light", auto: "follows your browser" };
  /** @type {Record<Theme, string>} */
  const toWords = { dark: "dark", light: "light", auto: "follow your browser" };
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
    if (!isTheme(want) || btn.disabled) {
      return;
    }
    btn.disabled = true;
    try {
      const r = await postForm(THEME_PATH, { theme: want });
      if (r.ok) {
        document.documentElement.dataset.theme = want;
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
