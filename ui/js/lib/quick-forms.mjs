// @ts-check
// Forms, a little quicker (1.1.0 PR 5, quick wins). Every form still goes to the server as a person sent it.
//
// - A list's selects (Library, Show, Rows, Order...) open the chosen view at once: a GET form's own address with its
//   fields, the same page the form's button opens. Never a POST: a write stays a button a person presses. A choice
//   stepped to by key waits for Enter or for the focus to leave the select (1.3.0): on Windows and Linux each arrow
//   key is a choice.
// - A pressed button shows "Working…" and a second press of the same form is ignored until the next page comes (a
//   minute at most), so a slow page can't be sent twice. The first press goes through untouched.
// - Settings and the setup wizard ask before leaving with a changed field that wasn't saved; a changed Settings card
//   says "Not saved yet" by its Save button and on its line (1.3.0).
// - Add a notification target sends only the fields its chosen type takes (the server still ignores the rest).

import { LEAVING_MS, markLeaving } from "./live-pulse.mjs";

/** forms whose selects open their view at once: the list filters and the Wanted and Ranks pickers */
export const AUTO_GO = "form.filters, form.wsel";
/** how long a pressed form ignores another press, and its button stays "Working…" (ms): until its page comes, or this
 * long when it never does (the owner stopped the load) */
export const BUSY_MS = LEAVING_MS;
/** ... and one whose answer is a file (data-download): this page stays, so its button works again soon */
export const DOWNLOAD_BUSY_MS = 8000;
export const BUSY_WORDS = "Working…";

/**
 * The address a GET form opens with these fields: its action with the fields as the query (the fragment dropped).
 * @param {string} action the form's action, as the browser resolved it
 * @param {Iterable<[string, string]>} entries
 */
export function getUrl(action, entries) {
  const base = String(action || "")
    .split("#")[0]
    .split("?")[0];
  const p = new URLSearchParams();
  for (const [k, v] of entries) {
    p.append(k, v);
  }
  const q = p.toString();
  return q ? `${base}?${q}` : base;
}

/**
 * Whether a path is one that asks before leaving with unsaved changes: Settings and the setup wizard.
 * @param {string} path location.pathname without the url-base
 */
export function guardsUnsaved(path) {
  return /^\/(?:settings|wizard)(?:\/|$)/.test(String(path || ""));
}

/**
 * Which types a field of Add a notification target belongs to: its label's data-types ("" or missing: every type).
 * @param {string | null} types
 * @param {string} type the chosen type
 */
export function fieldFor(types, type) {
  const t = String(types || "").trim();
  return !t || t.split(/\s+/).includes(type);
}

// ------------------------------------------------------------------------------------------------ the page

/** @param {Element} el */
function fieldText(el) {
  return el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement;
}

/**
 * Whether a select's choice differs from the one the page was sent with. A single select with no option marked
 * selected shows its first option, whose defaultSelected is still false: that is the page's own choice, not a change
 * (comparing each option's selected with defaultSelected flagged every such select, and the page asked before
 * leaving when nothing was touched).
 * A list box (size over 1) with none marked shows none selected.
 * @param {{multiple: boolean, size?: number, options: ArrayLike<{selected: boolean, defaultSelected: boolean}>}} sel
 */
export function selectChanged(sel) {
  const opts = Array.from(sel.options);
  if (sel.multiple) {
    return opts.some((o) => o.selected !== o.defaultSelected);
  }
  let want = opts.findIndex((o) => o.defaultSelected);
  if (want < 0) {
    want = opts.length && !((sel.size || 0) > 1) ? 0 : -1;
  }
  return opts.findIndex((o) => o.selected) !== want;
}

