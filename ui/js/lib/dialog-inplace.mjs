// @ts-check
// In-place buttons (1.1.0 PR 7, decision 4): a form the server marked data-inplace (service.py inplace_forms: a
// JS_POSTS route, and a form that fits its in-place shape) is sent with postForm instead of loading a new page. The
// answer is the server's JSON ({ok, message | error, undo?, link?, hidden?}), shown as a toast.
//
// Only what the person pressed is sent, once: no retry, nothing ticked or added, no confirm (the server refuses a
// script's confirm or danger tick box on every route). A refusal shows the server's words; nothing on the page changes
// before the server has said it is done. With script off, the same forms post as they always did.
//
// Part 2 (the owner's answers of 2026-12-18): Place for your own ranks, the bulk Hide and Stage selected bars, a
// review card's Hide, Setup's banner Hide and "No thanks", Run all and Check again, Keep all formats, the typed Score
// override and Decision forms, and Search now. Search now is an /act form: script sends it to its own route
// (SEARCH_NOW, the one JS_POSTS route that reaches an app), never to /act. A button with its own formaction is sent
// to that route, so a bar's other buttons (a confirm, a command to the arrs) still post as a page.

import { bulkHandled, formPairs, indexAfter, inplaceRoute, stagesChange } from "./dialog-rules.mjs";
import { clearBusy, showToast } from "./dialog-toast.mjs";
import { onList, setText } from "./dom.mjs";
import { followResult, pollNow } from "./live-pulse.mjs";
import { JS_POSTS, postForm, pressWords, statusWords, urlBase } from "./net.mjs";
import { TICKS_CHANGED, untickHidden } from "./quick-bulk.mjs";

/** @typedef {{ok?: boolean, message?: unknown, error?: unknown, hidden?: boolean | number,
 *   undo?: {path?: unknown, label?: unknown, fields?: unknown} | null, link?: {href?: unknown, label?: unknown},
 *   wait?: {tok: string, done: string, bad: string, gone: string},
 *   counts?: unknown}} Answer */

/**
 * Ranks → Organize's Up, Down and Place: the staged order shows after a reload. Up and Down (your own ranks', and a
 * legacy label's "/changes/legacy-step") move from where the row sits when pressed, so they keep working in place.
 */
const RANK_ROUTES = ["/changes/custom-tier", "/changes/legacy", "/changes/legacy-step", "/changes/rank-place"];

/** /act's Search now of one title, season or episode goes to its own route (service.py SEARCH_NOW_POST), never to /act. */
const SEARCH_NOW = "/act/search-now";

/** The bulk bars: their ticked rows ride along as tick boxes (form=), not hidden fields. */
const BULK_HIDE = "/fix/ignore-bulk";
const BULK_STAGE = "/changes/overlay-bulk";

/** Setup's banner Hide (Status): the banner leaves the page once the server has hidden it. */
const SETUP_HIDE = "/status/hide-setup";

/**
 * 1.1.2 (the owner's decision 5 of 2026-12-21): Unstage of one staged change (service.py UNSTAGE_POST). Its form
 * carries the change's index and the digest of the change the page showed; the server refuses it when the staged list
 * changed since, and the page shows that refusal on the row. Once the server has unstaged it, the row leaves the list
 * and the counts say what is left, with no page load (afterUnstage).
 */
export const UNSTAGE = "/changes/remove";

/**
 * The route a press sends to (dialog-rules.mjs inplaceRoute): the button's own formaction, else the form's action;
 * /act (Search now) goes to SEARCH_NOW. "" when it is not one script may send.
 * @param {HTMLFormElement} form
 * @param {HTMLElement | null} submitter
 * @returns {string}
 */
function routeFor(form, submitter) {
  return inplaceRoute(
    form.getAttribute("action") ?? "",
    submitter?.getAttribute("formaction"),
    urlBase(),
    JS_POSTS,
    SEARCH_NOW,
  );
}

