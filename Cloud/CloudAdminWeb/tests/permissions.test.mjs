import assert from "node:assert/strict";
import test from "node:test";

import { canSoftDelete, visibleNavigation } from "../src/js/permissions.js";

test("普通网页管理员看不到超级管理员审批栏目和注销能力", () => {
  const pages = visibleNavigation("WEB_ADMIN");
  assert.equal(pages.includes("web-admin-registrations"), false);
  assert.equal(pages.includes("web-admin-password-resets"), false);
  assert.equal(canSoftDelete("WEB_ADMIN"), false);
});

test("超级管理员拥有额外审批栏目和逻辑注销能力", () => {
  const pages = visibleNavigation("SUPER_ADMIN");
  assert.equal(pages.includes("web-admin-registrations"), true);
  assert.equal(pages.includes("web-admin-password-resets"), true);
  assert.equal(canSoftDelete("SUPER_ADMIN"), true);
});
