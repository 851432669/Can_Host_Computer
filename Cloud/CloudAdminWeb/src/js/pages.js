/** 各数据页只负责渲染，不保存令牌也不处理网络协议。 */
import { decideRegistration, records, registrationApplications, revokeUserAuthorization, updateUserAuthorization, users } from "./api.js";
import { beijingTime, text } from "./format.js";
import { authorizationDays, endFromDays, toLocalDateTimeValue } from "./authorization-editor.js";

export async function loadUsers() {
  const data = await users();
  const body = document.querySelector("#users-body");
  body.innerHTML = data.items.map(item => {
    const disabled = item.status === "DISABLED";
    const start = item.authorization_starts_at || new Date().toISOString();
    const end = item.authorization_expires_at || endFromDays(start, 365).toISOString();
    const days = item.authorization_duration_days ?? authorizationDays(start, end);
    return `<tr class="${disabled ? "authorization-revoked" : ""}" data-id="${text(item.public_id)}" data-start="${start}">
      <td>${text(item.username)}</td><td>${text(item.display_name)}</td>
      <td><select class="account-role" ${disabled ? "disabled" : ""}><option value="USER" ${item.role !== "ADMIN" ? "selected" : ""}>普通用户</option><option value="ADMIN" ${item.role === "ADMIN" ? "selected" : ""}>管理员</option></select></td>
      <td><span class="status-pill ${disabled ? "disabled" : "active"}">${text(item.status)}</span></td>
      <td><span class="status-pill ${item.online_status === "ONLINE" ? "online" : "offline"}">${text(item.online_status)}</span></td>
      <td>${beijingTime(item.authorization_starts_at)}</td>
      <td><input class="account-end" type="datetime-local" value="${toLocalDateTimeValue(end)}" ${disabled ? "disabled" : ""}></td>
      <td><input class="account-days" type="number" min="0.001" step="1" value="${days}" ${disabled ? "disabled" : ""}></td>
      <td>${beijingTime(item.created_at)}</td><td>${beijingTime(item.last_login_at)}</td>
      <td class="account-actions"><button class="save-account" ${disabled ? "disabled" : ""}>保存</button><button class="revoke-account" ${disabled ? "disabled" : ""}>中止授权</button></td></tr>`;
  }).join("") || '<tr><td colspan="11">暂无上位机注册账号</td></tr>';

  body.querySelectorAll("tr[data-id]").forEach(row => {
    const endInput = row.querySelector(".account-end");
    const daysInput = row.querySelector(".account-days");
    // 修改截止时间时，授权天数立即反算显示。
    endInput.addEventListener("change", () => {
      daysInput.value = authorizationDays(row.dataset.start, new Date(endInput.value));
    });
    // 修改授权天数时，保持授权开始不变并同步截止日期。
    daysInput.addEventListener("change", () => {
      endInput.value = toLocalDateTimeValue(endFromDays(row.dataset.start, daysInput.value));
    });
    row.querySelector(".save-account").addEventListener("click", async () => {
      await updateUserAuthorization(row.dataset.id, {
        role: row.querySelector(".account-role").value,
        authorization_starts_at: new Date(row.dataset.start).toISOString(),
        authorization_expires_at: new Date(endInput.value).toISOString(),
      });
      await loadUsers();
    });
    row.querySelector(".revoke-account").addEventListener("click", async () => {
      if (!confirm("确认中止该账号授权？中止后将不能再在线登录。")) return;
      await revokeUserAuthorization(row.dataset.id);
      await loadUsers();
    });
  });
}

export async function loadRecords() {
  const uid = document.querySelector("#device-uid").value.trim();
  const status = document.querySelector("#record-status").value;
  const data = await records(uid, status);
  document.querySelector("#records-body").innerHTML = data.items.map(item => `
    <tr><td>${beijingTime(item.started_at)}</td><td>${text(item.operator_username)}</td>
    <td>${text(item.device_uid)}</td><td>${text(item.can_adapter)}</td>
    <td>${text(item.firmware_file_name)}</td><td>${text(item.status)}</td>
    <td>${item.duration_seconds}</td></tr>
  `).join("") || '<tr><td colspan="7">暂无烧录记录</td></tr>';
}

function localInputDate(offsetDays = 0) {
  const value = new Date(Date.now() + offsetDays * 86400000);
  value.setMinutes(value.getMinutes() - value.getTimezoneOffset());
  return value.toISOString().slice(0, 16);
}

export async function loadRegistrations() {
  const data = await registrationApplications();
  const body = document.querySelector("#registrations-body");
  body.innerHTML = data.items.map(item => `
    <tr><td>${beijingTime(item.requested_at)}</td><td>${text(item.username)}</td>
    <td>${text(item.display_name)}</td><td>${text(item.machine_name)}</td><td>${text(item.machine_id)}</td>
    <td><select class="inline-select role"><option value="USER">普通用户</option><option value="ADMIN">管理员</option></select></td>
    <td><input class="inline-date starts" type="datetime-local" value="${localInputDate()}"></td>
    <td><input class="inline-date expires" type="datetime-local" value="${localInputDate(365)}"></td>
    <td><button class="secondary review-button" data-id="${text(item.public_id)}" data-decision="APPROVE">批准</button>
    <button class="secondary review-button" data-id="${text(item.public_id)}" data-decision="REJECT">拒绝</button></td></tr>
  `).join("") || '<tr><td colspan="9">暂无等待审核的注册申请</td></tr>';
  body.querySelectorAll(".review-button").forEach(button => {
    button.addEventListener("click", async () => {
      const row = button.closest("tr");
      if (button.dataset.decision === "REJECT") {
        const reason = prompt("请输入拒绝原因：");
        if (!reason) return;
        await decideRegistration(button.dataset.id, { decision: "REJECT", rejection_reason: reason });
      } else {
        if (!confirm("确认按当前角色和日期批准注册？")) return;
        await decideRegistration(button.dataset.id, {
          decision: "APPROVE", role: row.querySelector(".role").value,
          authorization_starts_at: new Date(row.querySelector(".starts").value).toISOString(),
          authorization_expires_at: new Date(row.querySelector(".expires").value).toISOString(),
        });
      }
      await loadRegistrations();
    });
  });
}
