// @ts-check
// The first module app.mjs imports, so it runs before any other: it marks the page as having script
// (<html class="js">), so the stylesheet shows what only works with script and hides what script replaces. Imports
// run in order, each module whole before the next; if a later module failed as it loaded, this mark is already made,
// and what the modules before it wired up (a toast, say) is styled as it should be.

if (typeof document !== "undefined") {
  document.documentElement.classList.add("js");
}