/**
 * The tick boxes that belong to a form (inside it, or elsewhere with form=), ticked ones only.
 * @param {HTMLFormElement} form
 * @returns {HTMLInputElement[]}
 */
function tickedBoxes(form) {
  /** @type {HTMLInputElement[]} */
  const out = [];
  for (const el of Array.from(form.elements)) {
    if (el instanceof HTMLInputElement && el.type === "checkbox" && el.checked) {
      out.push(el);
    }
  }
  return out;
}

/**
 * Take a row off the list (hidden: 85-hidden-rows.css) and close its More menu, so Show again brings the row back with
 * the menu shut, and a menu nobody sees never holds back the live updates. C11-6: its tick goes too, for the same
 * reason, and the bar counts again.
 * @param {HTMLElement} row
 */
function takeOff(row) {
  for (const box of Array.from(row.querySelectorAll("input.rmr"))) {
    if (box instanceof HTMLInputElement && box.checked) {
      box.checked = false;
      box.dispatchEvent(new Event("change", { bubbles: true })); // quick-menus.mjs says it is shut
    }
  }
  row.hidden = true;
  for (const box of Array.from(row.querySelectorAll("input.bsel"))) {
    if (box instanceof HTMLInputElement && box.checked) {
      box.checked = false;
      box.form?.dispatchEvent(new Event(TICKS_CHANGED)); // quick-bulk.mjs
    }
  }
}

/**
 * After a bulk bar's answer, for the boxes that were ticked when it was pressed (sent): Hide selected takes their rows
 * off the list only when the server says it hid every one of them (its "hidden" count); both untick them.
 * @param {HTMLFormElement} form
 * @param {HTMLInputElement[]} sent
 * @param {boolean} hide
 * @param {unknown} hidden the server's count of rows hidden
 * @param {boolean} had whether the focus was in the bar (or nowhere) when it was pressed (focusAtPress)
 * @returns {boolean} false when the page can't tell which rows the server hid: nothing on the page changed
 */
function afterBulk(form, sent, hide, hidden, had) {
  if (hide) {
    const ids = sent.filter((b) => b.name === "id");
    if (
      !bulkHandled(
        ids.map((b) => b.value),
        hidden,
      )
    ) {
      return false;
    }
    /** @type {HTMLTableRowElement | null} */
    let lastRow = null;
    for (const box of ids) {
      const row = box.closest("tr, li");
      if (row instanceof HTMLElement) {
        takeOff(row);
        if (row instanceof HTMLTableRowElement && row.id.startsWith("r-fix-")) {
          lastRow = row;
        }
      }
    }
    // R18-04: the press's button hides with the bar once nothing is ticked: the focus goes on to the next row
    if (had && lastRow) {
      keysToNext(lastRow, form.closest("section"));
    }
  }
  for (const box of sent) {
    box.checked = false;
  }
  form.dispatchEvent(new Event(TICKS_CHANGED)); // quick-bulk.mjs counts the ticks again
  return true;
}

/**
 * The form's fields as pairs, every repeat kept, and the pressed button's own name and value (a file never: no
 * in-place form has one).
 * @param {HTMLFormElement} form
 * @param {HTMLElement | null} submitter
 * @returns {[string, string][]}
 */
function fieldsOf(form, submitter) {
  const by =
    submitter instanceof HTMLButtonElement || submitter instanceof HTMLInputElement
      ? { name: submitter.name, value: submitter.value }
      : null;
  // quick-table.mjs put the filter's words in the way back for a press that leaves the page; one that stays sends the
  // server's own, so its counts are for the headings on the page
  const back = form.elements.namedItem("back");
  const own = back instanceof HTMLInputElement ? back.dataset.oaBack : undefined;
  /** @type {[string, string][]} */
  const pairs = formPairs(new FormData(form), by);
  return pairs.map(([k, v]) => [k, k === "back" && own !== undefined ? own : v]);
}

/**
 * The fields an Undo may send: string values only, from the server's own answer.
 * @param {unknown} raw
 * @returns {Record<string, string> | null}
 */
