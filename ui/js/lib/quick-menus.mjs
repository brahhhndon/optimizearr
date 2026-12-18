// @ts-check
// Menus and messages, with script (1.1.0 PR 5, quick wins). With script off they are tick boxes and <details> that
// CSS opens and closes; script adds what a menu is expected to do:
// - a row's More menu (input.rmr) and the phone menu (input.mtog) say aria-expanded, and only one row menu is open;
// - Esc closes an open menu or pop-up (About this page) and puts the focus back on its toggle;
// - a click outside closes it.
// Dismissed messages: closing a result banner takes its ?msg=, ?error= or ?note= off the address, so a reload or
// Back doesn't show it again. Nothing is stored and nothing is sent.

/** the tick boxes that open a menu: a row's More, the phone menu */
export const MENU_BOXES = "input.rmr, input.mtog";
/** the <details> that open over the page (positioned pop-ups), not the folds that push the page down */
export const POPUPS = ".toolbar details.intro";
/** the query flags that show a result banner (service.py _flash_of and _info_of) */
export const FLASH_FLAGS = Object.freeze(["msg", "error", "note"]);

/**
 * The address without the banner's flags; other parameters and the fragment kept.
 * @param {string} search location.search
 */
export function withoutFlash(search) {
  const p = new URLSearchParams(search || "");
  for (const k of FLASH_FLAGS) {
    p.delete(k);
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

// ------------------------------------------------------------------------------------------------ the page

/** @param {HTMLInputElement} box */
function sync(box) {
  box.setAttribute("aria-expanded", box.checked ? "true" : "false");
}

/** @param {HTMLInputElement} box */
function menuOf(box) {
  return box.parentElement ?? box;
}

/**
 * @param {HTMLInputElement} box
 * @param {boolean} focus
 */
function closeBox(box, focus) {
  if (!box.checked) {
    return;
  }
  box.checked = false;
  sync(box);
  if (focus) {
    box.focus();
  }
}

function openBoxes() {
  return /** @type {HTMLInputElement[]} */ (
    Array.from(document.querySelectorAll(MENU_BOXES)).filter((b) => b instanceof HTMLInputElement && b.checked)
  );
}

function openPopups() {
  return /** @type {HTMLDetailsElement[]} */ (
    Array.from(document.querySelectorAll(POPUPS)).filter((d) => d instanceof HTMLDetailsElement && d.open)
  );
}

function initMenus() {
  for (const b of Array.from(document.querySelectorAll(MENU_BOXES))) {
    if (b instanceof HTMLInputElement) {
      sync(b);
    }
  }
  document.addEventListener("change", (e) => {
    const box = e.target;
    if (!(box instanceof HTMLInputElement) || !box.matches(MENU_BOXES)) {
      return;
    }
    sync(box);
    if (box.checked && box.matches("input.rmr")) {
      for (const other of openBoxes()) {
        if (other !== box && other.matches("input.rmr")) {
          closeBox(other, false);
        }
      }
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || e.defaultPrevented) {
      return;
    }
    if (document.querySelector("dialog[open]")) {
      return; // Escape is the open dialog's own (it closes it): a row menu behind it stays as it is
    }
    const at = document.activeElement;
    let done = false;
    for (const box of openBoxes()) {
      const inside = at instanceof Node && menuOf(box).contains(at);
      closeBox(box, inside || at === document.body);
      done = true;
    }
    for (const d of openPopups()) {
      const inside = at instanceof Node && d.contains(at);
      d.open = false;
      if (inside) {
        d.querySelector("summary")?.focus();
      }
      done = true;
    }
    if (done) {
      e.preventDefault();
    }
  });
  document.addEventListener("click", (e) => {
    const t = e.target;
    if (!(t instanceof Node)) {
      return;
    }
    for (const box of openBoxes()) {
      // the phone menu's area is the whole sidebar; a row menu's is its toggle, its label and its pop-up
      const area = box.matches("input.mtog") ? (box.closest("nav") ?? menuOf(box)) : menuOf(box);
      if (!area.contains(t)) {
        closeBox(box, false);
      }
    }
    for (const d of openPopups()) {
      if (!d.contains(t)) {
        d.open = false;
      }
    }
  });
}

function initFlash() {
  document.addEventListener("change", (e) => {
    const box = e.target;
    if (!(box instanceof HTMLInputElement) || !box.matches("input.fxc") || !box.checked) {
      return;
    }
    const s = withoutFlash(location.search);
    if (s !== location.search) {
      try {
        history.replaceState(history.state, "", location.pathname + s + location.hash);
      } catch {
        // the banner is closed on screen either way
      }
    }
  });
}

if (typeof document !== "undefined") {
  initMenus();
  initFlash();
}
