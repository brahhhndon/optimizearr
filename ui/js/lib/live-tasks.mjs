// @ts-check
// Live updates (1.1.0, PR 6): Tasks' "Running and queued" kept current from pulse (its rows are service.py
// run_queue_rows, the ones the page drew), and a slow button's Working… page, which shows how long it has waited and
// opens the result as soon as pulse says it is in. Starting a job is still the form a person submits.

import { setText } from "./dom.mjs";
import { pageHref } from "./live-nav.mjs";
import { isLost, onPulse } from "./live-pulse.mjs";

/** @import { Pulse, QueueRow } from "./live-pulse.mjs" */

/** service.py BATCH_PILLS: a row's state as a pill's color. */
const PILLS = Object.freeze({
  waiting: "p-mut",
  running: "p-run",
  done: "p-ok",
  failed: "p-bad",
  findings: "p-warn",
  "needs setup": "p-find",
  "not run": "p-mut",
});

/**
 * A run time as service.py fmt_secs writes it: 45s, 2m 14s, 1h 3m.
 * @param {number} sec
 * @returns {string}
 */
export function fmtSecs(sec) {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) {
    return `${s}s`;
  }
  if (s < 3600) {
    return `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
  }
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

/**
 * A row's time words: the running one counts up from the server's "age" (its seconds so far when the pulse was made),
 * by the time since that pulse came in. Only this browser's own clock is read against itself, never against the
 * server's (a phone a few minutes off would show a wrong time). The rest as sent.
 * @param {QueueRow} r
 * @param {number} sinceS seconds since the pulse that sent r came in
 * @returns {string}
 */
export function rowTime(r, sinceS) {
  if (r.state === "running" && r.since && typeof r.age === "number") {
    return `since ${r.since}, ${fmtSecs(r.age + Math.max(0, sinceS))} so far`;
  }
  return r.time;
}

/**
 * @param {string} tag
 * @param {string} cls
 * @param {unknown} [text]
 */
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) {
    e.className = cls;
  }
  if (text !== undefined) {
    setText(e, text);
  }
  return e;
}

/**
 * The table run_queue_html draws, from the same rows.
 * @param {QueueRow[]} rows
 * @returns {HTMLElement}
 */
function queueTable(rows) {
  const now = Date.now() / 1000 - gotAt;
  const hasP = rows.some((r) => r.pos);
  const hasSrc = rows.some((r) => r.src);
  const hasT = rows.some((r) => rowTime(r, now));
  const table = el("table", "rq");
  const head = el("tr", "");
  if (hasP) {
    head.append(el("th", "num", "place"));
  }
  head.append(el("th", "", "job"), el("th", "", "state"));
  if (hasSrc) {
    head.append(el("th", "", "started by"));
  }
  if (hasT) {
    head.append(el("th", "", "time"));
  }
  table.append(head);
  for (const r of rows) {
    const tr = el("tr", "");
    if (hasP) {
      tr.append(el("td", "num", r.pos));
    }
    const job = el("td", "");
    const a = /** @type {HTMLAnchorElement} */ (el("a", "", r.label));
    a.href = `#job-${r.job}`;
    job.append(a);
    if (r.chip) {
      job.append(" ", el("span", "pill p-mut rbchip", "from Run all"));
    }
    const st = el("td", "");
    st.append(el("span", `pill ${PILLS[/** @type {keyof typeof PILLS} */ (r.state)] ?? "p-mut"}`, r.state));
    if (r.log) {
      const log = /** @type {HTMLAnchorElement} */ (el("a", "", "log"));
      log.href = pageHref(`/system/logs?job=${encodeURIComponent(r.job)}`);
      st.append(" ", log);
    }
    tr.append(job, st);
    if (hasSrc) {
      tr.append(el("td", "mut nw", r.src));
    }
    if (hasT) {
      const t = el("td", "mut nw", rowTime(r, now));
      if (r.state === "running") {
        t.dataset.liveTime = "1";
      }
      tr.append(t);
    }
    table.append(tr);
  }
  return table;
}

let shown = "";
/** @type {QueueRow|null} */
let running = null;
/** when the last pulse came in (this browser's clock, seconds) */
let gotAt = 0;

/**
 * R2 S02-R2-16: a job queued or running shows it on its own Tasks row at once (a pill in its first cell, from the
 * pulse), not only after the page reloads; a row whose job has left the queue loses that pill.
 * @param {QueueRow[]} queue
 */
