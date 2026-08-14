/**
 * 管理网页权限模型。
 *
 * 页面只查询这里的能力，不直接比较角色字符串，后续增加新角色时只需修改本文件。
 */
const BASE_NAVIGATION = Object.freeze([
  "overview",
  "users",
  "registrations",
  "password-resets",
  "records",
]);

const SUPER_NAVIGATION = Object.freeze([
  "web-admin-registrations",
  "web-admin-password-resets",
]);

export function visibleNavigation(role) {
  if (role === "SUPER_ADMIN") return [...BASE_NAVIGATION, ...SUPER_NAVIGATION];
  if (role === "WEB_ADMIN") return [...BASE_NAVIGATION];
  return [];
}

export function canSoftDelete(role) {
  return role === "SUPER_ADMIN";
}

export function canUseAdminPortal(role) {
  return role === "WEB_ADMIN" || role === "SUPER_ADMIN";
}
