// @ts-check
// Slow buttons (1.1.0 PR 7): Interactive Search asks every indexer and can take a minute or two. The press is still
// the same form a person submits (a navigation); this only shows, in the button itself, that it is working and for
// how long, and keeps a second press of the same button from sending the search twice while the first is on its way.
// The server marks such a button with its usual wait (<span class=wt> (1–2 min)</span>, service.py act_form).

import { slowWords } from "./dialog-rules.mjs";
import { setText } from "./dom.mjs";

/** @type {Set<HTMLFormElement>} */
const busy = new Set();
/** each form's latest press: a count from an earlier press stops when a new one starts */
/** @type {WeakMap<HTMLFormElement, number>} */
const presses = new WeakMap();
let pressed = 0;

/**
 * How long a slow button waits for its page before it works again: the search's page usually comes in 1–2 minutes;
 * if it never does (the owner stopped the load, the network dropped), the button is pressed again after this.
 */
export const SLOW_MAX_MS = 3 * 60 * 1000;

/**
 * @param {HTMLFormElement} form
 * @param {HTMLElement} wait the button's wait words
 */
function start(form, wait) {
  const usual = (wait.textContent ?? "").replace(/[()]/g, "").trim();
  const was = wait.textContent ?? "";
  const t0 = Date.now();
  const me = ++pressed;
  presses.set(form, me);
  busy.add(form);
  form.dataset.was = was;
  const btn = wait.closest("button");
  btn?.setAttribute("aria-busy", "true");
  btn?.classList.add("slow-busy");
  const tick = () => {
    if (!busy.has(form) || presses.get(form) !== me) {
      return;
    }
    if (Date.now() - t0 >= SLOW_MAX_MS) {
      release(form); // its page never came: the button works again, and the count stops
      return;
    }
    setText(wait, ` (${slowWords((Date.now() - t0) / 1000, usual)})`);
    setTimeout(tick, 1000);
  };
  tick();
}

/**
 * One slow button as it was: its words, and a press goes again.
 * @param {HTMLFormElement} form
 */
function release(form) {
  if (!busy.has(form)) {
    return;
  }
  const wait = form.querySelector("button .wt");
  if (wait) {
    wait.textContent = form.dataset.was ?? "";
  }
  const btn = wait?.closest("button");
  btn?.removeAttribute("aria-busy");
  btn?.classList.remove("slow-busy");
  delete form.dataset.was;
  busy.delete(form);
}

/** Back to the page from the results (the browser's back/forward cache): every button as it was. */
function reset() {
  for (const form of Array.from(busy)) {
    release(form);
  }
}

/** @param {SubmitEvent} ev */
function onSubmit(ev) {
  const form = ev.target;
  if (!(form instanceof HTMLFormElement) || ev.defaultPrevented) {
    return;
  }
  const wait = form.querySelector("button .wt");
  if (!(wait instanceof HTMLElement)) {
    return;
  }
  if (busy.has(form)) {
    ev.preventDefault(); // already asking: one search per press
    return;
  }
  start(form, wait);
}

if (typeof document !== "undefined") {
  document.addEventListener("submit", onSubmit);
  window.addEventListener("pageshow", (ev) => {
    if (ev.persisted) {
      reset();
    }
  });
}
