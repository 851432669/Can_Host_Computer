import assert from "node:assert/strict";
import test from "node:test";

import { createMessageDialog } from "../src/js/message-dialog.js";

function dialogFixture() {
  const classes = new Set(["hidden"]);
  const root = {
    classList: {
      add: value => classes.add(value),
      remove: value => classes.delete(value),
      contains: value => classes.has(value),
    },
  };
  const titleNode = { textContent: "" };
  const messageNode = { textContent: "" };
  const confirmButton = {
    listener: null,
    focused: false,
    addEventListener(_name, listener) { this.listener = listener; },
    focus() { this.focused = true; },
    click() { this.listener(); },
  };
  return { root, titleNode, messageNode, confirmButton };
}

test("成功消息框显示文案并在点击确定后关闭", () => {
  const fixture = dialogFixture();
  const dialog = createMessageDialog(fixture);

  dialog.show({ title: "修改成功", message: "账号授权信息已保存。" });
  assert.equal(fixture.root.classList.contains("hidden"), false);
  assert.equal(fixture.titleNode.textContent, "修改成功");
  assert.equal(fixture.messageNode.textContent, "账号授权信息已保存。");
  assert.equal(fixture.confirmButton.focused, true);

  fixture.confirmButton.click();
  assert.equal(fixture.root.classList.contains("hidden"), true);
});
