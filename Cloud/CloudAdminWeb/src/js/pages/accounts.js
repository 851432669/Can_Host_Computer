/** 上位机账号查询、授权编辑、左滑激活与逻辑注销页面。 */
import {
  revokeUserAuthorization, softDeleteUser, updateUserAuthorization, users,
} from "../api.js";
import {
  authorizationDays, beijingInputToUtcIso, DEFAULT_AUTHORIZATION_DAYS,
  endFromDays, utcIsoToBeijingInput,
} from "../authorization-editor.js";
import { beijingTime, text } from "../format.js";
import { canSoftDelete } from "../permissions.js";
import { isAccountVersionConflict } from "../account-conflict.js";
import { attachSwipeActions, availableSwipeActions } from "../swipe-actions.js";
import { renderPagination } from "./pagination.js";
import { saveAccountWithFeedback } from "../account-save-flow.js";
import { showMessageDialog } from "../message-dialog.js";
import { createDirtyState } from "../dirty-state.js";

const state = { role: "WEB_ADMIN", status: "", page: 1, pageSize: 20 };
const editState = createDirtyState();

function protocolRole(role) {
  return role === "DEVICE_ADMIN" ? "ADMIN" : "USER";
}

function rowMarkup(item) {
  const isDisabled = item.status === "DISABLED";
  const isDeleted = item.status === "DELETED";
  const start = item.authorization_starts_at || new Date().toISOString();
  const end = item.authorization_expires_at
    || endFromDays(start, DEFAULT_AUTHORIZATION_DAYS).toISOString();
  const days = Math.round(
    item.authorization_duration_days ?? authorizationDays(start, end),
  );
  const actions = availableSwipeActions(state.role, item.status);
  return `<div class="account-row ${isDisabled ? "revoked" : ""} ${isDeleted ? "deleted" : ""}"
      data-id="${text(item.public_id)}" data-status="${text(item.status)}"
      data-start="${text(start)}" data-revision="${Number(item.authorization_revision || 0)}">
    <div class="account-row-actions">
      ${actions.includes("activate") ? '<button class="activate-account">激活</button>' : ""}
      ${actions.includes("delete") ? '<button class="delete-account">注销</button>' : ""}
    </div>
    <div class="account-row-content account-grid">
      <span>${text(item.username)}</span><span>${text(item.display_name)}</span>
      <select class="account-role" ${isDisabled || isDeleted ? "disabled" : ""}>
        <option value="USER" ${protocolRole(item.role) === "USER" ? "selected" : ""}>普通用户</option>
        <option value="ADMIN" ${protocolRole(item.role) === "ADMIN" ? "selected" : ""}>管理员</option>
      </select>
      <span><b class="status-pill ${isDisabled || isDeleted ? "disabled" : "active"}">${text(item.status)}</b></span>
      <span><b class="status-pill ${item.online_status === "ONLINE" ? "online" : "offline"}">${text(item.online_status)}</b></span>
      <span class="account-start-label">${beijingTime(item.authorization_starts_at)}</span>
      <input class="account-end" type="datetime-local" step="1" value="${utcIsoToBeijingInput(end)}" ${isDisabled || isDeleted ? "disabled" : ""}>
      <input class="account-days" type="number" min="1" step="1" value="${days}" ${isDisabled || isDeleted ? "disabled" : ""}>
      <span>${beijingTime(item.created_at)}</span><span>${beijingTime(item.last_login_at)}</span>
      <span class="account-management">
        <button class="save-account" ${isDisabled || isDeleted ? "disabled" : ""}>保存</button>
        <button class="revoke-account" ${isDisabled || isDeleted ? "disabled" : ""}>中止授权</button>
      </span>
    </div>
  </div>`;
}

function enableForReauthorization(row, swipeController) {
  // 激活后立即销毁旧的左滑状态，避免点击输入框/保存时再次把账号行左滑。
  swipeController.disable();
  const start = new Date().toISOString();
  row.dataset.start = start;
  row.dataset.status = "ACTIVE";
  row.querySelector(".account-start-label").textContent = beijingTime(start);
  row.querySelector(".account-end").value = utcIsoToBeijingInput(
    endFromDays(start, DEFAULT_AUTHORIZATION_DAYS),
  );
  row.querySelector(".account-days").value = String(DEFAULT_AUTHORIZATION_DAYS);
  row.querySelectorAll("input, select, .save-account").forEach(node => { node.disabled = false; });
  row.querySelector(".revoke-account").disabled = true;
  const pill = row.querySelector(".status-pill.disabled");
  if (pill) { pill.textContent = "待保存"; pill.className = "status-pill active"; }
  row.classList.remove("revoked");
  editState.mark();
}

