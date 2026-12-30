// @ts-check
// Live checks while a form is being filled in (1.1.0 PR 7). They read and advise; they never save or send a form:
//   - Settings → Schedule: a job's When, as the save would read it, and when it would run next (GET
//     /ui/api/schedule-preview, the server's own checks and words, service.py schedule_preview).
//     Typing in one of its fields picks that field's button (1.2.10), as in Settings → Safety checks.
//   - a quality size (Profiles → Quality size): min ≤ preferred ≤ max as typed (sizeProblem). The browser holds the
//     form until it is right; the server checks it again when it is staged.
//   - a number field with limits (Settings, the setup wizard): the browser's own message under the field as it is typed.
// "Save and test" stays the form it is: it saves a key, and script never saves.

import { pickTyped, sizeProblem } from "./dialog-rules.mjs";
import { setText } from "./dom.mjs";
import { getJSON, LOGIN_WORDS, loginEnded } from "./net.mjs";

const PREVIEW_PATH = "/ui/api/schedule-preview";
const FIELDS = ["kind", "at", "wd", "every", "unit", "cron"];
const WAIT_MS = 400;

/**
 * A note under a field or a form, made once: polite, text only.
 * @param {Element} after where it goes (after this element)
 * @param {string} cls
 * @returns {HTMLElement}
 */
function noteAfter(after, cls) {
  const next = after.nextElementSibling;
  if (next instanceof HTMLElement && next.classList.contains(cls)) {
    return next;
  }
  const p = document.createElement("span"); // a span: it may sit inside a <label>
  p.className = `live-note ${cls}`;
  p.setAttribute("aria-live", "polite");
  after.after(p);
  return p;
}

// ---------------------------------------------------------------- a field picks its own button
/** @type {{[k: string]: string}} */
const WHEN_BUTTON = { at: "at", wd: "at", every: "every", unit: "every", cron: "cron" };

/**
 * @param {Element} box holds the buttons and their fields
 * @param {(name: string) => string | undefined} buttonOf
 */
function typingPicks(box, buttonOf) {
  box.addEventListener("input", (ev) => {
    const el = ev.target;
    if (!(el instanceof HTMLInputElement || el instanceof HTMLSelectElement)) {
      return;
    }
    const fields = [...box.querySelectorAll("input, select")].filter(
      (x) => x instanceof HTMLInputElement || x instanceof HTMLSelectElement,
    );
    for (const f of pickTyped(fields, buttonOf, el)) {
      const note = f.nextElementSibling;
      if (note instanceof HTMLElement && note.classList.contains("num-check")) {
        setText(note, ""); // it was about the value just taken back
      }
    }
  });
}

function setUpGuards() {
  for (const box of document.querySelectorAll("fieldset.hguard")) {
    typingPicks(box, (name) => (name.startsWith("p_") ? "read" : undefined));
  }
}

// ---------------------------------------------------------------- Settings → Schedule
/**
 * @param {HTMLDetailsElement} box one job's When fold
 * @param {string} job
 */
function schedulePreview(box, job) {
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let timer;
  let asked = 0;
  const last = box.lastElementChild ?? box;
  const note = noteAfter(last, "when-preview");
  const read = () => {
    /** @type {Record<string, string>} */
    const q = { job };
    for (const k of FIELDS) {
      const els = box.querySelectorAll(`[name="${k}_${job}"]`);
      for (const el of els) {
        if (el instanceof HTMLInputElement && el.type === "radio") {
          if (el.checked) {
            q[k] = el.value;
          }
        } else if (el instanceof HTMLInputElement || el instanceof HTMLSelectElement) {
          q[k] = el.value;
        }
      }
    }
    return q;
  };
  const ask = async () => {
    const mine = ++asked;
    /** @type {{ok?: boolean, words?: unknown, next?: unknown, error?: unknown}} */
    let a;
    try {
      a = /** @type {typeof a} */ (await getJSON(PREVIEW_PATH, read()));
    } catch (e) {
      if (mine === asked) {
        note.classList.add("bad");
        setText(note, loginEnded(e) ? LOGIN_WORDS : "Can't check this now. Save checks it.");
      }
      return;
    }
    if (mine !== asked) {
      return; // a newer edit asked again
    }
    note.classList.toggle("bad", !a.ok);
    if (!a.ok) {
      setText(note, a.error ?? "");
      return;
    }
    setText(
      note,
      `Saves as: ${a.words ?? ""}${a.next ? `. Next run: ${a.next}` : ""}. Nothing is saved until you press Save.`,
    );
  };
  const later = () => {
    clearTimeout(timer);
    asked += 1; // C11-3: an answer on its way is about the time before this edit, and so is the one on show
    note.classList.remove("bad");
    setText(note, "");
    timer = setTimeout(() => void ask(), WAIT_MS);
  };
  box.addEventListener("input", later);
  box.addEventListener("change", later);
  box.addEventListener("toggle", () => {
    if (box.open) {
      later();
    }
  });
  if (box.open) {
    later();
  }
}

function setUpSchedule() {
  for (const box of document.querySelectorAll("details.when")) {
    const radio = box.querySelector('input[type="radio"][name^="kind_"]');
    const job = radio instanceof HTMLInputElement ? radio.name.slice(5) : "";
    if (box instanceof HTMLDetailsElement && /^[a-z][a-z0-9-]{0,40}$/.test(job)) {
      typingPicks(box, (name) => (name.endsWith(`_${job}`) ? WHEN_BUTTON[name.slice(0, -job.length - 1)] : undefined));
      schedulePreview(box, job);
    }
  }
}

// ---------------------------------------------------------------- quality sizes
/** @param {HTMLFormElement} form */
function sizeCheck(form) {
  /** @param {string} n */
  const field = (n) => form.querySelector(`input[name="${n}"]`);
  const lo = field("min");
  const mid = field("preferred");
  const hi = field("max");
  if (!(lo instanceof HTMLInputElement && mid instanceof HTMLInputElement && hi instanceof HTMLInputElement)) {
    return;
  }
  const note = noteAfter(form.querySelector(".ctl") ?? hi, "size-check");
  const check = () => {
    const bad = sizeProblem(lo.value, mid.value, hi.value);
    for (const el of [lo, mid, hi]) {
      el.setCustomValidity("");
    }
    note.classList.toggle("bad", Boolean(bad));
    setText(note, bad ? bad.text : "");
    if (bad) {
      ({ min: lo, preferred: mid, max: hi })[bad.field].setCustomValidity(bad.text);
    }
  };
  form.addEventListener("input", check);
}

function setUpSizes() {
  for (const form of document.querySelectorAll("form.pstage")) {
    if (form instanceof HTMLFormElement && form.querySelector('input[name="section"][value="sizes"]')) {
      sizeCheck(form);
    }
  }
}

// ---------------------------------------------------------------- number fields with limits
function setUpNumbers() {
  document.addEventListener("input", (ev) => {
    const el = ev.target;
    if (!(el instanceof HTMLInputElement) || el.type !== "number" || !el.form || el.form.method !== "post") {
      return;
    }
    const msg = el.validity.valid ? "" : el.validationMessage;
    const next = el.nextElementSibling;
    if (!msg && !(next instanceof HTMLElement && next.classList.contains("num-check"))) {
      return;
    }
    const note = noteAfter(el, "num-check");
    note.classList.toggle("bad", Boolean(msg));
    setText(note, msg);
  });
}

if (typeof document !== "undefined") {
  setUpGuards();
  setUpSchedule();
  setUpSizes();
  setUpNumbers();
}