/** @param {HTMLFormElement} form */
function changed(form) {
  for (const el of Array.from(form.elements)) {
    if (!fieldText(el) || el.disabled) {
      continue;
    }
    if (el instanceof HTMLInputElement) {
      if (el.type === "hidden" || el.type === "submit" || el.type === "button") {
        continue;
      }
      if (el.type === "checkbox" || el.type === "radio") {
        if (el.checked !== el.defaultChecked) {
          return true;
        }
      } else if (el.value !== el.defaultValue) {
        return true;
      }
    } else if (el instanceof HTMLTextAreaElement) {
      if (el.value !== el.defaultValue) {
        return true;
      }
    } else if (el instanceof HTMLSelectElement) {
      if (selectChanged(el)) {
        return true;
      }
    }
  }
  return false;
}

/**
 * Whether this key, on a closed select, steps to another choice on its own (Windows and Linux): an arrow, Home, End,
 * Page Up or Down, or a typed letter. Space and Enter open the list or take its choice, and a shortcut is the browser's.
 * @param {{key: string, ctrlKey?: boolean, metaKey?: boolean, altKey?: boolean}} ev
 */
export function stepsSelect(ev) {
  if (ev.ctrlKey || ev.metaKey || ev.altKey) {
    return false;
  }
  return /^(?:Arrow(?:Up|Down|Left|Right)|Home|End|PageUp|PageDown)$/.test(ev.key) || /^\S$/u.test(ev.key);
}

/**
 * A list's select that opens its view at once: a GET form's, one choice.
 * @param {EventTarget | null} t
 * @returns {HTMLSelectElement | null}
 */
function autoSelect(t) {
  const form = t instanceof HTMLSelectElement && !t.multiple ? t.form : null;
  if (!form || form.method !== "get" || !form.matches(AUTO_GO)) {
    return null;
  }
  return /** @type {HTMLSelectElement} */ (t);
}

function initAutoGo() {
  /** @type {HTMLSelectElement | null} the select a key is stepping right now (its change comes with the key) */
  let stepping = null;
  /** @type {HTMLSelectElement | null} C11-4: stepped by key, waiting for Enter or for the focus to leave it */
  let waits = null;
  /** @param {HTMLSelectElement} sel */
  const go = (sel) => {
    waits = null;
    if (!sel.form) {
      return;
    }
    const entries = /** @type {[string, string][]} */ (
      Array.from(new FormData(sel.form).entries()).filter(([, v]) => typeof v === "string")
    );
    markLeaving();
    location.assign(getUrl(sel.form.action, entries));
  };
  /** @param {KeyboardEvent} ev */
  const onKey = (ev) => {
    const sel = autoSelect(ev.target);
    if (sel && waits === sel && ev.key === "Enter") {
      ev.preventDefault();
      go(sel);
    } else if (sel && stepsSelect(ev)) {
      stepping = sel;
      setTimeout(() => {
        stepping = null;
      }, 0);
    }
  };
  document.addEventListener("keydown", onKey);
  document.addEventListener("keypress", onKey); // a typed letter steps on this one
  document.addEventListener("change", (e) => {
    const sel = autoSelect(e.target);
    if (!sel) {
      return;
    }
    if (stepping === sel) {
      waits = sel;
    } else {
      go(sel); // picked with the mouse, a finger or from the open list
    }
  });
  document.addEventListener("focusout", (e) => {
    const sel = waits;
    if (!sel || e.target !== sel || document.activeElement === sel) {
      return; // only the window lost the focus: the select still has it on the way back
    }
    waits = null;
    if (selectChanged(sel)) {
      go(sel); // not when the keys went back to the choice on show
    }
  });
  // a list filter whose only fields are selects: its button is only for script off
  for (const f of Array.from(document.querySelectorAll(AUTO_GO))) {
    if (!(f instanceof HTMLFormElement) || f.method !== "get") {
      continue;
    }
    const typed = f.querySelector("input:not([type=hidden]):not([type=checkbox]):not([type=radio]), textarea");
    if (!typed && f.querySelector("select")) {
      f.classList.add("qk-auto");
    }
  }
}

