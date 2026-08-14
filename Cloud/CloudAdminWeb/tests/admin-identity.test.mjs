import assert from "node:assert/strict";
import test from "node:test";

import { adminRoleLabel, adminUsername } from "../src/js/admin-identity.js";

test("页面标题下只显示管理员账号名", () => {
  assert.equal(adminUsername({ username: "admin1", display_name: "张三" }), "admin1");
});

test("系统总览只显示中文网页管理角色", () => {
  assert.equal(adminRoleLabel("SUPER_ADMIN"), "超级管理员");
  assert.equal(adminRoleLabel("WEB_ADMIN"), "网页管理员");
});
