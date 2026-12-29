// @ts-check
// Putting text on the page. Script never builds HTML from a string: it sets textContent (or lets Preact render),
// so a release name or an arr's error text can never become markup.

/**
 * Bidi controls (marks, embeddings, overrides, isolates): service.py BIDI_MARKS, the same code points (a test
 * compares them). A release name could carry U+202E and show "...1080p.exe.mkv" for "...1080p.vkm.exe".
 */
export const BIDI_CODES = Object.freeze([
  0x200e, 0x200f, 0x061c, 0x202a, 0x202b, 0x202c, 0x202d, 0x202e, 0x2066, 0x2067, 0x2068, 0x2069,
]);

/**
 * Text as the page shows it: each bidi control becomes a visible marker such as ⟨U+202E⟩, as service.py _e does.
 * @param {unknown} value
 * @returns {string}
 */
export function showText(value) {
  const s = value == null ? "" : String(value);
  let out = "";
  for (const ch of s) {
    const c = /** @type {number} */ (ch.codePointAt(0));
    out += BIDI_CODES.includes(c) ? `⟨U+${c.toString(16).toUpperCase().padStart(4, "0")}⟩` : ch;
  }
  return out;
}

/**
 * Set an element's text (never its HTML).
 * @param {Element} el
 * @param {unknown} value
 */
export function setText(el, value) {
  el.textContent = showText(value);
}

/**
 * Whether a row is on its list: on screen, or in a closed section that would show it once it opens. A row the page
 * took off (Hide, the filter) or one behind "Show N more" isn't. The row's own boxes don't tell: Chrome gives a row in
 * a closed section one all the same, other browsers none.
 * @param {Element} row
 * @returns {boolean}
 */
export function onList(row) {
  for (let e = /** @type {Element | null} */ (row); e && e.tagName !== "MAIN"; e = e.parentElement) {
    if (getComputedStyle(e).display === "none") {
      return false;
    }
  }
  return true;
}
