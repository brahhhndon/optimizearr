// @ts-check
// Page width in the header (1.1.0 PR 5, quick wins; a server form since the screenshot review, A7): the server puts
// a "Full width" form beside the theme switch on every page (one button, width=<the other one>, back=<this page>),
// so it is there with script off too and on a page that loads no script. With script on, this sends the same choice
// in place (/ui/width is in JS_POSTS: a cookie for this browser, nothing in the config) and widens or narrows the
// page at once. The theme has its own switch beside it (quick-theme.mjs, its own cookie route).

import { showToast } from "./dialog-toast.mjs";
import { postForm, statusWords } from "./net.mjs";

export const WIDTH_PATH = "/ui/width";
const REFUSED_WORDS = "The width didn't change. Reload the page and press it again.";
const UNREACHED_WORDS = "The page couldn't be reached. Check the connection, then reload the page.";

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
    if (btn.getAttribute("aria-disabled") === "true") {
      return;
    }
    const want = nextWidth(document.body.classList.contains("wide"));
    // busy, not disabled, so the button keeps the focus (as the theme switch, R18-13)
    btn.setAttribute("aria-disabled", "true");
    try {
      const r = await postForm(WIDTH_PATH, { width: want });
      if (r.ok) {
        document.body.classList.toggle("wide", want === "full");
      } else {
        showToast(statusWords(r.status, REFUSED_WORDS), { tone: "bad" });
      }
    } catch {
      showToast(UNREACHED_WORDS, { tone: "bad" }); // the page stays as it was
    } finally {
      btn.removeAttribute("aria-disabled");
      show();
    }
  });
}

if (typeof document !== "undefined") {
  init();
}