export function markRows(queue) {
  /** @type {Map<string, string>} */
  const now = new Map();
  for (const r of queue) {
    if (/^[A-Za-z0-9_-]{1,64}$/.test(String(r.job)) && (r.state === "waiting" || r.state === "running")) {
      now.set(`job-${r.job}`, r.state === "running" ? "running" : "queued");
    }
  }
  for (const pill of Array.from(document.querySelectorAll("tr[id^='job-'] span.lq"))) {
    if (!now.has(pill.closest("tr")?.id ?? "")) {
      pill.remove();
    }
  }
  for (const [id, word] of now) {
    const row = document.getElementById(id);
    const cell = row instanceof HTMLTableRowElement ? row.cells[0] : null;
    if (!cell) {
      continue;
    }
    const pill = cell.querySelector("span.lq") ?? el("span", "", "");
    pill.className = `pill lq ${word === "running" ? "p-run" : "p-mut"}`;
    setText(pill, word);
    if (!pill.parentElement) {
      cell.append(" ", pill);
    }
  }
}

/** @param {Pulse} p */
function drawQueue(p) {
  markRows(p.queue);
  const sec = document.getElementById("run-queue");
  const h2 = sec?.querySelector(":scope > h2");
  const foot = sec?.lastElementChild;
  if (!sec || !h2 || !foot || foot === h2) {
    return;
  }
  running = p.queue.find((r) => r.state === "running") ?? null;
  gotAt = Date.now() / 1000;
  const key = JSON.stringify([
    p.queue.map((r) => ({ ...r, time: r.state === "running" ? "" : r.time, age: null })),
    p.batch,
  ]);
  if (key === shown) {
    tick();
    return;
  }
  shown = key;
  while (h2.nextElementSibling && h2.nextElementSibling !== foot) {
    h2.nextElementSibling.remove();
  }
  const parts = [];
  if (p.batch && p.batch.length === 2) {
    const head = el("p", "rbhead");
    head.append(el("b", "", "Last Run all:"), ` ${p.batch[0]}`);
    parts.push(head, el("p", "mut", p.batch[1]));
  }
  parts.push(p.queue.length ? queueTable(p.queue) : el("p", "mut", "Nothing running or queued."));
  h2.after(...parts);
}

/** The running row's "so far" counts on between pulses. */
function tick() {
  const cell = document.querySelector("#run-queue td[data-live-time]");
  if (cell && running && !isLost()) {
    setText(cell, rowTime(running, Date.now() / 1000 - gotAt));
  }
}

/**
 * The Working… page: how long it has waited, and the result's page once it is in. The count stops when the result is
 * in, so a slow reload keeps "Done: opening the result…".
 * @param {(fn: (p: Pulse) => void) => unknown} [listen] the pulse to follow (live-pulse.mjs; a test passes its own)
 */
export function workingPage(listen = onPulse) {
  const mark = document.getElementById("act-wait");
  if (!mark) {
    return;
  }
  const loaded = Date.now() / 1000;
  const age = Number.parseInt(mark.dataset.age ?? "0", 10) || 0;
  // not a live region: the count isn't read out every second ("Working…" above already says what is happening)
  const note = el("p", "live-note");
  mark.closest("section")?.querySelector(".dlg-b")?.append(note);
  const count = () => setText(note, `Still working: ${fmtSecs(age + Date.now() / 1000 - loaded)} so far.`);
  count();
  const ticker = setInterval(count, 1000);
  let opening = false;
  listen((p) => {
    // the result is in (or gone): this same address shows it, as the page's own refresh would
    if (!opening && (p.act === null || p.act?.done)) {
      opening = true;
      clearInterval(ticker);
      setText(note, "Done: opening the result…");
      location.reload();
    }
  });
}

/**
 * Tasks opens on Needs a look (1.1.2): a link to a job whose row sits in a closed fold ("N more jobs on, nothing to
 * look at", the off jobs) opens that fold and shows the row. Only a fold on this page is opened: nothing is sent.
 * @param {string} hash the address's #fragment
 */
export function openRowFold(hash) {
  if (!/^#job-[A-Za-z0-9_-]{1,64}$/.test(hash)) {
    return;
  }
  const row = document.getElementById(hash.slice(1));
  const fold = row?.closest("details");
  if (row && fold && !fold.open) {
    fold.open = true;
    row.scrollIntoView();
  }
}

if (typeof document !== "undefined") {
  openRowFold(location.hash);
  window.addEventListener("hashchange", () => openRowFold(location.hash));
  onPulse(drawQueue);
  if (document.getElementById("run-queue")) {
    setInterval(tick, 1000);
  }
  workingPage();
}
