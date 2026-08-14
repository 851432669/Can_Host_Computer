import assert from "node:assert/strict";
import test from "node:test";

import { ApiError } from "../src/js/api.js";
import { isAccountVersionConflict } from "../src/js/account-conflict.js";

test("仅识别账号修订号冲突，不把其他409错误误判为并发修改", () => {
  assert.equal(isAccountVersionConflict(
    new ApiError("账号信息已被修改", 409, "ACCOUNT_VERSION_CONFLICT"),
  ), true);
  assert.equal(isAccountVersionConflict(
    new ApiError("账号已注销", 409, "USER_DELETED"),
  ), false);
  assert.equal(isAccountVersionConflict(new Error("网络错误")), false);
});
