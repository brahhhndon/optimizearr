// @ts-check
// The header's Find box as a jump-to box: while you type it lists the pages that match, your titles (GET
// /ui/api/find, the same title search as the Find page) and, for a pasted release name, Explain. Arrow keys pick,
// Enter goes there (with Ctrl or Cmd: in a new tab); Enter with nothing picked submits the box as before (Find, or
// Explain for a release name).
// Every entry is a link: picking one only opens a page.
// 1.1.2 (R11-01): the pages come from the server's one fixed index (service.py jump_index: every sidebar page, hub
// tab, Settings tab and Settings place, each job's Schedule row, the ranks and release groups), read once from GET
// /ui/api/jump?v=<the hash the header box names> and cached; the sidebar's own links stay as a fallback. When the one
// match is a page, it is picked, so Enter opens it.
// 1.2.10 (X4-1): the settings' own names are a second small file, GET /ui/api/jump-fields?v=<the hash the index names>:
// a setting typed by its name opens its card at that field.

import { setText } from "./dom.mjs";
import { markLeaving } from "./live-pulse.mjs";
import { getJSON, urlBase } from "./net.mjs";
import { oneTimer, selectedFlags, stepPick, words } from "./power-calc.mjs";

/** @typedef {[string, string]} JumpField a field's id on its page ("" for its card's own place), and its label */
/** @typedef {{ label: string, href: string, words: string, sub?: string, fields?: JumpField[],
 *   loose?: boolean }} JumpEntry loose: it hasn't every typed word, so it is never picked for the owner */
/** @typedef {{ p?: [string, string, string][], j?: [string, string][], g?: string, r?: string[], x?: string }} JumpIndex */
/** @typedef {{ title: string, year: number | null, lib: string, href: string }} TitleHit */
/** @typedef {{ q: string, release: string | null, titles: TitleHit[], total: number }} FindAnswer */

const SAME_SITE = /^\/(?!\/)[^\s\\]*$/;
const WAIT_MS = 200;

/**
 * the first text of a link (its name, without a badge's number or its "off" word)
 * @param {Element} a
 * @returns {string}
 */
function linkName(a) {
  const t = a.firstChild;
  return (t && t.nodeType === Node.TEXT_NODE ? t.textContent : a.textContent || "")?.trim() || "";
}

/**
 * A label without the words a sidebar badge adds to it ("Setup 9/11", "Leaving Soon off", "Queue 3").
 * @param {string} s
 * @returns {string}
 */
export function bareLabel(s) {
  return String(s || "")
    .replace(
      /\s+(?:\d+\/\d+|\+?\d[\d,]*(?:\s+more)?|off|not set up)(?:\s+(?:\+?\d[\d,]*(?:\s+more)?|off|not set up))*$/u,
      "",
    )
    .trim();
}

/** @returns {JumpEntry[]} the sidebar's links, with the group a link sits in ("Settings → Notifications") */
function sidebarPages() {
  /** @type {JumpEntry[]} */
  const out = [];
  const base = urlBase();
  for (const a of document.querySelectorAll("nav .links a[href]")) {
    const raw = a.getAttribute("href") || "";
    const href = base && raw.startsWith(`${base}/`) ? raw.slice(base.length) : raw;
    const name = bareLabel(linkName(a));
    if (!name || !SAME_SITE.test(href)) {
      continue;
    }
    const grp = a.closest("details")?.querySelector("summary");
    const g = grp ? bareLabel(linkName(grp)) : "";
    out.push({ label: g && g !== name ? `${g} → ${name}` : name, href, words: "" });
  }
  return out;
}

const SCHEDULE_JOB_RX = /^[a-z][a-z0-9-]{0,40}$/;
const GROUP_RX = /^[\w.&+-]{1,40}$/u;
const HASH_RX = /^[0-9a-f]{12}$/;
const ANCHOR_RX = /^[\w-]{0,80}$/;

/**
 * The settings' names by their card's address; anything of another shape is left out.
 * @param {unknown} raw
 * @returns {Map<string, JumpField[]>}
 */
function fieldsByCard(raw) {
  /** @type {Map<string, JumpField[]>} */
  const out = new Map();
  for (const c of Array.isArray(raw) ? raw : []) {
    if (Array.isArray(c) && typeof c[0] === "string" && SAME_SITE.test(c[0]) && Array.isArray(c[1])) {
      out.set(
        c[0],
        c[1].filter(
          (f) =>
            Array.isArray(f) && typeof f[0] === "string" && ANCHOR_RX.test(f[0]) && f[1] && typeof f[1] === "string",
        ),
      );
    }
  }
  return out;
}

