/** 管理网页入口：只负责登录状态、权限导航和页面模块编排。 */
import { currentUser, health, login, logout } from "./api.js";
import { bindAdminAuthWorkflows } from "./admin-auth-workflows.js";
import {
  bindAccountFilters, bindRecordFilters, hasDirtyAccountEdits, loadRecords,
  loadRegistrations, loadUsers, loadUsersIfClean, loadWebAdminPasswordResets,
  loadWebAdminRegistrations, setAccountRole,
} from "./pages.js";
import { loadPasswordResets } from "./password-resets.js";
import { canUseAdminPortal, visibleNavigation } from "./permissions.js";
import { adminRoleLabel, adminUsername } from "./admin-identity.js";
import { createAutoRefresh } from "./auto-refresh.js";
import { bindWebAdminAccountFilters, loadWebAdminAccounts } from "./pages/web-admin-accounts.js";
import { bindTicketCenter, loadTickets } from "./pages/tickets.js";

const loginView = document.querySelector("#login-view");
const dashboard = document.querySelector("#dashboard-view");
let signedInUser = null;
let activePage = "overview";
let autoRefresh = null;

/** 切换到管理员登录界面。 */
function showLogin() {
  autoRefresh?.stop();
  signedInUser = null;
  sessionStorage.removeItem("access_token");
  loginView.classList.remove("hidden");
  dashboard.classList.add("hidden");
}

/** 根据管理员角色显示允许访问的导航栏目。 */
function applyNavigation(role) {
  const allowed = new Set(visibleNavigation(role));
  document.querySelectorAll(".nav-item[data-page]").forEach(button => {
    button.classList.toggle("hidden", !allowed.has(button.dataset.page));
  });
  document.querySelectorAll(".super-only").forEach(node => {
    node.classList.toggle("hidden", role !== "SUPER_ADMIN");
  });
  setAccountRole(role);
}

/** 加载管理员身份并显示系统总览。 */
async function showDashboard() {
  try {
    signedInUser = await currentUser();
    if (!canUseAdminPortal(signedInUser.role)) throw new Error("当前账号没有网页管理权限");
    applyNavigation(signedInUser.role);
    document.querySelector("#current-user").textContent = adminUsername(signedInUser);
    document.querySelector("#admin-name").textContent = adminRoleLabel(signedInUser.role);
    loginView.classList.add("hidden");
    dashboard.classList.remove("hidden");
    autoRefresh.start();
  } catch (_) { showLogin(); }
}

document.querySelector("#login-form").addEventListener("submit", async event => {
  event.preventDefault();
  const errorNode = document.querySelector("#login-error");
  errorNode.textContent = "";
  try {
    const result = await login(
      document.querySelector("#username").value.trim(),
      document.querySelector("#password").value,
    );
    if (!canUseAdminPortal(result.user.role)) throw new Error("当前账号没有网页管理权限");
    sessionStorage.setItem("access_token", result.access_token);
    await showDashboard();
  } catch (error) { errorNode.textContent = error.message; }
});

const loaders = {
  users: loadUsersIfClean,
  registrations: loadRegistrations,
  "password-resets": loadPasswordResets,
  records: loadRecords,
  tickets: loadTickets,
  "web-admin-accounts": loadWebAdminAccounts,
  "web-admin-registrations": loadWebAdminRegistrations,
  "web-admin-password-resets": loadWebAdminPasswordResets,
};

/** 健康状态可被首次加载和自动刷新重复调用。 */
async function refreshHealth() {
  try {
    await health();
    document.querySelector("#health").textContent = "服务正常";
    document.querySelector("#service-status").textContent = "正常";
  } catch (error) {
    document.querySelector("#health").textContent = "服务异常";
    document.querySelector("#service-status").textContent = "异常";
    throw error;
  }
}

/** 每轮只刷新当前页面；账号存在未保存修改时保留编辑内容。 */
async function refreshActivePage() {
  try { await refreshHealth(); } catch (_) { return; }
  if (activePage === "users" && hasDirtyAccountEdits()) return;
  const loader = loaders[activePage];
  if (loader) await loader();
}

autoRefresh = createAutoRefresh({
  intervalMs: 15000,
  refresh: refreshActivePage,
  shouldRefresh: () => !document.hidden && !dashboard.classList.contains("hidden"),
  // 自动刷新失败保留现有内容，下一周期继续尝试，不连续打扰管理员。
  onError: error => console.warn("页面自动刷新失败", error),
});

document.querySelectorAll(".nav-item[data-page]").forEach(button => {
  button.addEventListener("click", async () => {
    activePage = button.dataset.page;
    document.querySelectorAll(".nav-item").forEach(item => item.classList.remove("active"));
    button.classList.add("active");
    document.querySelectorAll(".page").forEach(page => page.classList.add("hidden"));
    document.querySelector(`#${button.dataset.page}-page`).classList.remove("hidden");
    document.querySelector("#page-title").textContent = button.textContent;
    if (loaders[button.dataset.page]) await loaders[button.dataset.page]();
    autoRefresh.reset();
  });
});

bindAdminAuthWorkflows();
bindAccountFilters();
bindRecordFilters();
bindTicketCenter();
bindWebAdminAccountFilters();
document.querySelector("#refresh-registrations").addEventListener("click", loadRegistrations);
document.querySelector("#refresh-password-resets").addEventListener("click", loadPasswordResets);
document.querySelector("#refresh-web-admin-registrations").addEventListener("click", loadWebAdminRegistrations);
document.querySelector("#refresh-web-admin-password-resets").addEventListener("click", loadWebAdminPasswordResets);
document.querySelector("#logout").addEventListener("click", async () => {
  try { await logout(); } catch (_) { /* 网络中断时仍允许本地退出。 */ }
  showLogin();
});

refreshHealth().catch(() => {});

if (sessionStorage.getItem("access_token")) showDashboard(); else showLogin();
