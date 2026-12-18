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
]);

/** The request header that marks a request as sent by page script: service.py SCRIPT_HEADER. */
export const SCRIPT_HEADER = "X-Optimizearr-Fetch";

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
 * @returns {Promise<unknown>}
 */
export async function getJSON(path, params) {
  if (!READ_RX.test(path) || path.includes("..")) {
    throw new Error(`not a read this page offers: ${path}`);
  }
  const q = params ? `?${new URLSearchParams(params)}` : "";
  const r = await fetch(urlBase() + path + q, {
    credentials: "same-origin",
    mode: "same-origin",
    headers: { Accept: "application/json" },
  });
  if (!r.ok) {
    throw new Error(`${path}: HTTP ${r.status}`);
  }
  return r.json();
}

/**
 * POST a form to a route in JS_POSTS, same origin only. The server checks the route, the login and the form again.
 * @param {string} path one of JS_POSTS
 * @param {Record<string, string>} fields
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