function undoFields(raw) {
  if (!raw || typeof raw !== "object") {
    return null;
  }
  /** @type {Record<string, string>} */
  const out = {};
  for (const [k, v] of Object.entries(raw)) {
    if (typeof v !== "string") {
      return null;
    }
    out[k] = v;
  }
  return out;
}

/**
 * Read the server's JSON answer; a page or a proxy's error page is not one.
 * @param {Response} r
 * @returns {Promise<Answer>}
 */
export async function answerOf(r) {
  if (r.status === 401) {
    return { ok: false, error: statusWords(401, "") }; // the login has ended: the server's words are for a client
  }
  try {
    const a = /** @type {Answer} */ (await r.json());
    if (a && typeof a === "object") {
      return a;
    }
  } catch {
    // not JSON: said below
  }
  return { ok: false, error: `The page answered HTTP ${r.status}. Reload the page and press the button again.` };
}

/**
 * Send one in-place form and show the answer.
 * @param {HTMLFormElement} form
 * @param {string} route
 * @param {[string, string][]} fields
 * @param {HTMLElement | null} button
 * @param {HTMLInputElement[]} sent the tick boxes that were ticked when it was pressed
 * @param {boolean} [had] whether the focus was on the press's row or bar when it was pressed (focusAtPress)
 */
async function send(form, route, fields, button, sent, had = false) {
  form.dataset.busy = "1";
  button?.setAttribute("aria-busy", "true");
  /** @type {Answer} */
  let a;
  try {
    a = await answerOf(await postForm(route, fields));
  } catch (e) {
    a = { ok: false, error: pressWords(e) };
  } finally {
    delete form.dataset.busy;
    button?.removeAttribute("aria-busy");
    // quick-forms.mjs set its "Working…" right after the press (a timer of 0): wait for it, then give the button back
    setTimeout(() => clearBusy(form), 0);
  }
  if (route === UNSTAGE) {
    // in place, never the page load other staging presses on Changes ask for: the list keeps its place on screen
    if (!a.ok) {
      refuseUnstage(form, a.error);
      showToast(a.error ?? "That didn't work. Reload the page and try again.", { tone: "bad" });
      return;
    }
    afterUnstage(form, a);
    // the sidebar's count now. 1.1.3 (U5-03): the staged list is part of the pulse's state, so Changes, whose plan and
    // Apply… are for the old list, says "Updated: reload" at once and loads itself again when the toast has gone (no
    // press while several are unstaged in a row is lost to a reload)
    pollNow(false);
    showToast(a.message);
    return;
  }
  if (!a.ok) {
    showToast(a.error ?? "That didn't work. Reload the page and try again.", { tone: "bad" });
    return;
  }
  if (route === "/fix/ignore" || route === BULK_HIDE || route === "/jobs/run") {
    // 1.1.2 (R04-6): the sidebar's badge is asked for now; the page's own counts are written once the rows are off.
    // R2 S02-R2-16: after Run now, the pulse at once, so the job's row says "queued" (live-tasks.mjs markRows)
    pollNow(false);
  }
  if (stagesChange(route)) {
    // 1.1.2 (54): the sidebar's Changes to apply count now, and on Changes its staged list (the page loads itself
    // again once the toast is gone). Its typed fields go back as they came, so they don't hold that reload
    const onChanges = document.getElementById("staged") !== null;
    if (onChanges && route !== BULK_STAGE) {
      form.reset();
    }
    pollNow(onChanges);
  }
  const row = form.closest("tr");
  if ((route === BULK_HIDE || route === BULK_STAGE) && !afterBulk(form, sent, route === BULK_HIDE, a.hidden, had)) {
    if (route === BULK_HIDE) {
      writeCounts(a.counts);
    }
    showToast(a.message, { action: { label: "Show the list again", run: () => location.reload() } });
    return;
  }
  if (route === SETUP_HIDE) {
    const banner = form.closest(".nsrow, section");
    if (banner instanceof HTMLElement) {
      banner.hidden = true;
    }
  }
  if (route === "/fix/ignore" && row) {
    takeOff(row); // hidden, or shown again from the Hidden list: either way it leaves this list
    if (had) {
      keysToNext(row, row.closest("section")); // R2 S05-03: a mouse press too (had is read at the press)
    }
  }
  if (route === "/fix/ignore" || route === BULK_HIDE) {
    // 1.1.2 (R04-6): the section's heading, its chip, the tabs and the lead say the new counts (the server's, as
    // text), after the rows are off the list so "Select all N" counts the rows left on show
    writeCounts(a.counts);
  }
  if (route === "/fix/ignore" && !row && button instanceof HTMLButtonElement) {
    button.dataset.oaDone = "1"; // clearBusy (queued above) leaves it off: a second press would hide it again
    button.disabled = true;
  }
  const undo = a.undo && typeof a.undo === "object" ? a.undo : null;
  // 1.3.0: Hide selected's Undo brings every row it took off back
  const rows = route === BULK_HIDE ? sent.map((b) => b.closest("tr")) : [row];
  const uPath = undo && typeof undo.path === "string" ? undo.path : "";
  const uFields = undo ? undoFields(undo.fields) : null;
  if (uPath && uFields && JS_POSTS.includes(uPath)) {
    showToast(a.message, {
      action: {
        label: typeof undo?.label === "string" ? undo.label : "Undo",
        run: () => {
          void undoNow(uPath, uFields, rows);
        },
      },
      link: a.link ?? undefined,
    });
    return;
  }
  if (RANK_ROUTES.includes(route)) {
    // round 2 (S04-R2-02): the staged count and the moved row's score from the answer, as text; the order itself
    // shows after a reload, and the toast says so
    writeRankAnswer(a);
    const words = typeof a.message === "string" ? a.message : "";
    showToast(`${words} The ladder below still shows the old order:`.trim(), {
      action: { label: "Show the new order", run: () => location.reload() },
    });
    return;
  }
  const wait = a.wait && typeof a.wait.tok === "string" ? a.wait : null;
  const t = showToast(a.message, { link: a.link ?? undefined, keep: wait !== null });
  if (wait) {
    // 1.2.9 (X8-3): it stays until the result is in, then says it
    followResult(wait.tok, (ok) => {
      t.remove();
      showToast(ok === null ? wait.gone : ok ? wait.done : wait.bad, {
        tone: ok ? "ok" : "bad",
        link: ok === null ? { href: "/activity", label: "Activity log" } : (a.link ?? undefined),
      });
    });
  }
}

