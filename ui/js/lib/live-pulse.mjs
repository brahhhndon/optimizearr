// @ts-check
// Live updates (1.1.0, PR 6): poll the server's pulse (GET /ui/api/pulse) and hand it to the parts of the page that
// show it (live-nav.mjs: the sidebar and the running pill; live-tasks.mjs: Running and queued, the Working… page).
//
// Every 5 seconds while the tab is shown, none while it is hidden; slower after an error (up to a minute). The browser
// asks with the last ETag, so a pulse that didn't change costs the server almost nothing (a 304).
// When what the page shows has changed (a job finished, the queue or the config moved: pulse "state"), the page
// loads itself again (1.1.1, item 43), keeping its address, its anchor, its scroll position, the folds the owner
// opened or closed and the control the keyboard stands on (1.3.0). It doesn't when that would lose something of the owner's: a form field they changed, a dialog,
// menu or pop-up that is open, a toast (its Undo), a button still sending, text they selected or the focus in a
// text box (not one the page itself put the focus back in: pageFocus, 1.1.3). While the page's own check waits or
// runs, the spot beside the heading says "Checking…", and "Checked just now" once it ended well (1.3.0). Else the quiet "Updated: reload" link shows beside the heading and beside the line that waits on the
// job, and the page reloads once that is over. Never for a page a POST answered (reloading it would send the form
// again: the server marks the others live-reload), nor with ?norefresh=1 (Stop auto-refresh). A hidden tab doesn't
// poll; it looks, and reloads, when it is shown again. One reload per change; a page that keeps changing reloads
// more and more slowly (reloadGap). The Working… page reloads once its result is in (live-tasks.mjs), and a page
// that asked to reload (live-every) does when pulse can't be read.

import { showToast } from "./dialog-toast.mjs";
import { setText } from "./dom.mjs";
import { getJSON, HttpError, LOGIN_WORDS, loginEnded, serverAnswered, timedOut } from "./net.mjs";

export const PULSE = "/ui/api/pulse";
export const EVERY_MS = 5000; // a poll while the tab is shown
export const WAIT_EVERY_MS = 2000; // on the Working… page: its result usually comes within a minute
export const MAX_BACKOFF_MS = 60000;
export const FAILS_BEFORE_FALLBACK = 3;
export const PULSE_LIMIT_MS = 10000; // a pulse that takes longer is no answer
export const FAILS_BEFORE_LOST = 2; // polls in a row with no answer before the page says so
export const MIN_AGE_MS = 4000; // a page this new never reloads itself (a poll comes every 5 s anyway)
export const FREE_RELOADS = 3; // reloads in a row, each soon after the one before, before they slow down
export const RESET_MS = 120000; // a reload this long after the last one starts the count again
export const LEAVING_MS = 60000; // how long a pressed link or form holds a reload (a download never leaves the page)
export const STATE_KEY = "oaLive"; // this page's own entry in history.state (the tab's history, never storage)

/**
 * @typedef {{n: number, at: number, y?: number, folds?: Fold[], focus?: Place|null, jobs?: string[]}} LiveRec
 * @typedef {{k: string, nth: number}} Place a control: its key (focusKey), and its place among those with the same one
 * @typedef {{i: number, open: boolean, s: string}} Fold
 */

/**
 * @typedef {{n: number, c: string, w: string}} Count
 * @typedef {{n?: number | string, c?: string, w?: string, pg?: string, split?: number[], ring?: number[]}} Badge
 * @typedef {{h: string, d: string, t: string, ron?: boolean}} FootRow
 * @typedef {{t: string, h: string, c: string, title: string, bar: boolean, k?: string, a?: string}} RunPill
 * @typedef {{pos: string, job: string, label: string, chip: boolean, state: string, src: string, time: string,
 *   log: boolean, since: string|null, started: number|null, age?: number|null}} QueueRow
 * @typedef {{v: number, gen: string, state: string, running: RunPill|null,
 *   nav: {links: Record<string, Badge>, groups: (Count|null)[], mfix: Count|null, more?: Count|null},
 *   foot: FootRow[], queue: QueueRow[], batch: string[]|null, checked?: string[], act?: {done: boolean, started: number, ok?: boolean}|null}} Pulse
 */

