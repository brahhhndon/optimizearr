// @ts-check
// Page width in the header (1.1.0 PR 5, quick wins): a "Full width" switch next to Help and Settings, the same choice
// as Settings → General → Page width. It posts to /ui/width (in JS_POSTS: a cookie for this browser, nothing in the
// config), then widens or narrows the page in place. With script off the choice stays on Settings → General.
// The theme has its own switch beside it (quick-theme.mjs, a form the server builds, its own cookie route).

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
  const bar = document.querySelector("header.top .hl");
  if (!bar) {
    return;
  }
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "qk-width";
  btn.textContent = "Full width";
  btn.title = "Full width for wide tables (this browser only)";
  const show = () => btn.setAttribute("aria-pressed", document.body.classList.contains("wide") ? "true" : "false");
  show();
  btn.addEventListener("click", async () => {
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
  bar.prepend(btn);
}

if (typeof document !== "undefined") {
  init();
}
