// @ts-check
// The first module app.mjs imports, so it runs before any other: it marks the page as having script
// (<html class="js">), so the stylesheet shows what only works with script and hides what script replaces. Imports
// run in order, each module whole before the next; if a later module failed as it loaded, this mark is already made,
// and what the modules before it wired up (a toast, say) is styled as it should be.

if (typeof document !== "undefined") {
  document.documentElement.classList.add("js");
  // 1.3.0: beside the page (1024 px and wider) the menu's Library section stays open on every page, when the whole menu
  // still fits the window then. Done here, before the page is drawn, so nothing moves. A lower window and a phone are as
  // the server sent them
  const nav = document.querySelector('nav[aria-label="Main"]');
  const lib = nav?.querySelector(".links details.g0");
  if (nav && lib instanceof HTMLDetailsElement && !lib.open && matchMedia("(min-width:1024px)").matches) {
    lib.open = true;
    lib.open = nav.scrollHeight <= nav.clientHeight;
  }
}
