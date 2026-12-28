// node:test for what three page modules do on an event (ui/js/lib/quick-table.mjs, power-trends.mjs, ladder-edit.mjs):
// the sort click, the filter box's note, the chart's readout and a held Alt+arrow. The rules each uses have their own
// tests; these hold the calls. The page is faked thinly: elements with attributes, a map of queries and listeners.
import assert from "node:assert/strict";
import { mock, test } from "node:test";
// the modules these three import, loaded while there is no page
import "../../../ui/js/lib/dialog-inplace.mjs";
import "../../../ui/js/lib/dialog-toast.mjs";
import "../../../ui/js/lib/live-pulse.mjs";
import "../../../ui/js/lib/quick-bulk.mjs";

const g = /** @type {any} */ (globalThis);

/** an element: attributes, the answers querySelector gives, listeners, and what was put in it */
class El {
  /** @param {Record<string, any>} [own] @param {Record<string, any>} [finds] @param {Record<string, string>} [attrs] */
  constructor(own = {}, finds = {}, attrs = {}) {
    this.finds = finds;
    this.attrs = { ...attrs };
    /** @type {Record<string, ((ev: any) => void)[]>} */
    this.on = {};
    /** @type {any[]} */
    this.kids = [];
    this.dataset = {};
    this.style = {};
    const names = new Set();
    this.classList = {
      add: (/** @type {string[]} */ ...n) => n.forEach((x) => names.add(x)),
      remove: (/** @type {string[]} */ ...n) => n.forEach((x) => names.delete(x)),
      contains: (/** @type {string} */ n) => names.has(n),
      toggle: (/** @type {string} */ n, /** @type {boolean} */ yes) => (yes ? names.add(n) : names.delete(n)),
    };
    Object.assign(this, own);
  }
  /** @param {string} n */
  getAttribute(n) {
    return this.attrs[n] ?? null;
  }
  /** @param {string} n */
  hasAttribute(n) {
    return n in this.attrs;
  }
  /** @param {string} n @param {string} v */
  setAttribute(n, v) {
    this.attrs[n] = v;
  }
  /** @param {string} n */
  removeAttribute(n) {
    delete this.attrs[n];
  }
  /** @param {string} s */
  querySelector(s) {
    const f = this.finds[s];
    return (Array.isArray(f) ? f[0] : f) ?? null;
  }
  /** @param {string} s */
  querySelectorAll(s) {
    return this.finds[s] ?? [];
  }
  /** @param {string} s */
  closest(s) {
    return this.finds[`^${s}`] ?? null;
  }
  /** @param {string} t @param {(ev: any) => void} f */
  addEventListener(t, f) {
    this.on[t] = [...(this.on[t] ?? []), f];
  }
  /** @param {string} t @param {any} ev */
  fire(t, ev) {
    for (const f of this.on[t] ?? []) {
      f(ev);
    }
  }
  /** @param {any[]} k */
  append(...k) {
    this.kids.push(...k);
  }
  /** @param {any[]} k */
  before(...k) {
    this.put = k;
  }
  /** @param {any[]} k */
  after(...k) {
    this.put = k;
  }
  /** @param {any} k */
  appendChild(k) {
    this.kids.push(k);
  }
  replaceChildren() {
    this.kids = [];
  }
  getBoundingClientRect() {
    return { left: 0, top: 0, bottom: 10, width: 100, height: 10 };
  }
}
class Form extends El {}
class Input extends El {}
class Table extends El {}
class Row extends El {}
class Cell extends El {}
class Anchor extends El {}
class Svg extends El {}

/** the page: its queries' answers, and every element class the modules ask about */
function page(/** @type {Record<string, any>} */ finds) {
  const made = /** @type {El[]} */ ([]);
  const make = (/** @type {string} */ tag) => {
    const e = new El({ tag });
    made.push(e);
    return e;
  };
  const makeNS = (/** @type {any} */ _n, /** @type {string} */ t) => make(t);
  g.document = new El({ body: new El(), createElement: make, createElementNS: makeNS, dispatchEvent() {} }, finds);
  g.window = g;
  g.location = { pathname: "/upgrades", search: "", hash: "", reload() {} };
  g.history = { state: null, replaceState() {} };
  Object.assign(g, {
    Element: El,
    HTMLElement: El,
    HTMLFormElement: Form,
    HTMLInputElement: Input,
    HTMLTableElement: Table,
    HTMLTableRowElement: Row,
    HTMLTableCellElement: Cell,
    HTMLAnchorElement: Anchor,
    HTMLDetailsElement: class extends El {},
    HTMLButtonElement: class extends El {},
    HTMLSelectElement: class extends El {},
    SVGSVGElement: Svg,
    addEventListener() {},
  });
  return made;
}