/** @param {HTMLButtonElement | HTMLInputElement} btn */
function setBusy(btn) {
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  btn.classList.add("qk-busy");
  if (btn instanceof HTMLButtonElement && btn.children.length === 0 && btn.textContent) {
    btn.dataset.qkWords = btn.textContent;
    btn.textContent = BUSY_WORDS;
  }
}

/** @param {HTMLButtonElement | HTMLInputElement} btn */
function unBusy(btn) {
  btn.disabled = btn.dataset.oaDone === "1"; // a press done for good (dialog-inplace.mjs) stays off
  btn.removeAttribute("aria-busy");
  btn.classList.remove("qk-busy");
  if (btn instanceof HTMLButtonElement && btn.dataset.qkWords !== undefined) {
    btn.textContent = btn.dataset.qkWords;
    delete btn.dataset.qkWords;
  }
}

/**
 * Start a form's busy timer again: an earlier press's timer is cleared first, so it never gives back the button of a
 * later press that is still on its way.
 * @template K
 * @param {{ get(k: K): number | undefined, set(k: K, v: number): unknown }} timers
 * @param {K} key
 * @param {number} ms
 * @param {() => void} fn
 */
export function restartTimer(timers, key, ms, fn) {
  const was = timers.get(key);
  if (was !== undefined) {
    clearTimeout(was);
  }
  timers.set(key, /** @type {number} */ (/** @type {unknown} */ (setTimeout(fn, ms))));
}

/**
 * Whether a press is left to dialog-slow.mjs: a slow button (its wait words, <span class=wt>) counts its own time
 * for minutes and refuses a second press itself; this module's short busy time would give it back mid-search.
 * @param {{ querySelector(s: string): unknown }} form
 */
export function leftToSlow(form) {
  return Boolean(form.querySelector("button .wt"));
}

/** @type {Set<HTMLFormElement>} */
const busy = new Set();
/** each busy form's timer, cleared when the form is given back or pressed again */
/** @type {WeakMap<HTMLFormElement, number>} */
const timers = new WeakMap();
/** @type {HTMLFormElement | null} */
let leaving = null;

/** @param {HTMLFormElement} form */
function release(form) {
  const t = timers.get(form);
  if (t !== undefined) {
    clearTimeout(t);
    timers.delete(form);
  }
  busy.delete(form);
  delete form.dataset.qkBusy;
  for (const b of Array.from(form.querySelectorAll(".qk-busy"))) {
    if (b instanceof HTMLButtonElement || b instanceof HTMLInputElement) {
      unBusy(b);
    }
  }
  for (const b of Array.from(document.querySelectorAll(".qk-busy"))) {
    if ((b instanceof HTMLButtonElement || b instanceof HTMLInputElement) && b.form === form) {
      unBusy(b);
    }
  }
}

function initBusy() {
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement)) {
      return;
    }
    if (form.dataset.qkBusy === "1") {
      e.preventDefault(); // the second press of a form already on its way
      return;
    }
    if (e.defaultPrevented) {
      return;
    }
    const sub = /** @type {SubmitEvent} */ (e).submitter;
    const target = (sub?.getAttribute("formtarget") || form.getAttribute("target") || "").toLowerCase();
    if (target && target !== "_self") {
      return; // another tab or frame: this page stays as it is
    }
    leaving = form;
    if (leftToSlow(form)) {
      return; // Interactive Search: dialog-slow.mjs shows its own count and keeps the button until its page comes
    }
    form.dataset.qkBusy = "1";
    busy.add(form);
    // after the form's fields are read (a disabled button would leave out its own name and value)
    window.setTimeout(() => {
      if (sub instanceof HTMLButtonElement || sub instanceof HTMLInputElement) {
        setBusy(sub);
      }
    }, 0);
    restartTimer(timers, form, form.hasAttribute("data-download") ? DOWNLOAD_BUSY_MS : BUSY_MS, () => release(form));
  });
  // back to this page from the browser's cache: every button works again
  window.addEventListener("pageshow", () => {
    leaving = null;
    for (const f of Array.from(busy)) {
      release(f);
    }
  });
}

