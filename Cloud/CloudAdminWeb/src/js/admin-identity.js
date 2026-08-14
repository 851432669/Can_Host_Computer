/**
 * 管理网页中的登录身份显示规则。
 * 该模块只负责文字映射，不访问页面元素，便于其他页面复用和测试。
 */

/** 页面标题下方只展示账号名，不再拼接姓名。 */
export function adminUsername(user) {
  return String(user?.username || "--");
}

/** 将服务端网页角色转换为中文名称。 */
export function adminRoleLabel(role) {
  if (role === "SUPER_ADMIN") return "超级管理员";
  if (role === "WEB_ADMIN") return "网页管理员";
  return "未知角色";
}
