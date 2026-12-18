// @ts-check
// Page width in the header (1.1.0 PR 5, quick wins; a server form since the screenshot review, A7): the server puts
// a "Full width" form beside the theme switch on every page (one button, width=<the other one>, back=<this page>),
// so it is there with script off too and on a page that loads no script. With script on, this sends the same choice
// in place (/ui/width is in JS_POSTS: a cookie for this browser, nothing in the config) and widens or narrows the
// page at once. The theme has its own switch beside it (quick-theme.mjs, its own cookie route).

import { postForm } from "./net.mjs";

export const WIDTH_PATH = "/ui/width";

/**
 * The width to ask for when the switch is pressed, from whether the page is wide now.
 * @param {boolean} wide
 * @returns {"normal" | "full"}
 */
export function nextWidth(wide) {
  return wide ? "normal" : "full";
}

function init() {
  const form = document.querySelector("header.top form.wdt");
  const btn = form?.querySelector("button.qk-width");
  if (!(form instanceof HTMLFormElement) || !(btn instanceof HTMLButtonElement)) {
    return;
  }
  const show = () => {
    const wide = document.body.classList.contains("wide");
    btn.setAttribute("aria-pressed", wide ? "true" : "false");
    btn.value = nextWidth(wide);
  };
  show();
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (btn.disabled) {
      return;
    }
    const want = nextWidth(document.body.classList.contains("wide"));
    btn.disabled = true;
    try {
      const r = await postForm(WIDTH_PATH, { width: want });
      if (r.ok) {
        document.body.classList.toggle("wide", want === "full");
      }
    } catch {
      // no answer: the page stays as it was
    } finally {
      btn.disabled = false;
      show();
    }
  });
}

if (typeof document !== "undefined") {
  init();
}