/**
 * The server's index as jump entries: its pages and Settings places, each job's Schedule row, each rank and
 * release group (the Ladder's Groups with it typed in). Anything that isn't one of this site's own paths is left out.
 * @param {JumpIndex | null | undefined} ix
 * @param {unknown} [fields] the settings' names, as /ui/api/jump-fields gives them
 * @returns {JumpEntry[]}
 */
export function indexEntries(ix, fields) {
  /** @type {JumpEntry[]} */
  const out = [];
  if (!ix || typeof ix !== "object") {
    return out;
  }
  const names = fieldsByCard(fields);
  for (const p of Array.isArray(ix.p) ? ix.p : []) {
    if (Array.isArray(p) && typeof p[0] === "string" && typeof p[1] === "string" && SAME_SITE.test(p[1])) {
      out.push({ label: p[0], href: p[1], words: typeof p[2] === "string" ? p[2] : "", fields: names.get(p[1]) });
    }
  }
  for (const j of Array.isArray(ix.j) ? ix.j : []) {
    if (Array.isArray(j) && SCHEDULE_JOB_RX.test(String(j[0])) && typeof j[1] === "string") {
      const href = `/settings?tab=schedule&open=${j[0]}#job-${j[0]}`;
      out.push({
        label: `Settings › Schedule › ${j[1]}`,
        href,
        words: `${j[0]} job when runs`,
        fields: names.get(href),
      });
    }
  }
  for (const r of Array.isArray(ix.r) ? ix.r : []) {
    if (typeof r === "string" && r) {
      out.push({
        label: r,
        href: `/ladder?tab=groups&q=${encodeURIComponent(r)}`,
        words: "rank",
        sub: "rank → Ladder",
      });
    }
  }
  for (const g of typeof ix.g === "string" ? ix.g.split(" ") : []) {
    if (GROUP_RX.test(g)) {
      out.push({
        label: g,
        href: `/ladder?tab=groups&q=${encodeURIComponent(g)}`,
        words: "group",
        sub: "release group → Ladder",
      });
    }
  }
  return out;
}

/**
 * The entries that match what is typed, best first, at most max: a label (or its last part, the tab's own name)
 * that starts with it, then a label with a
 * word for each typed word, then the same over the label and its keywords ("undo" finds Undo an apply, "cap" the
 * upgrade search's searches a day), then a card with a setting of that name, then a label that holds it. The same page once.
 * An entry found by its keywords or by a setting's name shows that setting and opens there (as jump_match, service.py).
 * 1.3.0 (U3-1): when nothing has every word, the same without the small ones, then the pages that have the most of the
 * words left, and more than half of them; one found by a keyword says which word it was.
 * @param {JumpEntry[]} entries
 * @param {string} q
 * @param {number} max
 * @returns {JumpEntry[]}
 */
export function matchEntries(entries, q, max) {
  const w = words(q);
  if (!w.length) {
    return [];
  }
  const full = matchAll(entries, w);
  if (full.length) {
    return full.slice(0, max).map((e) => withWord(e, w));
  }
  const big = w.filter((x) => !SMALL_WORDS.includes(x));
  let some = big.length && big.length < w.length ? matchAll(entries, big) : [];
  if (!some.length) {
    some = matchMost(entries, big);
  }
  return some.slice(0, max).map((e) => ({ ...withWord(e, big), loose: true }));
}

/** Words an owner types around the ones that count (service.py JUMP_SMALL; a test compares them). */
export const SMALL_WORDS = Object.freeze(
  "a an the my is are was were to of in for it this that what where how do does did i me s and on any not".split(" "),
);

/**
 * A typed word starts this one (under 3 letters: is this one).
 * @param {string} x
 * @param {string} n
 */
function starts(x, n) {
  return x.length < 3 ? n === x : n.startsWith(x);
}

/**
 * The pages whose name and keywords have the most of the words, when that is more than half of them.
 * @param {JumpEntry[]} entries
 * @param {string[]} w
 * @returns {JumpEntry[]}
 */
function matchMost(entries, w) {
  const pages = entries.filter((e) => !e.sub); // a rank or a release group is found by its own name only
  const n = pages.map((e) => {
    const all = words(`${e.label} ${e.words}`);
    return w.filter((x) => all.some((y) => starts(x, y))).length;
  });
  const top = Math.max(0, ...n);
  const seen = new Set();
  return top * 2 > w.length
    ? pages.filter((e, i) => n[i] === top && !seen.has(e.href) && Boolean(seen.add(e.href)))
    : [];
}

