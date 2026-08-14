import assert from "node:assert/strict";
import test from "node:test";

import { availableSwipeActions, swipeOffset } from "../src/js/swipe-actions.js";
import { attachSwipeActions } from "../src/js/swipe-actions.js";

class FakeNode {
  constructor(width = 0) {
    this.width = width;
    this.style = {};
    this.listeners = new Map();
  }
  addEventListener(name, callback) { this.listeners.set(name, callback); }
  removeEventListener(name) { this.listeners.delete(name); }
  getBoundingClientRect() { return { width: this.width }; }
  dispatch(name, clientX) {
    this.listeners.get(name)?.({ clientX, pointerId: 1 });
  }
}

test("中止账号左滑只出现激活以及超级管理员可见的注销", () => {
  assert.deepEqual(availableSwipeActions("WEB_ADMIN", "DISABLED"), ["activate"]);
  assert.deepEqual(
    availableSwipeActions("SUPER_ADMIN", "DISABLED"),
    ["activate", "delete"],
  );
  assert.deepEqual(availableSwipeActions("SUPER_ADMIN", "ACTIVE"), []);
});

test("左滑位移被限制在操作栏宽度以内", () => {
  assert.equal(swipeOffset(200, 120, 150), -80);
  assert.equal(swipeOffset(200, 0, 150), -150);
  assert.equal(swipeOffset(100, 160, 150), 0);
});

test("激活账号后关闭左滑并解除监听，后续点击不会再次左滑", () => {
  const content = new FakeNode();
  const actionArea = new FakeNode(100);
  const row = { querySelector: selector => (
    selector === ".account-row-content" ? content : actionArea
  ) };
  const controller = attachSwipeActions(row);
  content.dispatch("pointerdown", 200);
  content.dispatch("pointerup", 100);
  assert.equal(content.style.transform, "translateX(-100px)");

  controller.disable();
  assert.equal(content.style.transform, "translateX(0px)");
  content.dispatch("pointerdown", 200);
  content.dispatch("pointerup", 100);
  assert.equal(content.style.transform, "translateX(0px)");
});
