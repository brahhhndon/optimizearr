// @ts-check
// The small rules behind PR 7's in-place buttons and live checks (1.1.0 "Fewer page loads"), kept free of the DOM so
// node:test can check them (dev/js/test/dialog-rules.test.mjs). Every one is advice for the page: the server checks
// the same things again and is the only judge.

/**
 * A form's action as a route the server knows ("/fix/ignore"), without the page's url base; "" for anything else
 * (another origin, a query, a path outside the base).
 * @param {string} action the form's action attribute as written
 * @param {string} base the page's url base ("" or "/optimizearr")
 * @returns {string}
 */
export function routeOf(action, base) {
  const a = String(action ?? "");
  if (a[0] !== "/" || a[1] === "/" || a.includes("?") || a.includes("#") || a.includes("\\")) {
    return "";
  }
  if (!base) {
    return a;
  }
  return a.startsWith(`${base}/`) ? a.slice(base.length) : "";
}

/**
 * The route an in-place press goes to: the pressed button's own formaction when it has one, else the form's action,
 * as routeOf reads it. /act (only a form the server marked: Search now of one title, season or episode) goes to
 * searchNow, its own route, and only from the form's action, never a button's. "" when the route is not in posts:
 * the form posts as a page.
 * @param {string} action the form's action attribute
 * @param {string | null | undefined} own the pressed button's formaction attribute, if it has one
 * @param {string} base the page's url base
 * @param {readonly string[]} posts JS_POSTS
 * @param {string} searchNow the Search now route (one of posts)
 * @returns {string}
 */
export function inplaceRoute(action, own, base, posts, searchNow) {
  const hasOwn = own !== null && own !== undefined;
  const route = routeOf(hasOwn ? own : action, base);
  if (route === "/act") {
    return hasOwn || !posts.includes(searchNow) ? "" : searchNow;
  }
  return posts.includes(route) ? route : "";
}

/**
 * Whether an in-place press stages a change (1.1.2, item 54): every staging route is under /changes/. Once the server
 * has said it is staged, the sidebar's Changes to apply count and the Changes page's staged list are out of date.
 * @param {string} route the route the press went to (inplaceRoute)
 * @returns {boolean}
 */
export function stagesChange(route) {
  return typeof route === "string" && route.startsWith("/changes/") && route.length > "/changes/".length;
}

/** A same-origin path the server sent in its JSON for a link ("/changes"): letters, digits and / _ - ? = & only. */
const LINK_RX = /^\/[A-Za-z0-9/_-]{0,80}(?:\?[A-Za-z0-9_=&-]{0,120})?$/;

/**
 * The server's link path when it is one of the page's own plain paths, else "".
 * @param {unknown} href
 * @returns {string}
 */
export function safeLink(href) {
  return typeof href === "string" && LINK_RX.test(href) && href[1] !== "/" ? href : "";
}

/**
 * One quality size field as typed: a number, "none" (no limit: preferred and max only), blank (leave it), or bad.
 * @param {string} raw
 * @param {boolean} noneOk
 * @returns {{kind: "blank"} | {kind: "none"} | {kind: "num", value: number} | {kind: "bad"}}
 */
export function sizeValue(raw, noneOk) {
  const s = String(raw ?? "").trim();
  if (!s) {
    return { kind: "blank" };
  }
  if (s.toLowerCase() === "none") {
    return noneOk ? { kind: "none" } : { kind: "bad" };
  }
  if (!/^\d{1,6}(?:\.\d{1,3})?$/.test(s)) {
    return { kind: "bad" };
  }
  return { kind: "num", value: Number(s) };
}

/**
 * What is wrong with a quality size's min, preferred and max as typed ("" when nothing): each a number (MB a
 * minute), none for no limit (preferred, max), or blank to leave it; and min ≤ preferred ≤ max where two are numbers.
 * @param {string} min
 * @param {string} preferred
 * @param {string} max
 * @returns {{field: "min" | "preferred" | "max", text: string} | null}
 */
