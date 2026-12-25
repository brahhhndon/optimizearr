// Opens pages of the made-up demo in Playwright's WebKit and prints what it saw as JSON (tools/webkit_check.py starts it
// and judges the answer with the layout check's own rules). Only the demo on 127.0.0.1 is ever asked: every other host is
// refused, and every request that isn't a GET too, but for the one move the press test makes in the demo.
import { readFileSync } from "node:fs";
import { webkit } from "playwright-core";

const { origin, pages, widths, measure, settle } = JSON.parse(readFileSync(0, "utf8"));
if (new URL(origin).hostname !== "127.0.0.1") {
  throw new Error("only a demo on 127.0.0.1 is opened");
}
const MOVE = "/changes/rank-place";

/** a page that keeps what went wrong on it */
async function open(ctx, mayMove) {
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(`exception: ${e}`));
  page.on("console", (m) => m.type() === "error" && errors.push(`console: ${m.text()}`));
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    const read = ["GET", "HEAD"].includes(r.request().method());
    const ok = u.origin === origin && (read || (mayMove && u.pathname === MOVE));
    if (!ok) {
      errors.push(`refused: ${r.request().method()} ${u.host}${u.pathname}`);
    }
    return ok ? r.continue() : r.abort();
  });
  return { page, errors };
}

/** wait until the page's script has started, then say where it stands */
async function settled(page) {
  const js = () => document.documentElement.classList.contains("js");
  await page.waitForFunction(js, null, { timeout: 5000 }).catch(() => {});
  return page.evaluate(settle);
}

const context = (browser, width) =>
  browser.newContext({ viewport: { width, height: 900 }, isMobile: width < 768, hasTouch: width < 768 });

async function look(browser, width, path) {
  const ctx = await context(browser, width);
  const { page, errors } = await open(ctx, false);
  const out = { width, page: path, errors };
  try {
    const r = await page.goto(origin + path, { timeout: 30000 });
    out.status = r?.status() ?? 0;
    out.settle = await settled(page);
    out.shut = JSON.parse(await page.evaluate(`${measure}(false)`));
    out.open = JSON.parse(await page.evaluate(`${measure}(true)`));
  } catch (e) {
    errors.push(`failed: ${String(e).slice(0, 300)}`);
  }
  await ctx.close();
  return out;
}

/** the Ladder's Down button: one move is staged, the page stays the Ladder, and the moved row has the focus after it */
async function press(browser, width, nth) {
  const ctx = await context(browser, width);
  const { page, errors } = await open(ctx, true);
  const out = { width, page: "/ladder", press: true, errors };
  try {
    await page.goto(`${origin}/ladder`, { timeout: 30000 });
    await settled(page);
    const row = page.locator("tr.lrow[data-kind]:has(form input[name=do][value=down])").nth(nth);
    out.row = await row.getAttribute("id");
    await row.locator("details.lfold > summary").click();
    const loaded = page.waitForEvent("load", { timeout: 20000 });
    await row.locator("form:has(input[name=do][value=down]) button").first().click();
    await loaded;
    await settled(page);
    const moved = () => document.activeElement !== document.body;
    await page.waitForFunction(moved, null, { timeout: 5000 }).catch(() => {});
    out.focus = await page.evaluate(() => document.activeElement?.closest("[data-kind]")?.id ?? "");
    out.path = new URL(page.url()).pathname;
    out.staged = await page.locator(".lstagedp .lbadge").count();
  } catch (e) {
    errors.push(`failed: ${String(e).slice(0, 300)}`);
  }
  await ctx.close();
  return out;
}

const browser = await webkit.launch();
const looks = [];
for (const width of widths) {
  for (const path of pages) {
    looks.push(await look(browser, width, path));
  }
}
for (const [i, width] of widths.entries()) {
  // last: a move changes the demo. Another row each time: the same one twice would put the first move back
  looks.push(await press(browser, width, 1 + 2 * i));
}
console.log(JSON.stringify({ version: browser.version(), looks }));
await browser.close();