/** @type {((p: Pulse) => void)[]} */
const listeners = [];

/** @type {{tok: string, fn: (ok: boolean | null) => void}[]} the slow buttons whose message waits for its result */
const follows = [];

/**
 * Tell fn once a slow button's result is in (1.2.9, X8-3): whether it worked, or null when the server doesn't know it
 * any more. One at a time, in the order they were pressed.
 * @param {string} tok its /act/wait token
 * @param {(ok: boolean | null) => void} fn
 */
export function followResult(tok, fn) {
  if (/^[0-9a-f]{16}$/.test(tok)) {
    follows.push({ tok, fn });
    kick?.(false);
  }
}

let lost = false;

/** Whether the server has stopped answering: what the page shows is from before (live-tasks.mjs stops its count). */
export function isLost() {
  return lost;
}

/** @type {((reload: boolean) => void) | null} start() sets it: ask for a pulse now */
let kick = null;

/**
 * Ask for a pulse now, not at the next poll (1.1.2, item 54: a change staged in place shows in the sidebar's count at
 * once). reload: this page shows what changed too (Changes' staged list), so it loads itself again as soon as nothing
 * holds it (the toast, a field the owner changed), as it does when the pulse's state moves.
 * @param {boolean} [reload]
 */
export function pollNow(reload = false) {
  kick?.(reload);
}

/**
 * Call fn with each new pulse (once per change of its "gen").
 * @param {(p: Pulse) => void} fn
 */
export function onPulse(fn) {
  listeners.push(fn);
}

/**
 * The pulse the server sent, or null when it isn't one (a login page, a proxy's error).
 * @param {unknown} x
 * @returns {Pulse|null}
 */
export function asPulse(x) {
  if (!x || typeof x !== "object") {
    return null;
  }
  const p = /** @type {Record<string, unknown>} */ (x);
  if (p.v !== 1 || typeof p.gen !== "string" || typeof p.state !== "string" || !p.nav || typeof p.nav !== "object") {
    return null;
  }
  if (!Array.isArray(p.foot) || !Array.isArray(p.queue)) {
    return null;
  }
  return /** @type {Pulse} */ (/** @type {unknown} */ (p));
}

/**
 * The wait before the next poll: the normal one, doubled for each failure in a row, at most a minute.
 * @param {number} base
 * @param {number} fails
 * @returns {number}
 */
export function nextDelay(base, fails) {
  return fails ? Math.min(MAX_BACKOFF_MS, base * 2 ** Math.min(fails, 6)) : base;
}

/**
 * How long this page must have been open before it may reload itself: MIN_AGE_MS, doubled for each reload in a row
 * past FREE_RELOADS (each within RESET_MS of the one before), at most a minute. n: the count to write with the
 * reload.
 * @param {unknown} rec the record the last reload left in history.state, if any
 * @param {number} now Date.now()
 * @returns {{n: number, gap: number}}
 */
export function reloadGap(rec, now) {
  const r = /** @type {Partial<LiveRec>|null} */ (rec && typeof rec === "object" ? rec : null);
  const at = typeof r?.at === "number" ? r.at : Number.NaN;
  const was = typeof r?.n === "number" && r.n > 0 ? Math.floor(r.n) : 0;
  const n = now - at >= 0 && now - at < RESET_MS ? was : 0;
  const gap =
    n < FREE_RELOADS ? MIN_AGE_MS : Math.min(MAX_BACKOFF_MS, MIN_AGE_MS * 2 ** Math.min(n - FREE_RELOADS + 1, 6));
  return { n: n + 1, gap };
}

/**
 * Whether the address asks for no reloading: ?norefresh=1, exactly (service.py refresh_control).
 * @param {string} search location.search
 */
export function stopped(search) {
  return new URLSearchParams(search || "").getAll("norefresh").includes("1");
}

