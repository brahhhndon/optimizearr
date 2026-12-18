// @ts-check
// Live updates (1.1.0, PR 6): poll the server's pulse (GET /ui/api/pulse) and hand it to the parts of the page that
// show it (live-nav.mjs: the sidebar and the running pill; live-tasks.mjs: Running and queued, the Working… page).
//
// Every 5 seconds while the tab is shown, none while it is hidden; slower after an error (up to a minute). The browser
// asks with the last ETag, so a pulse that didn't change costs the server almost nothing (a 304).
// When what the page shows has changed (a job finished, the queue or the config moved: pulse "state"), a quiet
// "Updated: reload" link appears beside the heading. Script never reloads a page by itself, except the Working…
// page once its result is in, and a page that asked to reload (live-every) when pulse can't be read.

import { setText } from "./dom.mjs";
import { getJSON, LOGIN_WORDS, loginEnded } from "./net.mjs";

export const PULSE = "/ui/api/pulse";
export const EVERY_MS = 5000; // a poll while the tab is shown
export const WAIT_EVERY_MS = 2000; // on the Working… page: its result usually comes within a minute
export const MAX_BACKOFF_MS = 60000;
export const FAILS_BEFORE_FALLBACK = 3;

/**
 * @typedef {{n: number, c: string, w: string}} Count
 * @typedef {{n?: number, c?: string, w?: string, split?: number[], ring?: number[]}} Badge
 * @typedef {{h: string, d: string, t: string, ron?: boolean}} FootRow
 * @typedef {{t: string, h: string, c: string, title: string, bar: boolean, k?: string, a?: string}} RunPill
 * @typedef {{pos: string, job: string, label: string, chip: boolean, state: string, src: string, time: string,
 *   log: boolean, since: string|null, started: number|null, age?: number|null}} QueueRow
 * @typedef {{v: number, gen: string, state: string, running: RunPill|null,
 *   nav: {links: Record<string, Badge>, groups: (Count|null)[], mfix: Count|null},
 *   foot: FootRow[], queue: QueueRow[], batch: string[]|null, act?: {done: boolean, started: number}|null}} Pulse
 */

/** @type {((p: Pulse) => void)[]} */
const listeners = [];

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
 * A meta tag's content, or "".
 * @param {string} name
 * @returns {string}
 */
function meta(name) {
  return document.querySelector(`meta[name="${name}"]`)?.getAttribute("content") ?? "";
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
  h1.after(spot);
  return spot;
}

/**
 * Fill the spot: "Updated:" and a link that loads this page again (a link the owner follows; never pressed for them).
 * @param {HTMLElement} spot
 */
function showUpdated(spot) {
  if (spot.childNodes.length) {
    return;
  }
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
  const base = wait ? WAIT_EVERY_MS : EVERY_MS;
  const every = Number.parseInt(meta("live-every"), 10);
  let baseline = meta("live-state");
  let gen = "";
  let fails = 0;
  let fellBack = false;
  let loggedOut = false;
  /** @type {ReturnType<typeof setTimeout>|undefined} */
  let timer;
  const spot = wait ? null : updatedSpot();

  const schedule = () => {
    clearTimeout(timer);
    if (!document.hidden && !loggedOut) {
      timer = setTimeout(poll, nextDelay(base, fails));
    }
  };

  async function poll() {
    try {
      const p = asPulse(await getJSON(PULSE, tok ? { t: tok } : undefined));
      if (!p) {
        throw new Error("not a pulse");
      }
      fails = 0;
      if (!baseline) {
        baseline = p.state;
      } else if (p.state !== baseline && spot) {
        showUpdated(spot);
      }
      if (p.gen !== gen) {
        gen = p.gen;
        for (const fn of listeners) {
          fn(p);
        }
      }
    } catch (e) {
      if (loginEnded(e)) {
        // a 401: asking again won't help until the owner logs in. Said once; the page's own refresh still runs
        loggedOut = true;
        showLoginEnded(spot);
        if (every > 0 && !fellBack) {
          fellBack = true;
          setTimeout(() => location.reload(), every * 1000);
        }
        return;
      }
      fails += 1;
      // pulse can't be read: a page that asked to reload does, as its refresh would have (once)
      if (fails >= FAILS_BEFORE_FALLBACK && every > 0 && !fellBack) {
        fellBack = true;
        setTimeout(() => location.reload(), every * 1000);
      }
    }
    schedule();
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      clearTimeout(timer);
    } else if (!loggedOut) {
      poll();
    }
  });
  schedule();
}

// after every module has said what it shows (onPulse), so the first pulse reaches them all (not under node:test)
if (typeof document !== "undefined") {
  setTimeout(start, 0);
}
