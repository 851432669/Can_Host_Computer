import assert from "node:assert/strict";
import test from "node:test";

import { beijingTime } from "../src/js/format.js";

test("UTC时间统一转换为无T和Z的北京时间", () => {
  const result = beijingTime("2026-08-12T00:00:00Z");
  assert.equal(result, "2026-08-12 08:00:00");
  assert.equal(result.includes("T"), false);
  assert.equal(result.includes("Z"), false);
});

test("服务端无时区后缀时间仍按UTC转换为北京时间", () => {
  assert.equal(beijingTime("2026-08-14T00:00:00"), "2026-08-14 08:00:00");
});
