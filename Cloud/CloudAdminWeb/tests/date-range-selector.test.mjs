import assert from "node:assert/strict";
import test from "node:test";

import {
  dateRangeLabel, normalizeDateRange, recentDateRange,
} from "../src/js/date-range-selector.js";

test("时间跨度摘要使用北京时间且不出现ISO标记", () => {
  const label = dateRangeLabel(
    "2026-08-14T00:00:00.000Z", "2026-08-14T01:02:03.000Z",
  );
  assert.equal(label, "2026-08-14 08:00:00 至 2026-08-14 09:02:03");
});

test("北京时间控件值转换为UTC查询边界", () => {
  assert.deepEqual(normalizeDateRange(
    "2026-08-14T08:00:00", "2026-08-14T09:02:03",
  ), {
    startedFrom: "2026-08-14T00:00:00.000Z",
    startedTo: "2026-08-14T01:02:03.000Z",
  });
});

test("快捷时间范围以当前时刻为终点生成最近1天和30天", () => {
  const now = new Date("2026-08-14T04:30:00.000Z");
  assert.deepEqual(recentDateRange(1, now), {
    startedFrom: "2026-08-13T04:30:00.000Z",
    startedTo: "2026-08-14T04:30:00.000Z",
  });
  assert.deepEqual(recentDateRange(30, now), {
    startedFrom: "2026-07-15T04:30:00.000Z",
    startedTo: "2026-08-14T04:30:00.000Z",
  });
});

test("快捷时间范围拒绝非正整数天数", () => {
  assert.throws(() => recentDateRange(0, new Date()), /正整数/);
  assert.throws(() => recentDateRange(7.5, new Date()), /正整数/);
});
