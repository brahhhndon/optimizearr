// @ts-check
// The header's theme switch (1.1.0, decision 7): the server puts it in every page's header as a plain form (one
// button, theme=<the next one>, back=<this page>), so with script off it posts to /ui/theme and comes back here.
// With script on, this sends the same choice in place (/ui/theme is in JS_POSTS: a cookie for this browser, nothing
// in the config) and changes <html data-theme> at once. The button's data-now is what this browser chose (dark,
// light, auto, or "settings": no cookie, Settings' theme); its icon follows data-now in the stylesheet.

import { showToast } from "./dialog-toast.mjs";
import { setText } from "./dom.mjs";
import { postForm, statusWords } from "./net.mjs";

export const THEME_PATH = "/ui/theme";
const REFUSED_WORDS = "The theme didn't change. Reload the page and press it again.";
const UNREACHED_WORDS = "The page couldn't be reached. Check the connection, then reload the page.";

/** dark → light → follow the browser → Settings' theme → dark: service.py THEME_NEXT */
export const THEME_NEXT = Object.freeze({ dark: "light", light: "auto", auto: "settings", settings: "dark" });

/** @typedef {"dark" | "light" | "auto"} Theme */
/** @typedef {Theme | "settings"} Choice */

/** the short words beside the icon on a wide screen: service.py THEME_SHORT (a theme, never a bare "Settings") */
export const THEME_SHORT = Object.freeze({
  dark: "Theme: Dark",
  light: "Theme: Light",
  auto: "Theme: Auto",
  settings: "Theme: from Settings",
});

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
 * The state a press goes to from the one now (anything unknown counts as Settings' theme, as the server does),
 * skipping a step that would show the same theme as now (service.py theme_next): every press changes the page.
 * @param {unknown} now
 * @param {unknown} [settingsTheme] Settings' theme (the button's data-settings); unknown: nothing is skipped
 * @returns {Choice}
 */
export function nextTheme(now, settingsTheme) {
  const from = isChoice(now) ? now : "settings";
  /** @param {Choice} c */
  const shows = (c) => (c === "settings" ? settingsTheme : c);
  let nxt = /** @type {Choice} */ (THEME_NEXT[from]);
  for (let i = 0; i < 3; i++) {
    if (!isTheme(settingsTheme) || shows(nxt) !== shows(from)) {
      return nxt;
    }
    nxt = /** @type {Choice} */ (THEME_NEXT[nxt]);
  }
  return /** @type {Choice} */ (THEME_NEXT[from]);
}

/**
 * The short words for the state now: service.py theme_short. With no cookie, Settings' theme and where it comes from.
 * @param {Choice} now
 * @param {unknown} [settingsTheme]
 * @returns {string}
 */
export function themeShort(now, settingsTheme) {
  if (now === "settings" && isTheme(settingsTheme)) {
    return `${THEME_SHORT[settingsTheme]} (Settings)`;
  }
  return THEME_SHORT[now] ?? THEME_SHORT.settings;
}

/**
 * The button's words for the state now: service.py theme_switch_html.
 * @param {Choice} now
 * @param {unknown} [settingsTheme]
 * @returns {string}
 */
export function themeWords(now, settingsTheme) {
  /** @type {Record<Choice, string>} */
  const nowWords = { dark: "dark", light: "light", auto: "follows your browser", settings: "Settings' theme" };
  /** @type {Record<Choice, string>} */
  const toWords = { dark: "dark", light: "light", auto: "follow your browser", settings: "Settings' theme" };
  return `Theme: ${nowWords[now]}. Switch to ${toWords[nextTheme(now, settingsTheme)]} (this browser only)`;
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
    if (!isChoice(want) || btn.getAttribute("aria-disabled") === "true") {
      return;
    }
    // 1.1.2 (R18-13): busy, but not disabled: a disabled button loses the focus, and the next Tab would start over
    // at the skip link. aria-disabled says it is busy; a second press while it is waits for the answer
    btn.setAttribute("aria-disabled", "true");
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
        const settings = btn.dataset.settings;
        const told = a && typeof a === "object" && "next" in a ? a.next : undefined;
        btn.value = isChoice(told) ? told : nextTheme(want, settings);
        const words = themeWords(want, settings);
        const short = btn.querySelector(".thw");
        if (short) {
          setText(short, themeShort(want, settings));
        }
        btn.title = words;
        btn.setAttribute("aria-label", words);
      } else {
        showToast(statusWords(r.status, REFUSED_WORDS), { tone: "bad" });
      }
    } catch {
      showToast(UNREACHED_WORDS, { tone: "bad" }); // the page stays as it was
    } finally {
      btn.removeAttribute("aria-disabled");
    }
  });
}

if (typeof document !== "undefined") {
  init();
}
