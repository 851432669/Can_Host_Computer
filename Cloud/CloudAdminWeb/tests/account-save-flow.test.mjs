import assert from "node:assert/strict";
import test from "node:test";

import { saveAccountWithFeedback } from "../src/js/account-save-flow.js";

test("账号保存成功后先刷新数据再显示成功消息框", async () => {
  const calls = [];

  await saveAccountWithFeedback({
    save: async () => { calls.push("save"); },
    refresh: async () => { calls.push("refresh"); },
    notify: options => { calls.push(["notify", options]); },
  });

  assert.deepEqual(calls, [
    "save",
    "refresh",
    ["notify", { title: "修改成功", message: "账号授权信息已保存。" }],
  ]);
});
