// node:test for the live-update modules' pure parts (ui/js/lib/live-*.mjs): pulse's shape check and back-off, the
// run time words as service.py fmt_secs writes them, and the log stream's lines.
import assert from "node:assert/strict";
import { mock, test } from "node:test";
import { KEEP_LINES, LIVE_WORDS, lineClass, mayReopen, parseLines, trimLines } from "../../../ui/js/lib/live-log.mjs";
import {
  asPulse,
  EVERY_MS,
  FREE_RELOADS,
  fieldChanged,
  LEAVING_MS,
  linkLeaves,
  MAX_BACKOFF_MS,
  MIN_AGE_MS,
  nextDelay,
  RESET_MS,
  reloadGap,
  stopped,
} from "../../../ui/js/lib/live-pulse.mjs";
import { fmtSecs, rowTime, workingPage } from "../../../ui/js/lib/live-tasks.mjs";
import { HttpError } from "../../../ui/js/lib/net.mjs";

const PULSE = {
  v: 1,
  gen: "g",
  state: "s",
  running: null,
  nav: { links: {}, groups: [], mfix: null },
  foot: [],
  queue: [],
};

test("a pulse is taken only in the shape the server sends", () => {
  assert.equal(asPulse(PULSE), PULSE);
  for (const bad of [null, "x", 5, [], {}, { ...PULSE, v: 2 }, { ...PULSE, gen: 1 }, { ...PULSE, nav: null }]) {
    assert.equal(asPulse(bad), null);
  }
  assert.equal(asPulse({ ...PULSE, queue: "x" }), null);
});

test("polls back off after errors, to a minute at most", () => {
  assert.equal(nextDelay(EVERY_MS, 0), EVERY_MS);
  assert.equal(nextDelay(EVERY_MS, 1), 2 * EVERY_MS);
  assert.equal(nextDelay(EVERY_MS, 2), 4 * EVERY_MS);
  assert.equal(nextDelay(EVERY_MS, 50), MAX_BACKOFF_MS);
});

test("run times read as fmt_secs writes them", () => {
  assert.equal(fmtSecs(0), "0s");
  assert.equal(fmtSecs(45), "45s");
  assert.equal(fmtSecs(134), "2m 14s");
  assert.equal(fmtSecs(65), "1m 05s");
  assert.equal(fmtSecs(3780), "1h 3m");
  assert.equal(fmtSecs(-5), "0s");
});

test("the running row counts up; the others keep the server's words", () => {
  const row = {
    pos: "",
    job: "audit",
    label: "Audit",
    chip: false,
    state: "running",
    src: "Run now",
    time: "x",
    log: false,
    since: "14:03",
    started: 1000,
    age: 120,
  };
  // the server's seconds so far, and the time since that pulse came in: no clock read against the server's
  assert.equal(rowTime(row, 14), "since 14:03, 2m 14s so far");
  assert.equal(rowTime(row, 0), "since 14:03, 2m 00s so far");
  assert.equal(rowTime(row, -30), "since 14:03, 2m 00s so far"); // never counts back
  // a pulse without age (an older server): the server's own words
  assert.equal(rowTime({ ...row, age: null }, 14), "x");
  assert.equal(
    rowTime({ ...row, state: "waiting", since: null, started: null, age: null, time: "about 3 minutes left" }, 5),
    "about 3 minutes left",
  );
});

test("log lines: classes as log_view marks them, and only the server's shape", () => {
  assert.equal(lineClass(0), "");
  assert.equal(lineClass(1), "lerr");
  assert.equal(lineClass(2), "lrun");
  assert.deepEqual(parseLines('{"lines":[["a",0],["b",1]],"skipped":false}'), {
    lines: [
      ["a", 0],
      ["b", 1],
    ],
    skipped: false,
  });
  assert.deepEqual(parseLines('{"lines":[["a",0],[1,1],"c",["d"]],"skipped":true}'), {
    lines: [["a", 0]],
    skipped: true,
  });
  assert.deepEqual(parseLines("not json"), { lines: [], skipped: false });
  assert.deepEqual(parseLines("null"), { lines: [], skipped: false });
  assert.ok(KEEP_LINES >= 400); // at least what the page shows (LOG_LINES)
});