/**
 * The entry with the keyword that found it beside its name, when its name doesn't say it ("Storage" for "codec").
 * @param {JumpEntry} e
 * @param {string[]} w
 * @returns {JumpEntry}
 */
function withWord(e, w) {
  if (e.sub) {
    return e;
  }
  const name = words(e.label);
  const more = words(e.words);
  for (const x of w) {
    const by = name.some((n) => starts(x, n)) ? undefined : more.find((n) => starts(x, n));
    if (by) {
      return { ...e, sub: `matches “${by}”` };
    }
  }
  return e;
}

/**
 * matchEntries: every entry with all the words, best first, the same page once.
 * @param {JumpEntry[]} entries
 * @param {string[]} w
 * @returns {JumpEntry[]}
 */
function matchAll(entries, w) {
  const joined = w.join(" ");
  /** @type {[number, number, JumpEntry][]} */
  const hits = [];
  entries.forEach((entry, i) => {
    let e = entry;
    const name = words(e.label);
    const tail = words(e.label.split("›").pop() || "").join(" ");
    const all = name.concat(words(e.words));
    let rank = -1;
    if (name.join(" ").startsWith(joined) || tail.startsWith(joined)) {
      rank = 0;
    } else if (w.every((x) => name.some((n) => n.startsWith(x)))) {
      rank = 1;
    } else if (w.every((x) => all.some((n) => n.startsWith(x)))) {
      rank = 2;
    }
    const field =
      rank === 0 || rank === 1
        ? undefined
        : e.fields?.find((f) => {
            const own = rank === 2 ? words(f[1]) : words(f[1]).concat(name);
            return w.every((x) => own.some((n) => n.startsWith(x)));
          });
    if (field) {
      rank = rank === 2 ? 2 : 3;
      const href = field[0] ? `${e.href.split("#")[0]}#${field[0]}` : e.href;
      e = { ...e, label: `${e.label} · ${field[1]}`, href };
    } else if (rank < 0 && w.every((x) => name.join(" ").includes(x))) {
      rank = 4;
    }
    if (rank >= 0) {
      hits.push([rank, i, e]);
    }
  });
  // pages before ranks and groups at the same rank
  hits.sort((a, b) => a[0] - b[0] || Number(Boolean(a[2].sub)) - Number(Boolean(b[2].sub)) || a[1] - b[1]);
  const seen = new Set();
  /** @type {JumpEntry[]} */
  const out = [];
  for (const [, , e] of hits) {
    if (!seen.has(e.href)) {
      seen.add(e.href);
      out.push(e);
    }
  }
  return out;
}

/**
 * Which entry starts picked: the first when the list holds one page and nothing else (Enter opens it), else none
 * (Enter sends the box as typed). Before Find has answered (settled false) the list may still gain titles, so a
 * page is picked then only when its name is exactly what was typed (exact): "quiet" never opens Upgrade search's
 * settings while "The Quiet Archive" is on its way (R2 S12-R4, S08-05).
 * @param {number} pages
 * @param {number} others
 * @param {boolean} [settled] Find has answered, failed, or is not asked (one letter)
 * @param {boolean} [exact] the one page's name is the typed words
 * @returns {number}
 */
export function firstPick(pages, others, settled = true, exact = false) {
  if (pages !== 1 || others !== 0) {
    return -1;
  }
  return settled || exact ? 0 : -1;
}

/**
 * May Enter open the picked entry? Only when the list on screen was made for the text in the box now: right after
 * fast typing it still shows the older text's answers, and Enter then goes to the Find page for what is typed (APPS-3).
 * @param {number} active the picked entry, -1 for none
 * @param {string} drawnFor the text the list was made for
 * @param {string} typed the box's text now
 * @returns {boolean}
 */
export function enterOpens(active, drawnFor, typed) {
  return active >= 0 && drawnFor === typed.trim();
}

/**
 * The entry's name (or its last part, the tab's own name) is exactly the typed words.
 * @param {JumpEntry} e
 * @param {string} q
 * @returns {boolean}
 */
export function exactLabel(e, q) {
  const w = words(q).join(" ");
  return Boolean(w) && (words(e.label).join(" ") === w || words(e.label.split("›").pop() || "").join(" ") === w);
}

