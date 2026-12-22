// @ts-check
// Live updates (1.1.0, PR 6): the sidebar's badges, the menu's To fix count, the sidebar foot and the header's
// running pill, drawn again from each new pulse (live-pulse.mjs). The server sends each one as data, made by the same
// functions that draw them in the page (service.py nav_badge_spec, nav_group_spec, menu_fix_spec, nav_foot_rows,
// running_spec); this module builds the same elements with textContent. It touches only the badges, never a link
// a person follows.

import { setText, showText } from "./dom.mjs";
import { onPulse } from "./live-pulse.mjs";
import { urlBase } from "./net.mjs";

/** @import { Badge, Pulse, QueueRow } from "./live-pulse.mjs" */

/** A link the server sent: one of the page's own paths (a fixed list in service.py). */
const HREF_RX = /^\/(?![/\\])[A-Za-z0-9/?=&#._-]{0,120}$/;

/**
 * A server path as this install's address (under service.url_base when it has one).
 * @param {string} h
 * @returns {string}
 */
export function pageHref(h) {
  return HREF_RX.test(h) ? urlBase() + h : `${urlBase()}/`;
}

/**
 * An element with a class and text.
 * @param {string} tag
 * @param {string} cls
 * @param {unknown} [text]
 * @returns {HTMLElement}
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
 * A number to see and its words for a screen reader, as nav_badge_html draws it.
 * @param {Badge} b
 * @returns {HTMLElement}
 */
export function badgeEl(b) {
  if (b.split) {
    const [broken, more] = b.split;
    const both = Boolean(broken && more);
    const wrap = el("span", "nsp");
    wrap.title = b.w ?? "";
    const pills = el("span", "nspi");
    pills.setAttribute("aria-hidden", "true");
    if (broken) {
      const p = el("span", "n bad", broken);
      if (both) {
        p.title = `${broken} broken now`;
      }
      pills.append(p);
    }
    if (more) {
      const p = el("span", "n warn", both ? `+${more} more` : more);
      if (both) {
        p.title = more === 1 ? "1 more problem" : `${more} more problems`;
      }
      pills.append(p);
    }
    wrap.append(pills, el("span", "sr", b.w ?? ""));
    return wrap;
  }
  if (b.ring) {
    const [done, of] = b.ring;
    const wrap = el("span", "n mut");
    wrap.title = `${done} of ${of} setup steps done`;
    const ring = el("span", "ring");
    ring.style.setProperty("--p", String(of ? Math.round((done / of) * 100) : 0));
    ring.setAttribute("aria-hidden", "true");
    wrap.append(ring, document.createTextNode(`${done}/${of}`));
    return wrap;
  }
  const wrap = el("span", `n ${b.c ?? ""}`);
  wrap.title = b.w ?? "";
  if (b.pg) {
    // a closed section's number from one page names that page ("Apps 11"), as nav_badge_html does
    const pg = el("span", "gpn", `${b.pg} `);
    pg.setAttribute("aria-hidden", "true");
    wrap.append(pg);
  }
  const num = el("span", "", b.n ?? 0);
  num.setAttribute("aria-hidden", "true");
  wrap.append(num, el("span", "sr", b.w ?? ""));
  return wrap;
}

/**
 * Take an element's badge out (the number and the space before it) and put the new one in, before the "off" word.
 * @param {Element} host a sidebar link or a section's summary
 * @param {Badge|null|undefined} b
 */
function setBadge(host, b) {
  for (const old of host.querySelectorAll(":scope > span.n, :scope > span.nsp")) {
    // the space before the badge (the end of the link's own words, or a node of its own)
    const sp = old.previousSibling;
    const t = sp && sp.nodeType === Node.TEXT_NODE ? (sp.textContent ?? "") : "";
    if (sp && t.endsWith(" ")) {
      if (t === " ") {
        sp.remove();
      } else {
        sp.textContent = t.slice(0, -1);
      }
    }
    old.remove();
  }
  if (!b) {
    return;
  }
  const off = host.querySelector(":scope > span.offw");
  const at = off?.previousSibling?.nodeType === Node.TEXT_NODE ? off.previousSibling : off;
  host.insertBefore(document.createTextNode(" "), at ?? null);
  host.insertBefore(badgeEl(b), at ?? null);
}

/**
 * A bar item's badge (the phone's bottom bar, the tablet's rail), as nav_bar_badge_html draws it: the number to see
 * with its words on hover, and a link named with them ("Changes: 2 changes staged, not applied yet").
 * @param {Element} host a bar link or More's label
 * @param {Badge|null|undefined} b
 */
function setBarBadge(host, b) {
  for (const old of host.querySelectorAll(":scope > span.n")) {
    const sp = old.previousSibling;
    if (sp && sp.nodeType === Node.TEXT_NODE && sp.textContent === " ") {
      sp.remove();
    }
    old.remove();
  }
  const word = host.querySelector(":scope > span.pl")?.textContent ?? "";
  if (!b || b.n === undefined) {
    if (host.tagName === "A") {
      host.removeAttribute("aria-label");
    }
    return;
  }
  const n = el("span", `n ${b.c ?? ""}`, b.n.toLocaleString("en-US"));
  n.title = b.w ?? "";
  n.setAttribute("aria-hidden", "true");
  host.append(document.createTextNode(" "), n);
  if (host.tagName === "A") {
    host.setAttribute("aria-label", `${word}: ${b.w ?? ""}`);
  }
}

/**
 * The path a sidebar link stands for: its address without url_base, query or fragment.
 * @param {HTMLAnchorElement} a
 * @returns {string}
 */
function linkPath(a) {
  const base = urlBase();
  const p = a.pathname;
  return base && p.startsWith(base) ? p.slice(base.length) || "/" : p;
}

/** @type {Record<string, string>} */
const drawn = {};

/**
 * Run draw only when its part of the pulse changed since it was last drawn.
 * @param {string} key
 * @param {unknown} value
 * @param {() => void} draw
 */
function once(key, value, draw) {
  const s = JSON.stringify(value ?? null);
  if (drawn[key] !== s) {
    drawn[key] = s;
    draw();
  }
}

/** @param {Pulse} p */
function drawNav(p) {
  const nav = document.querySelector('nav[aria-label="Main"]');
  if (!nav) {
    return;
  }
  once("links", p.nav.links, () => {
    for (const a of nav.querySelectorAll(".links a")) {
      const path = linkPath(/** @type {HTMLAnchorElement} */ (a));
      if (path !== "/settings") {
        setBadge(a, p.nav.links[path]);
      }
    }
  });
  once("groups", p.nav.groups, () => {
    const groups = nav.querySelectorAll(".links details.grp > summary");
    p.nav.groups.forEach((g, i) => {
      const s = groups[i];
      if (s) {
        setBadge(s, g);
      }
    });
  });
  // 1.1.2 (decision 14): the phone's bottom bar and the tablet's icon rail: To fix says the menu's one number, the
  // others their sidebar badge, More the menu's sections added up (nav_bar_spec, nav_more_spec)
  once("pbar", [p.nav.links, p.nav.mfix, p.nav.more], () => {
    for (const a of nav.querySelectorAll(".pbar > a.pb")) {
      const path = linkPath(/** @type {HTMLAnchorElement} */ (a));
      const b = path === "/fix" ? p.nav.mfix : p.nav.links[path];
      setBarBadge(a, b && b.n !== undefined ? b : null);
    }
    const more = nav.querySelector(".pbar > label.pmore");
    if (more) {
      setBarBadge(more, p.nav.more ?? null);
    }
  });
  once("mfix", p.nav.mfix, () => {
    nav.querySelector(":scope > a.mfix")?.remove();
    const m = p.nav.mfix;
    if (m) {
      const a = /** @type {HTMLAnchorElement} */ (el("a", `mfix ${m.c}`));
      a.href = pageHref("/fix");
      a.title = m.w;
      const n = el("span", "", m.n.toLocaleString("en-US"));
      n.setAttribute("aria-hidden", "true");
      a.append(n, el("span", "sr", m.w));
      nav.querySelector(":scope > a.brand")?.after(a);
    }
  });
  once("foot", p.foot, () => {
    nav.querySelector(":scope > .nfoot")?.remove();
    if (!p.foot.length) {
      return;
    }
    const foot = el("div", "nfoot");
    foot.setAttribute("role", "group");
    foot.setAttribute("aria-label", "At a glance");
    for (const r of p.foot) {
      const a = /** @type {HTMLAnchorElement} */ (el("a", r.ron ? "ron" : ""));
      a.href = pageHref(r.h);
      const dot = el("i", `dot ${r.d}`);
      dot.setAttribute("aria-hidden", "true");
      a.append(dot, document.createTextNode(showText(r.t)));
      foot.append(a);
    }
    nav.append(foot);
  });
}

/**
 * Where the running pill (and its bar) go in the header: before the held pill when it shows, else before div.hl, so
 * the order is the server's (nav_fill): runbar, runpill, heldpill, div.hl (the CSS a.runpill+a.heldpill needs it).
 * @param {ParentNode} head
 * @returns {Element | null}
 */
export function runPillAt(head) {
  return head.querySelector(":scope > .heldpill") ?? head.querySelector(":scope > div.hl");
}

/**
 * 1.1.2 (R03-06): what the running pill adds to its words from pulse's queue (the same rows Tasks shows): the running
 * job's seconds so far when the pulse was made (null when the job isn't the queue's running row) and how many wait.
 * @param {string} job the pill's job (running_spec's "j"; "" for the upgrade search)
 * @param {QueueRow[]} queue
 * @returns {{ age: number | null, waiting: number }}
 */
export function runExtra(job, queue) {
  const rows = Array.isArray(queue) ? queue : [];
  const run = job ? rows.find((r) => r.state === "running" && r.job === job) : undefined;
  const age = run && typeof run.age === "number" && Number.isFinite(run.age) && run.age >= 0 ? run.age : null;
  return { age, waiting: rows.filter((r) => r.state === "waiting").length };
}

/**
 * The pill's added words: " · 2m 05s" and " · +3 waiting" (either may be empty).
 * @param {number | null} secs
 * @param {number} waiting
 * @returns {[string, string]}
 */
export function runWords(secs, waiting) {
  return [secs === null ? "" : ` · ${fmtSecs(secs)}`, waiting > 0 ? ` · +${waiting} waiting` : ""];
}

/**
 * A run time as service.py fmt_secs writes it (45s, 2m 14s, 1h 3m), as live-tasks.mjs fmtSecs does (not imported:
 * live-tasks imports this module).
 * @param {number} sec
 * @returns {string}
 */
function fmtSecs(sec) {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) {
    return `${s}s`;
  }
  if (s < 3600) {
    return `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
  }
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

/** @type {ReturnType<typeof setInterval> | undefined} */
let ticking;

/** @param {Pulse} p */
function drawRunning(p) {
  const r0 = p.running;
  const extra = runExtra(
    r0 && /** @type {{ j?: string }} */ (r0).j ? String(/** @type {{ j?: string }} */ (r0).j) : "",
    p.queue,
  );
  once("running", [r0, extra.waiting, extra.age === null], () => {
    const head = document.querySelector("header.top");
    if (!head) {
      return;
    }
    for (const old of head.querySelectorAll(":scope > .runbar, :scope > .runpill")) {
      old.remove();
    }
    clearInterval(ticking);
    const r = p.running;
    if (!r) {
      return;
    }
    const at = runPillAt(head);
    if (r.bar) {
      const bar = el("span", "runbar");
      bar.setAttribute("aria-hidden", "true");
      head.insertBefore(bar, at);
    }
    // the kind (search or job) colors and shapes the phone's dot; only the two the server sends become a class
    const kind = r.k === "search" || r.k === "job" ? ` rp-${r.k}` : "";
    const a = /** @type {HTMLAnchorElement} */ (el("a", `pill ${r.c} runpill${kind}`, r.t));
    a.href = pageHref(r.h);
    a.title = r.title;
    if (r.a) {
      a.setAttribute("aria-label", r.a);
    }
    // its time so far, counted on this browser's clock from when the pulse came (never against the server's), and
    // the jobs waiting after it: text in two spans, the pill's own words first
    const [tw, ww] = runWords(extra.age, extra.waiting);
    const time = el("span", "rpt", tw);
    a.append(time, el("span", "rpw", ww));
    if (extra.age !== null) {
      const got = Date.now() / 1000 - extra.age;
      ticking = setInterval(() => {
        if (!time.isConnected) {
          clearInterval(ticking);
          return;
        }
        setText(time, runWords(Date.now() / 1000 - got, 0)[0]);
      }, 1000);
    }
    head.insertBefore(a, at);
  });
}

/**
 * The header's amber "held" pill (service.py held_html), while the sidebar foot's upgrade search row says held.
 * @param {Pulse} p
 */
function drawHeld(p) {
  const held = Array.isArray(p.foot) && p.foot.some((r) => r.h === "/search#sweep" && r.t === "Upgrade search: held");
  once("held", held, () => {
    const head = document.querySelector("header.top");
    if (!head) {
      return;
    }
    head.querySelector(":scope > .heldpill")?.remove();
    if (!held) {
      return;
    }
    const a = /** @type {HTMLAnchorElement} */ (el("a", "pill p-warn heldpill"));
    a.href = pageHref("/search#sweep");
    a.title = "The upgrade search is held: Upgrade search says why";
    a.setAttribute("aria-label", "Upgrade search: held");
    a.append(el("span", "hpw", "Upgrade search: "), document.createTextNode("held"));
    head.insertBefore(a, head.querySelector(":scope > div.hl"));
  });
}

if (typeof document !== "undefined") {
  onPulse(drawNav);
  onPulse(drawRunning);
  onPulse(drawHeld);
}
