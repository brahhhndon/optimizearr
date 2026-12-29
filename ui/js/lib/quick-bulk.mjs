// @ts-check
// The bulk bar, with script (1.1.0 PR 5, quick wins): a live "N selected · X GB", shift-click to tick a run
// of rows, and no ticking past the bar's cap. Each button whose own cap is lower than the count is paused, with the
// number to untick beside it. The server checks every cap again when a form comes in: this only saves a wasted press.
// Nothing here sends a form or presses a button: the owner still presses the bar's button.
// 1.1.2 (R14-F3, R14-F4): a paused button offers "Keep the first N ticked" (it unticks the rest, in the page's order),
// "Select all N in this section" ticks the boxes in place (the link still works with script off), and the bar says
// that Shift-click ticks a run of rows.
// 1.1.3 (G-01): each tick box says which of the bar's buttons its row takes nothing from (data-no, written by the
// server from the same answer its press gives). A button none of the ticked rows takes is off, with the reason; one
// only some of them take says "2 of the 5 ticked". The server checks each row again.

/**
 * A bar button's cap: its data-cap, else the "at most N" its tip says. null when it has none.
 * @param {string | null} dataCap
 * @param {string | null} title
 * @returns {number | null}
 */
export function capOf(dataCap, title) {
  const d = String(dataCap ?? "").trim();
  if (/^\d{1,6}$/.test(d) && Number(d) > 0) {
    return Number(d);
  }
  const m = /\bat most ([\d,]{1,9})\b/i.exec(String(title || ""));
  if (!m) {
    return null;
  }
  const n = Number(m[1].replace(/,/g, ""));
  return Number.isInteger(n) && n > 0 ? n : null;
}

/**
 * Bytes as the page says them: "12.4 GB", "1.05 TB", "850 MB".
 * @param {number} n
 */
export function sizeWords(n) {
  if (!(n > 0)) {
    return "0 GB";
  }
  if (n >= 1e12) {
    return `${(n / 1e12).toFixed(2)} TB`;
  }
  if (n >= 1e9) {
    return `${(n / 1e9).toFixed(1)} GB`;
  }
  return `${Math.max(1, Math.round(n / 1e6))} MB`;
}

/**
 * The bar's count line: "3 selected · 12.4 GB" (the size only when the rows say theirs), and the ticked rows the
 * filter hides, which a press leaves out: "3 selected · 12.4 GB · 2 hidden by the filter, not sent". R2 S05-10: no
 * "cap N" here: each button's own cap is on the caps line (and a button past it says so), never one bar-wide number.
 * @param {number} count the ticked rows on show
 * @param {number | null} bytes
 * @param {number} [hidden] ticked rows the filter hides
 */
export function countWords(count, bytes, hidden = 0) {
  const parts = [`${count.toLocaleString("en-US")} selected`];
  if (bytes !== null) {
    parts.push(sizeWords(bytes));
  }
  if (hidden > 0) {
    parts.push(`${hidden} hidden by the filter, not sent`);
  }
  return parts.join(" · ");
}

/**
 * The boxes a shift-click ticks: from the last box pressed to this one, both included, in page order.
 * @param {number} from
 * @param {number} to
 * @returns {[number, number]}
 */
export function rangeOf(from, to) {
  return from <= to ? [from, to] : [to, from];
}

/**
 * The ticked boxes a press would send: ticked and on show. A tick the filter hides is never sent, so it never counts
 * toward a cap.
 * @template {{ checked: boolean }} T
 * @param {T[]} list
 * @param {(b: T) => boolean} hidden
 */
export function shownTicked(list, hidden) {
  return list.filter((b) => b.checked && !hidden(b));
}

/**
 * The boxes between the last box pressed and this one, both included, in the order the page shows them now (a sort in
 * the page moves rows, so the order is read at the press, never kept from load). Empty when either has gone.
 * @template T
 * @param {T[]} now the boxes in tree order at the press
 * @param {T} last
 * @param {T} box
 * @returns {T[]}
 */
export function rangeBoxes(now, last, box) {
  const a = now.indexOf(last);
  const b = now.indexOf(box);
  if (a < 0 || b < 0) {
    return [];
  }
  const [lo, hi] = rangeOf(a, b);
  return now.slice(lo, hi + 1);
}

/**
 * What a row's tick box refuses: "search:0 stage:Keep:2" -> { search: 0, "stage:Keep": 2 } (the number is the reason's
 * place in the bar's data-whys; 0 is "this row has no such button").
 * @param {string | null} text
 * @returns {Map<string, number>}
 */
