// @ts-check
// The Ladder (1.1.2, the page /ladder, the rank editor): one library's ranks on one page. With script on:
// - a staging form on the ladder the server marked data-inplace (▲ ▼, Move, Set, Keep or Stop scoring) is sent in
//   place, and the page loads itself again once the server says it is staged, so the new order shows at once; the
//   control pressed has the focus again after that load (round 2, S03-09). A Move list's pick is sent by its Move
//   button, as without script (S03-10: an arrow key on a closed list never stages);
// - each rank or label with a Move list gets a grip (⠿) in its row's fold: drag it to a new place, or focus it, press Space, move with the arrow
//   keys and press Space again (Escape puts it back). The drop picks a place from that row's own Move list
//   (power-calc.mjs ladderPick) and stages it, the same request its Move button sends;
// - the fold of the row an address or the kept focus names is opened, and an old address whose place is on another tab
//   now goes on to that tab;
// - Alt+↑ and Alt+↓ on a row press nothing: they send that row's own ▲ or ▼ form, the same request.
// Script off, the page is the same forms, each a page load. The server checks every request again.

import { UNSTAGE, unstageInPlace } from "./dialog-inplace.mjs";
import { formPairs, routeOf } from "./dialog-rules.mjs";
import { showToast } from "./dialog-toast.mjs";
import { setText } from "./dom.mjs";
import { pageFocus } from "./live-pulse.mjs";
import { JS_POSTS, postForm, urlBase } from "./net.mjs";
import { gapAt, gapStep, ladderPick } from "./power-calc.mjs";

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
  keepFocusAt(form.closest("[data-kind]")?.id ?? "", ctl);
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

/** Where the work not sent yet is kept over the load a press makes (1.1.10): typed scores, ticks and open folds. */
const WORK_KEY = "ladderWork";
const WORK = "[data-kind] details, [data-kind] form.lscore input[name=value], [data-kind] input.ltick";

/**
 * @typedef {object} WorkPlace where a fold or a field is: its row, its tag and name, and which one of that tag in the row
 * @property {string} id
 * @property {string} tag
 * @property {string} name
 * @property {number} nth
 */

/**
 * What each fold and field holds that the next page wouldn't: [its row, tag, name and number, the value] each. The sent
 * form's own field is left out: the server has it now.
 * @param {{at: WorkPlace, open?: boolean, type?: string, checked?: boolean, value?: string, defaultValue?: string,
 *   sent?: boolean}[]} els
 * @returns {[string, string | true][]}
 */
export function workOf(els) {
  /** @type {[string, string | true][]} */
  const out = [];
  for (const el of els) {
    const key = placeKey(el.at);
    if (!key || el.sent) {
      continue;
    }
    if (el.at.tag === "DETAILS" ? el.open : el.type === "checkbox" && el.checked) {
      out.push([key, true]);
    } else if (el.at.tag === "INPUT" && el.type !== "checkbox" && el.value !== el.defaultValue) {
      out.push([key, (el.value ?? "").slice(0, 12)]);
    }
  }
  return out;
}

/** @param {WorkPlace} at */
function placeKey(at) {
  return at.id ? [at.id, at.tag, at.name, at.nth].join("|") : "";
}

/**
 * @param {Element} el
 * @returns {WorkPlace}
 */
function placeOf(el) {
  const row = el.closest("[data-kind]");
  const nth = row ? Array.from(row.querySelectorAll(el.tagName)).indexOf(el) : -1;
  return { id: row?.id ?? "", tag: el.tagName, name: el.getAttribute("name") ?? "", nth };
}

/** @param {HTMLFormElement} sent */
function keepWork(sent) {
  const els = Array.from(document.querySelectorAll(WORK), (el) => {
    const at = placeOf(el);
    if (el instanceof HTMLInputElement) {
      const { type, checked, value, defaultValue } = el;
      return { at, type, checked, value, defaultValue, sent: sent.contains(el) };
    }
    return { at, open: el instanceof HTMLDetailsElement && el.open };
  });
  try {
    history.replaceState({ ...(history.state ?? {}), [WORK_KEY]: workOf(els) }, "");
  } catch {
    // no state: the page opens as it is drawn
  }
}

