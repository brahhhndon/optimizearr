// node:test for the in-place buttons, the confirm dialog, toasts and slow buttons (ui/js/lib/dialog-*.mjs, net.mjs):
// what a press sends, what an answer says, and when the dialog stays away. No page: the DOM parts are faked thinly.
import assert from "node:assert/strict";
import { test } from "node:test";
import { bulkHandled, formPairs, indexAfter } from "../../../ui/js/lib/dialog-rules.mjs";
import { dialogOffered, onSubmit as confirmSubmit } from "../../../ui/js/lib/dialog-confirm.mjs";
import { answerOf } from "../../../ui/js/lib/dialog-inplace.mjs";
import { SLOW_MAX_MS } from "../../../ui/js/lib/dialog-slow.mjs";
import { giveBack, pausableTimer } from "../../../ui/js/lib/dialog-toast.mjs";
import {
  getJSON,
  HttpError,
  LOGIN_WORDS,
  loginEnded,
  postForm,
  pressWords,
  SCRIPT_HEADER,
  serverAnswered,
  statusWords,
  timedOut,
} from "../../../ui/js/lib/net.mjs";

test("a press sends every ticked row: repeats are kept, in order", () => {
  const got = formPairs(
    [
      ["back", "/fix"],
      ["id", "a"],
      ["id", "b"],
      ["id", "c"],
    ],
    null,
  );
  assert.deepEqual(got, [
    ["back", "/fix"],
    ["id", "a"],
    ["id", "b"],
    ["id", "c"],
  ]);
});

test("the pressed button's own name and value go too, on every browser", () => {
  // Hide selected for good: without days=forever the server would hide for 30 days
  assert.deepEqual(formPairs([["id", "a"]], { name: "days", value: "forever" }), [
    ["id", "a"],
    ["days", "forever"],
  ]);
  // a button with no name adds nothing; a file (not a string) never goes
  assert.deepEqual(formPairs([["id", "a"]], { name: "", value: "x" }), [["id", "a"]]);
  assert.deepEqual(formPairs([["f", { size: 1 }]], null), []);
});

test("Hide selected takes rows off the list only when the server hid every one sent", () => {
  assert.ok(bulkHandled(["a", "b"], 2));
  assert.ok(bulkHandled(["a", "a", "b"], 2)); // the server counts each id once
  assert.ok(!bulkHandled(["a", "b"], 1));
  assert.ok(!bulkHandled(["a", "b"], true));
  assert.ok(!bulkHandled(["a", "b"], undefined));
  assert.ok(!bulkHandled([], 0));
});

test("Unstage of a move that shifted several ranks moves the rows after each of them up", () => {
  assert.deepEqual(
    [0, 2, 4, 6].map((i) => indexAfter(i, [1, 3, 5])),
    [0, 1, 2, 3],
  );
  assert.equal(indexAfter(3, []), 3);
});

test("postForm sends repeated fields as pairs, with the script header, only to JS_POSTS", async () => {
  /** @type {{url: string, init: RequestInit}[]} */
  const calls = [];
  const g = /** @type {any} */ (globalThis);
  g.document = { querySelector: () => null };
  g.fetch = async (/** @type {string} */ url, /** @type {RequestInit} */ init) => {
    calls.push({ url, init });
    return { status: 200 };
  };
  try {
    await postForm("/fix/ignore-bulk", [
      ["id", "a"],
      ["id", "b"],
      ["days", "30"],
    ]);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/fix/ignore-bulk");
    assert.equal(String(calls[0].init.body), "id=a&id=b&days=30");
    assert.equal(/** @type {Record<string, string>} */ (calls[0].init.headers)[SCRIPT_HEADER], "1");
    await assert.rejects(postForm("/act", [["do", "x"]]));
    await assert.rejects(postForm("/changes/apply", {}));
    assert.equal(calls.length, 1); // a route outside JS_POSTS is never fetched
  } finally {
    delete g.fetch;
    delete g.document;
  }
});

