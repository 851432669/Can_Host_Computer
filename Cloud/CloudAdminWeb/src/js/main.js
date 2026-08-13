/** 管理网页入口，仅负责页面状态和模块编排。 */
import { currentUser, health, login, logout } from "./api.js";
import { loadRecords, loadRegistrations, loadUsers } from "./pages.js";
import { loadPasswordResets } from "./password-resets.js";

const loginView = document.querySelector("#login-view");
const dashboard = document.querySelector("#dashboard-view");

function showLogin() {
  sessionStorage.removeItem("access_token");
  loginView.classList.remove("hidden");
  dashboard.classList.add("hidden");
}

async function showDashboard() {
  try {
    const user = await currentUser();
    if (user.role !== "ADMIN") throw new Error("当前账号不是管理员");
    document.querySelector("#current-user").textContent = `${user.display_name} · ${user.username}`;
    document.querySelector("#admin-name").textContent = user.display_name;
    loginView.classList.add("hidden");
    dashboard.classList.remove("hidden");
  } catch (error) { showLogin(); }
}

document.querySelector("#login-form").addEventListener("submit", async event => {
  event.preventDefault();
  const errorNode = document.querySelector("#login-error");
  errorNode.textContent = "";
  try {
    const result = await login(
      document.querySelector("#username").value,
      document.querySelector("#password").value,
    );
    if (result.user.role !== "ADMIN") throw new Error("当前账号没有管理权限");
    sessionStorage.setItem("access_token", result.access_token);
    await showDashboard();
  } catch (error) { errorNode.textContent = error.message; }
});

document.querySelectorAll(".nav-item[data-page]").forEach(button => {
  button.addEventListener("click", async () => {
    document.querySelectorAll(".nav-item").forEach(item => item.classList.remove("active"));
    button.classList.add("active");
    document.querySelectorAll(".page").forEach(page => page.classList.add("hidden"));
    document.querySelector(`#${button.dataset.page}-page`).classList.remove("hidden");
    document.querySelector("#page-title").textContent = button.textContent;
    if (button.dataset.page === "users") await loadUsers();
    if (button.dataset.page === "registrations") await loadRegistrations();
    if (button.dataset.page === "password-resets") await loadPasswordResets();
    if (button.dataset.page === "records") await loadRecords();
  });
});

document.querySelector("#refresh-users").addEventListener("click", loadUsers);
document.querySelector("#refresh-registrations").addEventListener("click", loadRegistrations);
document.querySelector("#refresh-password-resets").addEventListener("click", loadPasswordResets);
document.querySelector("#search-records").addEventListener("click", loadRecords);
document.querySelector("#logout").addEventListener("click", async () => {
  // 尽力通知服务器撤销当前网页会话；网络中断时仍允许返回登录页。
  try { await logout(); } catch (_) { /* 心跳超时会完成兜底离线 */ }
  showLogin();
});

health().then(() => {
  document.querySelector("#health").textContent = "服务正常";
  document.querySelector("#service-status").textContent = "正常";
}).catch(() => {
  document.querySelector("#health").textContent = "服务异常";
  document.querySelector("#service-status").textContent = "异常";
});

if (sessionStorage.getItem("access_token")) showDashboard(); else showLogin();
