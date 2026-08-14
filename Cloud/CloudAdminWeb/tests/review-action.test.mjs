import assert from "node:assert/strict";
import test from "node:test";

import { runReviewAction } from "../src/js/review-action.js";


test("审核成功后刷新列表并显示成功消息", async () => {
  const button = { disabled: false };
  const events = [];
  const result = await runReviewAction({
    button,
    decide: async () => events.push("decide"),
    reload: async () => events.push("reload"),
    notify: value => events.push(value.title),
    successMessage: "申请已批准。",
  });
  assert.equal(result, true);
  assert.equal(button.disabled, false);
  assert.deepEqual(events, ["decide", "reload", "审核成功"]);
});

test("审核接口失败时恢复按钮并显示具体错误", async () => {
  const button = { disabled: false };
  let notice;
  const result = await runReviewAction({
    button,
    decide: async () => { throw new Error("需要超级管理员权限"); },
    reload: async () => {},
    notify: value => { notice = value; },
    successMessage: "申请已批准。",
  });
  assert.equal(result, false);
  assert.equal(button.disabled, false);
  assert.equal(notice.title, "审核失败");
  assert.equal(notice.message, "需要超级管理员权限");
});
