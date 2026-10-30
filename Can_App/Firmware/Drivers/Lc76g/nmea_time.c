#include "lc76g.h"
#include <string.h>

/* 功能：校验闰年，供 UTC 日期转换使用。
 * 上层：NmeaUtc；下层：纯整数运算。 */
static uint8_t Leap(uint32_t year)
{
    return (year % 4U == 0U) && ((year % 100U != 0U) || (year % 400U == 0U));
}

/* 功能：RMC 的 ddmmyy/hhmmss 转 UTC 秒，非法日期返回零，绝不在 MCU 加八小时。
 * 上层：Lc76gParse；下层：Leap；北京时间仅在显示层转换。 */
uint32_t NmeaUtc(const char *date, const char *time)
{
    static const uint8_t months[] = {31,28,31,30,31,30,31,31,30,31,30,31};
    uint32_t day, month, year, hour, minute, second, days = 0U, i, count;
    if (strlen(date) != 6U || strlen(time) < 6U ||
        strspn(date, "0123456789") != 6U || strspn(time, "0123456789") < 6U)
        return 0U;
    day = (date[0]-'0')*10U + date[1]-'0';
    month = (date[2]-'0')*10U + date[3]-'0';
    year = 2000U + (date[4]-'0')*10U + date[5]-'0';
    hour = (time[0]-'0')*10U + time[1]-'0';
    minute = (time[2]-'0')*10U + time[3]-'0';
    second = (time[4]-'0')*10U + time[5]-'0';
    if (month < 1U || month > 12U || hour > 23U || minute > 59U || second > 59U)
        return 0U;
    count = months[month-1U] + (month == 2U && Leap(year));
    if (day < 1U || day > count)
        return 0U;
    for (i = 1970U; i < year; ++i)
        days += 365U + Leap(i);
    for (i = 1U; i < month; ++i)
        days += months[i-1U] + (i == 2U && Leap(year));
    return ((days + day - 1U)*24U + hour)*3600U + minute*60U + second;
}
