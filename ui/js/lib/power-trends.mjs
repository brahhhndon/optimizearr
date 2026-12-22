// @ts-check
// Trends: each small chart (the server draws it, with its numbers in data-vals and data-days) shows the value and
// day under the pointer, or under the arrow keys once focused. Above the table, one larger chart: pick what it shows
// (mis-scored, cutoff unmet, free space) and which libraries, each a toggle button. Everything is drawn from the
// numbers the page already has; with script off the page is as the server drew it.

import { setText } from "./dom.mjs";
import {
  andList,
  chartKey,
  chartRange,
  EVERY_LIBRARY,
  midValue,
  nearestIndex,
  parseVals,
  polyPoints,
  sameLines,
  valueText,
} from "./power-calc.mjs";

// SVG's namespace, read from the server's own charts (so no address is written here)
let SVG = "";
const SERIES_WORDS = /** @type {Record<string, string>} */ ({
  misscored: "Mis-scored",
  cutoff: "Below your quality",
  free: "Free space",
});
// the chart's heading and caption: what a line counts (B9, 1.1.0 review)
const SERIES_TITLE = /** @type {Record<string, string>} */ ({
  misscored: "Mis-scored files",
  cutoff: "Files below your quality",
  free: "Free space",
});
const COLORS = 6;

/**
 * a library's line class: its color, and from the 7th library on a second dash pattern (d1, d2), so no two
 * libraries share both color and dash (R17-5)
 * @param {number} i the library's place
 * @returns {string}
 */
function lineClass(i) {
  const k = Math.max(0, i);
  const d = Math.min(2, Math.floor(k / COLORS));
  return `tcl c${k % COLORS}${d ? ` d${d}` : ""}`;
}

/** @typedef {{ lib: string, series: string, vals: number[], days: string[] }} Line */

/**
 * @param {string} day YYYY-MM-DD
 * @returns {string} "Dec 9"
 */
function dayText(day) {
  const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(day || "");
  if (!m) {
    return "";
  }
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

const tip = document.createElement("div");
tip.className = "sptip";
tip.setAttribute("role", "status");
tip.hidden = true;

/**
 * @param {Element} near
 * @param {string} text
 */
function showTip(near, text) {
  setText(tip, text);
  tip.hidden = false;
  const r = near.getBoundingClientRect();
  tip.style.left = `${Math.round(r.left + window.scrollX)}px`;
  tip.style.top = `${Math.round(r.bottom + window.scrollY + 4)}px`;
}

/** @param {SVGSVGElement} svg */
function hoverSpark(svg) {
  const vals = parseVals(svg.getAttribute("data-vals"));
  const days = (svg.getAttribute("data-days") || "").split(",");
  const poly = svg.querySelector("polyline");
  if (!(poly instanceof SVGPolylineElement) || poly.points.length !== vals.length || vals.length < 2) {
    return;
  }
  const series = svg.getAttribute("data-series") || "";
  const label = svg.getAttribute("data-label") || "";
  const dot = /** @type {SVGElement} */ (document.createElementNS(SVG, "circle"));
  dot.setAttribute("r", "3");
  dot.setAttribute("class", "spdot");
  dot.style.display = "none";
  svg.append(dot);
  let at = vals.length - 1;
  /** @param {number} i */
  const mark = (i) => {
    at = i;
    const p = poly.points.getItem(i);
    dot.setAttribute("cx", String(p.x));
    dot.setAttribute("cy", String(p.y));
    dot.style.display = "";
    const day = days.length === vals.length ? dayText(days[i]) : "";
    showTip(svg, `${label}${day ? `, ${day}` : ""}: ${valueText(vals[i], series)}`);
  };
  const leave = () => {
    dot.style.display = "none";
    tip.hidden = true;
  };
  svg.setAttribute("tabindex", "0");
  svg.addEventListener("pointermove", (ev) => {
    const r = svg.getBoundingClientRect();
    mark(nearestIndex(vals.length, r.width, ev.clientX - r.left));
  });
  svg.addEventListener("pointerleave", leave);
  svg.addEventListener("focus", () => mark(at));
  svg.addEventListener("blur", leave);
  svg.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
      ev.preventDefault();
      mark(Math.min(vals.length - 1, Math.max(0, at + (ev.key === "ArrowLeft" ? -1 : 1))));
    }
  });
}

/**
 * @param {string} name
 * @param {Record<string, string>} attrs
 * @returns {SVGElement}
 */
function svgEl(name, attrs) {
  const el = /** @type {SVGElement} */ (document.createElementNS(SVG, name));
  for (const [k, v] of Object.entries(attrs)) {
    el.setAttribute(k, v);
  }
  return el;
}

/**
 * a line's sample (its color and dash), for a library's toggle: the toggles are the chart's key
 * @param {number} i the library's color
 * @returns {SVGElement}
 */
