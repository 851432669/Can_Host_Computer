#include "app_diagnostics.h"
#include "app_status_adc.h"
#include "app_serial.h"
#include "app_module_config.h"
#include "ec200u.h"
#include "lc76g.h"
#include "persistence.h"
#include <string.h>

/* 功能：将模块缓存编码成定长数值；过期定位和网络状态不伪装成实时有效。
 * 上层：AppDiagnosticsTick；下层：只读模块缓存、HAL_GetTick；无硬件阻塞操作。 */
uint32_t AppDiagnosticValue(uint8_t field)
{
    const Ec200uState *m = Ec200uGet();
    const Lc76gState *g = Lc76gGet();
    const PersistenceState *e = PersistenceGet();
    uint32_t now = HAL_GetTick(), value = 0U;
    uint8_t live = m->ever_ok && now-m->last_ok < 15000U;
    if (field >= 9U && field <= 12U)
    {
        memcpy(&value, m->imei+(field-9U)*4U, 4U);
        return value;
    }
    switch (field)
    {
    case 0U: return 1U;
    case 1U: return now/1000U;
    case 2U: return AppStatusMillivolts();
    case 3U: return AppStatusLevel();
    case 4U: return live;
    case 5U: return live ? m->sim : 0U;
    case 6U: return live ? m->rssi : 99U;
    case 7U: return live ? m->registration : 99U;
    case 8U: return live ? m->attached : 99U;
    case 13U: return m->timeouts;
    case 14U: return m->ever_ok ? (now-m->last_ok)/1000U : 0xFFFFFFFFU;
    case 16U: return g->seen && now-g->last_sentence < APP_GNSS_STALE_MS;
    case 17U: return g->fix && now-g->last_fix < APP_GNSS_STALE_MS;
    case 18U: return (uint32_t)g->latitude_e7;
    case 19U: return (uint32_t)g->longitude_e7;
    case 20U: return g->satellites;
    case 21U: return g->speed_cms;
    case 22U: return g->utc;
    case 23U: return g->seen ? (now-g->last_sentence)/1000U : 0xFFFFFFFFU;
    case 24U: return g->bad_checksum;
    case 25U: return AppSerialErrors(0U);
    case 26U: return AppSerialErrors(1U);
    case 32U: return e->health;
    case 33U: return APP_EEPROM_SIZE;
    case 34U: return e->parameters;
    case 35U: return e->generation;
    case 36U: return e->test;
    case 37U: return e->errors;
    case 38U: return AppStatusRaw();
    default: return 0xFFFFFFFFU;
    }
}
