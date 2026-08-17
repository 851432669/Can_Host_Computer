/** 烧录记录组合查询和分页页面。 */
import { records } from "../api.js";
import {
  dateRangeLabel, normalizeDateRange, recentDateRange,
} from "../date-range-selector.js";
import { utcIsoToBeijingInput } from "../authorization-editor.js";
import { beijingTime, text } from "../format.js";
import { renderPagination } from "./pagination.js";

const state = { page: 1, pageSize: 20, startedFrom: "", startedTo: "" };

/** 按时间、操作人等条件查询烧录记录。 */
export async function loadRecords(page = state.page) {
  state.page = page;
  const data = await records({
    uid: document.querySelector("#device-uid").value.trim(),
    operator: document.querySelector("#record-operator").value.trim(),
    status: document.querySelector("#record-status").value,
    startedFrom: state.startedFrom, startedTo: state.startedTo,
    page: state.page, pageSize: state.pageSize,
  });
  document.querySelector("#records-body").innerHTML = data.items.map(item => `
    <tr><td>${beijingTime(item.started_at)}</td><td>${text(item.operator_username)}</td>
    <td>${text(item.device_uid)}</td><td>${text(item.can_adapter)}</td>
    <td>${text(item.firmware_file_name)}</td><td>${text(item.status)}</td>
    <td>${item.duration_seconds ?? "--"}</td></tr>
  `).join("") || '<tr><td colspan="7">暂无符合条件的烧录记录</td></tr>';
  renderPagination(document.querySelector("#records-pagination"), data.page, data.page_size, data.total, loadRecords);
}

/** 绑定或切换bindRecordFilters相关页面数据或交互。 */
export function bindRecordFilters() {
  const popup = document.querySelector("#record-date-popup");
  const button = document.querySelector("#record-date-button");
  button.addEventListener("click", () => popup.classList.toggle("hidden"));
  document.querySelectorAll("[data-range-days]").forEach(preset => {
    preset.addEventListener("click", () => {
      const range = recentDateRange(Number(preset.dataset.rangeDays));
      state.startedFrom = range.startedFrom;
      state.startedTo = range.startedTo;
      document.querySelector("#record-start-time").value = utcIsoToBeijingInput(range.startedFrom);
      document.querySelector("#record-end-time").value = utcIsoToBeijingInput(range.startedTo);
      button.textContent = dateRangeLabel(range.startedFrom, range.startedTo);
      popup.classList.add("hidden");
      loadRecords(1);
    });
  });
  document.querySelector("#apply-record-time").addEventListener("click", () => {
    const range = normalizeDateRange(
      document.querySelector("#record-start-time").value,
      document.querySelector("#record-end-time").value,
    );
    state.startedFrom = range.startedFrom;
    state.startedTo = range.startedTo;
    button.textContent = dateRangeLabel(state.startedFrom, state.startedTo);
    popup.classList.add("hidden");
    loadRecords(1);
  });
  document.querySelector("#record-all-time").addEventListener("click", () => {
    state.startedFrom = ""; state.startedTo = "";
    document.querySelector("#record-start-time").value = "";
    document.querySelector("#record-end-time").value = "";
    button.textContent = "全部时间";
    popup.classList.add("hidden");
    loadRecords(1);
  });
  document.querySelector("#search-records").addEventListener("click", () => loadRecords(1));
  document.querySelector("#refresh-records").addEventListener("click", () => loadRecords(state.page));
}