/**
 * Whether a named form field holds something the owner changed that the address doesn't carry. A GET form's field
 * whose value is already in the address (a filter typed and kept there) comes back with the reload.
 * @param {{name?: string, type?: string, value?: string, defaultValue?: string, checked?: boolean,
 *   defaultChecked?: boolean, options?: ArrayLike<{selected: boolean, defaultSelected: boolean}>, multiple?: boolean,
 *   selectedIndex?: number, form?: {method?: string}|null, files?: {length: number}|null, tagName?: string}} el
 * @param {URLSearchParams} [params] the address's query
 * @returns {boolean}
 */
export function fieldChanged(el, params) {
  const type = String(el.type || "").toLowerCase();
  if (!el.name || ["hidden", "submit", "button", "reset", "image"].includes(type)) {
    return false; // unnamed: never sent, nothing to lose; a button has no input
  }
  let changed = false;
  if (type === "checkbox" || type === "radio") {
    changed = el.checked !== el.defaultChecked;
  } else if (type === "file") {
    changed = Boolean(el.files?.length);
  } else if (el.options && String(el.tagName || "").toUpperCase() === "SELECT") {
    const opts = Array.from(el.options);
    const any = opts.some((o) => o.defaultSelected);
    changed = any || el.multiple ? opts.some((o) => o.selected !== o.defaultSelected) : (el.selectedIndex ?? 0) > 0;
  } else {
    changed = (el.value ?? "") !== (el.defaultValue ?? "");
  }
  if (changed && params && String(el.form?.method || "").toLowerCase() === "get" && type !== "checkbox") {
    return params.get(el.name) !== (el.value ?? "");
  }
  return changed;
}

/** A field you type in (the focus there means the owner may be about to type). */
const TYPING =
  "textarea, select, [contenteditable=''], [contenteditable=true], input:not([type]), " +
  "input[type=text], input[type=search], input[type=number], input[type=email], input[type=url], " +
  "input[type=password], input[type=date], input[type=time], input[type=tel]";
/** Open things a reload would close: a dialog, a row's More menu, the phone menu, a pop-up, a busy button, a row
 * picked up by its grip (Ladder, Organize), a toast */
export const OPEN_BUT_TOASTS =
  "dialog[open], input.rmr:checked, input.mtog:checked, .toolbar details.intro[open], [aria-busy=true], " +
  ".lgrip[aria-pressed=true], .grip[aria-pressed=true]";
const OPEN = `${OPEN_BUT_TOASTS}, #oa-toasts > *`;
/** 1.1.2 (S12-O10): a reload this page asked for itself (a change staged in place on Changes) waits only for a toast
 * that offers something to press (its Undo) or refuses, not for a plain one that only says what was staged. C11-5: a
 * plain one still gets the time to be read (dialog-toast.mjs takes its data-hold off), and one being read keeps it */
const OPEN_ASKED = `${OPEN_BUT_TOASTS}, #oa-toasts > [data-hold], #oa-toasts > :hover, #oa-toasts > :focus-within`;

/**
 * The jobs the server drew this page with as running or waiting (its data-busy attribute: "plan apply"), [] when
 * none: only job-like words, never anything else from the attribute.
 * @param {string|null|undefined} attr
 * @returns {string[]}
 */
export function busyJobs(attr) {
  return String(attr || "")
    .split(/\s+/)
    .filter((j) => /^[a-z][a-z0-9-]{0,40}$/.test(j));
}

/**
 * 1.1.2 (S02-R2-04): the page shows a job running or waiting that the pulse no longer lists (it ended while the page
 * was drawn, so the pulse's state never moved after load): true when the page should load itself again.
 * @param {string[]} jobs busyJobs of the page
 * @param {{queue: {job: string}[]}} p the pulse
 * @returns {boolean}
 */
export function busyOver(jobs, p) {
  return jobs.length > 0 && Array.isArray(p?.queue) && !p.queue.some((r) => jobs.includes(r?.job));
}

export const CHECKING_WORDS = "Checking…";
export const CHECKED_WORDS = "Checked just now";

/**
 * X8-4: what the page says of its own check: that it waits or runs, that it was just done (the pulse's "checked":
 * those that ended well within the last minute), else "".
 * @param {Iterable<string>} own the jobs this page's Check again runs, and those pressed on it
 * @param {{queue: {job: string, state: string}[], checked?: string[]}} p the pulse
 */
