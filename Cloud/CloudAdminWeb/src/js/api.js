/** 后端 HTTP 访问统一封装，页面组件不直接拼接鉴权头。 */
const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

function token() { return sessionStorage.getItem("access_token"); }

export async function request(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(data.message || data.detail || `请求失败（${response.status}）`, response.status);
  }
  return response.status === 204 ? null : response.json();
}

export function login(username, password) {
  return request("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
}

export function health() { return request("/health"); }
export function currentUser() { return request("/auth/me"); }
export function logout() { return request("/auth/logout", { method: "POST" }); }
export function users() { return request("/admin/users?page=1&page_size=100"); }
export function updateUserAuthorization(userId, payload) {
  return request(`/admin/users/${userId}/authorization`, {
    method: "PATCH", body: JSON.stringify(payload),
  });
}
export function revokeUserAuthorization(userId) {
  return request(`/admin/users/${userId}/revoke`, { method: "POST" });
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
export function records(uid, status) {
  const query = new URLSearchParams({ page: "1", page_size: "100" });
  if (uid) query.set("device_uid", uid);
  if (status) query.set("status", status);
  return request(`/flash-records?${query}`);
}
