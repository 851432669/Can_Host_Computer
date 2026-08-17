/** 超级管理员维护网页管理员授权；复用通用账号行控制器。 */
import {
  revokeWebAdminAccount, saveWebAdminAccount, softDeleteWebAdminAccount,
  webAdminAccounts,
} from "../api.js";
import { beijingInputToUtcIso, utcIsoToBeijingInput } from "../authorization-editor.js";
import {
  authorizationState, bindAccountLifecycle, bindAuthorizationFields,
  swipeActionMarkup,
} from "../account-row-behavior.js";
import { beijingTime, text } from "../format.js";
import { showMessageDialog } from "../message-dialog.js";
import { renderPagination } from "./pagination.js";

const state = { page: 1, pageSize: 20 };

/** 根据账号数据生成一行可编辑的列表结构。 */
function rowMarkup(item) {
  const disabled = item.status === "DISABLED";
  const { start, end, days } = authorizationState(item);
  return `<div class="account-row ${disabled ? "revoked" : ""}"
      data-id="${text(item.public_id)}" data-status="${text(item.status)}"
      data-revision="${Number(item.authorization_revision || 0)}" data-start="${text(start)}">
    <div class="account-row-actions">${swipeActionMarkup("SUPER_ADMIN", item.status)}</div>
    <div class="account-row-content web-account-grid">
      <span>${text(item.username)}</span>
      <span><b class="status-pill ${disabled ? "disabled" : "active"}">${text(item.status)}</b></span>
      <span class="account-start-label">${beijingTime(start)}</span>
      <input class="account-end" type="datetime-local" step="1" value="${utcIsoToBeijingInput(end)}" ${disabled ? "disabled" : ""}>
      <input class="account-days" type="number" min="1" step="1" value="${days}" ${disabled ? "disabled" : ""}>
      <span>${beijingTime(item.last_login_at)}</span>
      <span class="account-management"><button class="save-account" ${disabled ? "disabled" : ""}>保存</button><button class="revoke-account" ${disabled ? "disabled" : ""}>中止授权</button></span>
    </div>
  </div>`;
}

/** 绑定账号行的保存、中止、激活和注销事件。 */
function bindRow(row) {
  bindAuthorizationFields(row);
  const end = row.querySelector(".account-end");
  row.querySelector(".save-account").addEventListener("click", async () => {
    try {
      await saveWebAdminAccount(row.dataset.id, {
        expected_revision: Number(row.dataset.revision),
        authorization_starts_at: beijingInputToUtcIso(
          utcIsoToBeijingInput(row.dataset.start),
        ),
        authorization_expires_at: beijingInputToUtcIso(end.value),
      });
      await loadWebAdminAccounts(state.page);
      await showMessageDialog("修改成功", "网页管理员授权信息已保存。");
    } catch (error) {
      alert(error.message || "保存失败");
      await loadWebAdminAccounts(state.page);
    }
  });
  row.querySelector(".revoke-account").addEventListener("click", async () => {
    if (!confirm("确认中止该网页管理员的授权？")) return;
    await revokeWebAdminAccount(row.dataset.id);
    await loadWebAdminAccounts(state.page);
  });
  bindAccountLifecycle(row, {
    role: "SUPER_ADMIN", status: row.dataset.status,
    onDelete: async () => {
      await softDeleteWebAdminAccount(row.dataset.id);
      await loadWebAdminAccounts(state.page);
    },
  });
}

/** 按筛选条件加载网页管理员账号列表。 */
export async function loadWebAdminAccounts(page = state.page) {
  state.page = page;
  const data = await webAdminAccounts({
    username: document.querySelector("#web-account-username").value.trim(),
    status: document.querySelector("#web-account-status").value,
    page, pageSize: state.pageSize,
  });
  const body = document.querySelector("#web-admin-accounts-body");
  body.innerHTML = data.items.map(rowMarkup).join("")
    || '<p class="muted">暂无网页管理员账号</p>';
  body.querySelectorAll(".account-row").forEach(bindRow);
  renderPagination(
    document.querySelector("#web-admin-accounts-pagination"),
    data.page, data.page_size, data.total, loadWebAdminAccounts,
  );
}

/** 绑定或切换bindWebAdminAccountFilters相关页面数据或交互。 */
export function bindWebAdminAccountFilters() {
  document.querySelector("#search-web-admin-accounts").addEventListener(
    "click", () => loadWebAdminAccounts(1),
  );
  document.querySelector("#refresh-web-admin-accounts").addEventListener(
    "click", () => loadWebAdminAccounts(state.page),
  );
}
