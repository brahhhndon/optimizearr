// @ts-check
// In-place buttons (1.1.0 PR 7, decision 4): a form the server marked data-inplace (service.py inplace_forms: a
// JS_POSTS route, and a form that fits its in-place shape) is sent with postForm instead of loading a new page. The
// answer is the server's JSON ({ok, message | error, undo?, link?, hidden?}), shown as a toast.
//
// Only what the person pressed is sent, once: no retry, nothing ticked or added, no confirm (the server refuses a
// script's confirm or danger tick box on every route). A refusal shows the server's words; nothing on the page changes
// before the server has said it is done. With script off, the same forms post as they always did.
//
// Part 2 (the owner's answers of 2026-12-18): Place for your own ranks, the bulk Hide and Stage selected bars, a
// review card's Hide, Setup's banner Hide and "No thanks", Run all and Check again, Keep all formats, the typed Score
// override and Decision forms, and Search now. Search now is an /act form: script sends it to its own route
// (SEARCH_NOW, the one JS_POSTS route that reaches an app), never to /act. A button with its own formaction is sent
// to that route, so a bar's other buttons (a confirm, a command to the arrs) still post as a page.

import { inplaceRoute } from "./dialog-rules.mjs";
import { clearBusy, showToast } from "./dialog-toast.mjs";
import { JS_POSTS, postForm, urlBase } from "./net.mjs";
import { TICKS_CHANGED } from "./quick-bulk.mjs";

/** @typedef {{ok?: boolean, message?: unknown, error?: unknown, hidden?: boolean,
 *   undo?: {path?: unknown, label?: unknown, fields?: unknown} | null, link?: {href?: unknown, label?: unknown}}} Answer */

/** Ranks → Organize's Up, Down and Place: the staged order shows after a reload. */
const RANK_ROUTES = ["/changes/custom-tier", "/changes/legacy"];

/** /act's Search now of one title, season or episode goes to its own route (service.py SEARCH_NOW_POST), never to /act. */
const SEARCH_NOW = "/act/search-now";

/** The bulk bars: their ticked rows ride along as tick boxes (form=), not hidden fields. */
const BULK_HIDE = "/fix/ignore-bulk";
const BULK_STAGE = "/changes/overlay-bulk";

/** Setup's banner Hide (Status): the banner leaves the page once the server has hidden it. */
const SETUP_HIDE = "/status/hide-setup";

/**
 * The route a press sends to (dialog-rules.mjs inplaceRoute): the button's own formaction, else the form's action;
 * /act (Search now) goes to SEARCH_NOW. "" when it is not one script may send.
 * @param {HTMLFormElement} form
 * @param {HTMLElement | null} submitter
 * @returns {string}
 */
function routeFor(form, submitter) {
  return inplaceRoute(
    form.getAttribute("action") ?? "",
    submitter?.getAttribute("formaction"),
    urlBase(),
    JS_POSTS,
    SEARCH_NOW,
  );
}

/**
 * The tick boxes that belong to a form (inside it, or elsewhere with form=), ticked ones only.
 * @param {HTMLFormElement} form
 * @returns {HTMLInputElement[]}
 */
function tickedBoxes(form) {
  /** @type {HTMLInputElement[]} */
  const out = [];
  for (const el of Array.from(form.elements)) {
    if (el instanceof HTMLInputElement && el.type === "checkbox" && el.checked) {
      out.push(el);
    }
  }
  return out;
}

/**
 * After a bulk bar's answer: Hide selected takes the ticked rows off the list; both untick them.
 * @param {HTMLFormElement} form
 * @param {boolean} hide
 */
function afterBulk(form, hide) {
  for (const box of tickedBoxes(form)) {
    if (hide && box.name === "id") {
      const row = box.closest("tr, li");
      if (row instanceof HTMLElement) {
        row.hidden = true;
      }
    }
    box.checked = false;
  }
  form.dispatchEvent(new Event(TICKS_CHANGED)); // quick-bulk.mjs counts the ticks again
}

/**
 * The form's fields as strings (a file never: no in-place form has one).
 * @param {HTMLFormElement} form
 * @param {HTMLElement | null} submitter
 * @returns {Record<string, string>}
 */
function fieldsOf(form, submitter) {
  /** @type {Record<string, string>} */
  const out = {};
  const data = submitter ? new FormData(form, submitter) : new FormData(form);
  for (const [k, v] of data) {
    if (typeof v === "string") {
      out[k] = v;
    }
  }
  return out;
}

