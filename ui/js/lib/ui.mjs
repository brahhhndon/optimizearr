// @ts-check
// Preact and htm, for the parts of a page that are worth a component (decision 2 of the 1.1.0 plan). Vendored under
// ../vendor (MANIFEST.json pins every file's hash); no build step: htm reads tagged templates in the browser, with
// no eval. A component mounts into a spot the server marked, over the server's own HTML, and never replaces a form
// the page needs with script off.
//
// No module imports this yet, on purpose: the owner decided on Preact and htm for 1.1.0 and pinned them, and every
// feature so far is small enough for plain DOM code. They stay served and pinned (JS_FILES, vendor/MANIFEST.json), so
// the first component needs no new download or review of the vendored files.
//
//   import { html, render, useState } from "./lib/ui.mjs";
//   render(html`<p>${showText(name)}</p>`, spot);

import htm from "../vendor/htm.mjs";
import { h, render } from "../vendor/preact.mjs";

/** htm bound to Preact's h: html`<b>${text}</b>` makes Preact elements (text is always text, never markup). */
export const html = htm.bind(h);
export { useCallback, useEffect, useMemo, useRef, useState } from "../vendor/hooks.mjs";
export { render };