export function checkWords(own, p) {
  const jobs = new Set(own);
  if (p.queue.some((r) => jobs.has(r.job) && (r.state === "waiting" || r.state === "running"))) {
    return CHECKING_WORDS;
  }
  return Array.isArray(p.checked) && p.checked.some((j) => jobs.has(j)) ? CHECKED_WORDS : "";
}

/** the jobs pressed on this page (a Run now sent in place) */
/** @type {Set<string>} */
const pressed = new Set();

/** @returns {string[]} the jobs the page's own Check again runs (service.py toolbar_actions), and those pressed on it */
function ownJobs() {
  const out = [...pressed];
  for (const via of Array.from(document.querySelectorAll("main form input[name=via][value=toolbar]"))) {
    out.push(...jobOf(via.closest("form")));
  }
  return out;
}

/**
 * The job a Run now form runs, as a list of one, or none.
 * @param {HTMLFormElement | null} form
 */
function jobOf(form) {
  const f = form?.getAttribute("action")?.endsWith("/jobs/run") ? form.querySelector("input[name=job]") : null;
  return busyJobs(f?.getAttribute("value"));
}

/** when the owner pressed a link or a form that loads another page (Date.now()), 0 when none is loading */
let leftAt = 0;

/** the page is about to load another one by script (a picked entry of the jump box, a list's select) */
export function markLeaving() {
  leftAt = Date.now();
}

/**
 * Whether a click on this link loads another page in this tab: a plain press, not a new tab, a download or a place on
 * this page.
 * @param {{href: string, target?: string, hasAttribute(n: string): boolean}} a the link
 * @param {{button: number, ctrlKey?: boolean, metaKey?: boolean, shiftKey?: boolean, altKey?: boolean}} ev
 * @param {string} here location.href
 * @returns {boolean}
 */
export function linkLeaves(a, ev, here) {
  if (ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || a.hasAttribute("download")) {
    return false;
  }
  if (a.target && a.target.toLowerCase() !== "_self") {
    return false;
  }
  if (!/^https?:/i.test(a.href)) {
    return false;
  }
  return !(a.href.includes("#") && a.href.split("#")[0] === here.split("#")[0]);
}

/**
 * Whether a page the owner asked for is still loading: a reload now would cancel it, and their press with it.
 * @param {number} at when it was asked for (0: never)
 * @param {number} now
 * @returns {boolean}
 */
export function stillLeaving(at, now) {
  return at > 0 && now - at >= 0 && now - at < LEAVING_MS;
}

/** note each link and form that starts to load another page (on window: after every handler that may take it over) */
function watchLeaving() {
  window.addEventListener("click", (ev) => {
    const a = ev.target instanceof Element ? ev.target.closest("a[href]") : null;
    if (!ev.defaultPrevented && a instanceof HTMLAnchorElement && linkLeaves(a, ev, location.href)) {
      markLeaving();
    }
  });
  window.addEventListener("submit", (ev) => {
    const form = ev.target;
    if (!(form instanceof HTMLFormElement)) {
      return;
    }
    for (const j of jobOf(form)) {
      pressed.add(j);
    }
    if (ev.defaultPrevented) {
      return;
    }
    const target = ev.submitter?.getAttribute("formtarget") || form.getAttribute("target") || "";
    if (!target || target.toLowerCase() === "_self") {
      markLeaving();
    }
  });
  window.addEventListener("pageshow", () => {
    leftAt = 0; // back on this page from the browser's cache
  });
}

/** @type {Element | null} the field the page itself gave the focus, until the owner uses it (pageFocus) */
let ownFocus = null;

/**
 * 1.1.3 (RANKS-2): give a control the focus back after a load the page made. Nobody is typing there, so it doesn't
 * hold the next reload (Planning… would never give way to Review and Apply); the first key, press or input in it is
 * the owner's, and holds it as any field they use does.
 * @param {HTMLElement} el
 * @param {() => void} [left] called once the focus has gone elsewhere on the page
 */
