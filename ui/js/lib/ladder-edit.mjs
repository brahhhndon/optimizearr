// @ts-check
// The Ladder (1.1.2 preview, the page /ladder): one library's ranks on one page. With script on:
// - a staging form on the ladder the server marked data-inplace (▲ ▼, Move, Set, Keep or Stop scoring) is sent in
//   place, and the page loads itself again once the server says it is staged, so the new order shows at once;
// - each row with a Move list gets a grip (⠿): drag it to a new place, or focus it, press Space, move with the arrow
//   keys and press Space again (Escape puts it back). The drop picks a place from that row's own Move list
//   (power-calc.mjs ladderPick) and stages it, the same request its Move button sends;
// - Alt+↑ and Alt+↓ on a row press nothing: they send that row's own ▲ or ▼ form, the same request.
// Script off, the page is the same forms, each a page load. The server checks every request again.

import { formPairs, routeOf } from "./dialog-rules.mjs";
import { showToast } from "./dialog-toast.mjs";
import { setText } from "./dom.mjs";
import { JS_POSTS, postForm, urlBase } from "./net.mjs";
import { ladderPick } from "./power-calc.mjs";

/** @import { Place } from "./power-calc.mjs" */

/**
 * @param {Element} tr
 * @returns {number | null}
 */
function scoreOf(tr) {
  const s = tr.getAttribute("data-score");
  return s === null ? null : Number(s);
}

/**
 * The places a row's Move list offers.
 * @param {HTMLSelectElement} sel
 * @returns {Place[]}
 */
function placesOf(sel) {
  /** @type {Place[]} */
  const out = [];
  for (const o of Array.from(sel.options)) {
    const sc = o.getAttribute("data-score");
    if (o.value && sc !== null) {
      out.push({ token: o.value, score: Number(sc) });
    }
  }
  return out;
}

/**
 * Send one staging form's fields to its own route, then load the page again (or say why not).
 * @param {HTMLFormElement} form
 * @param {[string, string][]} fields
 * @param {HTMLElement | null} status
 */