/**
 * A <pre> as the log box holds it: spans (1) and the line breaks between them (3).
 * @param {number[]} kinds
 */
function fakePre(kinds) {
  const nodes = kinds.map((nodeType) => ({
    nodeType,
    remove() {
      nodes.splice(nodes.indexOf(this), 1);
    },
  }));
  return {
    nodes,
    get firstChild() {
      return nodes[0] ?? null;
    },
    querySelectorAll: () => ({ length: nodes.filter((n) => n.nodeType === 1).length }),
  };
}

test("cr2 L7: a trimmed log keeps its lines and never starts with an empty line", () => {
  const pre = fakePre([1, 3, 1, 3, 1, 3, 1]); // four lines
  trimLines(pre, 2);
  assert.deepEqual(
    pre.nodes.map((n) => n.nodeType),
    [1, 3, 1],
  );
  const same = fakePre([1, 3, 1]);
  trimLines(same, 4);
  assert.equal(same.nodes.length, 3);
});

test("cr2 M13: the log stream stays shut after the login ends, and may try again after a 503", () => {
  assert.equal(mayReopen(new HttpError("/ui/api/pulse: HTTP 401", 401)), false);
  assert.equal(mayReopen(null), true);
  assert.equal(mayReopen(new HttpError("/ui/api/log-stream: HTTP 503", 503)), true);
  assert.match(LIVE_WORDS, /New lines appear/);
});

test("cr2 L5: the Working… page's count stops when the result is in", () => {
  const g = /** @type {any} */ (globalThis);
  mock.timers.enable({ apis: ["setInterval", "Date"] });
  /** @type {((p: any) => void)[]} */
  const heard = [];
  const note = { className: "", textContent: "" };
  try {
    let reloads = 0;
    g.location = { reload: () => (reloads += 1) };
    g.document = {
      getElementById: () => ({
        dataset: { age: "3" },
        closest: () => ({ querySelector: () => ({ append() {} }) }),
      }),
      createElement: () => note,
    };
    workingPage((fn) => heard.push(fn));
    mock.timers.tick(2000);
    assert.match(note.textContent, /^Still working: /);
    heard[0]({ act: { done: true } });
    assert.equal(note.textContent, "Done: opening the result…");
    assert.equal(reloads, 1);
    mock.timers.tick(5000); // a reload slower than a second: the words stay
    assert.equal(note.textContent, "Done: opening the result…");
  } finally {
    mock.timers.reset();
    delete g.document;
    delete g.location;
  }
});

