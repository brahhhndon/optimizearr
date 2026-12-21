// @ts-check
// Ranks → Organize: drag a rank of your own (or a legacy label) to a new place on the ladder, with a live preview of
// the cutoff lines (how many files would sit under each). Dropping only picks the row's Place in its own list; the
// owner still presses that row's Place button, which stages the change as it does without script. Keyboard: focus
// the grip, Space to pick the row up, the arrow keys to move it, Space or Enter to drop, Escape to put it back.
// The server marks the table (data-oa=organize) and its rows (data-score, data-files, data-move, data-cut).

import { setText } from "./dom.mjs";
import { cutsAfter, placeBetween } from "./power-calc.mjs";

/** @import { Edge, Place } from "./power-calc.mjs" */

/**
 * @param {Element} tr
 * @returns {Edge | null}
 */
function edgeOf(tr) {
  const cut = tr.getAttribute("data-cut");
  if (cut !== null) {
    return { score: Number(cut), cut: true };
  }
  const sc = tr.getAttribute("data-score");
  return sc === null ? null : { score: Number(sc) };
}

/**
 * @param {HTMLTableElement} table
 */
function organize(table) {
  /** @type {HTMLTableRowElement[]} */
  const all = Array.from(table.querySelectorAll("tr")).filter((tr) => edgeOf(tr) !== null);
  const movable = all.filter((tr) => tr.hasAttribute("data-move") && tr.querySelector("select[name=place]"));
  const placeRows = all.filter((tr) => tr.querySelector("form.lgpick select[name=place]"));
  // B13 (1.1.0 review): a row's place list and its Place button fold into one "Place ▾" button, which opens them
  // (script off, they show as the server drew them). A drop opens them too, with the place it picked. 1.1.2 (48):
  // every row with a Place form, this version's x265 ranks too (no drag for those), so the rows share one shape
  /**
   * open (or, with open=false, close) a row's place list; the toggle stays where it is, so the same button (or
   * Escape) folds the list back, and the focus goes back to it (R18-08, 1.1.2)
   * @param {HTMLTableRowElement} row
   * @param {boolean} [open]
   */
  function openPlace(row, open = true) {
    const f = row.querySelector("form.lgpick");
    const t = row.querySelector("button.plopen");
    if (!f || !t) {
      return;
    }
    f.classList.toggle("folded", !open);
    t.setAttribute("aria-expanded", open ? "true" : "false");
    setText(t, open ? "Place ▴" : "Place ▾");
  }
  placeRows.forEach((row, i) => {
    const f = row.querySelector("form.lgpick");
    if (!(f instanceof HTMLFormElement)) {
      return;
    }
    f.id = f.id || `lgpick${i}`;
    f.classList.add("folded");
    const t = document.createElement("button");
    t.type = "button";
    t.className = "small plopen";
    t.setAttribute("aria-expanded", "false");
    t.setAttribute("aria-controls", f.id);
    t.setAttribute("aria-label", `Pick a place for ${row.getAttribute("data-name") || "this rank"}`);
    setText(t, "Place ▾");
    f.before(t);
    t.addEventListener("click", () => {
      const open = f.classList.contains("folded");
      openPlace(row, open);
      if (open) {
        f.querySelector("select")?.focus();
      }
    });
    f.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !f.classList.contains("folded")) {
        ev.preventDefault();
        ev.stopPropagation();
        openPlace(row, false);
        t.focus();
      }
    });
  });

  if (!movable.length) {
    return;
  }
  const cutRows = all.filter((tr) => tr.hasAttribute("data-cut"));
  const status = document.createElement("p");
  status.className = "rkstatus";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  setText(status, "Drag a row's grip (⠿) to a new place, or focus it and press Space, then the arrow keys.");
  table.before(status);
  /** @type {Map<Element, HTMLElement>} */
  const cutNotes = new Map();
  for (const tr of cutRows) {
    const span = document.createElement("span");
    span.className = "cutpv";
    // inside the cell's phone-card wrapper (div.v) when the server added one, so it sits with the text
    (tr.querySelector("td > .v") || tr.querySelector("td"))?.append(span);
    cutNotes.set(tr, span);
  }

  /** @type {{ row: HTMLTableRowElement, slots: HTMLTableRowElement[], at: number, home: number } | null} */
  let drag = null;

  function clearMarks() {
    for (const tr of all) {
      tr.classList.remove("dropat", "dropend", "dragging");
    }
    for (const s of cutNotes.values()) {
      setText(s, "");
    }
  }

  /**
   * @param {HTMLTableRowElement} row
   * @returns {Place[]}
   */
  function placesOf(row) {
    const sel = row.querySelector("select[name=place]");
    return Array.from(sel ? sel.querySelectorAll("option[data-score]") : []).map((o) => ({
      token: o.getAttribute("value") || "",
      score: Number(o.getAttribute("data-score")),
    }));
  }

  /**
   * where the row would land at slot i (before slots[i]; i = slots.length is the end)
   * @param {number} i
   * @returns {Place | null}
   */
  function landing(i) {
    if (!drag) {
      return null;
    }
    const above = i > 0 ? edgeOf(drag.slots[i - 1]) : null;
    const below = i < drag.slots.length ? edgeOf(drag.slots[i]) : null;
    return placeBetween(placesOf(drag.row), above, below);
  }

  /** @param {number} i */
  function show(i) {
    if (!drag) {
      return;
    }
    drag.at = i;
    clearMarks();
    drag.row.classList.add("dragging");
    if (i < drag.slots.length) {
      drag.slots[i].classList.add("dropat");
    } else if (drag.slots.length) {
      drag.slots[drag.slots.length - 1].classList.add("dropend");
    }
    const name = drag.row.getAttribute("data-name") || "this rank";
    const p = landing(i);
    if (i === drag.home) {
      setText(status, `${name}: its own place. Move it up or down.`);
      return;
    }
    if (!p) {
      setText(status, `${name}: no place fits between these two rows.`);
      return;
    }
    const from = Number(drag.row.getAttribute("data-score"));
    const files = Number(drag.row.getAttribute("data-files")) || 0;
    const now = cutRows.map((tr) => ({
      at: Number(tr.getAttribute("data-cut")),
      below: Number(tr.getAttribute("data-below")) || 0,
    }));
    const after = cutsAfter(now, from, p.score, files);
    cutRows.forEach((tr, k) => {
      const note = cutNotes.get(tr);
      if (note && after[k].below !== now[k].below) {
        setText(
          note,
          ` With this move: ${after[k].below.toLocaleString("en-US")} files below it (now ${now[k].below.toLocaleString("en-US")}).`,
        );
      }
    });
    setText(status, `${name}: score ${from.toLocaleString("en-US")} → ${p.score.toLocaleString("en-US")}.`);
  }

  /** @param {HTMLTableRowElement} row */
  function start(row) {
    const slots = all.filter((tr) => tr !== row);
    drag = { row, slots, at: 0, home: all.indexOf(row) };
    show(drag.home);
  }

  /** @param {boolean} keep */
  function finish(keep) {
    if (!drag) {
      return;
    }
    const d = drag;
    const p = keep && d.at !== d.home ? landing(d.at) : null;
    drag = null;
    clearMarks();
    const grip = d.row.querySelector(".grip");
    grip?.setAttribute("aria-pressed", "false");
    if (!p) {
      setText(status, keep ? "Nothing picked: the row keeps its place." : "Put back: nothing picked.");
      return;
    }
    const sel = /** @type {HTMLSelectElement | null} */ (d.row.querySelector("select[name=place]"));
    const btn = /** @type {HTMLButtonElement | null} */ (d.row.querySelector("form.lgpick button"));
    if (!sel || !btn) {
      return;
    }
    // only the row's own list changes: staging is the Place button, pressed by the owner
    openPlace(d.row);
    sel.value = p.token;
    d.row.classList.add("picked");
    const words = sel.selectedOptions[0]?.textContent || "";
    setText(
      status,
      `Picked “${words}” for ${d.row.getAttribute("data-name") || "this rank"}. Press Place to stage it.`,
    );
    btn.focus();
  }

  /**
   * the slot under a pointer
   * @param {number} y
   * @returns {number}
   */
  function slotAt(y) {
    if (!drag) {
      return 0;
    }
    let i = 0;
    for (const tr of drag.slots) {
      const r = tr.getBoundingClientRect();
      if (y < r.top + r.height / 2) {
        return i;
      }
      i += 1;
    }
    return drag.slots.length;
  }

  for (const row of movable) {
    const grip = document.createElement("button");
    grip.type = "button";
    grip.className = "grip";
    grip.setAttribute("aria-pressed", "false");
    grip.setAttribute(
      "aria-label",
      `Move ${row.getAttribute("data-name") || "this rank"}: Space to pick it up, the arrow keys to move it`,
    );
    setText(grip, "⠿");
    (row.querySelector("td > .v") || row.querySelector("td"))?.prepend(grip);
    grip.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) {
        return;
      }
      ev.preventDefault();
      grip.setPointerCapture(ev.pointerId);
      start(row);
    });
    grip.addEventListener("pointermove", (ev) => {
      if (drag && drag.row === row) {
        show(slotAt(ev.clientY));
      }
    });
    grip.addEventListener("pointerup", () => finish(true));
    grip.addEventListener("pointercancel", () => finish(false));
    grip.addEventListener("keydown", (ev) => {
      const held = drag !== null && drag.row === row;
      if (ev.key === " " || ev.key === "Enter") {
        ev.preventDefault();
        if (held) {
          finish(true);
        } else {
          start(row);
          grip.setAttribute("aria-pressed", "true");
        }
      } else if (held && (ev.key === "ArrowUp" || ev.key === "ArrowDown")) {
        ev.preventDefault();
        const d = /** @type {NonNullable<typeof drag>} */ (drag);
        show(Math.min(d.slots.length, Math.max(0, d.at + (ev.key === "ArrowUp" ? -1 : 1))));
      } else if (held && ev.key === "Escape") {
        ev.preventDefault();
        finish(false);
      }
    });
    grip.addEventListener("blur", () => {
      if (drag && drag.row === row) {
        finish(false);
      }
    });
  }
}

const table = document.querySelector("table[data-oa=organize]");
if (table instanceof HTMLTableElement) {
  organize(table);
}
