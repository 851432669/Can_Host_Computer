/** 管理端统一显示北京时间，避免各页面自行处理时区。 */
export function beijingTime(value) {
  if (!value) return "--";
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  }).formatToParts(new Date(value));
  const part = name => parts.find(item => item.type === name)?.value || "00";
  return `${part("year")}-${part("month")}-${part("day")} ${part("hour")}:${part("minute")}:${part("second")}`;
}

export function text(value) {
  const span = document.createElement("span");
  span.textContent = value ?? "--";
  return span.innerHTML;
}
