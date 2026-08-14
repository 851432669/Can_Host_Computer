import assert from "node:assert/strict";
import test from "node:test";

import { buildRecordsQuery, buildUsersQuery } from "../src/js/api.js";

test("烧录查询同时携带操作人、UID、结果、时间和分页参数", () => {
  const query = buildRecordsQuery({
    uid: "00112233445566778899AABB", operator: "alice", status: "FAILED",
    startedFrom: "2026-08-14T00:00:00.000Z", startedTo: "2026-08-14T01:00:00.000Z",
    page: 2, pageSize: 20,
  });
  assert.equal(query.get("operator_username"), "alice");
  assert.equal(query.get("device_uid"), "00112233445566778899AABB");
  assert.equal(query.get("status"), "FAILED");
  assert.equal(query.get("started_from"), "2026-08-14T00:00:00.000Z");
  assert.equal(query.get("started_to"), "2026-08-14T01:00:00.000Z");
  assert.equal(query.get("page"), "2");
  assert.equal(query.get("page_size"), "20");
});

test("账号查询携带账号和状态筛选", () => {
  const query = buildUsersQuery({ username: "test", status: "DISABLED", page: 3 });
  assert.equal(query.get("username"), "test");
  assert.equal(query.get("status"), "DISABLED");
  assert.equal(query.get("page"), "3");
});