export const UNSAVED_WORDS = "Not saved yet";

/**
 * Put the "Not saved yet" mark in a place, or take it off.
 * @param {Element} at
 * @param {boolean} on
 * @param {boolean} [first] before what is there
 */
function unsavedMark(at, on, first = false) {
  const had = at.querySelector(":scope > .notsaved");
  if (!on) {
    had?.remove();
  } else if (!had) {
    const s = document.createElement("span");
    s.className = "warn notsaved";
    s.textContent = UNSAVED_WORDS;
    if (first) {
      at.prepend(s, " ");
    } else {
      at.append(" ", s);
    }
  }
}

/**
 * X4-5: a card whose fields differ from what the page came with says so in its save row and on its own line, which is
 * all a closed card shows. The wizard's steps save as they go on (their row is Back and Next): no mark there.
 * @param {HTMLFormElement} form
 */
function markUnsaved(form) {
  const row = form.querySelector("div.saverow:not(.wnav)");
  if (!row) {
    return;
  }
  const on = changed(form);
  unsavedMark(row, on, true);
  const saved = row.querySelector(".cardsaved");
  if (saved instanceof HTMLElement) {
    saved.hidden = on; // "Saved at 14:05" was about the values before these
  }
  for (let d = form.closest("details"); d; d = d.parentElement?.closest("details") ?? null) {
    const line = d.querySelector(":scope > summary");
    if (line) {
      unsavedMark(line, on || d.querySelector("form .notsaved") !== null);
    }
  }
}

function initUnsaved() {
  const base = document.querySelector('meta[name="url-base"]')?.getAttribute("content") || "";
  const path = base && location.pathname.startsWith(base) ? location.pathname.slice(base.length) : location.pathname;
  if (!guardsUnsaved(path)) {
    return;
  }
  /** @param {Event} e */
  const mark = (e) => {
    const t = e.target;
    const form =
      t instanceof HTMLFormElement ? t : fieldText(/** @type {Element} */ (t)) ? /** @type {any} */ (t).form : null;
    if (form instanceof HTMLFormElement && form.method === "post") {
      markUnsaved(form);
    }
  };
  document.addEventListener("input", mark);
  document.addEventListener("change", mark);
  document.addEventListener("reset", (e) => setTimeout(() => mark(e), 0)); // the fields are put back after the event
  window.addEventListener("pageshow", () => {
    for (const f of Array.from(document.querySelectorAll("main form"))) {
      if (f instanceof HTMLFormElement && f.method === "post") {
        markUnsaved(f); // the browser may have put typed words back (Back, a reload)
      }
    }
  });
  window.addEventListener("beforeunload", (e) => {
    const forms = Array.from(document.querySelectorAll("main form")).filter(
      (f) => f instanceof HTMLFormElement && f.method === "post" && f !== leaving,
    );
    const dirty = forms.some((f) => changed(/** @type {HTMLFormElement} */ (f)));
    leaving = null;
    if (dirty) {
      e.preventDefault();
      e.returnValue = ""; // older browsers ask only when this is set
    }
  });
}

function initNotifyTypes() {
  document.addEventListener("formdata", (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement) || !form.classList.contains("addtarget")) {
      return;
    }
    const type = /** @type {FormDataEvent} */ (e).formData.get("type");
    if (typeof type !== "string") {
      return;
    }
    const fd = /** @type {FormDataEvent} */ (e).formData;
    for (const label of Array.from(form.querySelectorAll("label[data-types]"))) {
      if (fieldFor(label.getAttribute("data-types"), type)) {
        continue;
      }
      for (const el of Array.from(label.querySelectorAll("input, select, textarea"))) {
        const name = el.getAttribute("name");
        if (name) {
          fd.delete(name);
        }
      }
    }
  });
}

if (typeof document !== "undefined") {
  initAutoGo();
  initBusy();
  initUnsaved();
  initNotifyTypes();
}