export function refusals(text) {
  const out = new Map();
  for (const part of String(text ?? "").split(" ")) {
    const at = part.lastIndexOf(":");
    const n = Number(part.slice(at + 1));
    if (at > 0 && Number.isInteger(n) && n >= 0) {
      out.set(part.slice(0, at), n);
    }
  }
  return out;
}

/**
 * How many of the ticked rows a button takes, and the reasons of the others, most given first.
 * @param {string | undefined} kind the button's data-kind; none: it takes every row
 * @param {(string | null)[]} ticked each ticked box's data-no
 * @returns {{ takes: number, whys: number[] }}
 */
export function takesOf(kind, ticked) {
  if (!kind) {
    return { takes: ticked.length, whys: [] };
  }
  /** @type {Map<number, number>} */
  const by = new Map();
  let takes = 0;
  for (const t of ticked) {
    const n = refusals(t).get(kind);
    if (n === undefined) {
      takes += 1;
    } else {
      by.set(n, (by.get(n) ?? 0) + 1);
    }
  }
  return { takes, whys: [...by].sort((a, b) => b[1] - a[1]).map(([n]) => n) };
}

/**
 * The lines under the bar's buttons for the ones that are off: a reason once, with the buttons it is for.
 * @param {{ name: string, whys: number[] }[]} off
 * @param {string[]} words the bar's data-whys
 * @returns {string[]}
 */
export function offLines(off, words) {
  /** @type {Map<string, string[]>} */
  const by = new Map();
  for (const { name, whys } of off) {
    const said = whys.map((n) => words[n] || "").filter(Boolean);
    const why = said.length ? said.slice(0, 2).join(", or ") : "";
    by.set(why, [...(by.get(why) ?? []), name.replace(/…$/, "")]);
  }
  return [...by].map(([why, names]) => {
    if (!why) {
      return `Not for the ticked rows: ${names.join(", ")}.`;
    }
    const off = names.map((n) => `“${n}”`).join(", ");
    return `${off} ${names.length === 1 ? "is" : "are"} off: ${why.replace(/\.$/, "")}.`;
  });
}

// ------------------------------------------------------------------------------------------------ the page

/** @param {HTMLFormElement} form */
function boxes(form) {
  return /** @type {HTMLInputElement[]} */ (
    Array.from(form.elements).filter(
      // the bar's own More actions switch (input.bmt, a phone's fold) is no row's tick
      (el) => el instanceof HTMLInputElement && el.type === "checkbox" && !el.disabled && !el.classList.contains("bmt"),
    )
  );
}

/** @param {HTMLFormElement} form */
function buttons(form) {
  return /** @type {HTMLButtonElement[]} */ (
    Array.from(form.elements).filter((el) => el instanceof HTMLButtonElement && el.type === "submit")
  );
}

/** @param {HTMLButtonElement} b */
function buttonCap(b) {
  return capOf(b.getAttribute("data-cap"), b.getAttribute("title"));
}

/** @param {HTMLButtonElement} b */
function buttonName(b) {
  const own = Array.from(b.childNodes)
    .filter((n) => !(n instanceof HTMLElement && n.classList.contains("qk-part")))
    .map((n) => n.textContent ?? "")
    .join("");
  return (b.dataset.qkWords ?? own).replace(/\s+/g, " ").trim();
}

/**
 * "2 of the 5 ticked" on a button only some of the ticked rows take ("" takes it off again).
 * @param {HTMLButtonElement} b
 * @param {string} words
 */
function partWords(b, words) {
  const had = b.querySelector("span.qk-part");
  const flat = / \(\d+ of the \d+ ticked\)$/;
  if (!had && b.dataset.qkWords === undefined && flat.test(b.textContent ?? "")) {
    // the words came back as plain text after a press (quick-forms.mjs, dialog-toast.mjs)
    b.textContent = (b.textContent ?? "").replace(flat, "");
  }
  if (!words) {
    had?.remove();
    return;
  }
  const p = had ?? document.createElement("span");
  p.className = "qk-part";
  p.textContent = ` (${words})`;
  if (!had) {
    b.append(p);
  }
}

/**
 * The bar's reasons (data-whys, a JSON list the server wrote).
 * @param {HTMLFormElement} form
 * @returns {string[]}
 */
function whysOf(form) {
  try {
    const v = JSON.parse(form.dataset.whys ?? "[]");
    return Array.isArray(v) ? v.map(String) : [];
  } catch {
    return [];
  }
}

/** The event a bar gets when script changed its tick boxes (dialog-inplace.mjs after an in-place press). */
export const TICKS_CHANGED = "oa-ticks";

/** The event a tick box gets when Shift+x pressed it (power-keys.mjs): the run from the last box to it follows. */
export const TICK_RUN = "oa-tick-run";