/**
 * Unstage in place for a page whose own script handles its forms (the Ladder's staged list): send this Unstage form
 * (its action must be UNSTAGE) and, once the server has said it is done, take its row off and write the counts, as on
 * Changes. A refusal (the staged list changed) shows on the row. Sends only what the form holds, once.
 * @param {HTMLFormElement} form
 * @param {HTMLElement | null} [button] the button pressed
 * @returns {Promise<void>}
 */
export async function unstageInPlace(form, button = null) {
  const route = routeFor(form, button);
  if (route !== UNSTAGE || form.dataset.busy) {
    return;
  }
  await send(form, UNSTAGE, fieldsOf(form, button), button, [], false);
}

/**
 * A count the server sent, as a whole number 0 or more; null for anything else.
 * @param {unknown} v
 * @returns {number | null}
 */
function countOf(v) {
  return typeof v === "number" && Number.isInteger(v) && v >= 0 ? v : null;
}

/**
 * The server's refusal of an Unstage (the staged list changed in another tab), said on the row itself, as text.
 * @param {HTMLFormElement} form
 * @param {unknown} words
 */
function refuseUnstage(form, words) {
  const row = form.closest("li");
  if (!(row instanceof HTMLElement)) {
    return;
  }
  let el = row.querySelector("span.unref");
  if (!el) {
    el = document.createElement("span");
    el.className = "bad unref";
    el.setAttribute("role", "status");
    row.appendChild(el);
  }
  setText(el, typeof words === "string" && words ? words : "That didn't work. Reload the page and try again.");
}

