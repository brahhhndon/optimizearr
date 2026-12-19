// @ts-check
// The header's Find box as a jump-to box: while you type it lists the sidebar's pages that match, your titles (GET
// /ui/api/find, the same title search as the Find page) and, for a pasted release name, Explain. Arrow keys pick,
// Enter goes there; Enter with nothing picked submits the box as before (Find, or Explain for a release name).
// Every entry is a link: picking one only opens a page.

import { setText } from "./dom.mjs";
import { getJSON, urlBase } from "./net.mjs";
import { matchPages, oneTimer, selectedFlags, stepPick } from "./power-calc.mjs";

/** @import { PageLink } from "./power-calc.mjs" */
/** @typedef {{ title: string, year: number | null, lib: string, href: string }} TitleHit */
/** @typedef {{ q: string, release: string | null, titles: TitleHit[], total: number }} FindAnswer */

const SAME_SITE = /^\/(?!\/)[^\s\\]*$/;
const WAIT_MS = 200;

/**
 * the first text of a link (its name, without a badge's number)
 * @param {Element} a
 * @returns {string}
 */
function linkName(a) {
  const t = a.firstChild;
  return (t && t.nodeType === Node.TEXT_NODE ? t.textContent : a.textContent || "")?.trim() || "";
}

/** @returns {PageLink[]} the sidebar's links, with the group a link sits in ("Settings → Notifications") */
function sidebarPages() {
  /** @type {PageLink[]} */
  const out = [];
  for (const a of document.querySelectorAll("nav .links a[href]")) {
    const href = a.getAttribute("href") || "";
    const name = linkName(a);
    if (!name || !SAME_SITE.test(href)) {
      continue;
    }
    const grp = a.closest("details")?.querySelector("summary");
    const g = grp ? linkName(grp) : "";
    out.push({ label: g && g !== name ? `${g} → ${name}` : name, href });
  }
  return out;
}

/**
 * @param {HTMLFormElement} form
 * @param {HTMLInputElement} box
 */
