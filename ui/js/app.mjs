// @ts-check
// Optimizearr's page script: the one module a page loads (service.py script_html puts its tag in the page's head).
//
// The page works the same with script off: every page is built by the server, every link and form works without
// this file, and every write is still a form a person submits. Script only makes the page quicker to use.
// The rules it follows are in CONTRIBUTING.md ("Page script") and checked by tests/test_page_script.py.
//
// Each feature is a module under lib/, imported here. Imports run before anything else in this file, in the order
// written, so the page's "has script" mark (<html class="js">) is the first import, lib/mark-js.mjs: it is made
// before any other module wires itself up.

import "./lib/mark-js.mjs";
import "./lib/quick-table.mjs";
import "./lib/quick-forms.mjs";
import "./lib/quick-bulk.mjs";
import "./lib/quick-menus.mjs";
import "./lib/quick-header.mjs";
import "./lib/quick-theme.mjs";
import "./lib/quick-copy.mjs";
import "./lib/dialog-inplace.mjs";
import "./lib/dialog-confirm.mjs";
import "./lib/dialog-slow.mjs";
import "./lib/dialog-checks.mjs";
import "./lib/live-pulse.mjs";
import "./lib/live-nav.mjs";
import "./lib/live-tasks.mjs";
import "./lib/live-log.mjs";
import "./lib/live-wanted.mjs";
import "./lib/power-jump.mjs";
import "./lib/power-keys.mjs";
import "./lib/power-trends.mjs";
import "./lib/power-whatif.mjs";
import "./lib/power-virt.mjs";
import "./lib/ladder-edit.mjs";
