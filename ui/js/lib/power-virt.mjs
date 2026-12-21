// @ts-check
// Long lists (Storage's Space hogs, Upgrades' flagged titles): a filter box over the rows, and, past VIRT_FROM rows,
// only the rows on screen are drawn (the rest wait outside the page, the space they take kept by two empty rows), so
// a list of thousands scrolls like a short one. "Show every row" puts them all back, for the browser's own find.
// A list the server folded (Show N more) is left folded until it is opened: only then do its rows join.
// The rows are the server's own, moved, never rebuilt; without script the list is the server's, paged or folded.

import { setText } from "./dom.mjs";
import { hashId, holdsAll, windowAt, words } from "./power-calc.mjs";

const FILTER_FROM = 30;
const VIRT_FROM = 120;
const EXTRA_PX = 800;

/**
 * @param {HTMLTableElement} table
 * @param {HTMLElement} box the marked container (the table itself, or a fold around it)
 */
function virt(table, box) {
  /** @type {HTMLTableRowElement[]} */
  const rows = Array.from(table.rows).filter(
    (tr) => tr.cells.length > 0 && !Array.from(tr.cells).some((c) => c.tagName === "TH"),
  );
  if (rows.length < FILTER_FROM) {
    return;
  }
  const body = /** @type {HTMLTableSectionElement} */ (rows[0].parentElement);
  // A fold's hidden rows (Show N more) stay folded until the owner opens it (F4-01: pulling them in unfolded 160
  // cards, 49,000 px): the rows already shown are the server's few, too few to need a filter or a window. Opened,
  // or named by the address's #fragment, every row joins: the filter and the window then cover them all.
  const folded = rows.filter((r) => r.parentElement !== body);
  const fold = box.querySelector("input.moret");
  if (folded.length && fold instanceof HTMLInputElement && !fold.checked) {
    const id = hashId(window.location.hash);
    if (!id || !folded.some((r) => r.id === id)) {
      const open = () => {
        if (fold.checked) {
          fold.removeEventListener("change", open);
          virt(table, box);
        }
      };
      fold.addEventListener("change", open);
      return;
    }
  }
  for (const r of folded) {
    body.append(r);
  }
  // the rows are all in the list now: the fold's Show fewer has nothing left to fold
  const foldLabel = box.querySelector("label.morel");
  if (folded.length && foldLabel instanceof HTMLElement) {
    foldLabel.hidden = true;
  }
  box.classList.add("virton");
  const cols = Math.max(1, ...rows.map((r) => r.cells.length));
  /** @param {string} cls */
  const pad = (cls) => {
    const tr = document.createElement("tr");
    tr.className = `vpad ${cls}`;
    tr.setAttribute("aria-hidden", "true");
    const td = document.createElement("td");
    td.colSpan = cols;
    tr.append(td);
    return tr;
  };
  const top = pad("vtop");
  const bottom = pad("vbot");
  rows[0].before(top);
  rows[rows.length - 1].after(bottom);

  const seen = rows.map((r) => r.getBoundingClientRect().height).filter((h) => h > 0);
  const guess = seen.length ? seen.reduce((a, b) => a + b, 0) / seen.length : 48;
  /** @type {Map<HTMLTableRowElement, number>} */
  const heights = new Map();
  /** @type {Map<HTMLTableRowElement, string>} */
  const texts = new Map();
  const textOf = (/** @type {HTMLTableRowElement} */ r) => {
    let t = texts.get(r);
    if (t === undefined) {
      t = words(r.textContent || "").join(" ");
      texts.set(r, t);
    }
    return t;
  };

  let shown = rows;
  let windowed = rows.length >= VIRT_FROM;
  let queued = false;

  const bar = document.createElement("div");
  bar.className = "vlbar"; // not .vbar: that is the size bar (4px high, its span a percentage wide)
  // the page's own filter box (form.filters, which Enter still sends to the server) filters these rows as you type;
  // a list without one gets its own box
  const own = document.querySelector("main form.filters[method=get] input[type=search][name=q]");
  const label = document.createElement("label");
  const input = own instanceof HTMLInputElement ? own : document.createElement("input");
  if (input !== own) {
    setText(label, "Filter these rows ");
    input.type = "search";
    input.maxLength = 100;
    label.append(input);
  }
  const count = document.createElement("span");
  count.className = "mut";
  count.setAttribute("role", "status");
  const all = document.createElement("button");
  all.type = "button";
  all.className = "small";
  setText(all, "Show every row");
  if (input === own) {
    bar.append(count, all);
  } else {
    bar.append(label, count, all);
  }
  box.before(bar);
  const typed = input.value.trim();

  function draw() {
    queued = false;
    let want = shown;
    let padTop = 0;
    let padBottom = 0;
    if (windowed) {
      const hs = shown.map((r) => heights.get(r) ?? guess);
      const v = windowAt(hs, top.getBoundingClientRect().top, window.innerHeight, EXTRA_PX);
      want = shown.slice(v.start, v.end);
      padTop = v.padTop;
      padBottom = v.padBottom;
    }
    const keep = new Set(want);
    for (const r of rows) {
      if (r.parentElement === body && !keep.has(r)) {
        r.remove();
      }
    }
    // the rows still there are in order: put each missing one after the row before it
    /** @type {Element} */
    let at = top;
    for (const r of want) {
      if (r.parentElement !== body) {
        at.after(r);
      }
      at = r;
    }
    /** @type {HTMLElement} */ (top.firstChild).style.height = `${padTop}px`;
    /** @type {HTMLElement} */ (bottom.firstChild).style.height = `${padBottom}px`;
    for (const r of want) {
      const h = r.getBoundingClientRect().height;
      if (h > 0) {
        heights.set(r, h);
      }
    }
    setText(
      count,
      shown.length === rows.length
        ? `${rows.length.toLocaleString("en-US")} rows`
        : `${shown.length.toLocaleString("en-US")} of ${rows.length.toLocaleString("en-US")} rows`,
    );
  }

  const soon = () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(draw);
    }
  };

  /** bring a row (the one a link's #fragment names) into the window and onto the screen */
  function reveal() {
    const id = hashId(window.location.hash); // "#100%" is not percent-encoding: taken as it is, never thrown
    const row = id ? rows.find((r) => r.id === id) : undefined;
    if (!row) {
      return;
    }
    if (!shown.includes(row)) {
      shown = rows;
    }
    if (windowed) {
      let y = 0;
      for (const r of shown) {
        if (r === row) {
          break;
        }
        y += heights.get(r) ?? guess;
      }
      window.scrollTo({ top: top.getBoundingClientRect().top + window.scrollY + y });
    }
    draw();
    row.scrollIntoView({ block: "start" });
  }

  input.addEventListener("input", () => {
    // what the server already filtered by (the page's q) needs no second pass
    const w = input === own && input.value.trim() === typed ? [] : words(input.value);
    shown = w.length ? rows.filter((r) => holdsAll(textOf(r), w)) : rows;
    draw();
  });
  all.addEventListener("click", () => {
    windowed = false;
    all.hidden = true;
    draw();
  });
  all.hidden = !windowed;
  window.addEventListener("scroll", soon, { passive: true });
  window.addEventListener("resize", soon);
  window.addEventListener("hashchange", reveal);
  draw();
  reveal();
}

if (typeof document !== "undefined") {
  for (const box of document.querySelectorAll("main [data-oa=virt]")) {
    const table = box instanceof HTMLTableElement ? box : box.querySelector("table");
    if (box instanceof HTMLElement && table instanceof HTMLTableElement) {
      virt(table, box);
    }
  }
}