/** Put the kept work back, once: a later load of this address starts as it is drawn. */
function restoreWork() {
  const { [WORK_KEY]: work, ...rest } = history.state ?? {};
  if (!Array.isArray(work)) {
    return;
  }
  history.replaceState(rest, "");
  const kept = new Map(work);
  for (const el of document.querySelectorAll(WORK)) {
    const v = kept.get(placeKey(placeOf(el)));
    if (v === undefined) {
      continue;
    }
    if (el instanceof HTMLDetailsElement) {
      el.open = true;
    } else if (el instanceof HTMLInputElement && el.type === "checkbox") {
      el.checked = true;
    } else if (el instanceof HTMLInputElement) {
      el.value = String(v);
    }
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
 * Open every fold an element is in (its row's, its score's), so it can be seen and focused.
 * @param {Element} el
 */
function unfold(el) {
  for (let d = el.closest("details"); d; d = d.parentElement?.closest("details") ?? null) {
    d.open = true;
  }
}

/** Open the fold of the row the address names (#lr-…), and go on to the tab an old address's place is on now. */
function followHash() {
  const el = location.hash.length > 1 ? document.getElementById(location.hash.slice(1)) : null;
  if (!el) {
    return;
  }
  const on = el.matches("p.lgo") ? el.querySelector("a") : null;
  if (on) {
    location.replace(on.href);
    return;
  }
  if (el.hasAttribute("data-kind")) {
    const d = el.querySelector("details.lfold");
    if (d instanceof HTMLDetailsElement) {
      d.open = true;
    } else {
      unfold(el);
      el.scrollIntoView();
    }
  }
}

/**
 * The staged list's Unstage buttons, top to bottom.
 * @returns {HTMLElement[]}
 */
function unstageButtons() {
  return Array.from(document.querySelectorAll(".lstagedp li form button")).filter((b) => b instanceof HTMLElement);
}

/**
 * After an Unstage and its load: the list open again and the focus on the Unstage that took the pressed one's place, or
 * the last one; with nothing left, on the bar's heading.
 * @param {number} at
 */
function focusStaged(at) {
  const all = unstageButtons();
  const el = all[Math.min(at, all.length - 1)] ?? document.querySelector(".lstagedp h2");
  if (!(el instanceof HTMLElement)) {
    return;
  }
  if (all.length) {
    unfold(el);
  } else {
    el.tabIndex = -1;
  }
  pageFocus(el, dropFocus);
  keepFocusAt("", `unstage:${at}`);
}

/** On a phone the libraries are one strip that scrolls sideways: bring the open one's into view. */
function showChip() {
  const on = document.querySelector(".lchips .lchip.on");
  const box = on?.parentElement;
  if (on && box && box.scrollWidth > box.clientWidth) {
    const a = on.getBoundingClientRect();
    const b = box.getBoundingClientRect();
    box.scrollLeft += a.left - b.left - (b.width - a.width) / 2;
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
  const staged = typeof got.ctl === "string" ? /^unstage:(\d{1,3})$/.exec(got.ctl) : null;
  if (staged) {
    focusStaged(Number(staged[1]));
    return;
  }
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
    unfold(el);
    pageFocus(el, dropFocus);
    // the focused control may be deep in the fold: the row's name (and what the press did, said under it) stays in view
    requestAnimationFrame(() => {
      const pad = Number.parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
      if (row.getBoundingClientRect().top < pad) {
        row.scrollIntoView({ block: "start" });
      }
      // and the control itself: on a phone it could end under the staged bar or off the screen (1.1.10)
      const low = Number.parseFloat(getComputedStyle(document.documentElement).scrollPaddingBottom) || 0;
      if (el.getBoundingClientRect().bottom > innerHeight - low) {
        el.scrollIntoView({ block: "nearest" });
      }
    });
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
    keepWork(form);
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
      const at = unstageButtons().findIndex((b) => form.contains(b));
      void unstageInPlace(form, btn).then(() => {
        if (!form.isConnected) {
          keepFocusAt("", `unstage:${Math.max(0, at)}`); // 1.1.8: the list and the focus are back after the load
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
    const tr = ev.target instanceof Element ? ev.target.closest("[data-kind]") : null;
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

  // the ranks ticked in their folds, said where the group move is
  const said = root.querySelector("p.lticked");
  const names = () =>
    Array.from(
      table.querySelectorAll("input.ltick:checked"),
      (x) => x.closest("[data-kind]")?.getAttribute("data-name") ?? "",
    );
  table.addEventListener("change", (ev) => {
    if (said && ev.target instanceof HTMLInputElement && ev.target.matches("input.ltick")) {
      const on = names();
      setText(said, on.length ? `Ticked: ${on.join(", ")}.` : "Tick each rank in its fold in the table first.");
      unfold(said);
    }
  });

  /** @type {{ row: HTMLTableRowElement, form: HTMLFormElement, places: Place[], at: number, from: number, grip: HTMLElement, name: string, alone: boolean } | null} */
  let lift = null;

  /** the rows a drop can go between, top to bottom: without the one lifted, unless it is one rank of a level that stays */
  function others() {
    return rows.filter((r) => r !== lift?.row || !lift.alone);
  }

  /**
   * The place a drop at gap `at` (0: above the first other row) picks, and its words.
   * @param {number} at
   */
  function pickAt(at) {
    if (!lift || at < 0) {
      return null; // -1: still over its own shared level's row, no gap chosen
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
    if (lift.at < 0) {
      setText(status, `Move ${lift.name} above or below this row to take it out of its level.`);
      return;
    }
    const o = others();
    if (lift.at < o.length) {
      o[lift.at].classList.add("ldrop-above");
    } else if (o.length) {
      o[o.length - 1].classList.add("ldrop-below");
    }
    const p = pickAt(lift.at);
    const name = lift.name;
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
    const me = form.closest("[data-kind]") ?? row;
    const sel = form.querySelector("select");
    if (!(sel instanceof HTMLSelectElement)) {
      return;
    }
    // one rank of a level several share: its row stays, so no gap is where it was
    const at = me === row ? Math.max(0, rows.indexOf(row)) : -1;
    lift = {
      row,
      form,
      places: placesOf(sel),
      at,
      from: at,
      grip,
      name: me.getAttribute("data-name") || "this row",
      alone: me === row,
    };
    row.classList.add("llift");
    grip.setAttribute("aria-pressed", "true");
    show();
  }

  for (const el of Array.from(table.querySelectorAll("[data-kind]"))) {
    const form = el.querySelector("form.lplace[data-inplace]");
    const row = el.closest("tr");
    if (!(form instanceof HTMLFormElement) || !(row instanceof HTMLTableRowElement)) {
      continue;
    }
    const grip = document.createElement("button");
    grip.type = "button";
    grip.className = "lgrip";
    grip.setAttribute("aria-pressed", "false");
    grip.setAttribute("aria-label", `Move ${el.getAttribute("data-name") || "this row"}: Space, then the arrow keys`);
    grip.title = "Drag to a new place";
    setText(grip, "⠿");
    form.parentElement?.prepend(grip);
    grip.addEventListener("keydown", (ev) => {
      if (ev.key === " " || ev.key === "Enter") {
        ev.preventDefault();
        if (lift && lift.grip === grip) {
          drop();
        } else {
          if (lift) {
            cancel(); // another row was lifted: put it back first
          }
          pickUp(row, form, grip);
        }
      } else if (lift && (ev.key === "ArrowUp" || ev.key === "ArrowDown")) {
        ev.preventDefault();
        lift.at = gapStep(lift.at, ev.key === "ArrowUp", others().length, others().indexOf(row));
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
      if (lift && lift.grip === grip) {
        cancel(); // focus left the lifted row's grip: put it back, as Organize's drag does
      }
    });
    grip.addEventListener("pointermove", (ev) => {
      if (!lift || lift.grip !== grip) {
        return;
      }
      const o = others();
      const at = gapAt(
        o.map((r) => r.getBoundingClientRect()),
        ev.clientY,
        o.indexOf(row),
      );
      if (at !== lift.at) {
        lift.at = at;
        show();
      }
    });
    grip.addEventListener("pointerup", () => {
      if (lift && lift.grip === grip) {
        drop();
      }
    });
    grip.addEventListener("pointercancel", cancel);
  }
}

if (typeof document !== "undefined") {
  showChip();
  const t = document.querySelector("table[data-oa=ladder]");
  if (t instanceof HTMLTableElement) {
    ladder(t);
    followHash();
    addEventListener("hashchange", followHash);
    restoreWork();
    restoreFocus(t);
  }
}
