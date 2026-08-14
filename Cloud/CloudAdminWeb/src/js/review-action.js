/**
 * 审核按钮的统一执行器。
 *
 * 各审核页面只负责组织业务参数；防重复点击、成功提示和API错误提示集中在这里，
 * 避免接口失败时出现“按钮没有反应”的假象。
 */
export async function runReviewAction({ button, decide, reload, notify, successMessage }) {
  if (button.disabled) return false;
  button.disabled = true;
  try {
    await decide();
    await reload();
    notify({ title: "审核成功", message: successMessage });
    return true;
  } catch (error) {
    notify({
      title: "审核失败",
      message: error?.message || "审核请求失败，请稍后重试。",
    });
    return false;
  } finally {
    // 刷新列表后旧按钮通常已离开DOM；保留恢复逻辑便于刷新失败时再次操作。
    button.disabled = false;
  }
}
