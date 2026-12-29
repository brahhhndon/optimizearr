// @ts-check
// The page script's only way to talk to the server: a test checks that no other module under ui/js fetches.
//
// Reads: GET of the page's own JSON (/api/..., /ui/api/...), same origin, with the login cookie.
// Writes: POST only to a route in JS_POSTS, which is service.py's JS_POSTS word for word (a test compares them).
// Every POST carries SCRIPT_HEADER, so the server knows script sent it: it refuses such a request to any other
// route, and refuses one that tries to confirm. A write that needs a confirm stays a form a person submits.

/**
 * POST routes page script may call: service.py JS_POSTS. Never a write to an app, a client, a file or the config,
 * with one exception the owner approved on 2026-12-18: "/act/search-now", Search now of one title, season or episode (an arr's search).
 */
export const JS_POSTS = Object.freeze([
  "/ui/width",
  "/ui/theme",
  "/fix/ignore",
  "/jobs/run",
  "/api/stop-sweep",
  "/changes/custom-tier",
  "/changes/legacy",
  "/changes/move",
  "/changes/format-choice",
  "/changes/overlay",
  "/act/search-now",
  "/fix/ignore-bulk",
  "/status/hide-setup",
  "/changes/score",
  "/changes/decision",
  "/changes/overlay-bulk",
  "/changes/legacy-step",
  "/changes/rank-place",
  "/changes/remove",
]);

/** The request header that marks a request as sent by page script: service.py SCRIPT_HEADER. */
export const SCRIPT_HEADER = "X-Optimizearr-Fetch";

/** What the page says when the server answers 401: the login cookie has ended (or was never sent). */
export const LOGIN_WORDS = "Your login has ended. Reload the page to log in again.";

/** A read or a press the server answered with an error status. */
export class HttpError extends Error {
  /**
   * @param {string} message
   * @param {number} status
   */
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

/** How long a press waits for its answer, and what the page says then: no second try, it may have been done. */
export const PRESS_LIMIT_MS = 30000;
export const NO_ANSWER_WORDS = "No answer yet. It may still have been done: reload the page to see.";
const UNREACHED = "The page couldn't be reached. Check the connection, then reload the page.";

/**
 * Whether a fetch ended at its own time limit (AbortSignal.timeout): Chrome 103 to 123 call it an AbortError, and
 * nothing else here aborts one. A browser without it (Safari before 16) waits as long as it takes.
 * @param {unknown} e
 * @returns {boolean}
 */
export function timedOut(e) {
  return e instanceof Error && (e.name === "TimeoutError" || e.name === "AbortError");
}

/**
 * The words for a press that got no answer: its time limit, or the server couldn't be reached.
 * @param {unknown} e
 * @returns {string}
 */
export function pressWords(e) {
  return timedOut(e) ? NO_ANSWER_WORDS : UNREACHED;
}

/**
 * The words for a press or a read the server refused by its status: 401 says to log in again, else the fallback.
 * @param {number} status
 * @param {string} fallback
 * @returns {string}
 */
export function statusWords(status, fallback) {
  return status === 401 ? LOGIN_WORDS : fallback;
}

/**
 * Whether an error from getJSON is the server's 401 (the login has ended).
 * @param {unknown} e
 * @returns {boolean}
 */
export function loginEnded(e) {
  return e instanceof HttpError && e.status === 401;
}

/**
 * Whether an error from getJSON came from the server itself: not when there was no answer (fetch's own error), nor a
 * proxy's 502 to 504 or 520 to 530 for a server that is away, nor at the read's own time limit, nor a page where the
 * read's JSON should be (a login page in front of it).
 * @param {unknown} e
 * @returns {boolean}
 */
export function serverAnswered(e) {
  const away = (/** @type {number} */ s) => (s >= 502 && s <= 504) || (s >= 520 && s <= 530);
  return e instanceof HttpError && !away(e.status);
}

const URL_BASE_RX = /^(?:\/[A-Za-z0-9._~-]{1,64}){0,4}$/;
const READ_RX = /^\/(?:api|ui\/api)\/[A-Za-z0-9._~/-]{1,200}$/;

/**
 * The page's address prefix (service.url_base) from <meta name="url-base">, "" when the page is at the root.
 * @returns {string}
 */
export function urlBase() {
  const m = document.querySelector('meta[name="url-base"]');
  const v = m?.getAttribute("content") ?? "";
  return URL_BASE_RX.test(v) ? v : "";
}

/**
 * GET one of the page's own JSON reads.
 * @param {string} path a fixed path under /api/ or /ui/api/ (no query: pass it in params)
 * @param {Record<string, string>} [params]
 * @param {number} [limit] stop waiting after this many ms (none: a What if may take its time)
 * @returns {Promise<unknown>}
 */
export async function getJSON(path, params, limit) {
  if (!READ_RX.test(path) || path.includes("..")) {
    throw new Error(`not a read this page offers: ${path}`);
  }
  const q = params ? `?${new URLSearchParams(params)}` : "";
  const r = await fetch(urlBase() + path + q, {
    credentials: "same-origin",
    mode: "same-origin",
    headers: { Accept: "application/json" },
    ...(limit ? { signal: AbortSignal.timeout?.(limit) } : {}),
  });
  if (!r.ok) {
    throw new HttpError(`${path}: HTTP ${r.status}`, r.status);
  }
  return r.json();
}

/**
 * POST a form to a route in JS_POSTS, same origin only. The server checks the route, the login and the form again.
 * A field that repeats (a bulk bar's ticked rows, all named id) is sent as pairs: every one of them goes.
 * @param {string} path one of JS_POSTS
 * @param {Record<string, string> | [string, string][]} fields
 * @returns {Promise<Response>}
 */
export function postForm(path, fields) {
  if (!JS_POSTS.includes(path)) {
    return Promise.reject(new Error(`page script may not post to ${path}`));
  }
  return fetch(urlBase() + path, {
    method: "POST",
    body: new URLSearchParams(fields),
    credentials: "same-origin",
    mode: "same-origin",
    headers: { [SCRIPT_HEADER]: "1", Accept: "application/json" },
    signal: AbortSignal.timeout?.(PRESS_LIMIT_MS),
  });
}

/** The one live stream page script may open: a log's new lines (service.py LOG_STREAM_PATH, Server-Sent Events). */
export const LOG_STREAM = "/ui/api/log-stream";

/** @typedef {EventSource} Stream an open Server-Sent Events stream (only this module names its type) */

/**
 * Open the log stream, same origin, with the login cookie. The browser opens it again by itself after the server
 * ends it (every 60 s), from the last line it got.
 * @param {Record<string, string>} params job and at (where the page's lines end)
 * @returns {Stream}
 */
export function openStream(params) {
  return new EventSource(`${urlBase()}${LOG_STREAM}?${new URLSearchParams(params)}`);
}