function swatch(i) {
  const sw = svgEl("svg", { viewBox: "0 0 24 8", class: "tcsw", "aria-hidden": "true", focusable: "false" });
  sw.append(svgEl("line", { x1: "1", y1: "4", x2: "23", y2: "4", class: lineClass(i) }));
  return sw;
}

/**
 * @param {HTMLTableElement} table
 * @param {Line[]} lines
 * @param {string[]} pageLibs every library the table lists (one with no line for a series is named as no data yet)
 */
function bigChart(table, lines, pageLibs) {
  const kinds = Object.keys(SERIES_WORDS).filter((k) => lines.some((l) => l.series === k));
  // a library's color is its place here, the same whichever series is shown
  const libs = [...new Set([...lines.map((l) => l.lib), ...pageLibs])];
  if (!kinds.length) {
    return;
  }
  // live review (library-20): with no mis-scored file in any library today, the chart opens on the series that
  // moves (below your quality), not on a flat line at 0
  const latest = (/** @type {string} */ k) =>
    lines.filter((l) => l.series === k).reduce((a, l) => a + (l.vals[l.vals.length - 1] || 0), 0);
  let kind = kinds[0];
  if (kind === "misscored" && !latest("misscored") && kinds.includes("cutoff") && latest("cutoff")) {
    kind = "cutoff";
  }
  const on = new Set(libs);
  // the drawing's own units: the SVG stretches to the card's width and a fixed height (no inset), its lines keep
  // their width (non-scaling-stroke) and its words are page text around it, so nothing in it is distorted
  const W = 640;
  const H = 180;
  const PAD = 4;

  const sec = document.createElement("section");
  sec.className = "tchart";
  const h = document.createElement("h2");
  const bar = document.createElement("div");
  bar.className = "tcbar";
  bar.setAttribute("role", "group");
  bar.setAttribute("aria-label", "What the chart shows");
  const legend = document.createElement("div");
  // tclegs: the libraries are key chips, not a second picker like the one above (review 3, C13)
  legend.className = "tcbar tclegs";
  legend.setAttribute("role", "group");
  legend.setAttribute("aria-label", "Libraries (each line's color and dash)");
  const svg = /** @type {SVGSVGElement} */ (
    svgEl("svg", {
      viewBox: `0 0 ${W} ${H}`,
      preserveAspectRatio: "none",
      class: "tcsvg",
      role: "img",
      "aria-label": "",
    })
  );
  // the axes' words: the top and bottom values left of the plot, the first and last day under it
  const plot = document.createElement("div");
  plot.className = "tcplot";
  const yAxis = document.createElement("div");
  yAxis.className = "tcy mut";
  yAxis.setAttribute("aria-hidden", "true");
  const yHi = document.createElement("span");
  const yMid = document.createElement("span");
  const yLo = document.createElement("span");
  yAxis.append(yHi, yMid, yLo);
  const xAxis = document.createElement("div");
  xAxis.className = "tcx mut";
  xAxis.setAttribute("aria-hidden", "true");
  const xFrom = document.createElement("span");
  const xTo = document.createElement("span");
  xAxis.append(xFrom, xTo);
  plot.append(yAxis, svg, xAxis);
  const cap = document.createElement("p");
  cap.className = "tccap";
  const read = document.createElement("p");
  read.className = "mut tcread";
  read.setAttribute("aria-live", "polite");
  // the libraries with no line for this series: named, never drawn as a 0 line (B1, review 2)
  const none = document.createElement("p");
  none.className = "mut tcnone";
  sec.append(h, bar, legend, none, plot, cap, read);
  table.before(sec);

  /** @type {Line[]} */
  let shown = [];
  let n = 0;
  const cross = svgEl("line", { class: "tccross", y1: "0", y2: String(H), x1: "0", x2: "0" });
  const REST = "Point at the chart for each day's values.";

  function draw() {
    const key = chartKey(lines, kind, pageLibs);
    shown = lines.filter((l) => l.series === kind && on.has(l.lib));
    svg.replaceChildren();
    n = Math.max(0, ...shown.map((l) => l.vals.length));
    const { lo, hi } = chartRange(
      shown.flatMap((l) => l.vals),
      kind,
    );
    // no line at the bottom: a flat 0 line would sit on it and read as the axis (review 3, C13)
    for (const y of [PAD, H / 2]) {
      svg.append(svgEl("line", { class: "tcgrid", x1: "0", x2: String(W), y1: String(y), y2: String(y) }));
    }
    const g = svgEl("g", { transform: `translate(0 ${PAD})` });
    for (const l of shown) {
      g.append(
        svgEl("polyline", {
          class: lineClass(libs.indexOf(l.lib)),
          points: polyPoints(l.vals, lo, hi, W, H - 2 * PAD, n),
          fill: "none",
        }),
      );
    }
    svg.append(g);
    cross.setAttribute("visibility", "hidden");
    svg.append(cross);
    // the longest line's days: the others end on the same last day
    const days = shown.reduce(
      (a, l) => (l.days.length === l.vals.length && l.days.length > a.length ? l.days : a),
      [""],
    );
    const from = dayText(days[0]);
    const to = dayText(days[days.length - 1]);
    setText(h, `Chart: ${SERIES_TITLE[kind].toLowerCase()} per library`);
    // a count of files says so once, on the top label; free space already ends in its unit
    setText(yHi, shown.length ? `${valueText(hi, kind)}${kind === "free" ? "" : " files"}` : "");
    setText(yMid, shown.length ? valueText(midValue(lo, hi), kind) : "");
    setText(yLo, shown.length ? valueText(lo, kind) : "");
    setText(xFrom, shown.length ? from : "");
    setText(xTo, shown.length ? to : "");
    const said = [];
    if (shown.length) {
      said.push(`${SERIES_TITLE[kind]} per library${from && to ? `, ${from} to ${to}` : ""}.`);
      for (const same of sameLines(shown)) {
        said.push(`${andList(same)}: the same every day, so their lines are drawn on top of each other.`);
      }
    } else {
      said.push("No library picked: press one above.");
    }
    setText(cap, said.join(" "));
    svg.setAttribute("aria-label", said.join(" "));
    setText(read, shown.length ? REST : "");
    for (const b of bar.querySelectorAll("button")) {
      b.setAttribute("aria-pressed", b.getAttribute("data-k") === kind ? "true" : "false");
    }
    for (const b of legend.querySelectorAll("button")) {
      const lib = b.getAttribute("data-k") || "";
      b.hidden = !key.drawn.includes(lib);
      b.setAttribute("aria-pressed", on.has(lib) ? "true" : "false");
      b.title = on.has(lib) ? `${lib}: shown. Press to hide its line.` : `${lib}: hidden. Press to show its line.`;
    }
    setText(none, key.none.length ? `No data yet: ${andList(key.none)}.` : "");
    none.hidden = !key.none.length;
  }

  for (const k of kinds) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "small";
    b.setAttribute("data-k", k);
    setText(b, SERIES_WORDS[k]);
    b.addEventListener("click", () => {
      kind = k;
      draw();
    });
    bar.append(b);
  }
  libs.forEach((lib, i) => {
    if (!lines.some((l) => l.lib === lib)) {
      return;
    }
    const b = document.createElement("button");
    b.type = "button";
    b.className = "small tcleg";
    b.setAttribute("data-k", lib);
    const t = document.createElement("span");
    setText(t, lib);
    b.append(swatch(i), t);
    b.addEventListener("click", () => {
      if (on.has(lib)) {
        on.delete(lib);
      } else {
        on.add(lib);
      }
      draw();
    });
    legend.append(b);
  });

  svg.addEventListener("pointermove", (ev) => {
    if (!shown.length || n < 1) {
      return;
    }
    const r = svg.getBoundingClientRect();
    const i = nearestIndex(n, r.width, ev.clientX - r.left);
    const x = n > 1 ? (i / (n - 1)) * W : W / 2;
    cross.setAttribute("x1", String(x));
    cross.setAttribute("x2", String(x));
    cross.setAttribute("visibility", "visible");
    const parts = [];
    let day = "";
    for (const l of shown) {
      const j = i - (n - l.vals.length);
      if (j >= 0) {
        parts.push(`${l.lib} ${valueText(l.vals[j], kind)}`);
        day = day || (l.days.length === l.vals.length ? dayText(l.days[j]) : "");
      }
    }
    setText(read, `${day ? `${day}: ` : ""}${parts.join(" · ")}`);
  });
  svg.addEventListener("pointerleave", () => {
    cross.setAttribute("visibility", "hidden");
    setText(read, shown.length ? REST : "");
  });
  draw();
}

const table = document.querySelector("table[data-oa=trends]");
const first = document.querySelector("main svg.spark[data-vals]");
if (table instanceof HTMLTableElement && first?.namespaceURI) {
  SVG = first.namespaceURI;
  document.body.append(tip);
  /** @type {Line[]} */
  const lines = [];
  for (const svg of document.querySelectorAll("main svg.spark[data-vals]")) {
    if (!(svg instanceof SVGSVGElement)) {
      continue;
    }
    hoverSpark(svg);
    const vals = parseVals(svg.getAttribute("data-vals"));
    const series = svg.getAttribute("data-series") || "";
    if (vals.length >= 2 && series in SERIES_WORDS) {
      lines.push({
        lib: svg.closest("tr[data-lib]")?.getAttribute("data-lib") || EVERY_LIBRARY,
        series,
        vals,
        days: (svg.getAttribute("data-days") || "").split(","),
      });
    }
  }
  const pageLibs = [...table.querySelectorAll("tr[data-lib]")].map((tr) => tr.getAttribute("data-lib") || "");
  bigChart(table, lines, pageLibs.filter(Boolean));
}