/**
 * After the server unstaged one change: its row leaves the list (the scroll stays where it was), every Unstage form
 * after it on the page moves up (the server's list moved the same way; each form's digest still names its
 * own change, so a page that was out of step is refused, never a different change unstaged), and the staged counts
 * (the step's heading, the step strip, the staged notes, the Ladder's badge) say what is left, as text.
 * @param {HTMLFormElement} form
 * @param {Answer & {unstaged?: unknown, with?: unknown, staged?: unknown}} a
 */
export function afterUnstage(form, a) {
  const first = countOf(a.unstaged);
  // 1.1.3: the other ranks of the same Ladder move went with it (one row on the page, several in the list)
  const others = Array.isArray(a.with) ? a.with.flatMap((x) => countOf(x) ?? []) : [];
  const gone = first === null ? [] : [first, ...others];
  const left = countOf(a.staged);
  const row = form.closest("li");
  const list = row?.parentElement ?? null;
  const y = window.scrollY;
  // the focus goes on to the next row's Unstage (or the one before it), else the step's heading
  const near = row?.nextElementSibling ?? row?.previousElementSibling ?? null;
  const nextBtn = near?.querySelector("button");
  row?.remove();
  if (gone.length) {
    for (const f of Array.from(document.querySelectorAll("form"))) {
      if (!(f.getAttribute("action") ?? "").endsWith(UNSTAGE)) {
        continue;
      }
      const box = f.querySelector("input[name=index]");
      const i = box instanceof HTMLInputElement ? Number(box.value) : NaN;
      if (box instanceof HTMLInputElement && Number.isInteger(i)) {
        box.value = String(indexAfter(i, gone));
      }
    }
  }
  if (list instanceof HTMLElement && !list.querySelector("li")) {
    list.hidden = true; // its small heading (Format choices, a library's name) goes with it
    const head = list.previousElementSibling;
    if (head instanceof HTMLElement && (head.matches("p.stagedsub") || head.tagName === "H3")) {
      head.hidden = true;
    }
  }
  if (left !== null) {
    writeStagedCount(left);
  }
  window.scrollTo(window.scrollX, y);
  if (nextBtn instanceof HTMLElement) {
    nextBtn.focus({ preventScroll: true });
  } else {
    const h = document.querySelector("#staged h2, aside.lstagedp h2");
    if (h instanceof HTMLElement) {
      if (!h.hasAttribute("tabindex")) {
        h.tabIndex = -1;
      }
      h.focus({ preventScroll: true });
    }
  }
}

/**
 * 1.1.3 (RANKS-8): the plan on the page holds the change just unstaged, so its Apply… goes at once (the server refuses
 * that plan too), and the step strip says what Apply waits for. The page loads itself again with the new plan.
 */
function holdApply() {
  const forms = Array.from(document.querySelectorAll("form.applyform"));
  if (!forms.length) {
    return; // no Apply on the page: its words are already about something else
  }
  for (const h of Array.from(document.querySelectorAll("h2.answer"))) {
    setText(h, "Plan is out of date: a change was unstaged after it.");
    h.className = "answer warn";
  }
  for (const s of Array.from(document.querySelectorAll("div.stepstrip a[href='#plan'] span.mut"))) {
    setText(s, "out of date");
  }
  for (const f of forms) {
    const p = document.createElement("p");
    p.className = "mut";
    setText(p, "Apply waits for a new plan.");
    f.replaceWith(p);
  }
  for (const s of Array.from(document.querySelectorAll("div.stepstrip a[href='#apply'] span.mut"))) {
    setText(s, "waits for a new plan");
  }
}

/**
 * The staged count written where the page shows it: Changes' step heading "(n)" and its step strip, the staged notes
 * (.stgn) and the Ladder's badge. With nothing left on Changes, the list's own lines go and the step says so.
 * @param {number} n
 */
