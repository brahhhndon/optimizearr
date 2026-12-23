// @ts-check
// The Ladder (1.1.2, the page /ladder, the rank editor): one library's ranks on one page. With script on:
// - a staging form on the ladder the server marked data-inplace (▲ ▼, Move, Set, Keep or Stop scoring) is sent in
//   place, and the page loads itself again once the server says it is staged, so the new order shows at once; the
//   control pressed has the focus again after that load (round 2, S03-09). A Move list's pick is sent by its Move
//   button, as without script (S03-10: an arrow key on a closed list never stages);
// - each row with a Move list gets a grip (⠿): drag it to a new place, or focus it, press Space, move with the arrow
//   keys and press Space again (Escape puts it back). The drop picks a place from that row's own Move list
//   (power-calc.mjs ladderPick) and stages it, the same request its Move button sends;
// - Alt+↑ and Alt+↓ on a row press nothing: they send that row's own ▲ or ▼ form, the same request.
// Script off, the page is the same forms, each a page load. The server checks every request again.

import { UNSTAGE, unstageInPlace } from "./dialog-inplace.mjs";
import { formPairs, routeOf } from "./dialog-rules.mjs";
import { showToast } from "./dialog-toast.mjs";
import { setText } from "./dom.mjs";
import { pageFocus } from "./live-pulse.mjs";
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

/** The history entry's own state key: the row and the control to focus after the page loads again (round 2,
 * S03-09). A reload keeps the entry's state; nothing is stored anywhere else. */
const FOCUS_KEY = "ladderFocus";

/**
 * Which control of its row a form is, in a word the next load finds again: "up", "down", "place", "score", or "".
 * @param {HTMLFormElement} form
 * @returns {string}
 */
function controlOf(form) {
  const d = form.querySelector("input[name=do]");
  const v = d instanceof HTMLInputElement ? d.value : "";
  if (v === "up" || v === "down") {
    return v;
  }
  if (form.classList.contains("lplace")) {
    return "place";
  }
  return form.classList.contains("lscore") ? "score" : "";
}

/**
 * Keep the row and the control in this history entry's state, for the next load.
 * @param {HTMLFormElement} form
 * @param {string} ctl
 */
function keepFocus(form, ctl) {
  keepFocusAt(form.closest("tr")?.id ?? "", ctl);
}

/**
 * @param {unknown} row
 * @param {unknown} ctl
 */
function keepFocusAt(row, ctl) {
  try {
    history.replaceState({ ...(history.state ?? {}), [FOCUS_KEY]: { row, ctl } }, "");
  } catch {
    // no state: the focus starts at the top, as without script
  }
}

/** Forget the kept control. */
function dropFocus() {
  try {
    const rest = { ...(history.state ?? {}) };
    delete rest[FOCUS_KEY];
    history.replaceState(rest, "");
  } catch {
    // left as it was: harmless, the next stage replaces it
  }
}

/**
 * After a load: focus the control kept by keepFocus in its row (moved to its new place), else that row's grip.
 * @param {HTMLTableElement} table
 */
function restoreFocus(table) {
  const st = history.state && typeof history.state === "object" ? history.state : null;
  const got = st ? st[FOCUS_KEY] : null;
  if (!got) {
    return;
  }
  dropFocus();
  const id = got && typeof got.row === "string" && /^lr-[a-z0-9_-]{1,60}$/.test(got.row) ? got.row : "";
  const row = id ? document.getElementById(id) : null;
  if (!row || !table.contains(row)) {
    return;
  }
  /** @type {Record<string, string>} */
  const sel = {
    up: "form:has(input[name=do][value=up]) button",
    down: "form:has(input[name=do][value=down]) button",
    place: "form.lplace select",
    score: "form.lscore input[name=value]",
    grip: "button.lgrip",
  };
  const want = typeof got.ctl === "string" && sel[got.ctl] ? sel[got.ctl] : sel.grip;
  const el = row.querySelector(want) ?? row.querySelector(sel.grip) ?? row.querySelector("button, input, select");
  if (el instanceof HTMLElement) {
    pageFocus(el, dropFocus);
    // the page may load itself again when the plan is done: the same control then, unless the focus has moved on
    keepFocusAt(got.row, got.ctl);
  }
}