test("Trends: the readout names the values of the day pointed at, not another day's", async () => {
  const chart = (/** @type {string} */ lib, /** @type {string} */ vals, /** @type {string} */ days) =>
    new Svg(
      { namespaceURI: "svg" },
      { polyline: [], "^tr[data-lib]": new El({}, {}, { "data-lib": lib }) },
      { "data-vals": vals, "data-days": days, "data-series": "misscored" },
    );
  const table = new Table();
  const a = chart("films", "10,20,30", "2026-12-01,2026-12-02,2026-12-03");
  const b = chart("shows", "7,9", "2026-12-01,2026-12-03"); // no audit on the 2nd
  const made = page({ "table[data-oa=trends]": table, "main svg.spark[data-vals]": [a, b] });
  await import("../../../ui/js/lib/power-trends.mjs");
  const svg = /** @type {any} */ (made.find((e) => e.attrs.class === "tcsvg"));
  const read = /** @type {any} */ (made.find((e) => String(/** @type {any} */ (e).className).includes("tcread")));
  svg.fire("pointermove", { clientX: 0 });
  assert.match(read.textContent, /films 10 · shows 7$/);
  svg.fire("pointermove", { clientX: 50 });
  assert.match(read.textContent, /films 20$/);
  svg.fire("pointermove", { clientX: 100 });
  assert.match(read.textContent, /films 30 · shows 9$/);

  // 1.2.10 (X7-1): a tap, a finger lifted, the keys, and what a screen reader is told
  const resting = "Tap or point at the chart for each day's values. The arrow keys work too.";
  svg.fire("pointerleave", { pointerType: "mouse" });
  assert.equal(read.textContent, resting);
  svg.fire("pointerdown", { clientX: 50 });
  svg.fire("pointerleave", { pointerType: "touch" });
  assert.match(read.textContent, /films 20$/);
  svg.fire("blur", {});
  assert.equal(read.textContent, resting);
  assert.deepEqual([svg.attrs.role, svg.attrs.tabindex], ["slider", "0"]);
  assert.deepEqual([svg.attrs["aria-valuemin"], svg.attrs["aria-valuemax"]], ["0", "2"]);
  const key = (/** @type {string} */ k, /** @type {Record<string, boolean>} */ held = {}) => {
    let stopped = false;
    svg.fire("keydown", { key: k, ...held, preventDefault: () => (stopped = true) });
    return stopped;
  };
  /** @type {[string, string, RegExp][]} */
  const steps = [
    ["Home", "0", /films 10 · shows 7$/],
    ["ArrowLeft", "0", /films 10 · shows 7$/],
    ["ArrowRight", "1", /films 20$/],
    ["End", "2", /films 30 · shows 9$/],
    ["ArrowRight", "2", /films 30 · shows 9$/],
    ["ArrowDown", "1", /films 20$/],
    ["ArrowUp", "2", /films 30 · shows 9$/],
  ];
  for (const [k, now, said] of steps) {
    assert.equal(key(k), true, k);
    assert.equal(svg.attrs["aria-valuenow"], now, k);
    assert.match(svg.attrs["aria-valuetext"], said, k);
    assert.equal(read.textContent, svg.attrs["aria-valuetext"], k);
  }
  key("Home");
  assert.equal(key("Tab"), false);
  for (const held of ["altKey", "ctrlKey", "metaKey"]) {
    assert.equal(key("End", { [held]: true }), false, held);
  }
  assert.equal(svg.attrs["aria-valuenow"], "0");
  // a library taken away: the last day is picked again; with none left a key does nothing
  const toggles = /** @type {any[]} */ (made).filter((e) => e.className === "small tcleg");
  toggles[0].fire("click", {});
  assert.deepEqual([svg.attrs["aria-valuenow"], svg.attrs["aria-valuemax"]], ["2", "2"]);
  toggles[1].fire("click", {});
  assert.deepEqual([key("Home"), svg.attrs["aria-valuetext"], svg.attrs["aria-valuemax"]], [false, "No library picked", "0"]);
});

