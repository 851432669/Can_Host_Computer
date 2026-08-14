import assert from "node:assert/strict";
import test from "node:test";

import { createAutoRefresh } from "../src/js/auto-refresh.js";

function fakeClock() {
  const timers = [];
  const cancelled = [];
  return {
    timers,
    cancelled,
    schedule(callback, delay) {
      const timer = { callback, delay };
      timers.push(timer);
      return timer;
    },
    cancel(timer) { cancelled.push(timer); },
  };
}

test("自动刷新固定等待15秒且本轮完成后才安排下一轮", async () => {
  const clock = fakeClock();
  let releaseRefresh;
  const pendingRefresh = new Promise(resolve => { releaseRefresh = resolve; });
  const controller = createAutoRefresh({
    intervalMs: 15000,
    refresh: () => pendingRefresh,
    schedule: clock.schedule,
    cancel: clock.cancel,
  });

  controller.start();
  assert.equal(clock.timers[0].delay, 15000);

  const firstRun = clock.timers.shift().callback();
  assert.equal(clock.timers.length, 0);
  releaseRefresh();
  await firstRun;
  assert.equal(clock.timers.length, 1);
  assert.equal(clock.timers[0].delay, 15000);
});

test("暂停条件成立时跳过请求并继续安排下一轮检查", async () => {
  const clock = fakeClock();
  let refreshCount = 0;
  const controller = createAutoRefresh({
    intervalMs: 15000,
    refresh: async () => { refreshCount += 1; },
    shouldRefresh: () => false,
    schedule: clock.schedule,
    cancel: clock.cancel,
  });

  controller.start();
  await clock.timers.shift().callback();
  assert.equal(refreshCount, 0);
  assert.equal(clock.timers.length, 1);
});

test("重置会取消旧定时器并重新开始15秒周期", () => {
  const clock = fakeClock();
  const controller = createAutoRefresh({
    intervalMs: 15000,
    refresh: async () => {},
    schedule: clock.schedule,
    cancel: clock.cancel,
  });

  controller.start();
  const oldTimer = clock.timers[0];
  controller.reset();
  assert.deepEqual(clock.cancelled, [oldTimer]);
  assert.equal(clock.timers.at(-1).delay, 15000);
});

test("刷新失败交给错误处理并保持后续周期", async () => {
  const clock = fakeClock();
  const errors = [];
  const controller = createAutoRefresh({
    intervalMs: 15000,
    refresh: async () => { throw new Error("服务器断开"); },
    onError: error => errors.push(error.message),
    schedule: clock.schedule,
    cancel: clock.cancel,
  });

  controller.start();
  await clock.timers.shift().callback();
  assert.deepEqual(errors, ["服务器断开"]);
  assert.equal(clock.timers.length, 1);
});