/**
 * Whether Alt+↑ or Alt+↓ stages a move: not a held key's repeats, nor a press while the last one is on its way. The
 * form carries the score it was drawn with, so the server would refuse the second one.
 * @param {{repeat: boolean}} ev
 * @param {{dataset: Record<string, string | undefined>}} form
 */
export function pressCounts(ev, form) {
  return !ev.repeat && !form.dataset.busy;
}

/**
 * Send one staging form's fields to its own route, then load the page again (or say why not).
 * @param {HTMLFormElement} form
 * @param {[string, string][]} fields
 * @param {HTMLElement | null} status
 * @param {string} [ctl] the control pressed, focused again after the load
 */
async function stage(form, fields, status, ctl) {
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
    keepFocus(form, ctl ?? controlOf(form));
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
    if (
      form instanceof HTMLFormElement &&
      !ev.defaultPrevented &&
      form.closest(".lstagedp") &&
      routeOf(form.getAttribute("action") ?? "", urlBase()) === UNSTAGE
    ) {
      // 1.1.2 (decision 5): Unstage in place (dialog-inplace.mjs); once its row is gone the page loads again, so the
      // ladder's scores show the list as it is now
      ev.preventDefault();
      const btn = ev.submitter instanceof HTMLButtonElement ? ev.submitter : null;
      void unstageInPlace(form, btn).then(() => {
        if (!form.isConnected) {
          location.reload();
        }
      });
      return;
    }
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-inplace") || ev.defaultPrevented) {
      return;
    }
    const by = ev.submitter instanceof HTMLButtonElement ? ev.submitter : null;
    if (by?.hasAttribute("formaction")) {
      // 1.1.2: "Every library…" opens the preview (a GET), as without script; it stages nothing
      return;
    }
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
      if (!pressCounts(ev, form)) {
        return;
      }
      form.dataset.busy = "1";
      void stage(form, formPairs(new FormData(form), null), status, want).then(() => {
        delete form.dataset.busy;
      });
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
    // 1.1.2 (the owner's decision 2 of 2026-12-21): a drop between two x265 ranks picks "just above" the rank under
    // it (or "just below" the one over it) by name, never a tie; other rows go by score as before
    const lvlBelow = at < o.length ? o[at].getAttribute("data-lvl") : null;
    const lvlAbove = at > 0 ? o[at - 1].getAttribute("data-lvl") : null;
    const named = lift.places.find(
      (p) =>
        (lvlBelow !== null && p.token === `above:${lvlBelow}`) ||
        (lvlAbove !== null && p.token === `below:${lvlAbove}`),
    );
    if (named) {
      return named;
    }
    const above = at > 0 ? scoreOf(o[at - 1]) : null;
    const below = at < o.length ? scoreOf(o[at]) : null;
    const cur = scoreOf(lift.row) ?? 0;
    return ladderPick(
      lift.places.filter((p) => !p.token.startsWith("with:")),
      above,
      below,
      cur,
    );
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
    void stage(form, fields, status, "grip");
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
        if (lift && lift.row === row) {
          drop();
        } else {
          if (lift) {
            cancel(); // another row was lifted: put it back first
          }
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
      grip.focus(); // round 2 (S03-09): a mouse press focuses the grip too, so the keys go on from it
      grip.setPointerCapture(ev.pointerId);
      pickUp(row, form, grip);
    });
    grip.addEventListener("blur", () => {
      if (lift && lift.row === row) {
        cancel(); // focus left the lifted row's grip: put it back, as Organize's drag does
      }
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
    restoreFocus(t);
  }
}
