// @ts-check
// Keys. On every page: "/" goes to the Find box, "u" to the newest message's button (an Undo), "?" shows the keys.
// On To fix: j and k move from row to row (a closed section opens as they reach it), o (or Enter) opens the row's
// title, e its Explain, and s and h put the focus on the row's Search or Hide 30 days button. x ticks or unticks the
// row's tick box, Shift+x a run of rows from the last one ticked (a tick is no write: the bar's button still has to be
// pressed). After a confirm page, ?row= names the row the button was on: the keys go on from there (1.1.2, R18-05).
// A key never presses a button: the owner presses Enter (or clicks) on the button the key went to, so every write is
// still the owner's own press. Keys do nothing while you type in a field or hold Ctrl, Alt or Cmd (but Ctrl+Enter or
// Cmd+Enter on a row, which opens its title in a new tab).

import { onList, setText } from "./dom.mjs";
import { markLeaving } from "./live-pulse.mjs";
import { keyIsOurs, keyRow } from "./power-calc.mjs";
import { TICK_RUN, TICKS_CHANGED } from "./quick-bulk.mjs";

const SAME_SITE = /^\/(?!\/)[^\s\\]*$/;

/** @type {[string, string][]} */
const EVERY_PAGE = [
  ["/", "Go to the Find box"],
  ["u", "Go to the newest message's button (Undo)"],
  ["?", "Show these keys"],
];
/** @type {[string, string][]} */
const TO_FIX = [
  ["j", "Next row"],
  ["k", "Previous row"],
  ["o or Enter", "Open the row's title (Ctrl+Enter or Cmd+Enter: in a new tab)"],
  ["e", "Explain (where the row has it)"],
  ["s", "Go to the row's Search button"],
  ["h", "Go to the row's Hide 30 days button"],
  ["x", "Tick or untick the row (Shift+x or Shift-click: every row from the last one)"],
  ["Escape", "Back to the row from its buttons or menu"],
];

/**
 * is the key meant for a field (or a shortcut of the browser)?
 * @param {KeyboardEvent} ev
 * @returns {boolean}
 */
function notOurs(ev) {
  const t = ev.target;
  return !keyIsOurs({
    mods: ev.ctrlKey || ev.metaKey || ev.altKey,
    composing: ev.isComposing,
    prevented: ev.defaultPrevented,
    // a tick box or a menu's switch takes no typed letters: j, k, x and Escape stay the page's keys there (R18-01)
    inField:
      (t instanceof HTMLInputElement && t.type !== "checkbox" && t.type !== "radio") ||
      t instanceof HTMLTextAreaElement ||
      t instanceof HTMLSelectElement ||
      (t instanceof HTMLElement && t.isContentEditable) ||
      (t instanceof Element && t.closest("dialog") !== null),
    // a modal open (the confirm dialog, these keys' help): the key is the dialog's, even when the focus sits on no
    // control in it (its target is then <body> or the dialog), and Escape is left for the dialog to close itself
    dialogOpen: document.querySelector("dialog[open]") !== null,
  });
}

/** @type {HTMLDialogElement | null} */
let help = null;

/** @param {boolean} rows */
function showHelp(rows) {
  if (!help) {
    help = document.createElement("dialog");
    help.className = "keyhelp";
    help.setAttribute("aria-labelledby", "keyhelp-h");
    const h = document.createElement("h2");
    h.id = "keyhelp-h";
    setText(h, "Keys");
    help.append(h);
    for (const [head, keys] of /** @type {[string, [string, string][]][]} */ ([
      ["Every page", EVERY_PAGE],
      ...(rows ? [["To fix", TO_FIX]] : []),
    ])) {
      const h3 = document.createElement("h3");
      setText(h3, head);
      const dl = document.createElement("dl");
      for (const [k, what] of keys) {
        const dt = document.createElement("dt");
        const kbd = document.createElement("kbd");
        setText(kbd, k);
        dt.append(kbd);
        const dd = document.createElement("dd");
        setText(dd, what);
        dl.append(dt, dd);
      }
      help.append(h3, dl);
    }
    const p = document.createElement("p");
    p.className = "mut";
    setText(
      p,
      "A key only moves the focus, ticks a row or opens a page. A button is pressed only when you press Enter on it.",
    );
    const close = document.createElement("button");
    close.type = "button";
    setText(close, "Close");
    close.addEventListener("click", () => help?.close());
    help.append(p, close);
    document.body.append(help);
  }
  if (!help.open) {
    help.showModal();
  }
}

