import assert from "node:assert/strict";
import test from "node:test";

import { AdminWorkflowStore } from "../src/js/admin-auth-workflows.js";

class MemoryStorage {
  constructor() { this.values = new Map(); }
  getItem(key) { return this.values.get(key) ?? null; }
  setItem(key, value) { this.values.set(key, value); }
  removeItem(key) { this.values.delete(key); }
}

test("网页管理员申请凭证保存在当前浏览器并可清除", () => {
  const storage = new MemoryStorage();
  const store = new AdminWorkflowStore(storage);
  store.save("password-reset", { application_id: "reset-1", claim_token: "secret" });
  assert.deepEqual(store.load("password-reset"), {
    application_id: "reset-1", claim_token: "secret",
  });
  store.clear("password-reset");
  assert.equal(store.load("password-reset"), null);
});