/**
 * Whether a tick box's row is off the list: the quick filter hides it (quick-table.mjs) or an in-place press took it
 * off (dialog-inplace.mjs). Its tick is never sent and a shift-click range skips it.
 * @param {HTMLInputElement} box
 */
function rowHidden(box) {
  return Boolean(box.closest("tr.qk-off, tr[hidden], li[hidden]"));
}

/**
 * Untick the boxes of a form whose rows are off the list, before the form is sent (as a page or in place).
 * @param {HTMLFormElement} form
 */
export function untickHidden(form) {
  for (const el of Array.from(form.elements)) {
    if (el instanceof HTMLInputElement && el.type === "checkbox" && el.checked && rowHidden(el)) {
      el.checked = false;
    }
  }
}

/** @param {HTMLFormElement} form */
function initBar(form) {
  const all = boxes(form);
  if (!all.length) {
    return;
  }
  const caps = buttons(form)
    .map(buttonCap)
    .filter((n) => n !== null);
  const maxCap = caps.length ? Math.max(...caps) : null;
  const sized = all.some((b) => b.hasAttribute("data-bytes"));
  const line = document.createElement("span");
  line.className = "qk-sel";
  line.setAttribute("role", "status");
  const over = document.createElement("span");
  over.className = "qk-over";
  form.prepend(line);
  form.append(over);
  const none = document.createElement("span");
  none.className = "mut qk-none";
  const whys = whysOf(form);
  /** @type {HTMLInputElement | null} */
  let last = null;

  const update = () => {
    const ticked = shownTicked(all, rowHidden);
    const off = all.filter((b) => b.checked && rowHidden(b)).length;
    const bytes = sized ? ticked.reduce((s, b) => s + (Number(b.getAttribute("data-bytes")) || 0), 0) : null;
    line.textContent = ticked.length || off ? `${countWords(ticked.length, bytes, off)}:` : "";
    barRoom(form, ticked.length > 0);
    over.replaceChildren();
    const no = ticked.map((b) => b.getAttribute("data-no"));
    /** @type {{ name: string, whys: number[] }[]} */
    const offs = [];
    for (const b of buttons(form)) {
      const cap = buttonCap(b);
      const kind = b.dataset.kind;
      const t = takesOf(kind, no);
      const past = cap !== null && t.takes > cap;
      const dead = ticked.length > 0 && t.takes === 0;
      partWords(b, t.takes > 0 && t.takes < ticked.length ? `${t.takes} of the ${ticked.length} ticked` : "");
      if (dead) {
        offs.push({ name: buttonName(b), whys: t.whys });
      }
      if ((past || dead) && !b.disabled) {
        b.disabled = true;
        b.dataset.qkCap = "1";
      } else if (!past && !dead && b.dataset.qkCap === "1") {
        b.disabled = false;
        delete b.dataset.qkCap;
      }
      if (past && cap !== null) {
        const p = document.createElement("span");
        p.textContent = `${buttonName(b)}: at most ${cap} a press. Untick ${t.takes - cap}, or `;
        const keep = document.createElement("button");
        keep.type = "button"; // no submit: it only unticks boxes on this page
        keep.className = "small qk-keep";
        keep.textContent = `Keep the first ${cap} ticked`;
        keep.addEventListener("click", () => {
          keepFirst(cap, kind);
        });
        p.append(keep);
        over.append(p);
      }
    }
    none.replaceChildren(
      ...offLines(offs, whys).map((words) => {
        const p = document.createElement("span");
        p.textContent = words;
        return p;
      }),
    );
  };

  /**
   * untick every ticked box after the first n the button takes (on show, in the page's order); a tick is no write
   * @param {number} n
   * @param {string | undefined} kind
   */
  const keepFirst = (n, kind) => {
    let kept = 0;
    for (const b of shownTicked(boxes(form), rowHidden)) {
      const takes = !kind || !refusals(b.getAttribute("data-no")).has(kind);
      kept += takes ? 1 : 0;
      b.checked = takes && kept <= n;
    }
    update();
  };

  // "Select all N in this section" ticks this bar's boxes in place, up to its cap; pressed again it clears them.
  // With script off it is the same link, a page that comes back with them ticked
  for (const a of Array.from(form.querySelectorAll("span.bsall a[href]"))) {
    a.addEventListener("click", (e) => {
      const list = boxes(form).filter((b) => !rowHidden(b));
      if (!list.length) {
        return;
      }
      e.preventDefault();
      const all = list.every((b) => b.checked);
      let n = 0;
      for (const b of list) {
        b.checked = !all && (maxCap === null || n < maxCap);
        n += b.checked ? 1 : 0;
      }
      update();
    });
  }
  const hint = document.createElement("span");
  hint.className = "mut qk-hint";
  hint.textContent = "Shift-click ticks a run of rows.";
  const room = form.querySelector("span.bmx") ?? form;
  // the reasons right under the buttons, above the caps and the notes (a phone's bar scrolls)
  const note = Array.from(room.children).find((el) => el.matches("span.mut"));
  room.insertBefore(none, note ?? null);
  room.append(hint);

  /** @param {string} words */
  const tell = (words) => {
    const p = document.createElement("span");
    p.textContent = words;
    over.append(p);
  };

  /**
   * a run of rows: every box from the last one pressed to this one gets its state, up to the bar's cap
   * @param {HTMLInputElement} box
   */
  const tickRun = (box) => {
    if (!last || last === box) {
      update();
      return;
    }
    let n = shownTicked(all, rowHidden).length;
    for (const x of rangeBoxes(boxes(form), last, box)) {
      if (x === box || rowHidden(x) || x.checked === box.checked) {
        continue;
      }
      if (box.checked && maxCap !== null && n >= maxCap) {
        update();
        tell(`At most ${maxCap} a press.`);
        return;
      }
      x.checked = box.checked;
      n += box.checked ? 1 : -1;
    }
    update();
  };

  for (const box of all) {
    // a tick by any key (Space, x) is where the next run starts, as a click is
    box.addEventListener("change", () => {
      last = box;
    });
    box.addEventListener(TICK_RUN, () => {
      tickRun(box);
      last = box;
    });
    box.addEventListener("click", (e) => {
      const me = /** @type {MouseEvent} */ (e);
      const count = shownTicked(all, rowHidden).length; // a tick the filter hides is not sent: it takes no room
      if (box.checked && maxCap !== null && count > maxCap) {
        e.preventDefault(); // the bar's cap: the server would refuse more in one press
        box.checked = false;
        update();
        tell(`At most ${maxCap} a press.`);
        return;
      }
      if (me.shiftKey) {
        tickRun(box);
      } else {
        update();
      }
      last = box;
      if (box.checked && !me.shiftKey) {
        clearOfBar(form, box);
      }
    });
  }
  window.addEventListener("pageshow", update);
  // an in-place press (dialog-inplace.mjs) unticks the rows it acted on: the count follows
  form.addEventListener(TICKS_CHANGED, update);
  // the quick filter hid or showed rows: the count says which ticks a press would leave out
  document.addEventListener(TICKS_CHANGED, update);
  // this runs before the form's fields are read (the form's own listener, ahead of the page's): a row the owner
  // can't see is never sent
  form.addEventListener("submit", () => {
    untickHidden(form);
    update();
  });
  update();
}

