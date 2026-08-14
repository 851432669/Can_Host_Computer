import assert from "node:assert/strict";
import test from "node:test";

import {
  authorizationDays,
  beijingInputToUtcIso,
  DEFAULT_AUTHORIZATION_DAYS,
  endFromDays,
  utcIsoToBeijingInput,
} from "../src/js/authorization-editor.js";

test("默认授权时长为7个整数天", () => {
  assert.equal(DEFAULT_AUTHORIZATION_DAYS, 7);
});

test("授权时长由开始和截止时间计算", () => {
  assert.equal(
    authorizationDays("2026-08-12T00:00:00Z", "2026-09-11T00:00:00Z"),
    30,
  );
});

test("授权时间存在秒级误差时只显示最接近的整数天", () => {
  assert.equal(
    authorizationDays("2026-08-12T00:00:00Z", "2026-08-19T00:01:00Z"),
    7,
  );
});

test("修改授权天数会保持开始时间并重算截止时间", () => {
  assert.equal(
    endFromDays("2026-08-12T00:00:00Z", 10).toISOString(),
    "2026-08-22T00:00:00.000Z",
  );
});

test("UTC日期固定转换为北京时间输入值", () => {
  assert.equal(
    utcIsoToBeijingInput("2026-08-12T00:00:00Z"),
    "2026-08-12T08:00:00",
  );
});

test("北京时间输入值固定转换回UTC且重复保存不漂移", () => {
  const original = "2026-08-12T00:00:00.000Z";
  const first = beijingInputToUtcIso(utcIsoToBeijingInput(original));
  const second = beijingInputToUtcIso(utcIsoToBeijingInput(first));
  assert.equal(first, original);
  assert.equal(second, original);
});