/**
 * The fields an Undo may send: string values only, from the server's own answer.
 * @param {unknown} raw
 * @returns {Record<string, string> | null}
 */
function undoFields(raw) {
  if (!raw || typeof raw !== "object") {
    return null;
  }
  /** @type {Record<string, string>} */
  const out = {};
  for (const [k, v] of Object.entries(raw)) {
    if (typeof v !== "string") {
      return null;
    }
    out[k] = v;
  }
  return out;
}

/**
 * Read the server's JSON answer; a page or a proxy's error page is not one.
 * @param {Response} r
 * @returns {Promise<Answer>}
 */
async function answerOf(r) {
  try {
    const a = /** @type {Answer} */ (await r.json());
    if (a && typeof a === "object") {
      return a;
    }
  } catch {
    // not JSON: said below
  }
  return { ok: false, error: `The page answered HTTP ${r.status}. Reload the page and press the button again.` };
}

/**
 * Send one in-place form and show the answer.
 * @param {HTMLFormElement} form
 * @param {string} route
 * @param {Record<string, string>} fields
 * @param {HTMLElement | null} button
 */
async function send(form, route, fields, button) {
  form.dataset.busy = "1";
  button?.setAttribute("aria-busy", "true");
  /** @type {Answer} */
  let a;
  try {
    a = await answerOf(await postForm(route, fields));
  } catch {
    a = { ok: false, error: "The page couldn't be reached. Check the connection, then reload the page." };
  } finally {
    delete form.dataset.busy;
    button?.removeAttribute("aria-busy");
    // quick-forms.mjs set its "Working…" right after the press (a timer of 0): wait for it, then give the button back
    setTimeout(() => clearBusy(form), 0);
  }
  if (!a.ok) {
    showToast(a.error ?? "That didn't work. Reload the page and try again.", { tone: "bad" });
    return;
  }
  const row = form.closest("tr");
  if (route === BULK_HIDE || route === BULK_STAGE) {
    afterBulk(form, route === BULK_HIDE);
  }
  if (route === SETUP_HIDE) {
    const banner = form.closest(".nsrow, section");
    if (banner instanceof HTMLElement) {
      banner.hidden = true;
    }
  }
  if (route === "/fix/ignore" && row) {
    row.hidden = true; // hidden, or shown again from the Hidden list: either way it leaves this list
  }
  if (route === "/fix/ignore" && !row && button instanceof HTMLButtonElement) {
    button.disabled = true;
  }
  const undo = a.undo && typeof a.undo === "object" ? a.undo : null;
  const uPath = undo && typeof undo.path === "string" ? undo.path : "";
  const uFields = undo ? undoFields(undo.fields) : null;
  if (uPath && uFields && JS_POSTS.includes(uPath)) {
    showToast(a.message, {
      action: {
        label: typeof undo?.label === "string" ? undo.label : "Undo",
        run: () => {
          void undoNow(uPath, uFields, row);
        },
      },
      link: a.link ?? undefined,
    });
    return;
  }
  if (RANK_ROUTES.includes(route)) {
    showToast(a.message, { action: { label: "Show the new order", run: () => location.reload() } });
    return;
  }
  showToast(a.message, { link: a.link ?? undefined });
}

/**
 * The toast's Undo: the server's own undo form (Show again), sent once.
 * @param {string} path
 * @param {Record<string, string>} fields
 * @param {HTMLElement | null} row
 */
async function undoNow(path, fields, row) {
  /** @type {Answer} */
  let a;
  try {
    a = await answerOf(await postForm(path, fields));
  } catch {
    a = { ok: false, error: "The page couldn't be reached. Check the connection, then reload the page." };
  }
  if (!a.ok) {
    showToast(a.error ?? "Undo didn't work. Reload the page and use Show again.", { tone: "bad" });
    return;
  }
  if (row) {
    row.hidden = false;
  }
  showToast(a.message);
}

/** @param {SubmitEvent} ev */
function onSubmit(ev) {
  const form = ev.target;
  if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-inplace") || ev.defaultPrevented) {
    return;
  }
  const submitter = ev.submitter instanceof HTMLElement ? ev.submitter : null;
  const route = routeFor(form, submitter);
  if (!route || (form.getAttribute("method") ?? "").toLowerCase() !== "post") {
    return; // not one script may send: the form posts as usual
  }
  ev.preventDefault();
  if (form.dataset.busy) {
    return; // pressed again while the first press is on its way
  }
  void send(form, route, fieldsOf(form, submitter), submitter);
}

if (typeof document !== "undefined") {
  document.addEventListener("submit", onSubmit);
}