/**
 * R2 S05-09: the stuck bar's real height as --oa-bmh on the page (the CSS's scroll room under the rows and the
 * toasts' lift), while a row of this bar is ticked. A number in a style property, never HTML.
 * @param {HTMLFormElement} form
 * @param {boolean} on
 */
function barRoom(form, on) {
  const root = document.documentElement;
  if (on) {
    root.style.setProperty("--oa-bmh", `${Math.ceil(form.getBoundingClientRect().height)}px`);
    form.dataset.qkRoom = "1";
  } else if (form.dataset.qkRoom) {
    delete form.dataset.qkRoom;
    if (!document.querySelector("form.bulk[data-qk-room]")) {
      root.style.removeProperty("--oa-bmh");
    }
  }
}

/**
 * R2 S02-R2-13: after a tick, the next row's tick box is never left under the stuck bar: the page scrolls just
 * enough to show it (a scroll, nothing ticked or sent).
 * @param {HTMLFormElement} form
 * @param {HTMLInputElement} box
 */
function clearOfBar(form, box) {
  requestAnimationFrame(() => {
    const list = boxes(form).filter((b) => !rowHidden(b) && b.getClientRects().length);
    const next = list[list.indexOf(box) + 1];
    if (!next) {
      return;
    }
    const bar = form.getBoundingClientRect();
    const r = next.getBoundingClientRect();
    const stuck = bar.bottom >= window.innerHeight - 2;
    if (stuck && r.bottom > bar.top - 4 && r.top < window.innerHeight) {
      window.scrollBy(0, Math.ceil(r.bottom - bar.top + 12));
    }
  });
}

function init() {
  for (const f of Array.from(document.querySelectorAll("form.bulk"))) {
    if (f instanceof HTMLFormElement && f.method === "post") {
      initBar(f);
    }
  }
}

if (typeof document !== "undefined") {
  init();
}
