// @ts-check
// Trends: each small chart (the server draws it, with its numbers in data-vals and data-days) shows the value and
// day under the pointer, or under the arrow keys once focused. Above the table, one larger chart: pick what it shows
// (mis-scored, cutoff unmet, free space) and which libraries, each a toggle button. Everything is drawn from the
// numbers the page already has; with script off the page is as the server drew it.

import { setText } from "./dom.mjs";
import { nearestIndex, parseVals, polyPoints, valueText } from "./power-calc.mjs";

// SVG's namespace, read from the server's own charts (so no address is written here)
let SVG = "";
const SERIES_WORDS = /** @type {Record<string, string>} */ ({
  misscored: "Mis-scored",
  cutoff: "Cutoff unmet",
  free: "Free space",
});
const COLORS = 6;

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
 * @param {HTMLTableElement} table
 * @param {Line[]} lines
 */
function bigChart(table, lines) {
  const kinds = Object.keys(SERIES_WORDS).filter((k) => lines.some((l) => l.series === k));
  const libs = [...new Set(lines.map((l) => l.lib))];
  if (!kinds.length) {
    return;
  }
  let kind = kinds[0];
  const on = new Set(libs);
  const W = 640;
  const H = 180;

  const sec = document.createElement("section");
  sec.className = "tchart";
  const h = document.createElement("h2");
  setText(h, "Chart");
  const bar = document.createElement("div");
  bar.className = "tcbar";
  bar.setAttribute("role", "group");
  bar.setAttribute("aria-label", "What the chart shows");
  const legend = document.createElement("div");
  legend.className = "tcbar";
  legend.setAttribute("role", "group");
  legend.setAttribute("aria-label", "Libraries");
  const svg = /** @type {SVGSVGElement} */ (
    svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "tcsvg", role: "img", "aria-label": "" })
  );
  const read = document.createElement("p");
  read.className = "mut tcread";
  read.setAttribute("aria-live", "polite");
  sec.append(h, bar, legend, svg, read);
  table.before(sec);

  /** @type {Line[]} */
  let shown = [];
  let n = 0;
  const cross = svgEl("line", { class: "tccross", y1: "0", y2: String(H), x1: "0", x2: "0" });

  function draw() {
    shown = lines.filter((l) => l.series === kind && on.has(l.lib));
    svg.replaceChildren();
    n = Math.max(0, ...shown.map((l) => l.vals.length));
    const all = shown.flatMap((l) => l.vals);
    const lo = Math.min(...all);
    const hi = Math.max(...all);
    svg.setAttribute("aria-label", `${SERIES_WORDS[kind]}, ${shown.length} of ${libs.length} libraries`);
    for (const l of shown) {
      svg.append(
        svgEl("polyline", {
          class: `tcl c${libs.indexOf(l.lib) % COLORS}`,
          points: polyPoints(l.vals, lo, hi, W, H - 8, n),
          fill: "none",
        }),
      );
    }
    cross.setAttribute("visibility", "hidden");
    svg.append(cross);
    setText(read, shown.length ? `Range ${valueText(lo, kind)} to ${valueText(hi, kind)}.` : "No library picked.");
    for (const b of bar.querySelectorAll("button")) {
      b.setAttribute("aria-pressed", b.getAttribute("data-k") === kind ? "true" : "false");
    }
    for (const b of legend.querySelectorAll("button")) {
      b.setAttribute("aria-pressed", on.has(b.getAttribute("data-k") || "") ? "true" : "false");
    }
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
    const b = document.createElement("button");
    b.type = "button";
    b.className = `small tcleg c${i % COLORS}`;
    b.setAttribute("data-k", lib);
    setText(b, lib);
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
  svg.addEventListener("pointerleave", () => cross.setAttribute("visibility", "hidden"));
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
        lib: svg.closest("tr[data-lib]")?.getAttribute("data-lib") || "every library",
        series,
        vals,
        days: (svg.getAttribute("data-days") || "").split(","),
      });
    }
  }
  bigChart(table, lines);
}
