// node:test for what the Ladder keeps over the load a press makes (ui/js/lib/ladder-edit.mjs, 1.1.10).
import assert from "node:assert/strict";
import { test } from "node:test";
import { workOf } from "../../../ui/js/lib/ladder-edit.mjs";

const at = (/** @type {string} */ tag, /** @type {string} */ name, nth = 0, id = "lr-a") => ({ id, tag, name, nth });

test("typed scores, ticks and open folds are kept; what was sent or never changed isn't", () => {
  const got = workOf([
    { at: at("DETAILS", ""), open: true },
    { at: at("DETAILS", "", 1), open: false },
    { at: at("INPUT", "value"), type: "text", value: "120", defaultValue: "100" },
    { at: at("INPUT", "value", 1), type: "text", value: "100", defaultValue: "100" },
    { at: at("INPUT", "value", 2), type: "text", value: "", defaultValue: "100" }, // emptied on purpose
    { at: at("INPUT", "value", 3), type: "text", value: "7", defaultValue: "", sent: true },
    { at: at("INPUT", "k", 4), type: "checkbox", checked: true, value: "x", defaultValue: "x" },
    { at: at("INPUT", "k", 5), type: "checkbox", checked: false, value: "x", defaultValue: "" },
    { at: at("INPUT", "value", 6, ""), type: "text", value: "9", defaultValue: "" }, // in no row: no place to put it back
  ]);
  assert.deepEqual(got, [
    ["lr-a|DETAILS||0", true],
    ["lr-a|INPUT|value|0", "120"],
    ["lr-a|INPUT|value|2", ""],
    ["lr-a|INPUT|k|4", true],
  ]);
});