function writeStagedCount(n) {
  const words = `${n.toLocaleString("en-US")} ${n === 1 ? "change" : "changes"}`;
  const step = document.getElementById("staged");
  const c = step?.querySelector("h2 > span.mut");
  if (c instanceof HTMLElement) {
    setText(c, `(${n.toLocaleString("en-US")})`);
    c.hidden = n === 0;
  }
  for (const a of Array.from(document.querySelectorAll("div.stepstrip a[href='#staged'] span.mut"))) {
    setText(a, n ? n.toLocaleString("en-US") : "none");
  }
  holdApply();
  for (const el of Array.from(document.querySelectorAll("section.note .stgn"))) {
    setText(el, words);
  }
  for (const el of Array.from(document.querySelectorAll("aside.lstagedp h2 .lbadge"))) {
    setText(el, n.toLocaleString("en-US"));
  }
  if (n === 0 && step) {
    for (const el of Array.from(step.querySelectorAll("ul.staged, p.stagedsub"))) {
      if (el instanceof HTMLElement) {
        el.hidden = true;
      }
    }
    for (const f of Array.from(step.querySelectorAll("form"))) {
      if ((f.getAttribute("action") ?? "").endsWith("/changes/discard")) {
        f.hidden = true; // nothing left to discard
      }
    }
    if (!step.querySelector("p.unnone")) {
      const p = document.createElement("p");
      p.className = "mut emptyl unnone";
      setText(p, "Nothing staged now. Add a change below, or stage one from another page.");
      const h = step.querySelector("h2");
      h?.after(p);
    }
  }
}

/**
 * Round 2 (S04-R2-02): an in-place Up, Down or Place's answer written where the page shows it, as text only: the
 * staged count (Organize's staged note, the Ladder's Staged badge) and the moved row's score cell ("3,200 → 2,700
 * staged"). Anything odd is left as it was.
 * @param {Answer & {staged?: unknown, row?: unknown, score?: unknown}} a
 */
function writeRankAnswer(a) {
  if (typeof a.staged === "number" && a.staged >= 0) {
    const n = a.staged;
    for (const el of Array.from(document.querySelectorAll("section.note .stgn"))) {
      setText(el, `${n.toLocaleString("en-US")} ${n === 1 ? "change" : "changes"}`);
    }
    for (const el of Array.from(document.querySelectorAll("aside.lstagedp h2 .lbadge"))) {
      setText(el, n.toLocaleString("en-US"));
    }
  }
  const id = typeof a.row === "string" && /^(?:or|pr|lr)-[a-z0-9_-]{1,60}$/.test(a.row) ? a.row : "";
  const row = id ? document.getElementById(id) : null;
  const cell = row?.querySelector("td.osc .v") ?? row?.querySelector("td.osc"); // the page shell may wrap it in .v
  if (cell && typeof a.score === "string" && a.score.length < 80) {
    setText(cell, a.score);
  }
}

/**
 * R04-6: a To fix count from the server's answer, written as text where the page shows it: the section's heading
 * ("(16 to do, 1 resolved since the scan)"), its chip and each tab's number. R2 S05-02: the tab's lead sentence, each
 * tab's " of N" under a filter and the section's "Select all N" too; a section with nothing left says so and its chip
 * leaves the index. Anything odd is left as it was.
 * @param {unknown} raw
 */
