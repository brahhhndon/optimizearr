// @ts-check
// Live updates (1.1.0, PR 6): a log's new lines on the Logs page as they are written, from the server's log stream
// (GET /ui/api/log-stream, Server-Sent Events; lib/net.mjs opens it). Only on a log shown whole (no Errors only or
// find filter: the server marks it with #live-log). The lines come redacted as the page's own are, and are added as
// text. The stream closes while the tab is hidden and opens again, from where it left off, when it is shown.

import { setText } from "./dom.mjs";
import { getJSON, LOGIN_WORDS, loginEnded, openStream } from "./net.mjs";

/** @import { Stream } from "./net.mjs" */

export const KEEP_LINES = 4000; // lines kept in the box; older ones leave from the top
const CLOSED = 2; // a stream's readyState once the browser has given up on it (a 401, a 404, a 503: too many open)
const PULSE = "/ui/api/pulse"; // a small read that says whether the login still holds (live-pulse.mjs reads it too)

/**
 * Why the stream stopped, as far as the page can tell: a stream doesn't say its status, so a read of pulse does.
 * @param {unknown} e what that read threw, or null when it worked
 * @returns {string}
 */
export function stoppedWords(e) {
  if (loginEnded(e)) {
    return LOGIN_WORDS;
  }
  return "New lines stopped coming. Reload the page to see new lines.";
}

/** The note under a log that streams. */
export const LIVE_WORDS = "New lines appear here as the log grows.";

/**
 * Whether the stream may open again (on the tab's next return): not once the login has ended, which only a new login
 * mends; a stream refused for another reason (a 503, too many live logs) may work the next time.
 * @param {unknown} e what the read of pulse threw, or null when it worked
 */
export function mayReopen(e) {
  return !loginEnded(e);
}

/**
 * Keep a log box to `keep` lines: drop the oldest lines (each a span and the line break after it), and never leave a
 * line break at the top (a blank first line).
 * @param {{ firstChild: { nodeType: number, remove(): void } | null, querySelectorAll(s: string): { length: number } }} pre
 * @param {number} keep
 */
export function trimLines(pre, keep) {
  let extra = pre.querySelectorAll(":scope > span").length - keep;
  while (extra > 0 && pre.firstChild) {
    if (pre.firstChild.nodeType === ELEMENT) {
      extra -= 1;
    }
    pre.firstChild.remove();
  }
  while (pre.firstChild && pre.firstChild.nodeType === TEXT) {
    pre.firstChild.remove();
  }
}

const ELEMENT = 1; // Node.ELEMENT_NODE
const TEXT = 3; // Node.TEXT_NODE

/**
 * The class a line gets, as service.py log_view marks it: 1 an error (red), 2 a run's ===== line.
 * @param {number} flag
 * @returns {string}
 */
export function lineClass(flag) {
  return flag === 2 ? "lrun" : flag === 1 ? "lerr" : "";
}

/**
 * The lines an event carries, or [] when it isn't the shape the server sends.
 * @param {string} data
 * @returns {{lines: [string, number][], skipped: boolean}}
 */
export function parseLines(data) {
  try {
    const x = JSON.parse(data);
    const lines = Array.isArray(x?.lines)
      ? x.lines.filter(
          /** @param {unknown} l */ (l) => Array.isArray(l) && typeof l[0] === "string" && typeof l[1] === "number",
        )
      : [];
    return { lines, skipped: x?.skipped === true };
  } catch {
    return { lines: [], skipped: false };
  }
}

function start() {
  const mark = document.getElementById("live-log");
  const pre = mark?.parentElement?.querySelector("pre.full");
  const job = mark?.dataset.job ?? "";
  let at = mark?.dataset.at ?? "";
  if (!mark || !pre || !job) {
    return;
  }
  const note = document.createElement("p");
  note.className = "live-note";
  setText(note, LIVE_WORDS);
  pre.after(note);
  /** @type {Stream|null} */
  let es = null;
  let stopped = false; // the login has ended: no stream opens again until the page is loaded after a new login

  /** @param {{lines: [string, number][], skipped: boolean}} got */
  const add = (got) => {
    const page = document.scrollingElement ?? document.documentElement;
    const atEnd = page.scrollTop + page.clientHeight >= page.scrollHeight - 40;
    if (got.skipped) {
      const s = document.createElement("span");
      s.className = "lerr";
      setText(s, "(some lines were skipped here: reload the page to read the whole log)");
      pre.append(pre.childNodes.length ? "\n" : "", s);
    }
    for (const [text, flag] of got.lines) {
      const s = document.createElement("span");
      const cls = lineClass(flag);
      if (cls) {
        s.className = cls;
      }
      setText(s, text);
      pre.append(pre.childNodes.length ? "\n" : "", s);
    }
    trimLines(pre, KEEP_LINES);
    if (atEnd) {
      page.scrollTop = page.scrollHeight;
    }
  };

  const open = () => {
    if (es || stopped) {
      return;
    }
    const s = openStream({ job, at });
    es = s;
    s.addEventListener("lines", (ev) => {
      const e = /** @type {MessageEvent} */ (ev);
      at = e.lastEventId || at;
      if (note.textContent !== LIVE_WORDS) {
        setText(note, LIVE_WORDS); // streaming again (after a 503 on an earlier try): the stop words no longer hold
      }
      add(parseLines(String(e.data)));
    });
    s.addEventListener("error", () => {
      if (s.readyState === CLOSED) {
        s.close();
        es = null;
        getJSON(PULSE).then(
          () => setText(note, stoppedWords(null)),
          (e) => {
            stopped = !mayReopen(e);
            setText(note, stoppedWords(e));
          },
        );
      }
    });
  };
  const close = () => {
    es?.close();
    es = null;
  };

  document.addEventListener("visibilitychange", () => (document.hidden ? close() : open()));
  window.addEventListener("pagehide", close);
  if (!document.hidden) {
    open();
  }
}

if (typeof document !== "undefined") {
  start();
}
