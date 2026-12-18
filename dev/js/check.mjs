// Dev and CI only: `node --check` on every module the page serves (ui/js, vendored ones included), so a syntax
// error fails before a browser sees it. Run from dev/js: `npm run check`.
import { spawnSync } from "node:child_process";
import { readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../ui/js/", import.meta.url));
const files = readdirSync(root, { recursive: true })
  .map(String)
  .filter((f) => f.endsWith(".mjs"))
  .sort();
let bad = 0;
for (const f of files) {
  const r = spawnSync(process.execPath, ["--check", join(root, f)], { encoding: "utf8" });
  if (r.status !== 0) {
    bad += 1;
    process.stderr.write(`${relative(root, join(root, f))}\n${r.stderr}\n`);
  }
}
process.stdout.write(`node --check: ${files.length - bad} of ${files.length} modules ok\n`);
process.exit(bad ? 1 : 0);