test("item 43: a page reloads itself soon after a change, slower when it keeps reloading", () => {
  const now = 1_000_000;
  // a page opened by hand (no record) or long after its last reload: the first of the count
  assert.deepEqual(reloadGap(null, now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap({ n: 9, at: now - RESET_MS }, now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap("odd", now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap({ n: 2, at: "x" }, now), { n: 1, gap: MIN_AGE_MS });
  assert.deepEqual(reloadGap({ n: 2, at: now + 5000 }, now), { n: 1, gap: MIN_AGE_MS }); // a clock that went back
  // a few in a row are free; past those each waits twice as long, never over a minute
  assert.equal(reloadGap({ n: FREE_RELOADS - 1, at: now - 5000 }, now).gap, MIN_AGE_MS);
  assert.equal(reloadGap({ n: FREE_RELOADS, at: now - 5000 }, now).gap, 2 * MIN_AGE_MS);
  assert.equal(reloadGap({ n: FREE_RELOADS + 1, at: now - 5000 }, now).gap, 4 * MIN_AGE_MS);
  assert.equal(reloadGap({ n: 500, at: now - 5000 }, now).gap, MAX_BACKOFF_MS);
  assert.equal(reloadGap({ n: 4, at: now - 5000 }, now).n, 5);
});

test("item 43: ?norefresh=1 (Stop auto-refresh) stops the reload, nothing else does", () => {
  assert.equal(stopped("?norefresh=1"), true);
  assert.equal(stopped("?job=sweep&norefresh=1"), true);
  assert.equal(stopped("?norefresh=yes"), false);
  assert.equal(stopped("?at=plan"), false);
  assert.equal(stopped(""), false);
});

test("item 43: a field the owner changed holds the reload; the address may carry it", () => {
  const post = { method: "post" };
  const get = { method: "get" };
  const text = (value, defaultValue, form = post, name = "n") => ({ name, type: "text", value, defaultValue, form });
  assert.equal(fieldChanged(text("a", "a")), false);
  assert.equal(fieldChanged(text("ab", "a")), true);
  assert.equal(fieldChanged(text("ab", "a", post, "")), false); // unnamed: never sent
  assert.equal(fieldChanged({ name: "x", type: "hidden", value: "2", defaultValue: "1" }), false);
  assert.equal(fieldChanged({ name: "x", type: "submit", value: "2", defaultValue: "1" }), false);
  // a tick box or a radio, against how the page drew it
  assert.equal(fieldChanged({ name: "id", type: "checkbox", checked: true, defaultChecked: false }), true);
  assert.equal(fieldChanged({ name: "id", type: "checkbox", checked: true, defaultChecked: true }), false);
  assert.equal(fieldChanged({ name: "r", type: "radio", checked: false, defaultChecked: true }), true);
  // a GET form's field that the address already holds (a filter kept there) comes back with the reload
  const params = new URLSearchParams("?q=megusta");
  assert.equal(fieldChanged(text("megusta", "", get, "q"), params), false);
  assert.equal(fieldChanged(text("megus", "", get, "q"), params), true);
  assert.equal(fieldChanged(text("megusta", "", post, "q"), params), true); // a POST form's is the owner's input
  // a select: against its selected option, or the first when none is marked
  const opt = (selected, defaultSelected) => ({ selected, defaultSelected });
  const sel = (options, selectedIndex, multiple = false) => ({
    name: "s",
    type: "select-one",
    tagName: "SELECT",
    options,
    selectedIndex,
    multiple,
  });
  assert.equal(fieldChanged(sel([opt(true, false), opt(false, false)], 0)), false);
  assert.equal(fieldChanged(sel([opt(false, false), opt(true, false)], 1)), true);
  assert.equal(fieldChanged(sel([opt(false, false), opt(true, true)], 1)), false);
  assert.equal(fieldChanged(sel([opt(true, false), opt(false, true)], 0)), true);
  assert.equal(fieldChanged({ name: "f", type: "file", files: { length: 1 } }), true);
  assert.equal(fieldChanged({ name: "f", type: "file", files: { length: 0 } }), false);
  assert.equal(fieldChanged({ name: "t", type: "textarea", value: "x", defaultValue: "" }), true);
});

test("a link that opens another page here holds the reload; a new tab, a download and a place on this page don't", () => {
  const here = "http://x.test/upgrades?q=a#top";
  const link = (/** @type {string} */ href, target = "", dl = false) => ({
    href,
    target,
    hasAttribute: (/** @type {string} */ n) => n === "download" && dl,
  });
  const press = { button: 0 };
  assert.equal(linkLeaves(link("http://x.test/fix"), press, here), true);
  assert.equal(linkLeaves(link("http://x.test/upgrades?q=b"), press, here), true);
  assert.equal(linkLeaves(link("http://x.test/upgrades?q=a#titles"), press, here), false);
  assert.equal(linkLeaves(link("http://x.test/fix", "_blank"), press, here), false);
  assert.equal(linkLeaves(link("http://x.test/a.csv", "", true), press, here), false);
  assert.equal(linkLeaves(link("mailto:a@x.test"), press, here), false);
  assert.equal(linkLeaves(link("http://x.test/fix"), { button: 0, metaKey: true }, here), false);
  assert.equal(linkLeaves(link("http://x.test/fix"), { button: 1 }, here), false);
});

/**
 * live-pulse.mjs on a made-up page: its polls answered by `answer`, its reloads counted. mock.timers runs the clock.
 * @param {{answer: (url: string) => unknown, every?: number}} o answer: a pulse, a status number, or an Error (no answer)
 */
async function livePage(o) {
  /** @type {Record<string, ((e: any) => void)[]>} */
  const on = {};
  const listen = (/** @type {string} */ t, /** @type {(e: any) => void} */ fn) => {
    on[t] = [...(on[t] ?? []), fn];
  };
  class El {}
  class A extends El {
    href = "http://x.test/slow";
    target = "";
    hasAttribute() {
      return false;
    }
    closest() {
      return this;
    }
  }
  class Form extends El {
    getAttribute() {
      return null;
    }
  }
  const metas = /** @type {Record<string, string>} */ ({
    "live-state": "s",
    "live-reload": "1",
    "live-every": String(o.every ?? 0),
  });
  /** a made-up element, enough for a toast (dialog-toast.mjs) */
  class Node extends El {
    /** @type {any[]} */ kids = [];
    /** @type {Node | null} */ up = null;
    text = "";
    style = {};
    setAttribute() {}
    addEventListener() {}
    replaceChildren() {
      this.kids = [];
    }
    append(/** @type {any[]} */ ...xs) {
      for (const x of xs) {
        this.kids.push(x);
        if (x instanceof Node) {
          x.up = this;
        }
      }
    }
    remove() {
      const up = this.up;
      if (up) {
        up.kids = up.kids.filter((k) => k !== this);
      }
    }
    get children() {
      return this.kids;
    }
    get childNodes() {
      return this.kids;
    }
    get firstElementChild() {
      return this.kids[0];
    }
    get textContent() {
      return this.text;
    }
    set textContent(v) {
      this.text = v;
    }
  }
  const toasts = new Node();
  const page = { reloads: 0, open: "", field: { name: "q", type: "text", value: "", defaultValue: "" } };
  /** @type {Record<string, unknown>} */
  const fakes = {
    Element: El,
    HTMLAnchorElement: A,
    HTMLFormElement: Form,
    window: { addEventListener: listen, scrollY: 0, scrollTo() {} },
    history: { state: null, replaceState() {}, scrollRestoration: "auto" },
    location: { href: "http://x.test/", pathname: "/", search: "", reload: () => (page.reloads += 1) },
    fetch: async (/** @type {string} */ url) => {
      const a = o.answer(url);
      if (a instanceof Error) {
        throw a;
      }
      return typeof a === "number" ? { ok: false, status: a } : { ok: true, status: 200, json: async () => a };
    },
    document: {
      hidden: false,
      readyState: "complete",
      body: {},
      activeElement: null,
      forms: [{ elements: [page.field] }],
      addEventListener: listen,
      getElementById: (/** @type {string} */ id) => (id === "oa-toasts" ? toasts : null),
      getSelection: () => "",
      createElement: () => new Node(),
      querySelectorAll: () => [],
      querySelector(/** @type {string} */ q) {
        const m = /^meta\[name="([a-z-]+)"\]$/.exec(q);
        if (m) {
          return m[1] in metas ? { getAttribute: () => metas[m[1]] } : null;
        }
        return q.startsWith("nav[") || (page.open && q.includes(page.open)) ? {} : null;
      },
    },
  };
  const g = /** @type {Record<string, unknown>} */ (/** @type {unknown} */ (globalThis));
  const was = Object.fromEntries(Object.keys(fakes).map((k) => [k, Object.getOwnPropertyDescriptor(globalThis, k)]));
  for (const [k, v] of Object.entries(fakes)) {
    Object.defineProperty(g, k, { value: v, configurable: true, writable: true });
  }
  mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1_000_000 });
  const mod = await import(`../../../ui/js/lib/live-pulse.mjs?page=${++pages}`);
  return {
    page,
    mod,
    /** the words of each toast shown */
    toasts: () => toasts.kids.map((t) => String(t.kids[0].text)),
    fire: (/** @type {string} */ t, /** @type {object} */ e) => {
      for (const fn of on[t] ?? []) {
        fn(e);
      }
    },
    link: new A(),
    form: new Form(),
    /** let `s` seconds pass, a second at a time, the polls answered in between */
    async pass(/** @type {number} */ s) {
      for (let i = 0; i < s; i++) {
        mock.timers.tick(1000);
        for (let k = 0; k < 20; k++) {
          await Promise.resolve();
        }
      }
    },
    done() {
      mock.timers.reset();
      for (const [k, d] of Object.entries(was)) {
        if (d) {
          Object.defineProperty(globalThis, k, d);
        } else {
          delete g[k];
        }
      }
    },
  };
}
let pages = 0;
const NO_ANSWER = new TypeError("fetch failed");

test("BUG-JS-1: a page that is loading is never cancelled by a reload, for a minute at most", async () => {
  for (const how of ["link", "form"]) {
    let state = "s";
    const p = await livePage({ answer: () => ({ ...PULSE, state }) });
    try {
      await p.pass(6);
      if (how === "link") {
        p.fire("click", { button: 0, target: p.link, defaultPrevented: false });
      } else {
        p.fire("submit", { target: p.form, submitter: null, defaultPrevented: false });
      }
      state = "moved";
      await p.pass(LEAVING_MS / 1000 - 5);
      assert.equal(p.page.reloads, 0, how);
      await p.pass(15);
      assert.equal(p.page.reloads, 1, how);
    } finally {
      p.done();
    }
  }
});

test("BUG-JS-1: a press another handler took over, or Back to this page, holds nothing", async () => {
  let state = "s";
  const p = await livePage({ answer: () => ({ ...PULSE, state }) });
  try {
    await p.pass(6);
    p.fire("click", { button: 0, target: p.link, defaultPrevented: true });
    p.fire("submit", { target: p.form, submitter: null, defaultPrevented: false });
    p.fire("pageshow", { persisted: true });
    state = "moved";
    await p.pass(8);
    assert.equal(p.page.reloads, 1);
  } finally {
    p.done();
  }
});

test("BUG-JS-6: a row picked up by its grip holds the reload until it is dropped", async () => {
  for (const grip of [".lgrip[aria-pressed=true]", ".grip[aria-pressed=true]"]) {
    let state = "s";
    const p = await livePage({ answer: () => ({ ...PULSE, state }) });
    try {
      p.page.open = `, ${grip}`;
      await p.pass(6);
      state = "moved";
      await p.pass(20);
      assert.equal(p.page.reloads, 0, grip);
      p.page.open = "";
      await p.pass(6);
      assert.equal(p.page.reloads, 1, grip);
    } finally {
      p.done();
    }
  }
});

test("BUG-JS-3: with the server away the page waits; it reloads once the server answers", async () => {
  for (const away of [NO_ANSWER, 502]) {
    /** @type {unknown} */
    let answer = away;
    const p = await livePage({ answer: () => answer, every: 10 });
    try {
      await p.pass(300);
      assert.equal(p.page.reloads, 0);
      answer = PULSE;
      await p.pass(80);
      assert.equal(p.page.reloads, 1);
    } finally {
      p.done();
    }
  }
});

test("BUG-JS-3: typed text outlives the fallback's reload, whether pulse fails or the login ended", async () => {
  for (const bad of [500, 401]) {
    const p = await livePage({ answer: () => bad, every: 10 });
    try {
      p.page.field.value = "7";
      await p.pass(200);
      assert.equal(p.page.reloads, 0, String(bad));
      p.page.field.value = "";
      await p.pass(80);
      assert.equal(p.page.reloads, 1, String(bad));
    } finally {
      p.done();
    }
  }
});

const NO_TIME = Object.assign(new Error("too long"), { name: "TimeoutError" });

test("a page that lost the server says so once, and stops when it answers (1.2.9)", async () => {
  /** @type {unknown} */
  let says = PULSE;
  const l = await livePage({ answer: () => says });
  try {
    await l.pass(6);
    assert.equal(l.toasts().length, 0);
    says = NO_ANSWER;
    await l.pass(5);
    assert.equal(l.toasts().length, 0); // one poll with no answer: not yet
    await l.pass(40);
    assert.equal(l.toasts().length, 1);
    assert.match(l.toasts()[0], /^No answer from Optimizearr since \d\d:\d\d\. What this page shows may be old\./);
    says = PULSE;
    await l.pass(60);
    assert.equal(l.toasts().length, 0);
    assert.equal(l.page.reloads, 0);
    says = NO_TIME; // one slow poll is no loss; a second in a row is
    await l.pass(6);
    assert.equal(l.toasts().length, 0);
    await l.pass(12);
    assert.equal(l.toasts().length, 1);
  } finally {
    l.done();
  }
});

test("one slow poll between two answers says nothing (1.2.11)", async () => {
  let n = 0;
  const l = await livePage({ answer: () => [PULSE, NO_TIME, 500, NO_TIME][n++ % 4] });
  try {
    for (let i = 0; i < 40; i++) {
      await l.pass(6);
      assert.equal(l.toasts().length, 0);
    }
    assert.ok(n > 8);
  } finally {
    l.done();
  }
});

test("a login page in front of the server is no answer, and still ends a page's own wait (1.2.11)", async () => {
  /** @type {unknown} */
  let says = new SyntaxError("Unexpected token '<'"); // status 200 with HTML: r.json() throws this
  const l = await livePage({ answer: () => says, every: 10 });
  try {
    await l.pass(6);
    assert.equal(l.toasts().length, 0);
    await l.pass(12);
    assert.match(l.toasts()[0], /^No answer from Optimizearr since /);
    says = PULSE; // logged in again elsewhere
    await l.pass(20);
    assert.equal(l.toasts().length, 0);
    says = { v: 0 }; // JSON, but another program's
    await l.pass(40);
    assert.equal(l.toasts().length, 1);
    await l.pass(80);
    assert.equal(l.page.reloads, 1); // the reload shows the login page, as before
  } finally {
    l.done();
  }
});

test("a slow button's message hears its result, one button after the other (1.2.9)", async () => {
  /** @type {Record<string, unknown>} */
  const act = { a: { done: false, started: 1 }, b: { done: true, started: 1, ok: false }, c: null };
  /** @type {string[]} */
  const asked = [];
  const l = await livePage({
    answer: (url) => {
      const t = new URLSearchParams(url.split("?")[1] ?? "").get("t");
      asked.push(t ?? "");
      return t ? { ...PULSE, act: act[t[0]] } : PULSE;
    },
  });
  /** @type {[string, boolean | null][]} */
  const got = [];
  try {
    for (const k of ["a", "b", "c"]) {
      l.mod.followResult(k.repeat(16), (/** @type {boolean | null} */ ok) => got.push([k, ok]));
    }
    l.mod.followResult("not a token", () => got.push(["x", true]));
    await l.pass(8);
    assert.deepEqual(got, []);
    act.a = { done: true, started: 1, ok: true };
    await l.pass(12);
    assert.deepEqual(got, [
      ["a", true],
      ["b", false],
      ["c", null],
    ]);
    asked.length = 0;
    await l.pass(6);
    assert.deepEqual(new Set(asked), new Set([""]));
  } finally {
    l.done();
  }
});