function writeCounts(raw) {
  if (!raw || typeof raw !== "object") {
    return;
  }
  const c = /** @type {{area?: unknown, head?: unknown, chip?: unknown, chipw?: unknown, tabs?: unknown,
   *   lead?: unknown, all?: unknown, bsall?: unknown}} */ (raw);
  const area = typeof c.area === "string" && /^[a-z-]{1,40}$/.test(c.area) ? c.area : "";
  const sec = area ? document.getElementById(area) : null;
  if (sec && typeof c.head === "string") {
    const span = sec.querySelector("summary h2 > span.mut");
    if (span) {
      setText(span, `(${c.head})`);
    }
  }
  // a list that needs nothing from you has words for its count ("483 not counted")
  const chip =
    typeof c.chip === "number"
      ? c.chip.toLocaleString("en-US")
      : typeof c.chipw === "string" && /^[\d,]+ not counted$/.test(c.chipw)
        ? c.chipw
        : "";
  if (area && chip) {
    for (const a of Array.from(document.querySelectorAll("div.sidx a.sp"))) {
      const href = a.getAttribute("href") || "";
      const el = a.querySelector(".c");
      if (el && (href.endsWith(`#${area}`) || href.split("#")[0].split(/[?&]/).includes(`area=${area}`))) {
        setText(el, chip);
        if (a instanceof HTMLElement && c.bsall === 0 && c.chip === 0 && !a.hasAttribute("aria-current")) {
          a.hidden = true; // nothing left in the section: its chip leaves the index (the heading says so)
        } else if (a instanceof HTMLElement && c.chip) {
          a.hidden = false; // an Undo brought a row back: so does its chip
        }
      }
    }
  }
  writeTabs(c.tabs, "span.c", "");
  writeTabs(c.all, "span.c + span.mut", " of ");
  if (typeof c.lead === "string") {
    const lead = document.querySelector("div.fxtools p.pans .fxln") ?? document.querySelector("div.fxtools p.pans > b");
    if (lead) {
      setText(lead, c.lead);
      const p = lead.closest("p");
      if (p instanceof HTMLElement) {
        p.hidden = c.lead === ""; // nothing left on the tab: no count to say
      }
    }
  }
  if (sec && typeof c.bsall === "number") {
    // "Select all N in this section" counts the boxes it ticks: the rows still on show, never more than the server's
    const form = sec.querySelector("form.bulk");
    const boxes =
      form instanceof HTMLFormElement
        ? Array.from(form.elements).filter(
            (b) =>
              b instanceof HTMLInputElement &&
              b.classList.contains("bsel") &&
              !b.closest("tr[hidden], li[hidden], tr.qk-off"),
          ).length
        : 0;
    const n = Math.min(c.bsall, boxes);
    for (const a of Array.from(sec.querySelectorAll("span.bsall a[href]"))) {
      const was = a.textContent || "";
      if (/^Select all /.test(was)) {
        setText(
          a,
          was.replace(/^Select all (?:[\d,]+ )?/, n > 1 ? `Select all ${n.toLocaleString("en-US")} ` : "Select all "),
        );
      }
    }
  }
}

/**
 * Each tab's number from the server's {tab: n}, written into the tab link's el (its count, or its " of N").
 * @param {unknown} raw
 * @param {string} sel
 * @param {string} before
 */