/**
 * @param {HTMLFormElement} form
 * @param {HTMLInputElement} box
 */
function jump(form, box) {
  /** @type {JumpEntry[]} */
  let pages = sidebarPages();
  const ixHash = form.dataset.jump || "";
  /** @type {Promise<void> | null} */
  let loading = null;
  /** the server's index, then the settings' names, read once (the first time the box is used); the sidebar's links until
   * both are in, so no setting joins a list that already picked its only page */
  function loadIndex() {
    if (!loading && HASH_RX.test(ixHash)) {
      loading = getJSON("/ui/api/jump", { v: ixHash })
        .then(async (got) => {
          const ix = /** @type {JumpIndex} */ (got);
          const v = String(ix?.x || "");
          // without the names the box finds pages and cards, as before
          const names = HASH_RX.test(v) ? await getJSON("/ui/api/jump-fields", { v }).catch(() => null) : null;
          const all = indexEntries(ix, names);
          if (all.length) {
            pages = all.concat(pages); // the index first: its labels name the hub ("Ladder › Groups")
          }
        })
        .catch(() => {
          // the sidebar's links still show
        });
    }
    return loading || Promise.resolve();
  }
  const list = document.createElement("div");
  list.id = "jumpl";
  list.className = "jumpl";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Pages and titles");
  list.hidden = true;
  form.append(list);
  box.setAttribute("role", "combobox");
  box.setAttribute("aria-autocomplete", "list");
  box.setAttribute("aria-controls", list.id);
  box.setAttribute("aria-expanded", "false");
  box.setAttribute("autocomplete", "off");

  let asked = 0;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;
  let active = -1;
  /** the text the list on screen was made for: an entry opens only while the box still says it */
  let drawnFor = "";

  /** @returns {HTMLAnchorElement[]} */
  function options() {
    return Array.from(list.querySelectorAll("a[role=option]"));
  }

  /** @param {number} i the entry to pick, -1 for none */
  function pick(i) {
    const opts = options();
    active = i >= 0 && i < opts.length ? i : -1;
    const flags = selectedFlags(active, opts.length);
    opts.forEach((o, k) => {
      o.setAttribute("aria-selected", flags[k]);
    });
    if (active >= 0) {
      box.setAttribute("aria-activedescendant", opts[active].id);
      opts[active].scrollIntoView({ block: "nearest" });
    } else {
      box.removeAttribute("aria-activedescendant");
    }
  }

  function close() {
    list.hidden = true;
    box.setAttribute("aria-expanded", "false");
    box.removeAttribute("aria-activedescendant");
    active = -1;
  }

  /**
   * @param {string} head
   * @param {{ text: string, sub?: string, href: string }[]} rows
   * @param {boolean} [own] the site's own pages (relative to url_base)
   */
  function group(head, rows, own) {
    if (!rows.length) {
      return;
    }
    const h = document.createElement("div");
    h.className = "jumph";
    setText(h, head);
    list.append(h);
    for (const r of rows) {
      const a = document.createElement("a");
      a.setAttribute("role", "option");
      a.id = `jumpo${list.querySelectorAll("a").length}`;
      a.href = own ? urlBase() + r.href : r.href;
      a.tabIndex = -1;
      const t = document.createElement("span");
      setText(t, r.text);
      a.append(t);
      if (r.sub) {
        const s = document.createElement("span");
        s.className = "mut libn"; // a library's name goes to the next line whole, never broken at its hyphen
        setText(s, r.sub);
        a.append(" ", s);
      }
      list.append(a);
    }
  }

  /**
   * @param {string} q
   * @param {FindAnswer | null} found
   * @param {boolean} [settled] no answer from Find is still to come (it answered, failed, or was not asked)
   */
  function draw(q, found, settled = found !== null) {
    list.replaceChildren();
    drawnFor = q;
    const base = urlBase();
    if (found?.release && SAME_SITE.test(found.release)) {
      group("Release name", [{ text: "Explain how it scores", sub: "→ Explain", href: base + found.release }]);
    }
    const hits = matchEntries(pages, q, 6);
    group(
      "Pages",
      hits.map((p) => ({ text: p.label, sub: p.sub, href: p.href })),
      true,
    );
    const titles = (found?.titles || []).filter((t) => SAME_SITE.test(t.href));
    group(
      found && found.total > titles.length ? `Titles (${titles.length} of ${found.total})` : "Titles",
      titles.map((t) => ({ text: t.year ? `${t.title} (${t.year})` : t.title, sub: t.lib, href: base + t.href })),
    );
    const n = options().length;
    list.hidden = !n;
    box.setAttribute("aria-expanded", n ? "true" : "false");
    // one page and nothing else: it is picked, so Enter opens it; else nothing picked: Enter sends the box as typed.
    // While Find is still answering, only a page named exactly as typed is picked
    const sure = !hits.some((p) => p.loose);
    pick(sure ? firstPick(hits.length, n - hits.length, settled, hits.length === 1 && exactLabel(hits[0], q)) : -1);
  }

  async function ask() {
    const q = box.value.trim();
    const n = ++asked;
    if (!q) {
      close();
      return;
    }
    await loadIndex();
    if (n !== asked) {
      return;
    }
    draw(q, null, q.length < 2);
    if (q.length < 2) {
      return;
    }
    try {
      const found = /** @type {FindAnswer} */ (await getJSON("/ui/api/find", { q }));
      if (n === asked) {
        draw(q, found && Array.isArray(found.titles) ? found : null, true);
      }
    } catch {
      // the pages still show, now with a lone page picked; Enter still submits the box as before
      if (n === asked) {
        draw(q, null, true);
      }
    }
  }

  box.addEventListener("input", () => {
    clearTimeout(timer);
    asked += 1; // an answer still on its way is for older text: it is dropped, and nothing of the old list stays picked
    if (drawnFor !== box.value.trim()) {
      pick(-1);
    }
    timer = setTimeout(ask, WAIT_MS);
  });
  box.addEventListener("keydown", (ev) => {
    if (ev.isComposing) {
      return;
    }
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      if (list.hidden) {
        return;
      }
      ev.preventDefault();
      if (drawnFor === box.value.trim()) {
        pick(stepPick(active, ev.key, options().length));
      }
    } else if (ev.key === "Escape" && !list.hidden) {
      ev.preventDefault();
      close();
    } else if (ev.key === "Enter" && !list.hidden && enterOpens(active, drawnFor, box.value)) {
      // a link picked: open it (no form is sent). Nothing picked: the form goes as it always has
      const href = options()[active]?.getAttribute("href") || "";
      if (SAME_SITE.test(href)) {
        ev.preventDefault();
        if (ev.ctrlKey || ev.metaKey) {
          window.open(href, "_blank", "noopener"); // as a Ctrl or Cmd press on the link itself: this page stays
          return;
        }
        markLeaving();
        window.location.assign(href);
      }
    }
  });
  // a press on an entry keeps the focus in the box, so the list stays open however long the button is held, and the
  // click opens the entry's link
  list.addEventListener("mousedown", (ev) => ev.preventDefault());
  const leaving = oneTimer();
  box.addEventListener("blur", () => {
    leaving.set(close, 150);
  });
  box.addEventListener("focus", () => {
    leaving.clear(); // back in the box before the list closed: it stays open
    loadIndex(); // read once, so the first word typed is answered at once
    if (box.value.trim()) {
      ask();
    }
  });
}