export function sizeProblem(min, preferred, max) {
  const lo = sizeValue(min, false);
  const mid = sizeValue(preferred, true);
  const hi = sizeValue(max, true);
  if (lo.kind === "bad") {
    return { field: "min", text: "Min: a number of MB a minute, or leave it blank." };
  }
  if (mid.kind === "bad") {
    return { field: "preferred", text: "Preferred: a number of MB a minute, none, or leave it blank." };
  }
  if (hi.kind === "bad") {
    return { field: "max", text: "Max: a number of MB a minute, none, or leave it blank." };
  }
  if (lo.kind === "num" && mid.kind === "num" && mid.value < lo.value) {
    return { field: "preferred", text: `Preferred (${mid.value}) is below Min (${lo.value}).` };
  }
  if (mid.kind === "num" && hi.kind === "num" && hi.value < mid.value) {
    return { field: "max", text: `Max (${hi.value}) is below Preferred (${mid.value}).` };
  }
  if (lo.kind === "num" && hi.kind === "num" && hi.value < lo.value) {
    return { field: "max", text: `Max (${hi.value}) is below Min (${lo.value}).` };
  }
  return null;
}

/**
 * A slow button's wait as the page says it: "Working… 12 s (usually 1–2 min)".
 * @param {number} seconds since the press
 * @param {string} usual the server's words for the usual wait ("1–2 min"), or ""
 * @returns {string}
 */
export function slowWords(seconds, usual) {
  const s = Math.max(0, Math.floor(seconds));
  const t = s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
  return usual ? `Working… ${t} (usually ${usual})` : `Working… ${t}`;
}

/**
 * The pairs an in-place press sends: the form's own string fields in order, every repeat kept (a bulk bar's ticked
 * rows all share one name), then the pressed button's own name and value, as a browser sends them. The form's data
 * is read without the button (FormData(form) leaves every button out), so the button's pair is added here on every
 * browser, also one that ignores FormData's second argument.
 * @param {Iterable<[string, unknown]>} entries FormData(form)'s entries
 * @param {{name?: string, value?: string} | null} submitter the pressed button
 * @returns {[string, string][]}
 */
export function formPairs(entries, submitter) {
  /** @type {[string, string][]} */
  const out = [];
  for (const [k, v] of entries) {
    if (typeof v === "string") {
      out.push([k, v]);
    }
  }
  const name = submitter?.name ?? "";
  if (name) {
    out.push([name, String(submitter?.value ?? "")]);
  }
  return out;
}

/**
 * Where a staged change stands in the server's list once others left it (Unstage in place: one row, or every rank one
 * Ladder move shifted): one up for each of them before it.
 * @param {number} i the index the page's form holds
 * @param {readonly number[]} gone the indexes the server took off
 * @returns {number}
 */
export function indexAfter(i, gone) {
  return i - gone.filter((n) => n < i).length;
}

/**
 * Whether Hide selected's answer covers every row the press sent: the server hides all of them or none, and says how
 * many (hidden). Only then does the page take the rows off the list itself.
 * @param {readonly string[]} sentIds the ticked rows' ids that went
 * @param {unknown} hidden the server's count
 * @returns {boolean}
 */
export function bulkHandled(sentIds, hidden) {
  const n = new Set(sentIds.filter((x) => x)).size;
  return typeof hidden === "number" && n > 0 && hidden === n;
}

/**
 * A field that belongs to one of a few buttons, as pickTyped reads it.
 * @typedef {{name: string, type: string, value: string, checked?: boolean, defaultValue?: string,
 *   dataset: {[k: string]: string | undefined},
 *   options?: Iterable<{value: string, defaultSelected: boolean}>}} TypedField
 */

/**
 * The value a field had before anyone typed in it (data-saved: a refused save draws the form again as typed).
 * @param {TypedField} f
 */
function untyped(f) {
  if (f.dataset.saved !== undefined) {
    return f.dataset.saved;
  }
  if (f.options) {
    const all = [...f.options];
    return (all.find((o) => o.defaultSelected) ?? all[0])?.value ?? "";
  }
  return f.defaultValue ?? "";
}

/**
 * Typing in a field picks its button, and the fields of the other buttons go back to what they were: what is on the
 * page is then what a save sends (F17-1).
 * @template {TypedField} T
 * @param {T[]} fields the buttons (radios) and their fields
 * @param {(name: string) => string | undefined} buttonOf a field's name -> the value of its button
 * @param {TypedField} changed what was typed in or picked
 * @returns {T[]} the fields put back
 */
export function pickTyped(fields, buttonOf, changed) {
  const picked = changed.type === "radio" ? changed.value : buttonOf(changed.name);
  if (picked === undefined) {
    return [];
  }
  const back = [];
  for (const f of fields) {
    if (f.type === "radio") {
      f.checked = f.value === picked;
      continue;
    }
    const own = buttonOf(f.name);
    if (own !== undefined && own !== picked && f.value !== untyped(f)) {
      f.value = untyped(f);
      back.push(f);
    }
  }
  return back;
}
