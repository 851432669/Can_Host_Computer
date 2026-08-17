/** 管理端统一显示北京时间，避免各页面自行处理时区。 */
export function beijingTime(value) {
  if (!value) return "--";
  const source = value instanceof Date ? value : String(value).trim();
  // MySQL DATETIME 经API序列化时可能没有时区后缀；服务端约定这类值仍为UTC。
  const normalized = value instanceof Date || /(?:Z|[+-]\d{2}:\d{2})$/i.test(source)
    ? source : `${source}Z`;
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  }).formatToParts(new Date(normalized));
  const part = name => parts.find(item => item.type === name)?.value || "00";
  return `${part("year")}-${part("month")}-${part("day")} ${part("hour")}:${part("minute")}:${part("second")}`;
}

/** 转义不可信文本，避免插入页面时产生脚本注入。 */
export function text(value) {
  const span = document.createElement("span");
  span.textContent = value ?? "--";
  return span.innerHTML;
}
