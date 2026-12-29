// @ts-check
// Instant filter and sort for the tables a page has already loaded (1.1.0 PR 5, quick wins).
//
// Filter: typing in a list's filter box (form.filters, its q box) hides the rows that don't hold every word, at once.
// Enter or the Filter button still asks the server, exactly as with script off.
// Sort: a column heading's sort link (a.srt) reorders the rows in place and puts the server's sort address in the
// address bar, so a reload or a shared link shows the same order. A page cut into pages (.pager) keeps both on the
// server: its rows are only one page of the list.
// Nothing here sends anything: it only shows and hides rows the server already wrote.

import { TICKS_CHANGED } from "./quick-bulk.mjs";

/** a filter box's words: lower case, split on spaces, empty words dropped */
export function filterTerms(/** @type {string} */ q) {
  return String(q || "")
    .toLowerCase()
    .split(/\s+/)
    .filter((w) => w.length > 0);
}

/**
 * Whether a row's text holds every word (any order, any case).
 * @param {string} text
 * @param {string[]} terms
 */
export function rowMatches(text, terms) {
  const t = String(text || "").toLowerCase();
  return terms.every((w) => t.includes(w));
}

const UNITS = /** @type {Record<string, number>} */ ({
  b: 1,
  kb: 1e3,
  mb: 1e6,
  gb: 1e9,
  tb: 1e12,
  kib: 1024,
  mib: 1024 ** 2,
  gib: 1024 ** 3,
  tib: 1024 ** 4,
  bytes: 1,
});
// the whole cell, never only its start: "12 min ago", "5 days ago" or "2026-01-05" is not a number (their leading
// number would sort "5 days ago" before "12 min ago"); a time cell sorts by its data-sort or its exact time instead
const NUM_RX = /^([+\-−]?)\s*(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(kib|mib|gib|tib|kb|mb|gb|tb|bytes|b)?\s*%?$/i;

/**
 * A cell's text as a number when the whole cell is one, with a known unit or "%" at most: "1,369", "5.09 TB",
 * "+1,200", "−350", "12%". null otherwise ("12 min ago", "2026-01-05", "x265", "new").
 * @param {string} text
 * @returns {number | null}
 */
export function parseNumber(text) {
  const m = NUM_RX.exec(String(text || "").trim());
  if (!m) {
    return null;
  }
  const n = Number(m[2].replace(/,/g, ""));
  if (!Number.isFinite(n)) {
    return null;
  }
  const unit = m[3] ? (UNITS[m[3].toLowerCase()] ?? 1) : 1;
  return (m[1] === "-" || m[1] === "−" ? -1 : 1) * n * unit;
}

/** @typedef {{ blank: boolean, n: number | null, s: string }} SortKey */

/**
 * A cell's sort key: its data-sort value, else a <time>'s datetime or title or a span.when's title (the exact time
 * behind "12 min ago"), else its text. A key that is a plain number (a data-sort of epoch seconds, "−100.5") sorts as
 * one. Blank cells ("", "-", "—") sort last either way.
 * @param {string} text
 * @param {string | null} [exact]
 * @returns {SortKey}
 */
export function sortKey(text, exact) {
  const s = String(exact ?? text ?? "").trim();
  const blank = s === "" || s === "-" || s === "—" || s === "–";
  return { blank, n: parseNumber(s), s: s.toLowerCase() };
}

/**
 * Whether a column sorts as numbers: its heading says so (th.num), or at least half its non-blank cells are numbers.
 * One word ("new") in a column of scores no longer turns it into a text sort.
 * @param {SortKey[]} keys
 * @param {boolean} headNum
 */
export function columnNumeric(keys, headNum) {
  const filled = keys.filter((k) => !k.blank);
  const nums = filled.filter((k) => k.n !== null).length;
  return filled.length > 0 && (headNum || nums * 2 >= filled.length);
}

/**
 * Compare two keys of one column. numeric (columnNumeric): two numbers compare as numbers, a cell that isn't one comes
 * after the numbers either way (as blanks do), and two words compare as text.
 * @param {SortKey} a
 * @param {SortKey} b
 * @param {boolean} numeric
 * @param {boolean} desc
 */
export function compareKeys(a, b, numeric, desc) {
  if (a.blank || b.blank) {
    return a.blank === b.blank ? 0 : a.blank ? 1 : -1;
  }
  if (numeric && (a.n === null) !== (b.n === null)) {
    return a.n === null ? 1 : -1;
  }
  const c =
    numeric && a.n !== null && b.n !== null
      ? a.n - b.n
      : a.s.localeCompare(b.s, undefined, { numeric: true, sensitivity: "base" });
  return desc ? -c : c;
}

/**
 * The direction a server sort link asks for ("asc" or "desc"), from its address's dir=.
 * @param {string} href
 * @returns {"asc" | "desc"}
 */
export function linkDir(href) {
  const q =
    String(href || "")
      .split("#")[0]
      .split("?")[1] || "";
  return new URLSearchParams(q).get("dir") === "desc" ? "desc" : "asc";
}

/**
 * The same address with dir= flipped (the link's next press).
 * @param {string} href
 */
export function flipDir(href) {
  const [head, frag] = String(href || "").split("#");
  const [path, q] = head.split("?");
  const p = new URLSearchParams(q || "");
  p.set("dir", p.get("dir") === "desc" ? "asc" : "desc");
  return `${path}?${p}${frag !== undefined ? `#${frag}` : ""}`;
}

/**
 * A sort link's address with q as the filter box has it now (from the page's address, which the filter keeps), not
 * the q the page loaded with, and with the address's library: a reload or a shared link shows the same rows.
 * @param {string} href
 * @param {string} search location.search
 */
export function hrefWithQ(href, search) {
  const [head, frag] = String(href || "").split("#");
  const [path, q] = head.split("?");
  const p = new URLSearchParams(q || "");
  const here = new URLSearchParams(search || "");
  const now = here.get("q") || "";
  if (now) {
    p.set("q", now);
  } else {
    p.delete("q");
  }
  const lib = here.get("lib");
  if (lib !== null && !p.has("lib")) {
    p.set("lib", lib);
  }
  const s = p.toString();
  return `${path}${s ? `?${s}` : ""}${frag !== undefined ? `#${frag}` : ""}`;
}

/**
 * The page's address with q set to the filter's words (q left out when empty); other parameters and the fragment kept.
 * @param {string} search location.search
 * @param {string} q
 */
export function searchWithQ(search, q) {
  const p = new URLSearchParams(search || "");
  if (q) {
    p.set("q", q);
  } else {
    p.delete("q");
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

/** The pages that open with the library picked last (service.py LIB_MEMORY; a test compares them). */
export const LIB_PAGES = Object.freeze(["/storage", "/fix", "/queue", "/upgrades", "/mismatches"]);

/**
 * The page's address with the library on show in it ("lib=" for every library), first as the server writes it. null
 * when the address names one already.
 * @param {string} search location.search
 * @param {string} lib
 * @returns {string | null}
 */
export function searchWithLib(search, lib) {
  const rest = String(search || "").replace(/^\?/, "");
  if (new URLSearchParams(rest).has("lib")) {
    return null;
  }
  return `?lib=${encodeURIComponent(lib)}${rest ? `&${rest}` : ""}`;
}

const BACK_Q_MAX = 1200; // the server takes a way back with up to this much q (service.py FIX_LIB_BACK_RX)

/**
 * A To fix address ("/fix?…" a button comes back to, or its "/fix/export?…") with q as the filter box has it now: right
 * after lib, where the server writes it and looks for it, and encoded as strictly as it asks. Any other address, a
 * plain "/fix" too, is given back as it is; so is one whose words are longer than the server takes.
 * @param {string} href
 * @param {string} q
 * @returns {string}
 */
export function fixWithQ(href, q) {
  const m = /^((?:[^?#]*)\/fix(?:\/export)?)\?([^#]*)(#.*)?$/.exec(String(href || ""));
  const enc = encodeURIComponent(q).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
  if (!m || enc.length > BACK_Q_MAX) {
    return href;
  }
  const parts = m[2].split("&").filter((p) => p && !p.startsWith("q="));
  if (q) {
    parts.splice(parts[0]?.startsWith("lib=") ? 1 : 0, 0, `q=${enc}`);
  }
  return `${m[1]}${parts.length ? "?" : ""}${parts.join("&")}${m[3] ?? ""}`;
}

/**
 * The line under the filter box: how many rows match, and when only the server can show the rest. The page holds the
 * rows its first words chose (first), so an emptied box still shows only those.
 * @param {string} q the box now
 * @param {string} first the box as the page came
 * @param {number} shown
 * @param {number} all
 */
export function filterNote(q, first, shown, all) {
  if (q === first) {
    return "";
  }
  return q ? `Showing ${shown} of ${all} rows. Press Enter to ask the server.` : "Press Enter to see the whole list.";
}

// ------------------------------------------------------------------------------------------------ the page

/** @param {HTMLTableRowElement} tr */
function isDataRow(tr) {
  return tr.cells.length > 0 && !tr.querySelector(":scope > th");
}

/** @param {HTMLTableElement} table */
function dataRows(table) {
  return Array.from(table.rows).filter((tr) => tr.closest("table") === table && isDataRow(tr));
}

/** @param {HTMLTableElement} table */
function simpleRows(table) {
  const rows = Array.from(table.rows).filter((tr) => tr.closest("table") === table);
  const data = rows.filter(isDataRow);
  if (rows.length - data.length !== 1 || data.length < 2) {
    return null; // one heading row and plain rows only: no group rows, no second heading
  }
  for (const tr of data) {
    for (const td of Array.from(tr.cells)) {
      if (td.colSpan > 1 || td.rowSpan > 1) {
        return null;
      }
    }
  }
  return data;
}

/** @param {Element} cell */
function cellKey(cell) {
  const ds = cell.getAttribute("data-sort");
  if (ds !== null) {
    return sortKey(ds, ds);
  }
  const t = cell.querySelector("time");
  const w = t ? null : cell.querySelector("span.when[title]");
  const exact = t ? t.getAttribute("datetime") || t.getAttribute("title") : w ? w.getAttribute("title") : null;
  const k = sortKey(cell.textContent || "", exact);
  if (k.n === null && !exact && cell.classList.contains("num") && cell.firstChild) {
    // a number column's cell with a note or a bar after its number ("+250" then "same rank"): its first part
    k.n = parseNumber(cell.firstChild.textContent || "");
  }
  return k;
}

/**
 * @param {HTMLTableElement} table
 * @param {HTMLTableCellElement} th
 * @param {HTMLAnchorElement} link
 */
function sortBy(table, th, link) {
  // the server sorts a long list power-virt.mjs draws, and a table that holds only part of its list (data-part)
  const rows = table.closest(".virton, [data-part]") ? null : simpleRows(table);
  if (!rows) {
    return false;
  }
  const head = /** @type {HTMLTableRowElement} */ (th.parentElement);
  const col = Array.from(head.cells).indexOf(th);
  const desc = linkDir(link.getAttribute("href") || "") === "desc";
  const keyed = rows.map((tr, i) => ({ tr, i, k: cellKey(tr.cells[col] ?? tr) }));
  const numeric = columnNumeric(
    keyed.map((x) => x.k),
    th.classList.contains("num"),
  );
  const slots = rows.map((tr) => /** @type {Node} */ (tr.parentNode));
  keyed.sort((a, b) => compareKeys(a.k, b.k, numeric, desc) || a.i - b.i);
  keyed.forEach((x, i) => {
    slots[i].appendChild(x.tr); // the same slots: a folded list keeps its first rows shown, the rest folded
  });
  for (const other of Array.from(head.cells)) {
    if (other !== th) {
      other.removeAttribute("aria-sort");
      other.querySelector("a.srt")?.classList.remove("asc", "desc");
    }
  }
  th.setAttribute("aria-sort", desc ? "descending" : "ascending");
  link.classList.remove("asc", "desc");
  link.classList.add(desc ? "desc" : "asc");
  const href = hrefWithQ(link.getAttribute("href") || "", location.search); // the words typed since the page loaded
  try {
    history.replaceState(history.state, "", href);
  } catch {
    // an address the browser won't take: the order on screen is still right
  }
  link.setAttribute("href", flipDir(href));
  return true;
}

function initSort() {
  if (document.querySelector(".pager")) {
    return;
  }
  document.addEventListener("click", (e) => {
    const me = /** @type {MouseEvent} */ (e);
    if (me.button !== 0 || me.ctrlKey || me.metaKey || me.shiftKey || me.altKey) {
      return; // a new tab or window: the server's sorted page, as without script
    }
    const link = /** @type {Element | null} */ (me.target instanceof Element ? me.target : null)?.closest("th a.srt");
    if (!(link instanceof HTMLAnchorElement)) {
      return;
    }
    const th = link.closest("th");
    const table = link.closest("table");
    if (th instanceof HTMLTableCellElement && table instanceof HTMLTableElement && sortBy(table, th, link)) {
      e.preventDefault();
    }
  });
}

/** @param {HTMLFormElement} form */
function tablesFor(form) {
  const main = document.querySelector("main") ?? document.body;
  return Array.from(main.querySelectorAll("table")).filter(
    // a long list power-virt.mjs draws in a window takes the same box itself (most of its rows are off the page)
    (t) =>
      !t.closest("form.filters") && !t.querySelector("table") && t !== form.closest("table") && !t.closest(".virton"),
  );
}

/**
 * To fix: a row's buttons that open a page of their own (a confirm, a search) come back to the list as it is filtered
 * now, and the downloads hold the same rows. The way back the server wrote stays beside it (data-oa-back): an in-place
 * press sends that one (dialog-inplace.mjs), as the counts it answers with are written over the server's. A bar's way
 * back stays as it is: its confirm takes a tab or an area only (FIX_BACKS), and would lose the tab with the words.
 * @param {string} q
 */
function keepFilter(q) {
  if (!location.pathname.endsWith("/fix")) {
    return;
  }
  for (const el of Array.from(document.querySelectorAll("main input[type=hidden][name=back]"))) {
    if (el instanceof HTMLInputElement && !el.form?.classList.contains("bulk")) {
      const was = el.dataset.oaBack ?? el.value;
      const now = fixWithQ(was, q);
      if (now !== el.value) {
        el.dataset.oaBack = was;
        el.value = now;
      }
    }
  }
  for (const a of Array.from(document.querySelectorAll("main a[href*='/fix/export?']"))) {
    a.setAttribute("href", fixWithQ(a.getAttribute("href") || "", q));
  }
}

/** @param {HTMLFormElement} form */
function initFilter(form) {
  const box = form.querySelector("input[type=search][name=q]");
  if (!(box instanceof HTMLInputElement)) {
    return;
  }
  const first = box.value.trim(); // the words the server chose these rows by
  const status = document.createElement("p");
  status.className = "mut qk-count";
  status.setAttribute("role", "status");
  form.after(status);
  /** @type {Set<HTMLInputElement>} */
  const opened = new Set();
  /** @type {Set<HTMLDetailsElement>} */
  const unfolded = new Set();
  let timer = 0;

  const run = () => {
    const tables = tablesFor(form);
    if (!tables.length) {
      return; // no table here to filter (the Logs page's find box): Enter asks the server, as without script
    }
    const q = box.value.trim();
    const terms = q === first ? [] : filterTerms(q);
    let shown = 0;
    let all = 0;
    for (const table of tables) {
      for (const tr of dataRows(table)) {
        const grp = tr.classList.contains("grp");
        if (grp) {
          continue;
        }
        all += 1;
        const ok = terms.length === 0 || rowMatches(tr.textContent || "", terms);
        tr.classList.toggle("qk-off", !ok);
        if (ok) {
          shown += 1;
        }
        if (ok && terms.length) {
          // a match behind "show more" or in a closed fold is shown
          const more = tr.closest("div.foldt")?.querySelector(":scope > input.moret");
          if (more instanceof HTMLInputElement && !more.checked) {
            more.checked = true;
            opened.add(more);
          }
          const fold = tr.closest("details");
          if (fold instanceof HTMLDetailsElement && !fold.open) {
            fold.open = true;
            unfolded.add(fold);
          }
        }
      }
    }
    if (!terms.length) {
      for (const m of opened) {
        m.checked = false;
      }
      opened.clear();
      for (const d of unfolded) {
        d.open = false;
      }
      unfolded.clear();
    }
    status.textContent = filterNote(q, first, shown, all);
    keepFilter(q);
    document.dispatchEvent(new Event(TICKS_CHANGED)); // a bulk bar says which of its ticks the filter hides
    try {
      history.replaceState(history.state, "", location.pathname + searchWithQ(location.search, q) + location.hash);
    } catch {
      // the address stays as it was; the rows are still filtered
    }
  };
  box.addEventListener("input", () => {
    clearTimeout(timer);
    timer = window.setTimeout(run, 120);
  });
}

/**
 * The library remembered from last time is in a cookie every tab shares: with it in this tab's own address, a reload
 * (the live updates' too) shows the same library, whatever another tab picked since.
 */
function keepLib() {
  const pick = document.querySelector("main form.filters select[name=lib]");
  if (!(pick instanceof HTMLSelectElement) || !LIB_PAGES.some((p) => location.pathname.endsWith(p))) {
    return;
  }
  const search = searchWithLib(location.search, pick.value);
  if (search !== null) {
    try {
      history.replaceState(history.state, "", location.pathname + search + location.hash);
    } catch {
      // the address stays as it was: the page opens with the library picked last, as with script off
    }
  }
}

function init() {
  keepLib();
  if (!document.querySelector(".pager")) {
    for (const f of Array.from(document.querySelectorAll("form.filters"))) {
      if (f instanceof HTMLFormElement && f.method === "get") {
        initFilter(f);
      }
    }
  }
  initSort();
}

if (typeof document !== "undefined") {
  init();
}
