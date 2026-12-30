// @ts-check
// Copy buttons for commands and paths (1.1.0 PR 5, quick wins): a small Copy after each command to paste
// (code.cmd) and each path the page shows in full (div.path), on the path's own line. A page that shows a secret
// once loads no script at all, so it never gets one. Copying reads only the text already on the page.

/** what gets a Copy button */
export const COPYABLE = "code.cmd, div.path";
export const COPIED_MS = 2000;

/**
 * The text to copy: the element's text with its line breaks and runs of spaces made single spaces, trimmed.
 * (A path wrapped with break chances copies as one line.)
 * @param {string} text
 */
export function copyText(text) {
  return String(text || "")
    .replace(/[​­]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Copy text: the clipboard API where the page is a secure context (HTTPS, localhost), else select it and ask the
 * browser to copy (plain HTTP on the LAN). Returns false when neither worked; the text is then left selected.
 * @param {Element} el
 * @param {string} text
 */
async function copy(el, text) {
  if (window.isSecureContext && navigator.clipboard) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // fall through to selecting it
    }
  }
  const sel = window.getSelection();
  if (!sel) {
    return false;
  }
  const range = document.createRange();
  range.selectNodeContents(el);
  sel.removeAllRanges();
  sel.addRange(range);
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    // the text stays selected for Ctrl+C
  }
  if (ok) {
    sel.removeAllRanges(); // C11-6: selected text holds the page's own reload (live-pulse.mjs)
  }
  return ok;
}

/** @param {Element} el */
function addButton(el) {
  const text = copyText(el.textContent || "");
  if (!text || el.closest("summary") || el.nextElementSibling?.classList.contains("qk-copy")) {
    return;
  }
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "qk-copy small";
  btn.textContent = "Copy";
  btn.setAttribute("aria-label", el.matches("code.cmd") ? "Copy the command" : "Copy the path");
  btn.addEventListener("click", async () => {
    const ok = await copy(el, copyText(el.textContent || ""));
    btn.textContent = ok ? "Copied" : "Press Ctrl+C";
    window.setTimeout(() => {
      btn.textContent = "Copy";
    }, COPIED_MS);
  });
  if (el.matches("div.path") && el.parentElement) {
    // a path and its Copy share one line (div.qk-pathrow, 23-review-layout.css): never a bar across a whole column
    const row = document.createElement("div");
    row.className = "qk-pathrow";
    el.before(row);
    row.append(el, btn);
    return;
  }
  el.after(btn);
}

function init() {
  for (const el of Array.from(document.querySelectorAll(COPYABLE))) {
    addButton(el);
  }
}

if (typeof document !== "undefined") {
  init();
}