async function stage(form, fields, status) {
  const route = routeOf(form.getAttribute("action") ?? "", urlBase());
  if (!route || !JS_POSTS.includes(route)) {
    return false;
  }
  if (status) {
    setText(status, "Staging…");
  }
  /** @type {{ok?: boolean, message?: unknown, error?: unknown}} */
  let a;
  try {
    const r = await postForm(route, fields);
    a = /** @type {typeof a} */ (await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` })));
  } catch {
    a = { ok: false, error: "The page couldn't be reached. Check the connection, then reload the page." };
  }
  if (a?.ok) {
    location.reload();
    return true;
  }
  if (status) {
    setText(status, "");
  }
  showToast(a?.error ?? "That didn't work. Reload the page and try again.", { tone: "bad" });
  return true;
}

/**
 * @param {HTMLTableElement} table
 */
function ladder(table) {
  const status = document.createElement("p");
  status.className = "lstatus";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  table.before(status);

  // in-place staging: before dialog-inplace.mjs (on document) sees it, so the answer reloads the page
  const root = table.closest(".ledit") ?? table;
  root.addEventListener("submit", (e) => {
    const ev = /** @type {SubmitEvent} */ (e);
    const form = ev.target;
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-inplace") || ev.defaultPrevented) {
      return;
    }
    const by = ev.submitter instanceof HTMLButtonElement ? ev.submitter : null;
    ev.preventDefault();
    if (form.dataset.busy) {
      return;
    }
    form.dataset.busy = "1";
    void stage(form, formPairs(new FormData(form), by), status).then((sent) => {
      delete form.dataset.busy;
      if (!sent) {
        status.textContent = "";
      }
    });
  });

  /** @type {HTMLTableRowElement[]} */
  const rows = Array.from(table.querySelectorAll("tbody tr[data-score]"));

  // a Move list's pick is sent at once (its Move button is hidden with script on): the pick is the press
  table.addEventListener("change", (ev) => {
    const sel = ev.target;
    if (!(sel instanceof HTMLSelectElement) || !sel.value) {
      return;
    }
    const form = sel.form;
    if (!form?.classList.contains("lplace") || !form.hasAttribute("data-inplace")) {
      return;
    }
    if (form.dataset.busy) {
      return;
    }
    form.dataset.busy = "1";
    void stage(form, formPairs(new FormData(form), null), status).then(() => {
      delete form.dataset.busy;
    });
  });

  // Alt+↑ / Alt+↓ on a row: its own ▲ or ▼ form
  table.addEventListener("keydown", (ev) => {
    if (!ev.altKey || (ev.key !== "ArrowUp" && ev.key !== "ArrowDown")) {
      return;
    }
    const tr = ev.target instanceof Element ? ev.target.closest("tr[data-score]") : null;
    const want = ev.key === "ArrowUp" ? "up" : "down";
    const form = tr?.querySelector(`form:has(input[name=do][value=${want}])`);
    if (form instanceof HTMLFormElement && form.hasAttribute("data-inplace")) {
      ev.preventDefault();
      void stage(form, formPairs(new FormData(form), null), status);
    }
  });

  /** @type {{ row: HTMLTableRowElement, form: HTMLFormElement, places: Place[], at: number, from: number, grip: HTMLElement } | null} */
  let lift = null;

  /** the rows other than the one lifted, top to bottom */
  function others() {
    return rows.filter((r) => r !== lift?.row);
  }

  /**
   * The place a drop at gap `at` (0: above the first other row) picks, and its words.
   * @param {number} at
   */
  function pickAt(at) {
    if (!lift) {
      return null;
    }
    const o = others();
    const above = at > 0 ? scoreOf(o[at - 1]) : null;
    const below = at < o.length ? scoreOf(o[at]) : null;
    const cur = scoreOf(lift.row) ?? 0;
    return ladderPick(lift.places, above, below, cur);
  }

  /** Mark the gap on the page and say what a drop there stages. */
  function show() {
    for (const r of rows) {
      r.classList.remove("ldrop-above", "ldrop-below");
    }
    if (!lift) {
      return;
    }
    const o = others();
    if (lift.at < o.length) {
      o[lift.at].classList.add("ldrop-above");
    } else if (o.length) {
      o[o.length - 1].classList.add("ldrop-below");
    }
    const p = pickAt(lift.at);
    const name = lift.row.getAttribute("data-name") || "this row";
    const sel = lift.form.querySelector("select");
    const opt = p && sel ? Array.from(sel.options).find((x) => x.value === p.token) : null;
    setText(
      status,
      opt ? `Drop to move ${name}: ${opt.textContent}` : `No place for ${name} here. Escape puts it back.`,
    );
  }

  function cancel() {
    if (lift) {
      lift.row.classList.remove("llift");
      lift.grip.setAttribute("aria-pressed", "false");
    }
    lift = null;
    show();
    setText(status, "");
  }

  function drop() {
    if (!lift) {
      return;
    }
    const p = pickAt(lift.at);
    const form = lift.form;
    const still = lift.at === lift.from;
    cancel();
    if (still) {
      return; // put down where it was picked up: nothing to stage
    }
    if (!p) {
      setText(status, "Nothing staged: no place there.");
      return;
    }
    const fields = formPairs(new FormData(form), null).filter(([k]) => k !== "place");
    fields.push(["place", p.token]);
    void stage(form, fields, status);
  }

  /**
   * @param {HTMLTableRowElement} row
   * @param {HTMLFormElement} form
   * @param {HTMLElement} grip
   */
  function pickUp(row, form, grip) {
    const sel = form.querySelector("select");
    if (!(sel instanceof HTMLSelectElement)) {
      return;
    }
    const at = Math.max(0, rows.indexOf(row));
    lift = { row, form, places: placesOf(sel), at, from: at, grip };
    row.classList.add("llift");
    grip.setAttribute("aria-pressed", "true");
    show();
  }

  rows.forEach((row) => {
    const form = row.querySelector("form.lplace[data-inplace]");
    const cell = row.querySelector("td.lname");
    if (!cell) {
      return;
    }
    if (!(form instanceof HTMLFormElement)) {
      const none = document.createElement("span");
      none.className = "lgrip";
      none.setAttribute("aria-hidden", "true");
      cell.prepend(none); // the names line up with the rows that have a grip
      return;
    }
    const grip = document.createElement("button");
    grip.type = "button";
    grip.className = "lgrip";
    grip.setAttribute("aria-pressed", "false");
    grip.setAttribute("aria-label", `Move ${row.getAttribute("data-name") || "this row"}: Space, then the arrow keys`);
    setText(grip, "⠿");
    cell.prepend(grip);
    grip.addEventListener("keydown", (ev) => {
      if (ev.key === " " || ev.key === "Enter") {
        ev.preventDefault();
        if (lift) {
          drop();
        } else {
          pickUp(row, form, grip);
        }
      } else if (lift && (ev.key === "ArrowUp" || ev.key === "ArrowDown")) {
        ev.preventDefault();
        lift.at = Math.min(others().length, Math.max(0, lift.at + (ev.key === "ArrowUp" ? -1 : 1)));
        show();
      } else if (lift && ev.key === "Escape") {
        ev.preventDefault();
        cancel();
      }
    });
    grip.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0) {
        return;
      }
      ev.preventDefault();
      grip.setPointerCapture(ev.pointerId);
      pickUp(row, form, grip);
    });
    grip.addEventListener("pointermove", (ev) => {
      if (!lift || lift.row !== row) {
        return;
      }
      const o = others();
      let at = o.length;
      for (let i = 0; i < o.length; i++) {
        const b = o[i].getBoundingClientRect();
        if (ev.clientY < b.top + b.height / 2) {
          at = i;
          break;
        }
      }
      if (at !== lift.at) {
        lift.at = at;
        show();
      }
    });
    grip.addEventListener("pointerup", () => {
      if (lift && lift.row === row) {
        drop();
      }
    });
    grip.addEventListener("pointercancel", cancel);
  });
}

if (typeof document !== "undefined") {
  const t = document.querySelector("table[data-oa=ladder]");
  if (t instanceof HTMLTableElement) {
    ladder(t);
  }
}