export function pageFocus(el, left) {
  el.focus();
  ownFocus = el;
  const mine = () => {
    if (ownFocus === el) {
      ownFocus = null;
    }
  };
  for (const t of ["keydown", "pointerdown", "input", "change"]) {
    el.addEventListener(t, mine, { once: true });
  }
  el.addEventListener("blur", () => {
    if (document.activeElement !== el) {
      mine(); // not when only the window lost the focus (another tab): the field still has it on the way back
      left?.();
    }
  });
}

/**
 * Why the page shouldn't reload now ("" when it may): the owner's input or something open that a reload would lose.
 * @param {boolean} [asked] the page asked for this reload itself (pollNow(true))
 * @returns {string}
 */
export function holdReason(asked = false) {
  if (stillLeaving(leftAt, Date.now())) {
    return "leaving";
  }
  if (document.querySelector(asked ? OPEN_ASKED : OPEN)) {
    return "open";
  }
  const act = document.activeElement;
  if (act && act !== document.body && act !== ownFocus && act.matches(TYPING)) {
    return "focus";
  }
  if (String(document.getSelection?.() ?? "").trim()) {
    return "selection";
  }
  const params = new URLSearchParams(location.search);
  for (const form of Array.from(document.forms)) {
    for (const el of Array.from(form.elements)) {
      if (fieldChanged(/** @type {any} */ (el), params)) {
        return "input";
      }
    }
  }
  return "";
}

/** this page's history entry's own record (from a reload), or null */
function liveRec() {
  const st = history.state;
  return st && typeof st === "object" && st[STATE_KEY] && typeof st[STATE_KEY] === "object" ? st[STATE_KEY] : null;
}

/**
 * Write rec into this history entry (the tab's own history: a reload keeps it, nothing else reads it).
 * @param {LiveRec|null} rec
 */
function setLiveRec(rec) {
  const st = history.state;
  if (st !== null && typeof st !== "object") {
    return false; // another kind of state: left alone
  }
  try {
    history.replaceState({ ...(st || {}), [STATE_KEY]: rec }, "");
    return true;
  } catch {
    return false;
  }
}

/** a fold's key: its summary's first words */
function foldKey(/** @type {HTMLDetailsElement} */ d) {
  return (d.querySelector(":scope > summary")?.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 60);
}

/**
 * A short number for some words (FNV-1a): what the history entry keeps of a control, never its words.
 * @param {string} s
 */
export function shortHash(s) {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) {
    h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  }
  return (h >>> 0).toString(36);
}

/**
 * What tells one control from the others, the same before and after a reload: its id, else its nearest id, where it
 * goes or what its form sends, and its words without their numbers (a count moves on).
 * @param {Element} el
 */
function focusKey(el) {
  if (el.id) {
    return `#${el.id}`;
  }
  const form = /** @type {{form?: HTMLFormElement | null}} */ (el).form;
  const sends = form
    ? Array.from(form.querySelectorAll("input[type=hidden]:not([name=cfg_stamp])"), (i) => {
        const f = /** @type {HTMLInputElement} */ (i);
        return `${f.name}=${f.value}`;
      })
    : [];
  const words = (el.getAttribute("aria-label") || el.textContent || "").replace(/\d+/g, "").replace(/\s+/g, " ").trim();
  const what = [el.tagName, el.closest("[id]")?.id, el.getAttribute("href"), el.getAttribute("formaction")];
  what.push(form?.getAttribute("action"), ...sends, el.getAttribute("name"), el.getAttribute("value"), words);
  return shortHash(what.map((w) => w ?? "").join("\n"));
}

/** what the keyboard can stand on in the page's main part: controls, and the rows the keys walk through */
const STANDS =
  "main :is(a[href], button, summary, input:not([type=hidden]), select, textarea, [tabindex], tr.kfocus, tr[id])";

/**
 * U5-1: the control the keyboard stands on, to put the focus back after a reload. Not one a mouse press left the focus
 * on (nothing shows it), nor a field you type in (it holds the reload, or the page gives it the focus back itself).
 * @returns {Place | null}
 */
