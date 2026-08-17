/** 授权日期与天数的纯计算函数，可独立测试，不依赖网页DOM。 */

export const DEFAULT_AUTHORIZATION_DAYS = 7;

/** 处理authorizationDays对应的前端交互。 */
export function authorizationDays(startValue, endValue) {
  const milliseconds = new Date(endValue).getTime() - new Date(startValue).getTime();
  if (!Number.isFinite(milliseconds) || milliseconds <= 0) return 0;
  // 网页授权以完整自然日为单位，忽略数据库时间精度造成的秒级误差。
  return Math.round(milliseconds / 86400000);
}

/** 处理endFromDays对应的前端交互。 */
export function endFromDays(startValue, daysValue) {
  const start = new Date(startValue);
  const days = Math.round(Number(daysValue));
  if (Number.isNaN(start.getTime()) || !Number.isFinite(days) || days <= 0) {
    throw new Error("授权开始时间和授权天数必须有效");
  }
  return new Date(start.getTime() + days * 86400000);
}

/** 处理utcDate对应的前端交互。 */
function utcDate(value) {
  if (value instanceof Date) return value;
  const text = String(value || "").trim();
  // MySQL DATETIME经API返回时可能没有时区后缀；服务端约定该值仍是UTC。
  const normalized = /(?:Z|[+-]\d{2}:\d{2})$/i.test(text) ? text : `${text}Z`;
  return new Date(normalized);
}

/** 处理twoDigits对应的前端交互。 */
function twoDigits(value) {
  return String(value).padStart(2, "0");
}

/** 处理utcIsoToBeijingInput对应的前端交互。 */
export function utcIsoToBeijingInput(value) {
  if (!value) return "";
  const source = utcDate(value);
  if (Number.isNaN(source.getTime())) return "";
  // 加8小时后使用UTC字段拼装，转换结果不依赖浏览器或电脑当前时区。
  const beijing = new Date(source.getTime() + 8 * 3600000);
  return `${beijing.getUTCFullYear()}-${twoDigits(beijing.getUTCMonth() + 1)}-${twoDigits(beijing.getUTCDate())}`
    + `T${twoDigits(beijing.getUTCHours())}:${twoDigits(beijing.getUTCMinutes())}:${twoDigits(beijing.getUTCSeconds())}`;
}

/** 处理beijingInputToUtcIso对应的前端交互。 */
export function beijingInputToUtcIso(value) {
  const match = String(value || "").match(
    /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/,
  );
  if (!match) throw new Error("北京时间格式无效");
  const [, year, month, day, hour, minute, second = "00"] = match;
  const milliseconds = Date.UTC(
    Number(year), Number(month) - 1, Number(day),
    Number(hour) - 8, Number(minute), Number(second),
  );
  const result = new Date(milliseconds);
  if (Number.isNaN(result.getTime())) throw new Error("北京时间格式无效");
  return result.toISOString();
}

// 保留旧函数名供尚未迁移的页面调用，语义改为固定北京时间。
export function toLocalDateTimeValue(value) {
  return utcIsoToBeijingInput(value);
}
