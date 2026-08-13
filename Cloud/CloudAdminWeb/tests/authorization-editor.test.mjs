import assert from "node:assert/strict";
import test from "node:test";

import {
  authorizationDays,
  endFromDays,
  toLocalDateTimeValue,
} from "../src/js/authorization-editor.js";

test("授权时长由开始和截止时间计算", () => {
  assert.equal(
    authorizationDays("2026-08-12T00:00:00Z", "2026-09-11T00:00:00Z"),
    30,
  );
});

test("修改授权天数会保持开始时间并重算截止时间", () => {
  assert.equal(
    endFromDays("2026-08-12T00:00:00Z", 10).toISOString(),
    "2026-08-22T00:00:00.000Z",
  );
});

test("ISO日期可转换为datetime-local值", () => {
  const value = toLocalDateTimeValue("2026-08-12T00:00:00Z");
  assert.match(value, /^2026-08-12T\d{2}:00$/);
});
