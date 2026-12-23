// @ts-check
// Ranks: a What if preview on the ladder page. The server puts What if's form in the page, hidden; script shows it
// and answers it in place from GET /api/what-if (read only: the last audit's files and the last release-group
// report's grabs, scored with the group moved; nothing is staged or sent). A group chip fills in its group. The
// full What if page is a link away, and with script off the chips open it as before.
// 1.1.2: under an answer, a link to the Ladder's Move a release group (the server's hidden link in the section): its
// group and rank are set from the box as URL parameters and it shows. It stages nothing: the Ladder is the one place a
// rank change is staged (the owner's decision of 2026-12-21), and the owner presses Stage move there.

import { setText } from "./dom.mjs";
import { getJSON, urlBase } from "./net.mjs";
import { whatIfFailWords, whatIfLine, whatIfWait } from "./power-calc.mjs";

/** @import { WhatIfCounts } from "./power-calc.mjs" */
/** @typedef {{ instances?: Record<string, { counts?: WhatIfCounts }>, notes?: string[] }} WhatIf */

const WAIT_MS = 400;

/** @param {HTMLElement} sec */
function preview(sec) {
  const f = sec.querySelector("form.whatif") ?? sec.querySelector("form");
  const st = sec.querySelector("[data-oa=wistage]");
  const stLink = st?.querySelector("a[href]");
  const o = sec.querySelector(".wipo");
  const g = f?.querySelector("input[name=group]");
  const t = f?.querySelector("select[name=tier]");
  if (!(f instanceof HTMLFormElement) || !(o instanceof HTMLElement) || !(g instanceof HTMLInputElement)) {
    return;
  }
  if (!(t instanceof HTMLSelectElement)) {
    return;
  }
  /** @type {HTMLFormElement} */
  const form = f;
  /** @type {HTMLElement} */
  const out = o;
  /** @type {HTMLInputElement} */
  const group = g;
  /** @type {HTMLSelectElement} */
  const tier = t;
  sec.hidden = false;
  // the server's example answer (B12): shown again whenever nothing is asked
  const example = Array.from(out.childNodes);
  let asked = 0;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;

  /**
   * The link to the Ladder's Move a release group for the group and rank just answered (URL parameters), or hidden
   * again.
   * @param {Record<string, string> | null} asked
   */
  function stageFor(asked) {
    if (!(st instanceof HTMLElement) || !(stLink instanceof HTMLAnchorElement)) {
      return;
    }
    if (!asked) {
      st.hidden = true;
      return;
    }
    const u = new URL(stLink.href, location.href);
    u.searchParams.set("group", asked.group);
    u.searchParams.set("tier", asked.tier);
    // the box's library: the move for that library only (blank: every library)
    if (asked.lib) {
      u.searchParams.set("library", asked.lib);
    } else {
      u.searchParams.set("library", "*"); // every library, said: the Ladder's form starts on its own one
    }
    stLink.href = u.toString();
    st.hidden = false;
  }

  /**
   * @param {string[]} lines
   * @param {string} [link]
   */
  function say(lines, link) {
    stageFor(null);
    out.replaceChildren();
    if (!lines.length && !link) {
      out.append(...example);
      return;
    }
    for (const l of lines) {
      const p = document.createElement("p");
      setText(p, l);
      out.append(p);
    }
    if (link) {
      const p = document.createElement("p");
      const a = document.createElement("a");
      a.href = link;
      setText(a, "The files and grabs on What if →");
      p.append(a);
      out.append(p);
    }
  }

  // one What if at a time, and one every WHATIF_GAP_MS at most (the server's limit, decision 10): a change made
  // meanwhile is asked once the last answer is in
  let busy = false;
  let again = false;
  let last = Number.NEGATIVE_INFINITY;

  async function ask() {
    const params = /** @type {Record<string, string>} */ ({});
    for (const [k, v] of new FormData(form)) {
      if (typeof v === "string" && v) {
        params[k] = v;
      }
    }
    if (!params.group || !params.tier || !group.checkValidity()) {
      asked += 1;
      say([]);
      return;
    }
    if (busy) {
      again = true;
      return;
    }
    const wait = whatIfWait(Date.now(), last);
    if (wait > 0) {
      asked += 1;
      say(["Working it out…"]);
      clearTimeout(timer);
      timer = setTimeout(ask, wait);
      return;
    }
    const n = ++asked;
    busy = true;
    last = Date.now();
    say(["Working it out…"]);
    try {
      const r = /** @type {WhatIf} */ (await getJSON("/api/what-if", params));
      if (n !== asked || again) {
        return;
      }
      const inst = r && typeof r.instances === "object" && r.instances ? r.instances : {};
      const lines = Object.entries(inst).map(([lib, v]) => whatIfLine(lib, v?.counts || {}));
      const notes = Array.isArray(r?.notes) ? r.notes.map(String) : [];
      say(
        lines.length ? [...lines, ...notes] : ["No file or grab of this group would score differently.", ...notes],
        `${urlBase()}/what-if?${new URLSearchParams(params)}`,
      );
      stageFor(params);
    } catch (e) {
      if (n === asked && !again) {
        say([whatIfFailWords(e)], `${urlBase()}/what-if?${new URLSearchParams(params)}`);
      }
    } finally {
      busy = false;
      if (again) {
        again = false;
        clearTimeout(timer);
        timer = setTimeout(ask, whatIfWait(Date.now(), last));
      }
    }
  }

  const soon = () => {
    clearTimeout(timer);
    timer = setTimeout(ask, WAIT_MS);
  };
  group.addEventListener("input", soon);
  tier.addEventListener("change", soon);
  for (const sel of form.querySelectorAll("select:not([name=tier])")) {
    sel.addEventListener("change", soon);
  }
  // Show answers here; the form's own GET (What if) is still a link away under the answer
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    clearTimeout(timer);
    ask();
  });
  // a group chip on the ladder fills in its group (a click with Ctrl, Cmd or Shift opens What if, as before)
  for (const chip of document.querySelectorAll("main a.chip[href]")) {
    const href = chip.getAttribute("href") || "";
    const m = /[?&]group=([^&#]+)/.exec(href);
    if (!m || !href.split("?")[0].endsWith("/what-if")) {
      continue;
    }
    chip.addEventListener("click", (ev) => {
      const e = /** @type {MouseEvent} */ (ev);
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button !== 0) {
        return;
      }
      e.preventDefault();
      group.value = decodeURIComponent(m[1].replace(/\+/g, " "));
      sec.scrollIntoView({ block: "nearest" });
      tier.focus();
      if (tier.value) {
        ask();
      }
    });
  }
}

const sec = document.querySelector("section[data-oa=whatif]");
if (sec instanceof HTMLElement) {
  preview(sec);
}