/** @returns {HTMLTableRowElement[]} To fix's rows (the server's ids r-fix-…), those in closed sections too */
function fixRows() {
  return /** @type {HTMLTableRowElement[]} */ (
    Array.from(document.querySelectorAll("main tr[id^='r-fix-']")).filter(
      (tr) => tr instanceof HTMLTableRowElement && onList(tr),
    )
  );
}

const say = document.createElement("p");
say.className = "sr";
say.setAttribute("role", "status");
say.setAttribute("aria-live", "polite");

/**
 * @param {HTMLTableRowElement} tr
 * @returns {string}
 */
function rowName(tr) {
  return (tr.querySelector(".t")?.textContent || "this row").trim().slice(0, 120);
}

/** @param {HTMLTableRowElement} tr */
function goRow(tr) {
  for (const r of document.querySelectorAll("tr.kfocus")) {
    r.classList.remove("kfocus");
  }
  tr.classList.add("kfocus");
  if (!tr.hasAttribute("tabindex")) {
    tr.tabIndex = -1;
  }
  for (let d = tr.closest("details"); d; d = d.parentElement?.closest("details") ?? null) {
    d.open = true; // j and k open the section they walk into: a row in a closed one takes no focus
  }
  tr.focus({ preventScroll: true });
  tr.scrollIntoView({ block: "nearest" });
}

/** @returns {HTMLTableRowElement | null} */
function currentRow() {
  const a = document.activeElement;
  const tr = a instanceof Element ? a.closest("tr[id^='r-fix-']") : null;
  const marked = document.querySelector("tr.kfocus");
  return keyRow(
    tr instanceof HTMLTableRowElement ? tr : null,
    marked instanceof HTMLTableRowElement ? marked : null,
    onList, // hidden in place or by the filter: off the list
  );
}

/**
 * the row's link or button whose words (its aria-label, else its text) match `words`, or whose address is `path`
 * @param {HTMLTableRowElement} tr
 * @param {{ words?: RegExp, path?: string }} want
 * @returns {HTMLElement | null}
 */
function inRow(tr, want) {
  for (const el of tr.querySelectorAll("a[href], button")) {
    if (!(el instanceof HTMLElement) || (el instanceof HTMLButtonElement && el.disabled)) {
      continue;
    }
    const words = (el.getAttribute("aria-label") || el.textContent || "").trim();
    const href = el.getAttribute("href") || "";
    if (want.path && SAME_SITE.test(href) && href.split("?")[0].endsWith(want.path)) {
      return el;
    }
    if (want.words?.test(words)) {
      return el;
    }
  }
  return null;
}

/**
 * focus a button for the owner to press (opening its row menu first when it sits in one)
 * @param {HTMLElement} el
 * @param {string} what
 */
function offer(el, what) {
  const menu = el.closest(".rmenu")?.querySelector("input.rmr");
  if (menu instanceof HTMLInputElement && !menu.checked) {
    menu.checked = true; // the row's More menu (a toggle, never a form field)
    // as a press of the toggle would: quick-menus.mjs sets its aria-expanded and closes the other row menus
    menu.dispatchEvent(new Event("change", { bubbles: true }));
  }
  el.focus();
  setText(say, `${what}: press Enter to press it, Escape to leave it.`);
}

/**
 * how many rows of the box's bar are ticked
 * @param {HTMLInputElement} box
 */
function ticks(box) {
  return Array.from(box.form?.elements ?? []).filter(
    (el) => el instanceof HTMLInputElement && el.classList.contains("bsel") && el.checked,
  ).length;
}

document.body.append(say);
const rowsHere = fixRows().length > 0;

/**
 * 1.1.2 (R18-05): after a confirm page or a Hide, ?row= names the row the button was on: the keys' row is that one,
 * or the next one shown when it has left the list (the focus stays where the page put it: the result banner)
 */
function rowFromAddress() {
  const id = new URLSearchParams(location.search).get("row") || "";
  if (!/^r-fix-[A-Za-z0-9_-]{1,76}$/.test(id)) {
    return;
  }
  let tr = document.getElementById(id);
  while (tr && !(tr instanceof HTMLTableRowElement && tr.id.startsWith("r-fix-") && onList(tr))) {
    tr = /** @type {HTMLElement | null} */ (tr.nextElementSibling);
  }
  if (tr instanceof HTMLTableRowElement) {
    for (const r of document.querySelectorAll("tr.kfocus")) {
      r.classList.remove("kfocus");
    }
    tr.classList.add("kfocus");
    if (!tr.hasAttribute("tabindex")) {
      tr.tabIndex = -1;
    }
  }
}
if (rowsHere) {
  rowFromAddress();
}

