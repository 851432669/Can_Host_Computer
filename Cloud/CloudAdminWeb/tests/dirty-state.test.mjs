import assert from "node:assert/strict";
import test from "node:test";

import { createDirtyState } from "../src/js/dirty-state.js";

test("账号编辑状态支持标记、查询和清除", () => {
  const state = createDirtyState();
  assert.equal(state.isDirty(), false);
  state.mark();
  assert.equal(state.isDirty(), true);
  state.clear();
  assert.equal(state.isDirty(), false);
});
