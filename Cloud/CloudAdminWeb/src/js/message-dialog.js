/** 管理网页统一消息框，业务页面无需关心显示和关闭细节。 */

export function createMessageDialog({ root, titleNode, messageNode, confirmButton }) {
  /** 绑定或切换hide相关页面数据或交互。 */
  function hide() {
    root.classList.add("hidden");
  }

  /** 绑定或切换show相关页面数据或交互。 */
  function show({ title, message }) {
    titleNode.textContent = title;
    messageNode.textContent = message;
    root.classList.remove("hidden");
    confirmButton.focus();
  }

  confirmButton.addEventListener("click", hide);
  return { show, hide };
}

let pageDialog = null;

/** 获取页面唯一消息框并显示，避免每次保存重复绑定按钮事件。 */
export function showMessageDialog(options) {
  if (!pageDialog) {
    pageDialog = createMessageDialog({
      root: document.querySelector("#message-dialog"),
      titleNode: document.querySelector("#message-dialog-title"),
      messageNode: document.querySelector("#message-dialog-text"),
      confirmButton: document.querySelector("#message-dialog-confirm"),
    });
  }
  pageDialog.show(options);
}