/**
 * Ctrl+Enter or Cmd+Enter on a row (never on a button or a field in it): its title in a new tab, this page stays.
 * Ctrl+o and Cmd+o are the browser's own.
 * @param {KeyboardEvent} ev
 * @returns {boolean}
 */
function newTab(ev) {
  const cur = currentRow();
  if (ev.key !== "Enter" || !(ev.ctrlKey || ev.metaKey) || ev.altKey || ev.defaultPrevented || ev.target !== cur) {
    return false;
  }
  const href = cur?.querySelector("a.tl[href]")?.getAttribute("href") || "";
  if (!SAME_SITE.test(href)) {
    return false;
  }
  ev.preventDefault();
  window.open(href, "_blank", "noopener");
  return true;
}

document.addEventListener("keydown", (ev) => {
  if (rowsHere && newTab(ev)) {
    return;
  }
  if (notOurs(ev)) {
    return;
  }
  if (ev.key === "?") {
    ev.preventDefault();
    showHelp(rowsHere);
    return;
  }
  if (ev.key === "u") {
    // the newest message's button (an Undo), which also holds the message while the focus is in it (R18-06)
    const toasts = document.querySelectorAll("#oa-toasts .toast");
    const last = toasts[toasts.length - 1];
    const b = last?.querySelector(".toast-btns button:not(.toast-x), .toast-btns a.btn");
    if (b instanceof HTMLElement) {
      ev.preventDefault();
      b.focus();
    }
    return;
  }
  if (ev.key === "/") {
    const box = document.querySelector("header.top form.find input[name=q]");
    if (box instanceof HTMLInputElement) {
      ev.preventDefault();
      box.focus();
      box.select();
    }
    return;
  }
  if (!rowsHere) {
    return;
  }
  const rows = fixRows();
  const cur = currentRow();
  const at = cur ? rows.indexOf(cur) : -1;
  // a key on a button or link of the row is that element's own (Enter presses it): only the row itself takes Enter
  const onRow = ev.target === cur;
  switch (ev.key) {
    case "j":
    case "k": {
      if (!rows.length) {
        return;
      }
      ev.preventDefault();
      const next = at < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, at + (ev.key === "j" ? 1 : -1)));
      goRow(rows[next]);
      setText(say, `${next + 1} of ${rows.length}: ${rowName(rows[next])}`);
      return;
    }
    case "o":
    case "Enter": {
      if (!cur || (ev.key === "Enter" && !onRow)) {
        return;
      }
      const a = cur.querySelector("a.tl[href]");
      const href = a?.getAttribute("href") || "";
      if (SAME_SITE.test(href)) {
        ev.preventDefault();
        markLeaving();
        window.location.assign(href);
      }
      return;
    }
    case "e": {
      const a = cur && inRow(cur, { path: "/explain" });
      const href = a?.getAttribute("href") || "";
      if (SAME_SITE.test(href)) {
        ev.preventDefault();
        markLeaving();
        window.location.assign(href);
      }
      return;
    }
    case "s":
    case "h": {
      if (!cur) {
        return;
      }
      const el =
        ev.key === "s"
          ? inRow(cur, { words: /^(?:Interactive )?Search\b/ })
          : inRow(cur, { words: /^Hide\b.*\b30 days$/ });
      if (el) {
        ev.preventDefault();
        offer(el, (el.textContent || "").trim());
      } else {
        setText(say, ev.key === "s" ? "This row has no Search button." : "This row can't be hidden.");
      }
      return;
    }
    case "x":
    case "X": {
      // a tick is no write: the bar's own button still sends nothing until it is pressed (R18-02)
      const box = cur?.querySelector("input.bsel");
      if (box instanceof HTMLInputElement && !box.disabled) {
        ev.preventDefault();
        const had = ticks(box);
        box.checked = !box.checked; // a tick box is no button: nothing is sent
        if (ev.shiftKey) {
          box.dispatchEvent(new Event(TICK_RUN)); // Shift: every row from the last one ticked (quick-bulk.mjs)
        } else {
          box.form?.dispatchEvent(new Event(TICKS_CHANGED)); // quick-bulk.mjs counts it, pauses a button past its cap
        }
        box.dispatchEvent(new Event("change", { bubbles: true }));
        const n = Math.abs(ticks(box) - had);
        const what = `${box.checked ? "Ticked" : "Unticked"}${n > 1 ? ` ${n} rows, to` : ""}`;
        setText(say, `${what}: ${cur ? rowName(cur) : ""}`);
      } else if (cur) {
        setText(say, "This row has no tick box.");
      }
      return;
    }
    case "Escape": {
      if (cur && !onRow) {
        ev.preventDefault();
        goRow(cur);
      }
      return;
    }
    default:
  }
});