function focusPlace() {
  const el = document.activeElement;
  if (!el || el === document.body || !el.matches(STANDS) || el.matches(TYPING) || !el.matches(":focus-visible")) {
    return null;
  }
  const k = focusKey(el);
  const same = Array.from(document.querySelectorAll(STANDS)).filter((e) => focusKey(e) === k);
  return { k, nth: same.indexOf(el) };
}

/**
 * Put the focus back on that control, if it is still on the page and shown; the page doesn't move.
 * @param {Place | null | undefined} at
 */
function focusBack(at) {
  if (!at || typeof at.k !== "string" || (document.activeElement && document.activeElement !== document.body)) {
    return;
  }
  const el = Array.from(document.querySelectorAll(STANDS)).filter((e) => focusKey(e) === at.k)[at.nth];
  if (!(el instanceof HTMLElement)) {
    return;
  }
  if (el instanceof HTMLTableRowElement) {
    el.tabIndex = -1; // the keys' own row (power-keys.mjs): j, k and x go on from it
    el.classList.add("kfocus");
  }
  el.focus({ preventScroll: true });
}

/** @returns {HTMLDetailsElement[]} the page's folds, in order */
function folds() {
  return /** @type {HTMLDetailsElement[]} */ (Array.from(document.querySelectorAll("main details")));
}

/**
 * Put back what the reload kept: the folds the owner opened or closed (when the same fold is still there), the control
 * the keyboard stood on and the scroll position, then hand scrolling back to the browser. True after such a reload.
 */
function restore() {
  const rec = liveRec();
  if (!rec || typeof rec.y !== "number") {
    return false;
  }
  for (const j of Array.isArray(rec.jobs) ? rec.jobs : []) {
    pressed.add(String(j));
  }
  const all = folds();
  for (const f of Array.isArray(rec.folds) ? rec.folds : []) {
    const d = typeof f?.i === "number" ? all[f.i] : undefined;
    if (d && foldKey(d) === f.s) {
      d.open = Boolean(f.open);
    }
  }
  focusBack(rec.focus);
  const y = rec.y;
  const back = () => {
    window.scrollTo(0, y);
    history.scrollRestoration = "auto";
  };
  setLiveRec({ n: rec.n, at: rec.at }); // read once: a later Back or reload is the browser's own
  back();
  if (document.readyState !== "complete") {
    window.addEventListener("load", back, { once: true }); // images and fonts may still move the page
  }
  return true;
}

/**
 * A meta tag's content, or "".
 * @param {string} name
 * @returns {string}
 */
function meta(name) {
  return document.querySelector(`meta[name="${name}"]`)?.getAttribute("content") ?? "";
}

/**
 * Fill the spot beside the line that waits on a job (Changes' running card, a "fills in when it finishes" line), the
 * spot the owner is looking at: the same words, not a live region (the heading's spot says it once).
 */
function showUpdatedNearWait() {
  const run = document.querySelector("main .running, main .refresh15");
  // the mark's own line, or the running card's words (not the card itself: its spinner and words sit side by side)
  const at = run?.classList.contains("refresh15") ? run.parentElement : (run?.querySelector(":scope > div") ?? run);
  if (!at || at.querySelector(".live-upd")) {
    return;
  }
  const spot = document.createElement("span");
  spot.className = "live-upd live-near";
  at.append(spot);
  showUpdated(spot);
}

/** The "Updated: reload" spot beside the heading (made empty at start: a screen reader hears it when it fills). */
function updatedSpot() {
  const h1 = document.querySelector("main .toolbar h1");
  if (!h1) {
    return null;
  }
  const spot = document.createElement("span");
  spot.className = "live-upd";
  spot.setAttribute("role", "status");
  // after Stop auto-refresh when the page has one (service.py refresh_control puts it right after the heading)
  const stop = h1.nextElementSibling?.matches("a.norefresh") ? h1.nextElementSibling : h1;
  stop.after(spot);
  return spot;
}

/**
 * Fill the spot: "Updated:" and a link that loads this page again (a link the owner follows; never pressed for them).
 * @param {HTMLElement} spot
 */
