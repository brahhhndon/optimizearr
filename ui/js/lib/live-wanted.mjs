// @ts-check
// Wanted while a library is read again in the background (1.3.0): the page asks the server's own copy (GET
// /api/wanted, which reads nothing by itself while that read runs) until the new read is in, then opens the page again
// with it. A page somebody is using (a word typed, a box ticked, a dialog or menu open) is left alone and gets a link.

import { setText } from "./dom.mjs";
import { getJSON } from "./net.mjs";

/** The first wait, each later one half as long again, and how often it asks: a read takes seconds, a slow one minutes. */
export const FIRST_MS = 3000;
export const TRIES = 10;
export const WAIT_WORDS = "(it shows here when it is in)";
export const IN_WORDS = "The new read is in.";

/**
 * The address without what made this one view: a check or a message must not be sent or shown again.
 * @param {string} href
 * @returns {string}
 */
export function plainHref(href) {
  const u = new URL(href);
  for (const k of ["fresh", "check", "msg", "error"]) {
    u.searchParams.delete(k);
  }
  return u.href;
}

/**
 * Whether somebody is in the middle of something here that a new page would take away.
 * @returns {boolean}
 */
function inUse() {
  const at = document.activeElement;
  return Boolean(
    document.querySelector("dialog[open], main input[type=checkbox]:checked, main details[open]:not([data-o])") ||
      at?.matches("input, select, textarea") ||
      String(getSelection() ?? ""),
  );
}

/**
 * Whether one library's read is still running, as the server says it. No answer counts as running: it is asked again.
 * @param {string} lib
 * @returns {Promise<boolean>}
 */
async function stillReading(lib) {
  try {
    const d = /** @type {{ reading?: unknown } | null} */ (await getJSON("/api/wanted", { lib }, 20000));
    return d?.reading === true;
  } catch {
    return true;
  }
}

/**
 * @param {HTMLElement} note the page's "reading again…" line
 */
async function follow(note) {
  let libs = (note.dataset.reading ?? "").split(" ").filter(Boolean);
  let wait = FIRST_MS;
  const says = note.querySelector("span");
  const was = says?.textContent ?? "";
  if (says) {
    setText(says, WAIT_WORDS);
  }
  for (let i = 0; i < TRIES && libs.length; i += 1) {
    await new Promise((go) => setTimeout(go, wait));
    wait *= 1.5;
    if (document.hidden) {
      continue;
    }
    const on = [];
    for (const lib of libs) {
      if (await stillReading(lib)) {
        on.push(lib);
      }
    }
    libs = on;
  }
  if (libs.length) {
    if (says) {
      setText(says, was);
    }
    return;
  }
  const to = plainHref(location.href);
  if (!inUse()) {
    location.replace(to);
    return;
  }
  const a = document.createElement("a");
  a.href = to;
  setText(a, "Show it");
  setText(note, `${IN_WORDS} `);
  note.append(a);
}

const line = document.querySelector("p.wfresh[data-reading]");
if (line instanceof HTMLElement) {
  for (const d of Array.from(document.querySelectorAll("main details[open]"))) {
    d.setAttribute("data-o", ""); // open as the page came: not somebody's doing
  }
  follow(line);
}
