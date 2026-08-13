/** 授权日期与天数的纯计算函数，可独立测试，不依赖网页DOM。 */

export function authorizationDays(startValue, endValue) {
  const milliseconds = new Date(endValue).getTime() - new Date(startValue).getTime();
  if (!Number.isFinite(milliseconds) || milliseconds <= 0) return 0;
  return Math.round((milliseconds / 86400000) * 1000) / 1000;
}

export function endFromDays(startValue, daysValue) {
  const start = new Date(startValue);
  const days = Number(daysValue);
  if (Number.isNaN(start.getTime()) || !Number.isFinite(days) || days <= 0) {
    throw new Error("授权开始时间和授权天数必须有效");
  }
  return new Date(start.getTime() + days * 86400000);
}

export function toLocalDateTimeValue(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}
