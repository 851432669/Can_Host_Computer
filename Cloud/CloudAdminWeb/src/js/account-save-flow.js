/** 账号保存成功后的固定流程：保存、刷新、提示，顺序不可颠倒。 */
export async function saveAccountWithFeedback({ save, refresh, notify }) {
  await save();
  await refresh();
  notify({ title: "修改成功", message: "账号授权信息已保存。" });
}