test("a table with only part of its list leaves the sort to the server; the filter box says what it can't show", async () => {
  /** @param {string[]} words @param {string | null} part the mark of a table that holds only part of its list */
  const sortable = (words, part) => {
    const link = new Anchor({}, {}, { href: "/upgrades?sort=title&dir=asc" });
    const th = new Cell({}, { "a.srt": link });
    const head = new Row({ cells: [th] }, { ":scope > th": th });
    const body = new El();
    const rows = words.map((w) => new Row({ textContent: w, parentNode: body, cells: [new Cell({ textContent: w })] }));
    const t = new Table({ rows: [head, ...rows], tBodies: [body] }, part ? { "^.virton, [data-part]": part } : {});
    for (const r of [head, ...rows]) {
      r.finds["^table"] = t;
    }
    Object.assign(th, { parentElement: head });
    link.finds = { "^th a.srt": link, "^th": th, "^table": t };
    return { body, link, t };
  };
  const box = new Input({ value: "dune" });
  const form = new Form({ method: "get" }, { "input[type=search][name=q]": box });
  const whole = sortable(["b", "a"], null);
  const part = sortable(["b", "a"], "part");
  const main = new El({}, { table: [whole.t] });
  page({ "form.filters": [form], main });
  await import("../../../ui/js/lib/quick-table.mjs");

  const press = (/** @type {any} */ target) => {
    let stopped = false;
    g.document.fire("click", { button: 0, target, preventDefault: () => (stopped = true) });
    return stopped;
  };
  assert.equal(press(whole.link), true); // sorted here
  assert.deepEqual(
    whole.body.kids.map((/** @type {any} */ r) => r.textContent),
    ["a", "b"],
  );
  assert.equal(press(part.link), false); // the link loads the server's order
  assert.deepEqual(part.body.kids, []);

  mock.timers.enable({ apis: ["setTimeout"] });
  try {
    const note = /** @type {any} */ (form).put[0];
    box.value = "";
    box.fire("input", {});
    mock.timers.tick(200);
    assert.equal(note.textContent, "Press Enter to see the whole list.");
  } finally {
    mock.timers.reset();
  }
});

test("Ladder: the open library's chip is in view, and the focus is on the next Unstage after a load (1.1.8)", async () => {
  const strip = new El({ scrollWidth: 900, clientWidth: 300, scrollLeft: 0 });
  strip.getBoundingClientRect = () => ({ left: 10, top: 0, bottom: 40, width: 300, height: 40 });
  const chip = new El({ parentElement: strip });
  chip.getBoundingClientRect = () => ({ left: 510, top: 0, bottom: 40, width: 100, height: 40 });
  /** @type {any} */
  let focused = null;
  const fold = new g.HTMLDetailsElement();
  const btn = () => {
    const b = new El({}, { "^details": fold });
    /** @type {any} */ (b).focus = () => {
      focused = b;
    };
    return b;
  };
  const all = [btn(), btn()];
  const h2 = btn();
  const finds = {
    "table[data-oa=ladder]": new Table(),
    ".lchips .lchip.on": chip,
    ".lstagedp li form button": all,
    ".lstagedp h2": h2,
  };
  const load = async (/** @type {number} */ n, /** @type {string} */ ctl) => {
    page(finds);
    g.HTMLDetailsElement = fold.constructor;
    const key = "ladderFocus";
    g.history = {
      state: { [key]: { row: "", ctl } },
      replaceState(/** @type {any} */ s) {
        this.state = s;
      },
    };
    await import(`../../../ui/js/lib/ladder-edit.mjs?load=${n}`);
    return g.history.state[key];
  };
  await load(1, "unstage:0");
  assert.equal(/** @type {any} */ (strip).scrollLeft, 400); // the chip in the middle of the strip
  assert.equal(focused, all[0]);
  assert.equal(/** @type {any} */ (fold).open, true);
  assert.deepEqual(await load(2, "unstage:7"), { row: "", ctl: "unstage:7" }); // kept for the next load of its own
  assert.equal(focused, all[1]); // the last one, when the pressed one was the last
  finds[".lstagedp li form button"] = [];
  await load(3, "unstage:0");
  assert.equal(focused, h2); // nothing left: the bar's heading
});

test("Ladder: Alt+arrow held down sends one move", async () => {
  const form = new Form({}, {}, { action: "/changes/rank-place", "data-inplace": "" });
  const row = new Row({}, { "form:has(input[name=do][value=up])": form });
  row.finds["^[data-kind]"] = row;
  const table = new Table();
  page({ "table[data-oa=ladder]": table });
  g.FormData = class {
    *[Symbol.iterator]() {
      yield ["do", "up"];
    }
  };
  /** @type {string[]} */
  const sent = [];
  g.fetch = (/** @type {string} */ url) => {
    sent.push(url);
    return new Promise(() => {}); // on its way
  };
  try {
    await import("../../../ui/js/lib/ladder-edit.mjs");
    const down = (/** @type {boolean} */ repeat) =>
      table.fire("keydown", { altKey: true, key: "ArrowUp", repeat, target: row, preventDefault() {} });
    down(true); // the key was already held when the page loaded
    assert.deepEqual(sent, []);
    down(false);
    down(true);
    down(false); // the first is still on its way
    assert.deepEqual(sent, ["/changes/rank-place"]);
  } finally {
    delete g.fetch;
    delete g.FormData;
  }
});
