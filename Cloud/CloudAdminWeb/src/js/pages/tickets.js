/** 管理网页工单中心：查询、查看上下文并回复。 */
import { adminTicket, adminTickets, replyTicket } from "../api.js";
import { beijingTime, text } from "../format.js";
import { showMessageDialog } from "../message-dialog.js";
import { renderPagination } from "./pagination.js";

const state = { page: 1, pageSize: 20, currentId: "" };
const category = { TECHNICAL: "技术问题", OTHER: "其他问题" };
const priority = { LOW: "低", MEDIUM: "中", HIGH: "高" };
const status = { OPEN: "待回复", ANSWERED: "已回复", CLOSED: "已关闭" };

/** 构建或格式化renderThread相关页面数据或交互。 */
function renderThread(item) {
  const replies = item.replies.map(reply => `<div class="ticket-message ${reply.is_admin ? "admin" : "user"}"><b>${reply.is_admin ? "管理员" : text(reply.author_username)}</b><small>${beijingTime(reply.created_at)}</small><p>${text(reply.message)}</p></div>`).join("");
  document.querySelector("#ticket-dialog-title").textContent = item.subject;
  document.querySelector("#ticket-dialog-content").innerHTML = `<div class="ticket-description"><b>${text(item.username)} · ${category[item.category]} · 优先级${priority[item.priority]}</b><p>${text(item.description)}</p><small>${beijingTime(item.created_at)}</small></div>${replies || '<p class="muted">暂未回复</p>'}`;
}

/** 绑定或切换openTicket相关页面数据或交互。 */
async function openTicket(id) {
  state.currentId = id; renderThread(await adminTicket(id));
  document.querySelector("#ticket-dialog").classList.remove("hidden");
}

/** 分页加载用户问题反馈工单。 */
export async function loadTickets(page = state.page) {
  state.page = page;
  const data = await adminTickets({ username: document.querySelector("#ticket-username").value.trim(), status: document.querySelector("#ticket-status").value, page, pageSize: state.pageSize });
  const body = document.querySelector("#tickets-body");
  body.innerHTML = data.items.map(item => `<tr><td>${beijingTime(item.created_at)}</td><td>${text(item.username)}</td><td>${text(item.subject)}</td><td>${category[item.category] || text(item.category)}</td><td>${priority[item.priority] || text(item.priority)}</td><td>${status[item.status] || text(item.status)}</td><td><button class="secondary view-ticket" data-id="${text(item.public_id)}">查看/回复</button></td></tr>`).join("") || '<tr><td colspan="7">暂无问题工单</td></tr>';
  body.querySelectorAll(".view-ticket").forEach(button => button.addEventListener("click", () => openTicket(button.dataset.id)));
  renderPagination(document.querySelector("#tickets-pagination"), data.page, data.page_size, data.total, loadTickets);
}

/** 绑定或切换bindTicketCenter相关页面数据或交互。 */
export function bindTicketCenter() {
  document.querySelector("#search-tickets").addEventListener("click", () => loadTickets(1));
  document.querySelector("#refresh-tickets").addEventListener("click", () => loadTickets(state.page));
  document.querySelector("#close-ticket-dialog").addEventListener("click", () => document.querySelector("#ticket-dialog").classList.add("hidden"));
  document.querySelector("#submit-ticket-reply").addEventListener("click", async () => {
    const input = document.querySelector("#ticket-reply"); const message = input.value.trim();
    if (!message) { alert("请输入回复内容"); return; }
    renderThread(await replyTicket(state.currentId, message)); input.value = "";
    await loadTickets(state.page); await showMessageDialog("回复成功", "工单回复已发送，用户消息中心将显示未读提醒。");
  });
}