function showUpdated(spot) {
  if (spot.querySelector("a")) {
    return;
  }
  spot.replaceChildren();
  spot.append("Updated: ");
  const a = document.createElement("a");
  a.href = location.pathname + location.search;
  setText(a, "reload");
  spot.append(a);
}

/**
 * Say once, beside the heading (or at the top of the page's main part), that the login has ended: pulse stops, and
 * the sidebar would otherwise stop updating without a word.
 * @param {HTMLElement | null} spot
 */
function showLoginEnded(spot) {
  let at = spot;
  if (!at) {
    at = document.createElement("p");
    at.setAttribute("role", "status");
    document.querySelector("main")?.prepend(at);
  }
  at.className = "live-upd live-login";
  at.replaceChildren();
  at.append(`${LOGIN_WORDS} `);
  const a = document.createElement("a");
  a.href = location.pathname + location.search;
  setText(a, "Reload");
  at.append(a);
}

function start() {
  if (!document.querySelector('nav[aria-label="Main"]')) {
    return; // a bare page (the login, a confirm) has no sidebar to keep current
  }
  const wait = document.getElementById("act-wait");
  const tok = wait?.dataset.t ?? "";
  watchLeaving();
  const base = wait ? WAIT_EVERY_MS : EVERY_MS;
  const every = Number.parseInt(meta("live-every"), 10);
  let baseline = meta("live-state");
  const asGet = meta("live-reload") === "1"; // the server answered a GET: reloading sends nothing again
  const mayReload = !wait && asGet && !stopped(location.search);
  // the fallback below loads the page as its meta refresh would: a page a POST answered is asked for again by GET
  const again = () => (asGet || wait ? location.reload() : location.replace(location.pathname + location.search));
  const loaded = Date.now();
  // the jobs this page was drawn with as running or waiting (Changes' plan or Apply): reload once the pulse lists none
  const busy = busyJobs(document.querySelector("main [data-busy]")?.getAttribute("data-busy"));
  let asked = false; // the page asked for the reload itself (pollNow(true))
  let pending = false; // the state moved and the page hasn't reloaded for it yet
  let reloading = false;
  let checking = false; // the page's own check waits or runs: nothing new to show for it yet (X8-4)
  let gen = "";
  let fails = 0;
  let missed = 0; // polls in a row the server itself didn't answer
  let answers = true; // something answered the last poll, a login page in front of it too (false: it can't be reached)
  let fellBack = false;
  let loggedOut = false;
  /** @type {ReturnType<typeof setTimeout>|undefined} */
  let timer;
  let answeredAt = loaded;
  /** @type {HTMLElement | null} the line that says the server doesn't answer, while it is shown */
  let lostLine = null;
  const spot = wait ? null : updatedSpot();
  /** @type {Map<HTMLDetailsElement, boolean>} */
  const foldsAtLoad = new Map();

  /** reload now if nothing holds the page, else say "Updated" where the owner looks; true when reloading */
  const tryReload = () => {
    if (reloading) {
      return true;
    }
    if (!mayReload || holdReason(asked)) {
      if (spot && !checking) {
        showUpdated(spot);
        showUpdatedNearWait();
      }
      return false; // looked at again with each poll: the reload comes once nothing holds the page
    }
    const { n, gap } = reloadGap(liveRec(), Date.now());
    if (document.hidden || Date.now() - loaded < gap) {
      return false; // shown again, or old enough, at a later poll
    }
    reloading = true;
    /** @type {Fold[]} */
    const moved = [];
    for (const [i, d] of folds().entries()) {
      if (foldsAtLoad.has(d) && foldsAtLoad.get(d) !== d.open) {
        moved.push({ i, open: d.open, s: foldKey(d) });
      }
    }
    if (setLiveRec({ n, at: Date.now(), y: window.scrollY, folds: moved, focus: focusPlace(), jobs: [...pressed] })) {
      history.scrollRestoration = "manual"; // restore() scrolls once the folds are back as they were
    }
    location.reload();
    return true;
  };

  /**
   * The pulse can't be read, or the login ended: a page that asked to reload does, as its refresh would have. Only
   * once nothing of the owner's would be lost and the server answers: reloading while it is away leaves the browser's
   * own error page. Looked at again until then.
   */
  const fallBack = () => {
    fellBack = true;
    setTimeout(() => {
      if (reloading) {
        return;
      }
      if (document.hidden || !answers || holdReason(asked)) {
        fallBack();
        return;
      }
      reloading = true;
      again();
    }, every * 1000);
  };

  /** @param {Pulse} p say in the spot how the page's own check stands */
  const sayCheck = (p) => {
    const words = checkWords(ownJobs(), p);
    checking = words === CHECKING_WORDS;
    if (spot && spot.textContent !== words && (checking || !spot.querySelector("a"))) {
      setText(spot, words); // "Updated: reload" stays until the page reloads, or its check runs again
    }
  };

  const schedule = () => {
    clearTimeout(timer);
    if (!document.hidden && !loggedOut) {
      timer = setTimeout(poll, nextDelay(follows.length ? WAIT_EVERY_MS : base, fails));
    }
  };

  /** 1.2.9 (X5-2): say once that the server doesn't answer and since when, until it does or the line is closed */
  const sayLost = () => {
    if (lost) {
      return;
    }
    lost = true;
    const d = new Date(answeredAt);
    const at = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    lostLine = showToast(`No answer from Optimizearr since ${at}. What this page shows may be old.`, {
      tone: "bad",
      action: {
        label: "Try again",
        run: () => {
          lost = false; // said again when this one gets no answer either
          kick?.(false);
        },
      },
    });
  };
  const answered = () => {
    answers = true;
    missed = 0;
    lost = false;
    answeredAt = Date.now();
    lostLine?.remove();
    lostLine = null;
  };

  async function poll() {
    const asks = tok || follows[0]?.tok;
    try {
      const p = asPulse(await getJSON(PULSE, asks ? { t: asks } : undefined, PULSE_LIMIT_MS));
      if (!p) {
        throw new Error("not a pulse");
      }
      fails = 0;
      answered();
      if (follows[0]?.tok === asks && (p.act === null || p.act?.done)) {
        follows.shift()?.fn(p.act ? p.act.ok !== false : null);
      }
      if (!baseline) {
        baseline = p.state;
      } else if (p.state !== baseline) {
        baseline = p.state; // one reload per change
        pending = true;
      }
      if (busyOver(busy, p)) {
        pending = true; // the job the page shows ended: its result is one reload away
      }
      sayCheck(p);
      if (pending && tryReload()) {
        return; // the page is going: no more polls, no more drawing
      }
      if (p.gen !== gen) {
        gen = p.gen;
        for (const fn of listeners) {
          fn(p);
        }
      }
    } catch (e) {
      if (serverAnswered(e)) {
        answered();
      } else {
        missed += 1;
        answers = !(e instanceof TypeError || e instanceof HttpError || timedOut(e));
      }
      if (loginEnded(e)) {
        // a 401: asking again won't help until the owner logs in. Said once; the page's own refresh still runs
        loggedOut = true;
        showLoginEnded(spot);
        if (every > 0 && !fellBack) {
          fallBack();
        }
        return;
      }
      fails += 1;
      if (missed >= FAILS_BEFORE_LOST) {
        sayLost();
      }
      if (fails >= FAILS_BEFORE_FALLBACK && every > 0 && !fellBack) {
        fallBack();
      }
    }
    schedule();
  }

  kick = (reload) => {
    if (reload) {
      pending = true;
      asked = true;
    }
    if (!loggedOut && !reloading) {
      clearTimeout(timer);
      void poll();
    }
  };
  for (const d of folds()) {
    foldsAtLoad.set(d, d.open); // as the page came (before restore): a fold the reload put back is still moved
  }
  const reloaded = restore();
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      clearTimeout(timer);
    } else if (!loggedOut) {
      poll();
    }
  });
  if (reloaded && !document.hidden) {
    void poll(); // the page loaded itself again: it says at once how its check stands
  } else {
    schedule();
  }
}

// after every module has said what it shows (onPulse), so the first pulse reaches them all (not under node:test)
if (typeof document !== "undefined") {
  setTimeout(start, 0);
}
