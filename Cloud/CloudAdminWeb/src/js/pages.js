/**
 * 兼容入口：导出各高内聚页面模块，并保留上位机注册审核页面。
 * 新业务不再继续堆积到本文件。
 */
import { decideRegistration, registrationApplications } from "./api.js";
import {
  beijingInputToUtcIso, DEFAULT_AUTHORIZATION_DAYS, utcIsoToBeijingInput,
} from "./authorization-editor.js";
import { beijingTime, text } from "./format.js";
import { showMessageDialog } from "./message-dialog.js";
import { runReviewAction } from "./review-action.js";

export {
  bindAccountFilters, hasDirtyAccountEdits, loadUsers, loadUsersIfClean, setAccountRole,
} from "./pages/accounts.js";
export { bindRecordFilters, loadRecords } from "./pages/records.js";
export { loadWebAdminPasswordResets, loadWebAdminRegistrations } from "./pages/web-admin-approvals.js";

/** 处理beijingInputAfterDays对应的前端交互。 */
function beijingInputAfterDays(offsetDays = 0) {
  return utcIsoToBeijingInput(new Date(Date.now() + offsetDays * 86400000));
}

/** 查询并返回loadRegistrations相关页面数据或交互。 */
export async function loadRegistrations() {
  const data = await registrationApplications();
  const body = document.querySelector("#registrations-body");
  body.innerHTML = data.items.map(item => `
    <tr><td>${beijingTime(item.requested_at)}</td><td>${text(item.username)}</td>
    <td>${text(item.display_name)}</td><td>${text(item.machine_name)}</td><td>${text(item.machine_id)}</td>
    <td><select class="inline-select role"><option value="USER">普通用户</option><option value="ADMIN">管理员</option></select></td>
    <td><input class="inline-date starts" type="datetime-local" step="1" value="${beijingInputAfterDays()}"></td>
    <td><input class="inline-date expires" type="datetime-local" step="1" value="${beijingInputAfterDays(DEFAULT_AUTHORIZATION_DAYS)}"></td>
    <td><button class="save-account review-button" data-id="${text(item.public_id)}" data-decision="APPROVE">批准</button>
    <button class="revoke-account review-button" data-id="${text(item.public_id)}" data-decision="REJECT">拒绝</button></td></tr>
  `).join("") || '<tr><td colspan="9">暂无等待审核的上位机注册申请</td></tr>';

  body.querySelectorAll(".review-button").forEach(button => {
    button.addEventListener("click", async () => {
      const row = button.closest("tr");
      let payload;
      if (button.dataset.decision === "REJECT") {
        const reason = prompt("请输入拒绝原因：");
        if (!reason) return;
        payload = { decision: "REJECT", rejection_reason: reason };
      } else {
        payload = {
          decision: "APPROVE", role: row.querySelector(".role").value,
          authorization_starts_at: beijingInputToUtcIso(row.querySelector(".starts").value),
          authorization_expires_at: beijingInputToUtcIso(row.querySelector(".expires").value),
        };
      }
      const decisionText = payload.decision === "APPROVE" ? "批准" : "拒绝";
      await runReviewAction({
        button,
        decide: () => decideRegistration(button.dataset.id, payload),
        reload: loadRegistrations,
        notify: showMessageDialog,
        successMessage: `上位机账号注册申请已${decisionText}。`,
      });
    });
  });
}
