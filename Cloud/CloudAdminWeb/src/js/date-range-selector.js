import { beijingTime } from "./format.js";
import { beijingInputToUtcIso } from "./authorization-editor.js";

/** 生成供筛选按钮显示的北京时间范围。 */
export function dateRangeLabel(startedFrom, startedTo) {
  if (!startedFrom || !startedTo) return "全部时间";
  return `${beijingTime(startedFrom)} 至 ${beijingTime(startedTo)}`;
}

/** 将 datetime-local 的北京时间值转换为后端使用的 UTC 边界。 */
export function normalizeDateRange(startInput, endInput) {
  if (!startInput && !endInput) return { startedFrom: "", startedTo: "" };
  if (!startInput || !endInput) throw new Error("请选择完整的开始和结束时间");
  const startedFrom = beijingInputToUtcIso(startInput);
  const startedTo = beijingInputToUtcIso(endInput);
  if (new Date(startedFrom) > new Date(startedTo)) {
    throw new Error("开始时间不能晚于结束时间");
  }
  return { startedFrom, startedTo };
}

/** 生成以当前时刻为终点的最近N个完整24小时查询范围。 */
export function recentDateRange(days, now = new Date()) {
  if (!Number.isInteger(days) || days <= 0) throw new Error("时间跨度必须为正整数天");
  const end = new Date(now);
  if (Number.isNaN(end.getTime())) throw new Error("当前时间无效");
  return {
    startedFrom: new Date(end.getTime() - days * 86400000).toISOString(),
    startedTo: end.toISOString(),
  };
}