test("an expired login says to log in again, in place and in reads", async () => {
  const notJson = async () => {
    throw new SyntaxError("not JSON");
  };
  const a401 = await answerOf(/** @type {Response} */ (/** @type {unknown} */ ({ status: 401, json: notJson })));
  assert.equal(a401.ok, false);
  assert.equal(a401.error, LOGIN_WORDS);
  assert.match(LOGIN_WORDS, /log in again/);
  const a502 = await answerOf(/** @type {Response} */ (/** @type {unknown} */ ({ status: 502, json: notJson })));
  assert.match(String(a502.error), /HTTP 502/);
  const said = { ok: false, error: "Press this button with the page reloaded" };
  const a403 = await answerOf(
    /** @type {Response} */ (/** @type {unknown} */ ({ status: 403, json: async () => said })),
  );
  assert.equal(a403, said); // the server's own words
  assert.equal(statusWords(401, "x"), LOGIN_WORDS);
  assert.equal(statusWords(500, "x"), "x");
  assert.ok(loginEnded(new HttpError("/ui/api/pulse: HTTP 401", 401)));
  assert.ok(!loginEnded(new HttpError("/ui/api/pulse: HTTP 503", 503)));
  assert.ok(!loginEnded(new Error("HTTP 401")));
});

test("the confirm dialog is offered only when the server says on and the page is a secure context", () => {
  assert.ok(dialogOffered("on", true));
  assert.ok(!dialogOffered("on", false)); // plain http on another host: the confirm page loads as a page
  assert.ok(!dialogOffered(null, true)); // no meta tag
  assert.ok(!dialogOffered(undefined, true));
  assert.ok(!dialogOffered("off", true));
});

test("without the dialog a confirm button's press is left alone: no target, no dialog", () => {
  const g = /** @type {any} */ (globalThis);
  class FakeForm {
    constructor() {
      /** @type {string[]} */
      this.set = [];
    }
    /** @param {string} n */
    hasAttribute(n) {
      return n === "data-dialog";
    }
    /** @param {string} n */
    setAttribute(n) {
      this.set.push(n);
    }
  }
  g.HTMLFormElement = FakeForm;
  try {
    for (const [meta, secure] of [
      ["on", false],
      [null, true],
    ]) {
      g.document = { querySelector: () => (meta === null ? null : { getAttribute: () => meta }) };
      g.window = { isSecureContext: secure };
      const form = new FakeForm();
      confirmSubmit(
        /** @type {SubmitEvent} */ (
          /** @type {unknown} */ ({ target: form, defaultPrevented: false, submitter: null })
        ),
      );
      assert.deepEqual(form.set, [], `${meta} ${secure}`);
    }
  } finally {
    delete g.HTMLFormElement;
    delete g.document;
    delete g.window;
  }
});

test("a toast waits while it is hovered or focused, then runs out the time it had left", () => {
  let t = 0;
  /** @type {{at: number, fn: () => void} | null} */
  let pending = null;
  let fired = 0;
  const clock = {
    now: () => t,
    set: (/** @type {() => void} */ fn, /** @type {number} */ ms) => {
      pending = { at: t + ms, fn };
      return pending;
    },
    clear: () => {
      pending = null;
    },
  };
  const run = (/** @type {number} */ to) => {
    t = to;
    const p = /** @type {{at: number, fn: () => void} | null} */ (pending);
    if (p && p.at <= t) {
      pending = null;
      p.fn();
    }
  };
  const timer = pausableTimer(8000, () => fired++, clock);
  run(3000);
  timer.pause(); // the pointer is over it: 5,000 ms left
  timer.pause(); // and the focus is in it
  run(60000);
  assert.equal(fired, 0);
  timer.resume(); // the pointer left; the focus is still in it
  run(70000);
  assert.equal(fired, 0);
  timer.resume(); // the focus left too
  run(74999);
  assert.equal(fired, 0);
  run(75000);
  assert.equal(fired, 1);
  timer.resume(); // a leave without an enter changes nothing
  run(200000);
  assert.equal(fired, 1);
});

test("a slow button works again after a few minutes if its page never comes", () => {
  assert.ok(SLOW_MAX_MS >= 2 * 60 * 1000); // longer than Interactive Search's usual 1–2 min
  assert.ok(SLOW_MAX_MS <= 5 * 60 * 1000);
});

