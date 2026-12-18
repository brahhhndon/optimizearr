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
  setText(note, "New lines appear here as they are written.");
  pre.after(note);
  /** @type {Stream|null} */
  let es = null;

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
    // keep the box to KEEP_LINES lines: drop the oldest (each line is a span and the line break before it)
    let extra = pre.querySelectorAll(":scope > span").length - KEEP_LINES;
    while (extra > 0 && pre.firstChild) {
      if (pre.firstChild.nodeType === Node.ELEMENT_NODE) {
        extra -= 1;
      }
      pre.firstChild.remove();
    }
    if (atEnd) {
      page.scrollTop = page.scrollHeight;
    }
  };

  const open = () => {
    if (es) {
      return;
    }
    const s = openStream({ job, at });
    es = s;
    s.addEventListener("lines", (ev) => {
      const e = /** @type {MessageEvent} */ (ev);
      at = e.lastEventId || at;
      add(parseLines(String(e.data)));
    });
    s.addEventListener("error", () => {
      if (s.readyState === CLOSED) {
        s.close();
        es = null;
        getJSON(PULSE).then(
          () => setText(note, stoppedWords(null)),
          (e) => setText(note, stoppedWords(e)),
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
