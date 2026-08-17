/** 密码重置审核页面；管理员只作决定，永远看不到用户新密码。 */

import { decidePasswordReset, passwordResetApplications } from "./api.js";
import { beijingTime, text } from "./format.js";
import { showMessageDialog } from "./message-dialog.js";
import { runReviewAction } from "./review-action.js";


/** 查询并返回loadPasswordResets相关页面数据或交互。 */
export async function loadPasswordResets() {
  const data = await passwordResetApplications();
  const body = document.querySelector("#password-resets-body");
  body.innerHTML = data.items.map(item => `
    <tr><td>${beijingTime(item.requested_at)}</td><td>${text(item.username)}</td>
    <td>${text(item.machine_id)}</td><td>${text(item.status)}</td>
    <td><button class="save-account reset-decision" data-id="${text(item.public_id)}" data-decision="APPROVE">批准</button>
    <button class="revoke-account reset-decision" data-id="${text(item.public_id)}" data-decision="REJECT">拒绝</button></td></tr>
  `).join("") || '<tr><td colspan="5">暂无等待审核的密码重置申请</td></tr>';

  body.querySelectorAll(".reset-decision").forEach(button => {
    button.addEventListener("click", async () => {
      const payload = { decision: button.dataset.decision };
      if (payload.decision === "REJECT") {
        const reason = prompt("请输入拒绝原因：");
        if (!reason) return;
        payload.rejection_reason = reason;
      } else if (!confirm("确认批准该账号在原绑定电脑修改密码？")) {
        return;
      }
      const decisionText = payload.decision === "APPROVE" ? "批准" : "拒绝";
      await runReviewAction({
        button,
        decide: () => decidePasswordReset(button.dataset.id, payload),
        reload: loadPasswordResets,
        notify: showMessageDialog,
        successMessage: `密码重置申请已${decisionText}。`,
      });
    });
  });
}
