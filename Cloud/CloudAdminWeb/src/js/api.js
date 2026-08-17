/** 后端 HTTP 访问统一封装，页面组件不直接拼接鉴权头。 */
const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(message, status, code = "") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** 处理token对应的前端交互。 */
function token() { return sessionStorage.getItem("access_token"); }

/** 请求云端 API，并统一处理鉴权失效和错误响应。 */
export async function request(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(
      data.message || data.detail || `请求失败（${response.status}）`,
      response.status,
      data.code || "",
    );
  }
  return response.status === 204 ? null : response.json();
}

/** 提交管理员账号密码并保存登录令牌。 */
export function login(username, password) {
  return request("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
}

/** 处理health对应的前端交互。 */
export function health() { return request("/health"); }
/** 处理currentUser对应的前端交互。 */
export function currentUser() { return request("/auth/me"); }
/** 关闭并释放logout相关页面数据或交互。 */
export function logout() { return request("/auth/logout", { method: "POST" }); }
/** 处理append对应的前端交互。 */
function append(query, key, value) {
  if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
}

/** 构建或格式化buildUsersQuery相关页面数据或交互。 */
export function buildUsersQuery({ username = "", status = "", page = 1, pageSize = 20 } = {}) {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  append(query, "username", username);
  append(query, "status", status);
  return query;
}

/** 处理users对应的前端交互。 */
export function users(filters = {}) {
  return request(`/admin/users?${buildUsersQuery(filters)}`);
}
/** 更新updateUserAuthorization相关页面数据或交互。 */
export function updateUserAuthorization(userId, payload) {
  return request(`/admin/users/${userId}/authorization`, {
    method: "PATCH", body: JSON.stringify(payload),
  });
}
/** 处理revokeUserAuthorization对应的前端交互。 */
export function revokeUserAuthorization(userId) {
  return request(`/admin/users/${userId}/revoke`, { method: "POST" });
}
/** 处理softDeleteUser对应的前端交互。 */
export function softDeleteUser(userId) {
  return request(`/admin/users/${userId}/soft-delete`, { method: "POST" });
}
/** 处理registrationApplications对应的前端交互。 */
export function registrationApplications() {
  return request("/admin/registrations?status=PENDING_REVIEW&page=1&page_size=100");
}
/** 更新decideRegistration相关页面数据或交互。 */
export function decideRegistration(requestId, payload) {
  return request(`/admin/registrations/${requestId}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
/** 处理passwordResetApplications对应的前端交互。 */
export function passwordResetApplications() {
  return request("/admin/password-resets?status=PENDING_REVIEW&page=1&page_size=100");
}
/** 更新decidePasswordReset相关页面数据或交互。 */
export function decidePasswordReset(requestId, payload) {
  return request(`/admin/password-resets/${requestId}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
/** 构建或格式化buildRecordsQuery相关页面数据或交互。 */
export function buildRecordsQuery({
  uid = "", operator = "", status = "", startedFrom = "", startedTo = "",
  page = 1, pageSize = 20,
} = {}) {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  append(query, "device_uid", uid);
  append(query, "operator_username", operator);
  append(query, "status", status);
  append(query, "started_from", startedFrom);
  append(query, "started_to", startedTo);
  return query;
}

/** 处理records对应的前端交互。 */
export function records(filters = {}) {
  return request(`/flash-records?${buildRecordsQuery(filters)}`);
}

// 网页管理员注册与找回密码：登录前即可调用的公开流程。
export function applyWebAdminRegistration(payload) {
  return request("/web-admin/registration/apply", { method: "POST", body: JSON.stringify(payload) });
}
/** 处理webAdminRegistrationStatus对应的前端交互。 */
export function webAdminRegistrationStatus(id, claimToken) {
  return request(`/web-admin/registration/${id}/status`, {
    method: "POST", body: JSON.stringify({ claim_token: claimToken }),
  });
}
/** 创建或保存applyWebAdminPasswordReset相关页面数据或交互。 */
export function applyWebAdminPasswordReset(payload) {
  return request("/web-admin/password-reset/apply", { method: "POST", body: JSON.stringify(payload) });
}
/** 处理webAdminPasswordResetStatus对应的前端交互。 */
export function webAdminPasswordResetStatus(id, claimToken) {
  return request(`/web-admin/password-reset/${id}/status`, {
    method: "POST", body: JSON.stringify({ claim_token: claimToken }),
  });
}
/** 更新completeWebAdminPasswordReset相关页面数据或交互。 */
export function completeWebAdminPasswordReset(id, payload) {
  return request(`/web-admin/password-reset/${id}/complete`, {
    method: "POST", body: JSON.stringify(payload),
  });
}

// 以下审核接口仅超级管理员可调用。
export function webAdminRegistrationApplications(status = "PENDING_REVIEW") {
  return request(`/admin/web-admin/registrations?status=${encodeURIComponent(status)}&page=1&page_size=100`);
}
/** 更新decideWebAdminRegistration相关页面数据或交互。 */
export function decideWebAdminRegistration(id, payload) {
  return request(`/admin/web-admin/registrations/${id}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
/** 处理webAdminPasswordResetApplications对应的前端交互。 */
export function webAdminPasswordResetApplications(status = "PENDING_REVIEW") {
  return request(`/admin/web-admin/password-resets?status=${encodeURIComponent(status)}&page=1&page_size=100`);
}
/** 更新decideWebAdminPasswordReset相关页面数据或交互。 */
export function decideWebAdminPasswordReset(id, payload) {
  return request(`/admin/web-admin/password-resets/${id}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}

// 超级管理员维护网页管理员账号。
export function webAdminAccounts({ username = "", status = "", page = 1, pageSize = 20 } = {}) {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  append(query, "username", username); append(query, "status", status);
  return request(`/admin/web-admin/accounts?${query}`);
}
/** 创建或保存saveWebAdminAccount相关页面数据或交互。 */
export function saveWebAdminAccount(id, payload) {
  return request(`/admin/web-admin/accounts/${id}/authorization`, { method: "PATCH", body: JSON.stringify(payload) });
}
/** 处理revokeWebAdminAccount对应的前端交互。 */
export function revokeWebAdminAccount(id) {
  return request(`/admin/web-admin/accounts/${id}/revoke`, { method: "POST" });
}
/** 处理softDeleteWebAdminAccount对应的前端交互。 */
export function softDeleteWebAdminAccount(id) {
  return request(`/admin/web-admin/accounts/${id}/soft-delete`, { method: "POST" });
}

// 工单接口由独立页面调用，避免和账号管理逻辑耦合。
export function adminTickets({ username = "", status = "", page = 1, pageSize = 20 } = {}) {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  append(query, "username", username); append(query, "status", status);
  return request(`/admin/tickets?${query}`);
}
/** 处理adminTicket对应的前端交互。 */
export function adminTicket(id) { return request(`/admin/tickets/${id}`); }
/** 处理replyTicket对应的前端交互。 */
export function replyTicket(id, message) {
  return request(`/admin/tickets/${id}/replies`, { method: "POST", body: JSON.stringify({ message }) });
}