function writeTabs(raw, sel, before) {
  if (!raw || typeof raw !== "object") {
    return;
  }
  const tabs = /** @type {Record<string, unknown>} */ (raw);
  for (const a of Array.from(document.querySelectorAll("div.tabs a[href]"))) {
    const m = /[?&]tab=([a-z]{1,20})(?:&|#|$)/.exec(a.getAttribute("href") || "");
    const n = m ? tabs[m[1]] : undefined;
    const el = a.querySelector(sel);
    if (el && typeof n === "number" && (!before || (el.textContent || "").startsWith(before))) {
      setText(el, `${before}${n.toLocaleString("en-US")}`);
    }
  }
}

/**
 * The keys' ring (power-keys.mjs, tr.kfocus) and the focus on this row, and on no other.
 * @param {HTMLTableRowElement} row
 */
function ringRow(row) {
  for (const r of document.querySelectorAll("tr.kfocus")) {
    r.classList.remove("kfocus");
  }
  row.classList.add("kfocus");
  if (!row.hasAttribute("tabindex")) {
    row.tabIndex = -1;
  }
  row.focus({ preventScroll: true });
}

/**
 * The keys' row (power-keys.mjs, tr.kfocus) and the focus move on to the next To fix row still on the list, so j, o
 * and h go on from there, never from a row the press took off. With none left in its section, the focus goes to the
 * section's heading (R18-04).
 * @param {HTMLTableRowElement} row
 * @param {Element | null} [section]
 */
function keysToNext(row, section = null) {
  row.classList.remove("kfocus");
  let next = row.nextElementSibling;
  while (next && !(next instanceof HTMLTableRowElement && next.id.startsWith("r-fix-") && onList(next))) {
    next = next.nextElementSibling;
  }
  if (next instanceof HTMLTableRowElement) {
    ringRow(next);
    return;
  }
  const head = section?.querySelector("summary");
  if (head instanceof HTMLElement) {
    head.focus({ preventScroll: true });
  }
}

/**
 * The toast's Undo: the server's own undo form (Show again), sent once.
 * @param {string} path
 * @param {Record<string, string>} fields
 * @param {(HTMLElement | null)[]} rows
 */
async function undoNow(path, fields, rows) {
  const at = document.activeElement; // where the message gave the focus back to
  /** @type {Answer} */
  let a;
  try {
    a = await answerOf(await postForm(path, fields));
  } catch (e) {
    a = { ok: false, error: pressWords(e) };
  }
  if (!a.ok) {
    showToast(a.error ?? "Undo didn't work. Reload the page and use Show again.", { tone: "bad" });
    return;
  }
  writeCounts(a.counts); // C11-1: the headings, tabs and chips count the row again
  pollNow(false); // and so does the sidebar
  for (const r of rows.slice(1)) {
    if (r) {
      r.hidden = false;
    }
  }
  const row = rows[0] ?? null;
  if (row) {
    row.hidden = false;
    if (
      row instanceof HTMLTableRowElement &&
      document.activeElement === at &&
      !at?.matches("input, select, textarea")
    ) {
      // U5-2: the focus goes to the row that came back, unless the owner has moved on since
      ringRow(row);
      row.scrollIntoView({ block: "nearest" });
    }
  }
  showToast(a.message);
}

/**
 * Whether this browser says which button was pressed (SubmitEvent.submitter, Safari 15.4 and later). Without it a
 * press can't be told from another button's of the same form: every form then posts as a page, as with script off.
 * @returns {boolean}
 */
function knowsSubmitter() {
  return typeof SubmitEvent !== "undefined" && "submitter" in SubmitEvent.prototype;
}

/** @param {SubmitEvent} ev */
function onSubmit(ev) {
  const form = ev.target;
  if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-inplace") || ev.defaultPrevented) {
    return;
  }
  if (!knowsSubmitter()) {
    return; // the form posts as a page
  }
  const submitter = ev.submitter instanceof HTMLElement ? ev.submitter : null;
  const route = routeFor(form, submitter);
  if (!route || (form.getAttribute("method") ?? "").toLowerCase() !== "post") {
    return; // not one script may send: the form posts as usual
  }
  ev.preventDefault();
  if (form.dataset.busy) {
    return; // pressed again while the first press is on its way
  }
  untickHidden(form); // a row the filter or an earlier press took off the list is never sent
  const sent = tickedBoxes(form);
  void send(form, route, fieldsOf(form, submitter), submitter, sent, focusAtPress(form, submitter));
}

/**
 * R2 S05-03: whether the focus goes on to the next row after the press, read at the press itself: quick-forms.mjs
 * disables the pressed button a moment later, which drops the focus to the page before the answer comes. A press of a
 * row's own button (the mouse's too), or one made while the row has the keys' ring; for a bar, a press from the bar
 * or with the focus nowhere.
 * @param {HTMLFormElement} form
 * @param {HTMLElement | null} submitter
 * @returns {boolean}
 */
function focusAtPress(form, submitter) {
  const now = document.activeElement;
  const row = form.closest("tr");
  if (row) {
    return row.contains(now) || row.classList.contains("kfocus") || (submitter !== null && row.contains(submitter));
  }
  return form.contains(now) || now === document.body || now === null;
}

if (typeof document !== "undefined") {
  document.addEventListener("submit", onSubmit);
}
