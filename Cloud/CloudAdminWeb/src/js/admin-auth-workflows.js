/**
 * 管理员注册/找回密码申请凭证存储。
 * 凭证只保存在当前浏览器，服务端审核完成并领取后立即清除。
 */
export class AdminWorkflowStore {
  constructor(storage = window.localStorage) {
    this.storage = storage;
    this.prefix = "can-cloud-admin-workflow:";
  }

  save(kind, value) {
    this.storage.setItem(`${this.prefix}${kind}`, JSON.stringify(value));
  }

  load(kind) {
    const raw = this.storage.getItem(`${this.prefix}${kind}`);
    if (!raw) return null;
    try { return JSON.parse(raw); } catch (_) { return null; }
  }

  clear(kind) {
    this.storage.removeItem(`${this.prefix}${kind}`);
  }
}

import {
  applyWebAdminPasswordReset, applyWebAdminRegistration,
  completeWebAdminPasswordReset, webAdminPasswordResetStatus,
  webAdminRegistrationStatus,
} from "./api.js";

/** 绑定或切换showPanel相关页面数据或交互。 */
function showPanel(name) {
  document.querySelectorAll("[data-auth-panel]").forEach(panel => {
    panel.classList.toggle("hidden", panel.dataset.authPanel !== name);
  });
}

/** 处理statusMessage对应的前端交互。 */
function statusMessage(result) {
  if (result.status === "PENDING_REVIEW") return "申请正在等待超级管理员审核。";
  if (result.status === "APPROVED") return "申请已批准。";
  if (result.status === "REJECTED") return `申请被拒绝：${result.rejection_reason || "未填写原因"}`;
  if (result.status === "COMPLETED") return "密码已修改，请返回登录。";
  return `当前状态：${result.status}`;
}

/** 绑定登录页的管理员注册和找回密码流程。 */
export function bindAdminAuthWorkflows(store = new AdminWorkflowStore()) {
  document.querySelectorAll("[data-show-auth]").forEach(button => {
    button.addEventListener("click", () => showPanel(button.dataset.showAuth));
  });

  const registerMessage = document.querySelector("#register-message");
  document.querySelector("#web-admin-register-form").addEventListener("submit", async event => {
    event.preventDefault(); registerMessage.textContent = "";
    try {
      const result = await applyWebAdminRegistration({
        username: document.querySelector("#register-username").value.trim(),
        display_name: document.querySelector("#register-display-name").value.trim(),
        password: document.querySelector("#register-password").value,
      });
      store.save("registration", result);
      registerMessage.textContent = "注册申请已提交，请等待超级管理员审核。";
    } catch (error) { registerMessage.textContent = error.message; }
  });

  document.querySelector("#query-register-status").addEventListener("click", async () => {
    const claim = store.load("registration");
    if (!claim) { registerMessage.textContent = "当前浏览器没有待查询的注册申请。"; return; }
    try {
      const result = await webAdminRegistrationStatus(claim.application_id, claim.claim_token);
      registerMessage.textContent = statusMessage(result);
      // 被拒绝的申请保留查询凭证，用户可以再次查看管理员填写的拒绝原因。
      if (result.status === "APPROVED") store.clear("registration");
    } catch (error) { registerMessage.textContent = error.message; }
  });

  const resetMessage = document.querySelector("#reset-message");
  document.querySelector("#web-admin-reset-form").addEventListener("submit", async event => {
    event.preventDefault(); resetMessage.textContent = "";
    try {
      const result = await applyWebAdminPasswordReset({
        username: document.querySelector("#reset-username").value.trim(),
      });
      store.save("password-reset", result);
      resetMessage.textContent = "密码重置申请已提交，请等待超级管理员审核。";
    } catch (error) { resetMessage.textContent = error.message; }
  });

  document.querySelector("#query-reset-status").addEventListener("click", async () => {
    const claim = store.load("password-reset");
    if (!claim) { resetMessage.textContent = "当前浏览器没有待查询的密码重置申请。"; return; }
    try {
      const result = await webAdminPasswordResetStatus(claim.application_id, claim.claim_token);
      resetMessage.textContent = statusMessage(result);
      document.querySelector("#reset-complete-fields").classList.toggle("hidden", result.status !== "APPROVED");
      // 拒绝后不清除凭证，避免拒绝原因只显示一次便无法再次查询。
    } catch (error) { resetMessage.textContent = error.message; }
  });

  document.querySelector("#complete-password-reset").addEventListener("click", async () => {
    const claim = store.load("password-reset");
    const password = document.querySelector("#reset-new-password").value;
    const confirmation = document.querySelector("#reset-confirm-password").value;
    if (!claim) { resetMessage.textContent = "密码重置申请凭证不存在。"; return; }
    if (!password || password !== confirmation) { resetMessage.textContent = "两次输入的新密码不一致。"; return; }
    try {
      const result = await completeWebAdminPasswordReset(claim.application_id, {
        claim_token: claim.claim_token, new_password: password,
      });
      store.clear("password-reset");
      resetMessage.textContent = statusMessage(result);
      document.querySelector("#reset-complete-fields").classList.add("hidden");
    } catch (error) { resetMessage.textContent = error.message; }
  });
}
