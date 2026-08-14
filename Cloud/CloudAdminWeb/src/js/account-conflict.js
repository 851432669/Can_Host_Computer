/** 判断授权保存是否因为账号已被另一管理员修改而失败。 */
export function isAccountVersionConflict(error) {
  return error?.status === 409 && error?.code === "ACCOUNT_VERSION_CONFLICT";
}