function bindRow(row) {
  const endInput = row.querySelector(".account-end");
  const daysInput = row.querySelector(".account-days");
  row.querySelector(".account-role").addEventListener("change", () => editState.mark());
  endInput.addEventListener("input", () => editState.mark());
  daysInput.addEventListener("input", () => editState.mark());
  endInput.addEventListener("change", () => {
    daysInput.value = authorizationDays(row.dataset.start, beijingInputToUtcIso(endInput.value));
  });
  daysInput.addEventListener("change", () => {
    const integerDays = Math.max(1, Math.round(Number(daysInput.value) || 1));
    daysInput.value = String(integerDays);
    endInput.value = utcIsoToBeijingInput(endFromDays(row.dataset.start, integerDays));
  });
  row.querySelector(".save-account").addEventListener("click", async () => {
    try {
      await saveAccountWithFeedback({
        save: () => updateUserAuthorization(row.dataset.id, {
          role: row.querySelector(".account-role").value,
          expected_revision: Number(row.dataset.revision),
          // 服务端返回无时区后缀时仍按UTC处理，避免每次保存把开始时间前移8小时。
          authorization_starts_at: beijingInputToUtcIso(utcIsoToBeijingInput(row.dataset.start)),
          authorization_expires_at: beijingInputToUtcIso(endInput.value),
        }),
        refresh: () => loadUsers(),
        notify: showMessageDialog,
      });
    } catch (error) {
      if (isAccountVersionConflict(error)) {
        alert("该账号已被其他管理员修改，页面将刷新最新信息，请重新确认后再保存。");
        await loadUsers();
        return;
      }
      alert(error.message || "保存账号信息失败");
    }
  });
  row.querySelector(".revoke-account").addEventListener("click", async () => {
    if (!confirm("确认中止该账号授权？中止后将不能继续登录。")) return;
    await revokeUserAuthorization(row.dataset.id);
    await loadUsers();
  });
  const hasSwipeActions = Boolean(row.querySelector(".account-row-actions")?.children.length);
  const swipeController = hasSwipeActions ? attachSwipeActions(row) : { disable() {} };
  row.querySelector(".activate-account")?.addEventListener(
    "click", () => enableForReauthorization(row, swipeController),
  );
  row.querySelector(".delete-account")?.addEventListener("click", async () => {
    if (!canSoftDelete(state.role) || !confirm("确认注销该账号？账号名和历史记录将永久保留。")) return;
    await softDeleteUser(row.dataset.id);
    await loadUsers();
  });
}

export function setAccountRole(role) { state.role = role; }

/** 自动刷新调用前可查询该状态，避免覆盖尚未保存的账号修改。 */
export function hasDirtyAccountEdits() { return editState.isDirty(); }

/**
 * 账号列表加载器。
 * protectEdits 仅供自动刷新使用，并在请求返回后再次检查，避免请求途中开始编辑造成覆盖。
 */
export async function loadUsers(page = state.page, { protectEdits = false } = {}) {
  if (protectEdits && editState.isDirty()) return;
  state.page = page;
  const data = await users({
    username: document.querySelector("#account-username").value.trim(),
    status: state.status, page: state.page, pageSize: state.pageSize,
  });
  if (protectEdits && editState.isDirty()) return;
  const body = document.querySelector("#users-body");
  body.innerHTML = data.items.map(rowMarkup).join("") || '<p class="muted">暂无符合条件的上位机账号</p>';
  body.querySelectorAll(".account-row").forEach(bindRow);
  renderPagination(document.querySelector("#users-pagination"), data.page, data.page_size, data.total, loadUsers);
  editState.clear();
}

/** 当前账号页面的安全自动刷新入口。 */
export async function loadUsersIfClean() {
  await loadUsers(state.page, { protectEdits: true });
}

export function bindAccountFilters() {
  document.querySelector("#search-users").addEventListener("click", () => loadUsers(1));
  document.querySelector("#refresh-users").addEventListener("click", () => loadUsers(state.page));
  document.querySelectorAll("#account-status-filter button").forEach(button => {
    button.addEventListener("click", () => {
      document.querySelectorAll("#account-status-filter button").forEach(item => item.classList.remove("active"));
      button.classList.add("active");
      state.status = button.dataset.status;
      loadUsers(1);
    });
  });
}
