#include "lc76g.h"
#include <string.h>

/* 功能：严格校验十六进制校验字符。
 * 上层：Lc76gParse；下层：纯字符运算。 */
static int Hex(char c)
{
    if (c >= '0' && c <= '9') return c-'0';
    if (c >= 'A' && c <= 'F') return c-'A'+10;
    if (c >= 'a' && c <= 'f') return c-'a'+10;
    return -1;
}

/* 功能：检查 NMEA XOR、保留空字段，并解析 RMC/GGA；无效定位立即清除有效标志。
 * 上层：Lc76gTick；下层：Coordinate、NmeaUtc；支持 GP/GN 等 talker 前缀。 */
void Lc76gParse(char *line, uint32_t now, Lc76gState *s)
{
    char *star = strchr(line, '*'), *p, *f[20];
    uint8_t sum = 0U, n = 1U;
    int high, low;
    int32_t lat, lon;
    uint32_t number;
    if (line[0] != '$' || !star || strlen(star) != 3U)
        return;
    high = Hex(star[1]); low = Hex(star[2]);
    for (p = line+1; p < star; ++p) sum ^= (uint8_t)*p;
    if (high < 0 || low < 0 || sum != (uint8_t)(high*16+low))
    {
        ++s->bad_checksum;
        return;
    }
    s->seen = 1U; s->last_sentence = now;
    *star = 0; f[0] = line+1;
    for (p = line+1; *p && n < 20U; ++p)
        if (*p == ',') { *p = 0; f[n++] = p+1; }
    if (strlen(f[0]) != 5U) return;
    if (strcmp(f[0]+2, "RMC") == 0 && n >= 10U)
    {
        s->rmc_valid = strcmp(f[2], "A") == 0;
        s->utc = NmeaUtc(f[9], f[1]);
        if (s->rmc_valid && strlen(f[4]) == 1U && strlen(f[6]) == 1U &&
            (f[4][0] == 'N' || f[4][0] == 'S') && (f[6][0] == 'E' || f[6][0] == 'W') &&
            NmeaCoordinate(f[3], f[4][0], &lat) && NmeaCoordinate(f[5], f[6][0], &lon))
        {
            s->latitude_e7 = lat; s->longitude_e7 = lon;
            s->speed_cms = NmeaSpeed(f[7], &number) ? number : 0U;
            s->fix = 1U; s->last_fix = now;
        }
        else s->fix = 0U;
    }
    else if (strcmp(f[0]+2, "GGA") == 0 && n >= 8U)
    {
        s->quality = NmeaUnsigned(f[6], 8U, &number) ? (uint8_t)number : 0U;
        s->satellites = NmeaUnsigned(f[7], 99U, &number) ? number : 0U;
        if (!s->quality) s->fix = 0U;
    }
}
