/** 超级管理员专用：审核网页管理员注册和密码重置申请。 */
import {
  decideWebAdminPasswordReset, decideWebAdminRegistration,
  webAdminPasswordResetApplications, webAdminRegistrationApplications,
} from "../api.js";
import { beijingTime, text } from "../format.js";
import { showMessageDialog } from "../message-dialog.js";
import { runReviewAction } from "../review-action.js";

/** 处理decisionPayload对应的前端交互。 */
function decisionPayload(decision) {
  if (decision === "APPROVE") return { decision };
  const rejectionReason = prompt("请输入拒绝原因：");
  return rejectionReason ? { decision, rejection_reason: rejectionReason } : null;
}

/** 构建或格式化renderApplications相关页面数据或交互。 */
function renderApplications(body, items, emptyText, decide, reload) {
  body.innerHTML = items.map(item => `
    <tr><td>${beijingTime(item.requested_at)}</td><td>${text(item.username)}</td>
    <td>${text(item.display_name)}</td><td>${text(item.status)}</td>
    <td><button class="save-account workflow-decision" data-id="${text(item.public_id)}" data-decision="APPROVE">批准</button>
    <button class="revoke-account workflow-decision" data-id="${text(item.public_id)}" data-decision="REJECT">拒绝</button></td></tr>
  `).join("") || `<tr><td colspan="5">${emptyText}</td></tr>`;
  body.querySelectorAll(".workflow-decision").forEach(button => {
    button.addEventListener("click", async () => {
      const payload = decisionPayload(button.dataset.decision);
      if (!payload) return;
      const decisionText = payload.decision === "APPROVE" ? "批准" : "拒绝";
      await runReviewAction({
        button,
        decide: () => decide(button.dataset.id, payload),
        reload,
        notify: showMessageDialog,
        successMessage: `网页管理员申请已${decisionText}。`,
      });
    });
  });
}

/** 查询并返回loadWebAdminRegistrations相关页面数据或交互。 */
export async function loadWebAdminRegistrations() {
  const data = await webAdminRegistrationApplications();
  renderApplications(
    document.querySelector("#web-admin-registrations-body"), data.items,
    "暂无等待审核的网页管理员注册申请", decideWebAdminRegistration,
    loadWebAdminRegistrations,
  );
}

/** 查询并返回loadWebAdminPasswordResets相关页面数据或交互。 */
export async function loadWebAdminPasswordResets() {
  const data = await webAdminPasswordResetApplications();
  renderApplications(
    document.querySelector("#web-admin-password-resets-body"), data.items,
    "暂无等待审核的网页管理员密码重置申请", decideWebAdminPasswordReset,
    loadWebAdminPasswordResets,
  );
}
