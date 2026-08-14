/** 后端 HTTP 访问统一封装，页面组件不直接拼接鉴权头。 */
const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(message, status, code = "") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function token() { return sessionStorage.getItem("access_token"); }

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

export function login(username, password) {
  return request("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
}

export function health() { return request("/health"); }
export function currentUser() { return request("/auth/me"); }
export function logout() { return request("/auth/logout", { method: "POST" }); }
function append(query, key, value) {
  if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
}

export function buildUsersQuery({ username = "", status = "", page = 1, pageSize = 20 } = {}) {
  const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  append(query, "username", username);
  append(query, "status", status);
  return query;
}

export function users(filters = {}) {
  return request(`/admin/users?${buildUsersQuery(filters)}`);
}
export function updateUserAuthorization(userId, payload) {
  return request(`/admin/users/${userId}/authorization`, {
    method: "PATCH", body: JSON.stringify(payload),
  });
}
export function revokeUserAuthorization(userId) {
  return request(`/admin/users/${userId}/revoke`, { method: "POST" });
}
export function softDeleteUser(userId) {
  return request(`/admin/users/${userId}/soft-delete`, { method: "POST" });
}
export function registrationApplications() {
  return request("/admin/registrations?status=PENDING_REVIEW&page=1&page_size=100");
}
export function decideRegistration(requestId, payload) {
  return request(`/admin/registrations/${requestId}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
export function passwordResetApplications() {
  return request("/admin/password-resets?status=PENDING_REVIEW&page=1&page_size=100");
}
export function decidePasswordReset(requestId, payload) {
  return request(`/admin/password-resets/${requestId}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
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

export function records(filters = {}) {
  return request(`/flash-records?${buildRecordsQuery(filters)}`);
}

// 网页管理员注册与找回密码：登录前即可调用的公开流程。
export function applyWebAdminRegistration(payload) {
  return request("/web-admin/registration/apply", { method: "POST", body: JSON.stringify(payload) });
}
export function webAdminRegistrationStatus(id, claimToken) {
  return request(`/web-admin/registration/${id}/status`, {
    method: "POST", body: JSON.stringify({ claim_token: claimToken }),
  });
}
export function applyWebAdminPasswordReset(payload) {
  return request("/web-admin/password-reset/apply", { method: "POST", body: JSON.stringify(payload) });
}
export function webAdminPasswordResetStatus(id, claimToken) {
  return request(`/web-admin/password-reset/${id}/status`, {
    method: "POST", body: JSON.stringify({ claim_token: claimToken }),
  });
}
export function completeWebAdminPasswordReset(id, payload) {
  return request(`/web-admin/password-reset/${id}/complete`, {
    method: "POST", body: JSON.stringify(payload),
  });
}

// 以下审核接口仅超级管理员可调用。
export function webAdminRegistrationApplications(status = "PENDING_REVIEW") {
  return request(`/admin/web-admin/registrations?status=${encodeURIComponent(status)}&page=1&page_size=100`);
}
export function decideWebAdminRegistration(id, payload) {
  return request(`/admin/web-admin/registrations/${id}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
export function webAdminPasswordResetApplications(status = "PENDING_REVIEW") {
  return request(`/admin/web-admin/password-resets?status=${encodeURIComponent(status)}&page=1&page_size=100`);
}
export function decideWebAdminPasswordReset(id, payload) {
  return request(`/admin/web-admin/password-resets/${id}/decision`, {
    method: "POST", body: JSON.stringify(payload),
  });
}
