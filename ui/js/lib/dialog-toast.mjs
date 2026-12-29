// @ts-check
// Toasts (1.1.0 PR 7): the result of a button the page script sent in place, at the foot of the page in one polite
// live region. Text only (setText); a link only to one of the page's own paths (safeLink). An action button (Undo)
// runs a function the caller gives, which sends nothing but a JS_POSTS form through net.mjs.

import { safeLink } from "./dialog-rules.mjs";
import { setText } from "./dom.mjs";
import { urlBase } from "./net.mjs";

/** @typedef {{label: string, run: () => void}} ToastAction */
/** @typedef {{tone?: "ok" | "bad", action?: ToastAction, link?: {href?: unknown, label?: unknown},
 *   keep?: boolean}} ToastOptions keep: it stays until closed, as a bad one does */

const KEEP_MS = 8000;
const KEEP_LONG_MS = 20000;
const MAX_SHOWN = 4;
const READ_MS = 3000; // how long a plain message holds a reload the page asked for itself (live-pulse.mjs OPEN_ASKED)

/**
 * A timer that waits while it is paused (a pointer over the toast, or the focus in it), then runs out the time it
 * had left.
 * @param {number} ms
 * @param {() => void} fn
 * @param {{now?: () => number, set?: (f: () => void, ms: number) => unknown, clear?: (t: unknown) => void}} [clock]
 * @returns {{pause: () => void, resume: () => void}}
 */
export function pausableTimer(ms, fn, clock = {}) {
  const now = clock.now ?? (() => Date.now());
  const set = clock.set ?? ((f, t) => setTimeout(f, t));
  const clear = clock.clear ?? ((t) => clearTimeout(/** @type {ReturnType<typeof setTimeout>} */ (t)));
  let left = ms;
  let since = now();
  /** @type {unknown} */
  let t = set(fn, left);
  let held = 0;
  return {
    pause() {
      held += 1;
      if (held === 1) {
        clear(t);
        left = Math.max(0, left - (now() - since));
      }
    },
    resume() {
      if (held === 0) {
        return;
      }
      held -= 1;
      if (held === 0) {
        since = now();
        t = set(fn, left);
      }
    },
  };
}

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
  /** @type {HTMLElement | null} where the focus was before it came to this message */
  let from = null;
  t.addEventListener("focusin", (ev) => {
    const was = ev.relatedTarget;
    if (was instanceof HTMLElement && !r.contains(was)) {
      from = was;
    }
  });
  // U5-2: a message that goes by a press gives the focus back, never to the page's top
  const leave = () => {
    const had = t.contains(document.activeElement);
    t.remove();
    if (had && from?.isConnected) {
      from.focus({ preventScroll: true });
    }
  };
  const row = document.createElement("div");
  row.className = "toast-btns";
  if (opts.action) {
    const act = opts.action;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "small";
    setText(b, act.label);
    b.addEventListener("click", () => {
      leave();
      b.disabled = true;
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
  close.addEventListener("click", leave);
  row.append(close);
  t.append(row);
  r.append(t);
  t.setAttribute("data-hold", "1");
  if (opts.tone !== "bad" && !opts.keep && !opts.action) {
    setTimeout(() => t.removeAttribute("data-hold"), READ_MS);
  }
  if (opts.tone !== "bad" && !opts.keep) {
    // it stays while the pointer is over it or the focus is in it (an Undo about to be pressed)
    const timer = pausableTimer(opts.action ? KEEP_LONG_MS : KEEP_MS, () => t.remove());
    t.addEventListener("mouseenter", timer.pause);
    t.addEventListener("mouseleave", timer.resume);
    t.addEventListener("focusin", timer.pause);
    t.addEventListener("focusout", timer.resume);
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
    if ((b instanceof HTMLButtonElement || b instanceof HTMLInputElement) && b.form === form) {
      giveBack(b);
    }
  }
}

/**
 * One busy button as it was: its words back and a press goes again, unless its press is done for good (data-oa-done:
 * a review card's Hide that worked, which the page leaves off).
 * @param {{ dataset: DOMStringMap, disabled: boolean, tagName: string, textContent: string | null,
 *   removeAttribute(n: string): void, classList: { remove(c: string): void } }} b
 */
export function giveBack(b) {
  b.disabled = b.dataset.oaDone === "1";
  b.removeAttribute("aria-busy");
  b.classList.remove("qk-busy");
  if (b.tagName === "BUTTON" && b.dataset.qkWords !== undefined) {
    b.textContent = b.dataset.qkWords;
    delete b.dataset.qkWords;
  }
}

// the live region is on the page, empty, before the first toast: a region added with its words already in it is often
// not read out
if (typeof document !== "undefined" && document.body) {
  region();
}
