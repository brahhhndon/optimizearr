// @ts-check
// The Ladder's Groups tab: What if, answered in place. 1.3.0 (F10-6): Move a release group is one form with two buttons.
// "What would change" is a GET of the What if page (so it works with script off); script answers it under the form, and
// again when the group, the rank or the library changes, from GET /api/what-if (read only: the last audit's files and
// the last release-group report's grabs, scored with the group moved; nothing is staged or sent). "Stage move" is never
// touched here: that press is the owner's.

import { setText } from "./dom.mjs";
import { getJSON, urlBase } from "./net.mjs";
import { whatIfFailWords, whatIfLine, whatIfWait } from "./power-calc.mjs";

/** @import { WhatIfCounts } from "./power-calc.mjs" */
/** @typedef {{ instances?: Record<string, { counts?: WhatIfCounts }>, notes?: string[], staged?: number }} WhatIf */

const WAIT_MS = 400;

/** @param {HTMLElement} sec */
function preview(sec) {
  const o = sec.querySelector(".wipo");
  const b = sec.querySelector("form button[formaction]");
  const f = b instanceof HTMLButtonElement ? b.form : null;
  const g = f?.querySelector("input[name=group]");
  const t = f?.querySelector("select[name=tier]");
  if (!(f && o instanceof HTMLElement && g instanceof HTMLInputElement && t instanceof HTMLSelectElement)) {
    return;
  }
  const form = f;
  const out = o;
  const group = g;
  const tier = t;
  const lib = form.querySelector("select[name=library]");
  let asked = 0;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;

  /**
   * @param {string[]} lines
   * @param {string} [link]
   */
  function say(lines, link) {
    out.replaceChildren();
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
    /** @type {Record<string, string>} */
    const params = { group: group.value.trim(), tier: tier.value };
    if (lib instanceof HTMLSelectElement && lib.value) {
      params.lib = lib.value;
    }
    // "shipped" takes a move of yours out: What if has no answer for it
    if (!params.group || !params.tier || params.tier === "shipped" || !group.checkValidity()) {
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
      const lines = Object.entries(inst).map(([name, v]) => whatIfLine(name, v?.counts || {}));
      const notes = Array.isArray(r?.notes) ? r.notes.map(String) : [];
      const staged = Number(r?.staged) || 0;
      if (staged) {
        notes.unshift(`On top of your ${staged} staged change${staged === 1 ? "" : "s"}.`);
      }
      say(
        lines.length ? [...lines, ...notes] : ["No file or grab of this group would score differently.", ...notes],
        `${urlBase()}/what-if?${new URLSearchParams(params)}`,
      );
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
  lib?.addEventListener("change", soon);
  // What would change answers here; Stage move, and a rank What if can't show, go on as the page's own form
  form.addEventListener("submit", (ev) => {
    if (ev.submitter !== b || tier.value === "shipped") {
      return;
    }
    ev.preventDefault();
    clearTimeout(timer);
    ask();
  });
}

const sec = document.querySelector("section[data-oa=whatif]");
if (sec instanceof HTMLElement) {
  preview(sec);
}
