// @ts-check
// In-place buttons (1.1.0 PR 7, decision 4): a form the server marked data-inplace (service.py inplace_forms: a
// JS_POSTS route, and a form that fits its in-place shape) is sent with postForm instead of loading a new page. The
// answer is the server's JSON ({ok, message | error, undo?, link?, hidden?}), shown as a toast.
//
// Only what the person pressed is sent, once: no retry, nothing ticked or added, no confirm (the server refuses a
// script's confirm or danger tick box on every route). A refusal shows the server's words; nothing on the page changes
// before the server has said it is done. With script off, the same forms post as they always did.

import { routeOf } from "./dialog-rules.mjs";
import { clearBusy, showToast } from "./dialog-toast.mjs";
import { JS_POSTS, postForm, urlBase } from "./net.mjs";

/** @typedef {{ok?: boolean, message?: unknown, error?: unknown, hidden?: boolean,
 *   undo?: {path?: unknown, label?: unknown, fields?: unknown} | null, link?: {href?: unknown, label?: unknown}}} Answer */

/** Ranks → Organize's Up and Down: the staged order shows after a reload (PR 8 brings drag to rank). */
const RANK_ROUTES = ["/changes/custom-tier", "/changes/legacy"];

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
  const route = routeOf(form.getAttribute("action") ?? "", urlBase());
  if (!JS_POSTS.includes(route) || (form.getAttribute("method") ?? "").toLowerCase() !== "post") {
    return; // not one script may send: the form posts as usual
  }
  ev.preventDefault();
  if (form.dataset.busy) {
    return; // pressed again while the first press is on its way
  }
  const submitter = ev.submitter instanceof HTMLElement ? ev.submitter : null;
  void send(form, route, fieldsOf(form, submitter), submitter);
}

if (typeof document !== "undefined") {
  document.addEventListener("submit", onSubmit);
}
