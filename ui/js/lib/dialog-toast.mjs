// @ts-check
// Toasts (1.1.0 PR 7): the result of a button the page script sent in place, at the foot of the page in one polite
// live region. Text only (setText); a link only to one of the page's own paths (safeLink). An action button (Undo)
// runs a function the caller gives, which sends nothing but a JS_POSTS form through net.mjs.

import { safeLink } from "./dialog-rules.mjs";
import { setText } from "./dom.mjs";
import { urlBase } from "./net.mjs";

/** @typedef {{label: string, run: () => void}} ToastAction */
/** @typedef {{tone?: "ok" | "bad", action?: ToastAction, link?: {href?: unknown, label?: unknown}}} ToastOptions */

const KEEP_MS = 8000;
const KEEP_LONG_MS = 20000;
const MAX_SHOWN = 4;

/** @returns {HTMLElement} the live region, made once */
function region() {
  const found = document.getElementById("oa-toasts");
  if (found) {
    return found;
  }
  const r = document.createElement("div");
  r.id = "oa-toasts";
  r.className = "toasts";
  r.setAttribute("role", "status");
  r.setAttribute("aria-live", "polite");
  document.body.append(r);
  return r;
}

/**
 * Show one toast. A bad one (a refusal) stays until closed; an ok one goes after a few seconds (longer with Undo).
 * @param {unknown} text the server's words (shown as text)
 * @param {ToastOptions} [opts]
 * @returns {HTMLElement}
 */
export function showToast(text, opts = {}) {
  const r = region();
  while (r.children.length >= MAX_SHOWN) {
    r.firstElementChild?.remove();
  }
  const t = document.createElement("div");
  t.className = `toast toast-${opts.tone === "bad" ? "bad" : "ok"}`;
  const p = document.createElement("p");
  setText(p, text);
  t.append(p);
  const row = document.createElement("div");
  row.className = "toast-btns";
  if (opts.action) {
    const act = opts.action;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "small";
    setText(b, act.label);
    b.addEventListener("click", () => {
      b.disabled = true;
      t.remove();
      act.run();
    });
    row.append(b);
  }
  const href = opts.link ? safeLink(opts.link.href) : "";
  if (href && opts.link) {
    const a = document.createElement("a");
    a.className = "btn small";
    a.setAttribute("href", urlBase() + href);
    setText(a, opts.link.label);
    row.append(a);
  }
  const close = document.createElement("button");
  close.type = "button";
  close.className = "small toast-x";
  close.setAttribute("aria-label", "Close this message");
  close.textContent = "✕";
  close.addEventListener("click", () => t.remove());
  row.append(close);
  t.append(row);
  r.append(t);
  if (opts.tone !== "bad") {
    setTimeout(() => t.remove(), opts.action ? KEEP_LONG_MS : KEEP_MS);
  }
  return t;
}

/**
 * Give a form's buttons back once its answer is in: quick-forms.mjs (PR 5) marks a pressed form busy ("Working…",
 * a second press ignored for a few seconds) because a press usually leaves the page. A button sent in place, or a
 * confirm that opened in the dialog, keeps the page, so its button works again as soon as there is an answer.
 * @param {HTMLFormElement} form
 */
export function clearBusy(form) {
  delete form.dataset.qkBusy;
  for (const b of Array.from(document.querySelectorAll(".qk-busy"))) {
    if (!(b instanceof HTMLButtonElement || b instanceof HTMLInputElement) || b.form !== form) {
      continue;
    }
    b.disabled = false;
    b.removeAttribute("aria-busy");
    b.classList.remove("qk-busy");
    if (b instanceof HTMLButtonElement && b.dataset.qkWords !== undefined) {
      b.textContent = b.dataset.qkWords;
      delete b.dataset.qkWords;
    }
  }
}
