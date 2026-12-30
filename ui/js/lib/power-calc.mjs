// @ts-check
// The arithmetic behind PR 8's power features, with no page in it (dev/js/test/power-calc.test.mjs runs it in Node):
// where a dragged rank lands, which rows of a long list are on screen, which
// sidebar pages match what is typed, and where a pointer sits on a chart.

/** @typedef {{ token: string, score: number }} Place a place a rank can go (the Place list's option) */

/**
 * The Ladder (1.1.2 preview): the place a row dropped between two rows takes, from its own Place list. A place
 * between the two scores wins; else one level with a neighbor (an x265 rank's "with" place). It never goes past the
 * drop: moving up, the lowest that fits; moving down, the highest. Its own score now is never a move.
 * @param {Place[]} places
 * @param {number | null} above the score of the row above the drop, null at the top
 * @param {number | null} below the score of the row below it, null at the bottom
 * @param {number} current the row's score now
 * @returns {Place | null} null when no place fits there
 */
export function ladderPick(places, above, below, current) {
  const up = above === null || current < above;
  const fits = places.filter(
    (p) =>
      Number.isFinite(p.score) &&
      p.score !== current &&
      (above === null || p.score <= above) &&
      (below === null || p.score >= below),
  );
  const inside = fits.filter((p) => (above === null || p.score < above) && (below === null || p.score > below));
  const pool = inside.length ? inside : fits;
  if (!pool.length) {
    return null;
  }
  return pool.reduce((best, p) => ((up ? p.score < best.score : p.score > best.score) ? p : best));
}

/**
 * Which gap between the rows a drag is over (0: above the first). A row lifted out of a level several ranks share
 * stays among the rows (`keep`, its index; -1: none): over that row no gap is chosen (-1), however tall its open fold
 * is; just above or just below it is a real move, out of the level.
 * @param {{ top: number, bottom: number }[]} boxes the rows a drop can go between, top to bottom
 * @param {number} y the pointer
 * @param {number} [keep]
 * @returns {number}
 */
export function gapAt(boxes, y, keep = -1) {
  const own = boxes[keep];
  if (own && y >= own.top && y <= own.bottom) {
    return -1;
  }
  const at = boxes.findIndex((b) => y < (b.top + b.bottom) / 2);
  return at < 0 ? boxes.length : at;
}

/**
 * The gap an arrow key goes to. From no gap (-1, a rank still in its shared level's row, `keep`): up is the gap just
 * above that row, down the one just below it.
 * @param {number} at
 * @param {boolean} up
 * @param {number} count how many rows
 * @param {number} [keep]
 * @returns {number}
 */
export function gapStep(at, up, count, keep = -1) {
  if (at < 0) {
    return up ? keep : keep + 1;
  }
  return Math.min(count, Math.max(0, at + (up ? -1 : 1)));
}

/**
 * The rows of a long list to draw, from where the list's top is on screen: the top edge of the empty row above the
 * drawn ones (power-virt.mjs's spacer), which stays where the list starts however tall the spacer is. (Its bottom edge
 * moves with the spacer's height, and a window measured from it jumped back to the list's start every other draw.)
 * @param {number[]} heights each row's height
 * @param {number} listTop the list's top relative to the view (getBoundingClientRect().top of the spacer)
 * @param {number} viewHeight
 * @param {number} extra
 */
export function windowAt(heights, listTop, viewHeight, extra) {
  return visibleRange(heights, -listTop, viewHeight, extra);
}

/**
 * The rows of a long list to draw: those within the view, and `extra` pixels above and below it.
 * @param {number[]} heights each row's height (measured, or a guess)
 * @param {number} viewTop the view's top, measured from the list's top (negative while the list is below the view)
 * @param {number} viewHeight
 * @param {number} extra
 * @returns {{ start: number, end: number, padTop: number, padBottom: number }} rows start..end-1, and the space the
 * rows not drawn take above and below them
 */
