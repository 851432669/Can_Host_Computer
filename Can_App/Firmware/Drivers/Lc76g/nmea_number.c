#include "lc76g.h"
#include <string.h>

/* 功能：有界解析无符号整数，拒绝空串、负号和溢出，不依赖scanf/浮点库。
 * 上层：NmeaCoordinate、Lc76gParse；下层：纯字符/整数运算。 */
uint8_t NmeaUnsigned(const char *text, uint32_t max, uint32_t *out)
{
    uint32_t value = 0U, digit;
    if (!*text) return 0U;
    while (*text)
    {
        if (*text < '0' || *text > '9') return 0U;
        digit = (uint32_t)(*text++ - '0');
        if (value > max/10U || (value == max/10U && digit > max%10U)) return 0U;
        value = value*10U + digit;
    }
    *out = value; return 1U;
}

/* 功能：解析十进制为千分之一节，验证全部字符，超出小数精度的位截断。
 * 上层：Lc76gParse；下层：整数运算；乘法使用64位避免高速值溢出。 */
uint8_t NmeaSpeed(const char *text, uint32_t *out)
{
    uint32_t whole = 0U, fraction = 0U, digits = 0U, n = 0U;
    uint8_t dot = 0U;
    if (!*text) return 0U;
    while (*text)
    {
        char c = *text++;
        if (c == '.' && !dot) { dot = 1U; continue; }
        if (c < '0' || c > '9') return 0U;
        ++n;
        if (!dot)
        {
            if (whole > 199U) return 0U;
            whole = whole*10U + (uint32_t)(c-'0');
        }
        else if (digits < 3U)
        {
            fraction = fraction*10U + (uint32_t)(c-'0');
            ++digits;
        }
    }
    if (!n || whole >= 2000U) return 0U;
    while (digits++ < 3U) fraction *= 10U;
    *out = (uint32_t)(((uint64_t)(whole*1000U + fraction)*51444U + 500000U)/1000000U);
    return 1U;
}

/* 功能：度分格式转1e-7度，保留七位分小数，严格限制半球与90/180度边界。
 * 上层：Lc76gParse；下层：整数运算，不引入strtod和浮点运行库。 */
uint8_t NmeaCoordinate(const char *text, char side, int32_t *out)
{
    const char *point = strchr(text, '.');
    uint32_t count = point ? (uint32_t)(point-text) : (uint32_t)strlen(text);
    uint32_t degree = 0U, minute, fraction = 0U, digits = 0U, max, i;
    if (side != 'N' && side != 'S' && side != 'E' && side != 'W') return 0U;
    max = (side == 'N' || side == 'S') ? 90U : 180U;
    if (count != (max == 90U ? 4U : 5U)) return 0U;
    for (i = 0U; i < count; ++i)
        if (text[i] < '0' || text[i] > '9') return 0U;
    for (i = 0U; i < count-2U; ++i) degree = degree*10U + (uint32_t)(text[i]-'0');
    minute = (text[count-2U]-'0')*10U + text[count-1U]-'0';
    if (point)
    {
        if (!point[1]) return 0U;
        for (++point; *point; ++point)
        {
            if (*point < '0' || *point > '9') return 0U;
            if (digits < 7U) { fraction = fraction*10U + (uint32_t)(*point-'0'); ++digits; }
        }
    }
    while (digits++ < 7U) fraction *= 10U;
    if (degree > max || minute >= 60U || (degree == max && (minute || fraction))) return 0U;
    *out = (int32_t)(degree*10000000U + (minute*10000000U + fraction + 30U)/60U);
    if (side == 'S' || side == 'W') *out = -*out;
    return 1U;
}