function jump(form, box) {
  const pages = sidebarPages();
  const list = document.createElement("div");
  list.id = "jumpl";
  list.className = "jumpl";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Pages and titles");
  list.hidden = true;
  form.append(list);
  box.setAttribute("role", "combobox");
  box.setAttribute("aria-autocomplete", "list");
  box.setAttribute("aria-controls", list.id);
  box.setAttribute("aria-expanded", "false");
  box.setAttribute("autocomplete", "off");

  let asked = 0;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;
  let active = -1;

  /** @returns {HTMLAnchorElement[]} */
  function options() {
    return Array.from(list.querySelectorAll("a[role=option]"));
  }

  /** @param {number} i the entry to pick, -1 for none */
  function pick(i) {
    const opts = options();
    active = i >= 0 && i < opts.length ? i : -1;
    const flags = selectedFlags(active, opts.length);
    opts.forEach((o, k) => {
      o.setAttribute("aria-selected", flags[k]);
    });
    if (active >= 0) {
      box.setAttribute("aria-activedescendant", opts[active].id);
      opts[active].scrollIntoView({ block: "nearest" });
    } else {
      box.removeAttribute("aria-activedescendant");
    }
  }

  function close() {
    list.hidden = true;
    box.setAttribute("aria-expanded", "false");
    box.removeAttribute("aria-activedescendant");
    active = -1;
  }

  /**
   * @param {string} head
   * @param {{ text: string, sub?: string, href: string }[]} rows
   */
  function group(head, rows) {
    if (!rows.length) {
      return;
    }
    const h = document.createElement("div");
    h.className = "jumph";
    setText(h, head);
    list.append(h);
    for (const r of rows) {
      const a = document.createElement("a");
      a.setAttribute("role", "option");
      a.id = `jumpo${list.querySelectorAll("a").length}`;
      a.href = r.href;
      a.tabIndex = -1;
      const t = document.createElement("span");
      setText(t, r.text);
      a.append(t);
      if (r.sub) {
        const s = document.createElement("span");
        s.className = "mut";
        setText(s, ` ${r.sub}`);
        a.append(s);
      }
      list.append(a);
    }
  }

  /**
   * @param {string} q
   * @param {FindAnswer | null} found
   */
  function draw(q, found) {
    list.replaceChildren();
    const base = urlBase();
    if (found?.release && SAME_SITE.test(found.release)) {
      group("Release name", [{ text: "Explain how it scores", sub: "→ Explain", href: base + found.release }]);
    }
    group(
      "Pages",
      matchPages(pages, q, 5).map((p) => ({ text: p.label, href: p.href })),
    );
    const titles = (found?.titles || []).filter((t) => SAME_SITE.test(t.href));
    group(
      found && found.total > titles.length ? `Titles (${titles.length} of ${found.total})` : "Titles",
      titles.map((t) => ({ text: t.year ? `${t.title} (${t.year})` : t.title, sub: t.lib, href: base + t.href })),
    );
    const any = options().length > 0;
    list.hidden = !any;
    box.setAttribute("aria-expanded", any ? "true" : "false");
    pick(-1); // nothing picked: Enter sends the box as typed
  }

  async function ask() {
    const q = box.value.trim();
    const n = ++asked;
    if (!q) {
      close();
      return;
    }
    draw(q, null);
    if (q.length < 2) {
      return;
    }
    try {
      const found = /** @type {FindAnswer} */ (await getJSON("/ui/api/find", { q }));
      if (n === asked && found && Array.isArray(found.titles)) {
        draw(q, found);
      }
    } catch {
      // the pages still show; Enter still submits the box as before
    }
  }

  box.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(ask, WAIT_MS);
  });
  box.addEventListener("keydown", (ev) => {
    if (ev.isComposing) {
      return;
    }
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      if (list.hidden) {
        return;
      }
      ev.preventDefault();
      pick(stepPick(active, ev.key, options().length));
    } else if (ev.key === "Escape" && !list.hidden) {
      ev.preventDefault();
      close();
    } else if (ev.key === "Enter" && active >= 0 && !list.hidden) {
      // a link picked: open it (no form is sent). Nothing picked: the form goes as it always has
      const href = options()[active]?.getAttribute("href") || "";
      if (SAME_SITE.test(href)) {
        ev.preventDefault();
        window.location.assign(href);
      }
    }
  });
  // a press on an entry keeps the focus in the box, so the list stays open however long the button is held, and the
  // click opens the entry's link
  list.addEventListener("mousedown", (ev) => ev.preventDefault());
  const leaving = oneTimer();
  box.addEventListener("blur", () => {
    leaving.set(close, 150);
  });
  box.addEventListener("focus", () => {
    leaving.clear(); // back in the box before the list closed: it stays open
    if (box.value.trim()) {
      ask();
    }
  });
}

// B11 (1.1.0 review): with script the box also jumps to pages, so it says so; a phone gets the short words that fit
// beside the running dot and three buttons at 375 px ("Find or jump to" was cut).
// Without script the server's words stay ("Find a title", short enough for a phone; review 6): that is all the box
// does then (its label says "Find a title or a release name")
const JUMP_WORDS = "Jump to a page or title";
const JUMP_WORDS_SHORT = "Jump to";

/**
 * the box's words with script on, and its "/" key hint (shown on a wide screen while the box is empty, by CSS)
 * @param {HTMLInputElement} box
 */
function say(box) {
  const narrow = typeof window.matchMedia === "function" && window.matchMedia("(max-width: 760px)").matches;
  box.placeholder = narrow ? JUMP_WORDS_SHORT : JUMP_WORDS;
  box.setAttribute("aria-label", "Jump to a page or a title, or find a release name");
  const hint = document.createElement("kbd");
  hint.className = "jumpk";
  hint.setAttribute("aria-hidden", "true");
  hint.title = "Press / to go to this box";
  setText(hint, "/");
  box.after(hint);
}

const form = document.querySelector("header.top form.find");
const box = form?.querySelector("input[name=q]");
if (form instanceof HTMLFormElement && box instanceof HTMLInputElement) {
  say(box);
  jump(form, box);
}