export function visibleRange(heights, viewTop, viewHeight, extra) {
  const lo = viewTop - extra;
  const hi = viewTop + viewHeight + extra;
  let y = 0;
  let start = heights.length;
  let padTop = 0;
  for (let i = 0; i < heights.length; i += 1) {
    if (y + heights[i] > lo) {
      start = i;
      padTop = y;
      break;
    }
    y += heights[i];
  }
  if (start === heights.length) {
    padTop = y;
  }
  let end = start;
  y = padTop;
  while (end < heights.length && y < hi) {
    y += heights[end];
    end += 1;
  }
  let rest = 0;
  for (let i = end; i < heights.length; i += 1) {
    rest += heights[i];
  }
  return { start, end, padTop, padBottom: rest };
}

/**
 * The words of a filter or a search, lowercased, accents dropped.
 * @param {string} q
 * @returns {string[]}
 */
export function words(q) {
  return String(q || "")
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

/**
 * Does a row's text hold every word of the filter?
 * @param {string} text
 * @param {string[]} want words()
 * @returns {boolean}
 */
export function holdsAll(text, want) {
  if (!want.length) {
    return true;
  }
  const have = words(text).join(" ");
  return want.every((w) => have.includes(w));
}

/** @typedef {{ label: string, href: string }} PageLink */

/**
 * The sidebar's pages that match what is typed: a page whose name starts with it first, then one with a word that
 * starts with it, then one that holds it; at most `max`.
 * @param {PageLink[]} pages
 * @param {string} q
 * @param {number} max
 * @returns {PageLink[]}
 */
export function matchPages(pages, q, max) {
  const w = words(q);
  if (!w.length) {
    return [];
  }
  const joined = w.join(" ");
  /** @type {[number, number, PageLink][]} */
  const hits = [];
  pages.forEach((p, i) => {
    const name = words(p.label).join(" ");
    let rank = -1;
    if (name.startsWith(joined)) {
      rank = 0;
    } else if (w.every((x) => name.split(" ").some((n) => n.startsWith(x)))) {
      rank = 1;
    } else if (w.every((x) => name.includes(x))) {
      rank = 2;
    }
    if (rank >= 0) {
      hits.push([rank, i, p]);
    }
  });
  hits.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const seen = new Set();
  /** @type {PageLink[]} */
  const out = [];
  for (const [, , p] of hits) {
    if (!seen.has(p.href) && out.length < max) {
      seen.add(p.href);
      out.push(p);
    }
  }
  return out;
}

/**
 * The point of a series nearest a pointer across a chart.
 * @param {number} n the series' points
 * @param {number} width the chart's width
 * @param {number} x the pointer, from the chart's left
 * @returns {number} the point's index (-1 with no points)
 */
export function nearestIndex(n, width, x) {
  if (n < 1) {
    return -1;
  }
  if (n === 1 || width <= 0) {
    return 0;
  }
  return Math.min(n - 1, Math.max(0, Math.round((x / width) * (n - 1))));
}

/**
 * A spark's numbers from its data-vals ("1,2.5,3"): numbers only, anything else dropped.
 * @param {string | null} text
 * @returns {number[]}
 */
export function parseVals(text) {
  return String(text || "")
    .split(",")
    .filter((x) => x.trim() !== "")
    .map(Number)
    .filter(Number.isFinite);
}

/**
 * A day as a number, so two days subtract to the days between them.
 * @param {string} day YYYY-MM-DD
 * @returns {number} NaN when it isn't one
 */
export function dayNumber(day) {
  const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(day || "");
  return m ? Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / 86400000 : Number.NaN;
}

/** @param {number} n a dayNumber */
export function dayOf(n) {
  return new Date(n * 86400000).toISOString().slice(0, 10);
}

/**
 * Points for SVG polylines: a series with one value a day, each placed by its date, scaled into a box. A day with no
 * value leaves a gap: each run of days in a row is a line of its own.
 * @param {number[]} vals
 * @param {number[]} at each value's dayNumber, in order
 * @param {number} from the chart's first day
 * @param {number} to its last
 * @param {number} lo the smallest value of every shown series
 * @param {number} hi the largest
 * @param {number} w
 * @param {number} h
 * @returns {string[]}
 */
export function polyRuns(vals, at, from, to, lo, hi, w, h) {
  /** @type {string[][]} */
  const runs = [];
  vals.forEach((v, i) => {
    const x = to > from ? ((at[i] - from) / (to - from)) * w : w / 2;
    const y = hi > lo ? h - ((v - lo) / (hi - lo)) * h : h / 2;
    if (!i || at[i] - at[i - 1] > 1) {
      runs.push([]);
    }
    runs[runs.length - 1].push(`${x.toFixed(1)},${y.toFixed(1)}`);
  });
  // a day on its own: the same point twice, so its round end shows as a dot
  return runs.map((r) => (r.length > 1 ? r : [r[0], r[0]]).join(" "));
}

/**
 * The place in a row of x positions nearest one of them.
 * @param {number[]} xs
 * @param {number} x
 * @returns {number} -1 with none
 */
export function nearestAt(xs, x) {
  let best = -1;
  xs.forEach((p, i) => {
    if (best < 0 || Math.abs(p - x) < Math.abs(xs[best] - x)) {
      best = i;
    }
  });
  return best;
}

/**
 * The Trends chart's value range (its y axis): a count starts at 0, so a line's height reads as its size; free space
 * spans its own values, but at least a tenth of the most free (1.3.0), so 7.90 to 7.88 TB is no cliff. A flat range is
 * widened, so the axis's two labels never say the same number. The x265 share spans its own values too, but at least 10
 * points of the 0 to 100, so a move from 41% to 42% is no cliff.
 * @param {number[]} vals every shown series' values
 * @param {string} series x265, misscored, cutoff or free
 * @returns {{ lo: number, hi: number }}
 */
export function chartRange(vals, series) {
  const ok = vals.filter(Number.isFinite);
  if (!ok.length) {
    return { lo: 0, hi: 1 };
  }
  let lo = Math.min(...ok);
  let hi = Math.max(...ok);
  if (series === "x265") {
    const span = Math.max(10, Math.ceil(hi) - Math.floor(lo));
    lo = Math.min(100 - span, Math.max(0, Math.round((lo + hi - span) / 2)));
    return { lo, hi: lo + span };
  }
  if (series === "free") {
    const span = Math.max(hi - lo, hi / 10, 1e9);
    lo = Math.max(0, (lo + hi - span) / 2);
    return { lo, hi: lo + span };
  }
  lo = Math.min(0, lo);
  if (hi <= lo) {
    hi = lo + 1;
  }
  return { lo, hi };
}

/**
 * 1.3.0: what the chart's lines say, in a sentence or two: for a count the total then and now, then the library that
 * moved most and the one that moved least. Only libraries with a point on both the first and the last day count. No
 * reason is given, as the chart doesn't know one.
 * @param {{ lib: string, vals: number[], at: number[] }[]} lines the lines shown
 * @param {string} series x265, misscored, cutoff or free
 * @param {number} from the first day's number
 * @param {number} to the last day's
 * @param {string} since the first day in words
 * @returns {string} "" with fewer than two such libraries, or one day
 */
export function movedWords(lines, series, from, to, since) {
  const both = lines
    .filter((l) => l.at.includes(from) && l.at.includes(to))
    .map((l) => ({ lib: l.lib, was: l.vals[l.at.indexOf(from)], now: l.vals[l.at.indexOf(to)] }));
  if (both.length < 2 || to <= from) {
    return "";
  }
  const size = (/** @type {number} */ d) => {
    const a = Math.abs(d);
    return series === "x265" ? `${a.toFixed(1)} points` : valueText(a, series);
  };
  const move = (/** @type {{ lib: string, was: number, now: number }} */ x) => {
    const d = x.now - x.was;
    return `${x.lib}, ${Math.abs(d) < 0.05 ? "no change" : `${d > 0 ? "up" : "down"} ${size(d)}`}`;
  };
  const order = [...both].sort((a, b) => Math.abs(b.now - b.was) - Math.abs(a.now - a.was));
  if (Math.abs(order[0].now - order[0].was) < 0.05) {
    return `Nothing moved since ${since}.`;
  }
  const sum = (/** @type {"was" | "now"} */ k) => both.reduce((n, x) => n + x[k], 0);
  const total =
    series === "x265" || series === "free"
      ? ""
      : `In all ${valueText(sum("was"), series)} files on ${since}, ${valueText(sum("now"), series)} now. `;
  return `${total}Moved most since ${since}: ${move(order[0])}. Least: ${move(order[order.length - 1])}.`;
}

// the Trends chart's name for a line drawn from the one share every library is on (its free space)
export const EVERY_LIBRARY = "every library";

/**
 * The Trends chart's key for one series (B1, review 2): the libraries with a line for it (each a toggle with a
 * swatch), and the libraries the page lists that have no line for it yet (named once as "no data yet", never drawn
 * as a 0 line). The line for every library at once (one share's free space) leaves none missing. A library keeps its own color whichever series is shown: its place in libs.
 * @param {{ lib: string, series: string }[]} lines
 * @param {string} kind
 * @param {string[]} libs every library the page lists, in order
 * @returns {{ drawn: string[], none: string[] }}
 */
export function chartKey(lines, kind, libs) {
  const has = new Set(lines.filter((l) => l.series === kind).map((l) => l.lib));
  const drawn = [...new Set([...lines.map((l) => l.lib), ...libs])].filter((n) => has.has(n));
  // one line for every library (one share's free space) covers them all: none is missing
  return { drawn, none: has.has(EVERY_LIBRARY) ? [] : [...new Set(libs)].filter((n) => !has.has(n)) };
}

/**
 * The value at the chart's middle grid line, for its label: halfway between the bottom and the top
 * @param {number} lo
 * @param {number} hi
 * @returns {number}
 */
export function midValue(lo, hi) {
  return lo + (hi - lo) / 2;
}

/**
 * Lines drawn on top of each other: the libraries whose shown values and days are all the same, in groups of two or
 * more.
 * @param {{ lib: string, vals: number[], at?: number[] }[]} lines
 * @returns {string[][]}
 */
export function sameLines(lines) {
  /** @type {Map<string, string[]>} */
  const by = new Map();
  for (const l of lines) {
    const k = `${l.vals.join(",")}|${(l.at ?? []).join(",")}`;
    by.set(k, [...(by.get(k) || []), l.lib]);
  }
  return [...by.values()].filter((g) => g.length > 1);
}

/**
 * Libraries named in a sentence: "a", "a and b", "a, b and c".
 * @param {string[]} names
 * @returns {string}
 */
export function andList(names) {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/**
 * A number as the page writes it: 1,234; a size in bytes as TB or GB; the x265 share as 43%.
 * @param {number} v
 * @param {string} series
 * @returns {string}
 */
export function valueText(v, series) {
  if (series === "free") {
    return v >= 1e12 ? `${(v / 1e12).toFixed(2)} TB` : `${(v / 1e9).toFixed(1)} GB`;
  }
  return (Number.isInteger(v) ? v.toLocaleString("en-US") : v.toFixed(1)) + (series === "x265" ? "%" : "");
}

/**
 * @typedef {{ files_up?: number, files_down?: number, files_checked?: number, grabs_up?: number,
 *   grabs_down?: number, grabs_checked?: number, files_start?: number, files_stop?: number }} WhatIfCounts
 */

/**
 * one library's What if counts, in plain words
 * @param {string} lib
 * @param {WhatIfCounts} c
 * @returns {string}
 */
export function whatIfLine(lib, c) {
  const n = (/** @type {number | undefined} */ v) => (Number.isFinite(v) ? Number(v) : 0).toLocaleString("en-US");
  // 1.1.9: the files that cross the line where their own profile's upgrades stop
  const line =
    c.files_start || c.files_stop
      ? `${n(c.files_start)} more can be replaced by better releases, ${n(c.files_stop)} no longer. `
      : "";
  return (
    `${lib}: ${n(c.files_up)} files would score up and ${n(c.files_down)} down (of ${n(c.files_checked)}). ` +
    line +
    `Recent grabs: ${n(c.grabs_up)} up, ${n(c.grabs_down)} down.`
  );
}

// The server lets one login run one What if at a time, about 30 a minute (decision 10, 1.1.0). The preview sends
// one at a time and at most one every WHATIF_GAP_MS (24 a minute), so typing never meets that limit.
export const WHATIF_GAP_MS = 2500;
export const WHATIF_BUSY = "Busy, try again in a moment.";

/**
 * how long the preview waits before it may send its next What if
 * @param {number} now
 * @param {number} last when the last one was sent (-Infinity: none yet)
 * @param {number} [gap]
 * @returns {number} milliseconds, 0 to send now
 */
export function whatIfWait(now, last, gap = WHATIF_GAP_MS) {
  return Number.isFinite(last) ? Math.max(0, last + gap - now) : 0;
}

/**
 * the preview's words for a What if that failed: the server's 429 (too many at once) says to wait
 * @param {unknown} e the error getJSON threw
 * @returns {string}
 */
export function whatIfFailWords(e) {
  const msg = e instanceof Error ? e.message : "";
  if (/\bHTTP 429$/.test(msg)) {
    return WHATIF_BUSY;
  }
  return `Can't show this here (${msg || "the read failed"}). What if says why.`;
}

/**
 * The #fragment's id, decoded: a fragment that isn't valid percent-encoding ("#100%") is taken as it is, never thrown
 * (a throw would stop the rest of the page's long lists from starting).
 * @param {string} hash location.hash
 */
export function hashId(hash) {
  const raw = String(hash || "").replace(/^#/, "");
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

/**
 * Jump to's next picked entry for an arrow key: from nothing picked, Down picks the first and Up the last; then they
 * wrap. -1 when the list is empty.
 * @param {number} active the picked entry, -1 for none
 * @param {"ArrowDown" | "ArrowUp"} key
 * @param {number} n the entries
 */
export function stepPick(active, key, n) {
  if (n <= 0) {
    return -1;
  }
  if (active < 0) {
    return key === "ArrowDown" ? 0 : n - 1;
  }
  return (active + (key === "ArrowDown" ? 1 : -1) + n) % n;
}

/**
 * Each entry's aria-selected: only the picked one is "true"; with nothing picked (-1, a list just drawn) none is.
 * @param {number} active
 * @param {number} n
 * @returns {("true" | "false")[]}
 */
export function selectedFlags(active, n) {
  return Array.from({ length: n }, (_, k) => (k === active ? "true" : "false"));
}

/**
 * Whether the keys (power-keys.mjs) take a key. Never while a dialog is open (the confirm dialog, the keys' own help):
 * a key there is the dialog's, Escape included, so the dialog closes on its own Escape and the page behind it stays.
 * @param {{ mods: boolean, composing: boolean, prevented: boolean, inField: boolean, dialogOpen: boolean }} k
 */
export function keyIsOurs(k) {
  return !(k.mods || k.composing || k.prevented || k.inField || k.dialogOpen);
}

/**
 * The To fix row the keys act on: the focused row, else the one marked kfocus while it is still on the list (an
 * in-place Hide or the filter takes a row off; the keys then start again from the top).
 * @template T
 * @param {T | null} focused
 * @param {T | null} marked
 * @param {(r: T) => boolean} shown
 * @returns {T | null}
 */
export function keyRow(focused, marked, shown) {
  if (focused) {
    return focused;
  }
  return marked && shown(marked) ? marked : null;
}

/**
 * One timer at a time: setting it again first clears the one before (Jump to's close after leaving the box is
 * dropped when the focus comes back).
 * @returns {{ set(fn: () => void, ms: number): void, clear(): void }}
 */
export function oneTimer() {
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let t;
  return {
    set(fn, ms) {
      clearTimeout(t);
      t = setTimeout(() => {
        t = undefined;
        fn();
      }, ms);
    },
    clear() {
      clearTimeout(t);
      t = undefined;
    },
  };
}