/** a busy button as quick-forms.mjs leaves it */
function busyButton(/** @type {Record<string, string>} */ data = {}) {
  /** @type {string[]} */
  const classes = ["qk-busy"];
  return {
    dataset: /** @type {DOMStringMap} */ ({ qkWords: "Hide 30 days", ...data }),
    disabled: true,
    tagName: "BUTTON",
    textContent: /** @type {string | null} */ ("Working…"),
    busy: true,
    removeAttribute(/** @type {string} */ n) {
      if (n === "aria-busy") {
        this.busy = false;
      }
    },
    classList: {
      remove: (/** @type {string} */ c) => {
        const i = classes.indexOf(c);
        if (i >= 0) {
          classes.splice(i, 1);
        }
      },
    },
    classes,
  };
}

test("cr2 M2: a review card's Hide that worked stays off once the busy words are cleared", () => {
  const done = busyButton({ oaDone: "1" });
  giveBack(done);
  assert.equal(done.disabled, true);
  assert.equal(done.textContent, "Hide 30 days");
  assert.equal(done.busy, false);
  assert.deepEqual(done.classes, []);
  const again = busyButton();
  giveBack(again);
  assert.equal(again.disabled, false); // any other in-place press works again
  assert.equal(again.textContent, "Hide 30 days");
});

test("a press or a read stops waiting at its limit, and a press says it may have been done (1.2.9)", async () => {
  const g = /** @type {any} */ (globalThis);
  /** @type {(AbortSignal | null | undefined)[]} */
  const signals = [];
  const limits = /** @type {number[]} */ ([]);
  const was = AbortSignal.timeout;
  AbortSignal.timeout = (ms) => {
    limits.push(ms);
    return was.call(AbortSignal, 1);
  };
  g.document = { querySelector: () => null };
  g.fetch = (/** @type {string} */ _url, /** @type {RequestInit} */ init) => {
    signals.push(init.signal);
    return new Promise((_, no) => {
      init.signal?.addEventListener("abort", () => no(init.signal?.reason));
    });
  };
  const keep = setInterval(() => {}, 1000);
  try {
    const e = await postForm("/fix/ignore", {}).catch((/** @type {unknown} */ x) => x);
    assert.ok(timedOut(e));
    assert.equal(pressWords(e), "No answer yet. It may still have been done: reload the page to see.");
    assert.match(pressWords(new TypeError("no")), /couldn't be reached/);
    const r = await getJSON("/ui/api/pulse", undefined, 10000).catch((/** @type {unknown} */ x) => x);
    assert.equal(serverAnswered(r), false);
    void getJSON("/api/what-if");
    assert.equal(signals[2], undefined); // no limit unless asked for
    assert.deepEqual(limits, [30000, 10000]);
    // Chrome 103 to 123 name the time limit an AbortError
    const old = Object.assign(new Error("aborted"), { name: "AbortError" });
    assert.ok(timedOut(old) && !serverAnswered(old));
    // Safari before 16 has no time limit: the press is sent all the same, and waits
    // @ts-expect-error an older browser
    AbortSignal.timeout = undefined;
    void postForm("/fix/ignore", {});
    void getJSON("/ui/api/pulse", undefined, 10000);
    assert.equal(signals.length, 5);
    assert.equal(signals[3] ?? signals[4], undefined);
    // a proxy's own errors for a server that is away
    assert.ok(![502, 504, 520, 530].some((s) => serverAnswered(new HttpError("away", s))));
    assert.ok([500, 401, 531].every((s) => serverAnswered(new HttpError("its own", s))));
    // a login page in front of the server: status 200, but no JSON
    g.fetch = async () => new Response("<!doctype html><form>", { status: 200 });
    assert.equal(serverAnswered(await getJSON("/ui/api/pulse").catch((/** @type {unknown} */ x) => x)), false);
  } finally {
    clearInterval(keep);
    AbortSignal.timeout = was;
    delete g.fetch;
    delete g.document;
  }
});
