// @ts-check
// Slow buttons (1.1.0 PR 7): Interactive Search asks every indexer and can take a minute or two. The press is still
// the same form a person submits (a navigation); this only shows, in the button itself, that it is working and for
// how long, and keeps a second press of the same button from sending the search twice while the first is on its way.
// The server marks such a button with its usual wait (<span class=wt> (1–2 min)</span>, service.py act_form).

import { slowWords } from "./dialog-rules.mjs";
import { setText } from "./dom.mjs";

/** @type {Set<HTMLFormElement>} */
const busy = new Set();

/**
 * @param {HTMLFormElement} form
 * @param {HTMLElement} wait the button's wait words
 */
function start(form, wait) {
  const usual = (wait.textContent ?? "").replace(/[()]/g, "").trim();
  const was = wait.textContent ?? "";
  const t0 = Date.now();
  busy.add(form);
  form.dataset.was = was;
  const btn = wait.closest("button");
  btn?.setAttribute("aria-busy", "true");
  btn?.classList.add("slow-busy");
  const tick = () => {
    if (!busy.has(form)) {
      return;
    }
    setText(wait, ` (${slowWords((Date.now() - t0) / 1000, usual)})`);
    setTimeout(tick, 1000);
  };
  tick();
}

/** Back to the page from the results (the browser's back/forward cache): every button as it was. */
function reset() {
  for (const form of busy) {
    const wait = form.querySelector("button .wt");
    if (wait) {
      wait.textContent = form.dataset.was ?? "";
    }
    const btn = wait?.closest("button");
    btn?.removeAttribute("aria-busy");
    btn?.classList.remove("slow-busy");
    delete form.dataset.was;
  }
  busy.clear();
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