// B11 (1.1.0 review): with script the box also jumps to pages, so it says so; a phone gets the short words that fit
// beside the running dot and three buttons at 375 px ("Find or jump to" was cut).
// Without script the server says the same wide words (live review 2026-12-21, system-20: FIND_BOX_WORDS): Find then
// offers a page whose name was typed first, so the box jumps there too; the "/" hint needs script
const JUMP_WORDS = "Jump to a page or title";
const JUMP_WORDS_SHORT = "Jump to";

/**
 * the box's words with script on, and its "/" key hint (shown on a wide screen while the box is empty, by CSS)
 * @param {HTMLInputElement} box
 */
function say(box) {
  const narrow = typeof window.matchMedia === "function" && window.matchMedia("(max-width: 47.5em)").matches;
  box.placeholder = narrow ? JUMP_WORDS_SHORT : JUMP_WORDS;
  box.setAttribute("aria-label", "Jump to a page or a title, or find a release name");
  const hint = document.createElement("kbd");
  hint.className = "jumpk";
  hint.setAttribute("aria-hidden", "true");
  hint.title = "Press / to go to this box";
  setText(hint, "/");
  box.after(hint);
}

if (typeof document !== "undefined") {
  const form = document.querySelector("header.top form.find");
  const box = form?.querySelector("input[name=q]");
  if (form instanceof HTMLFormElement && box instanceof HTMLInputElement) {
    say(box);
    jump(form, box);
  }
}
