#include "app_modules.h"
#include "app_serial.h"
#include "app_status_adc.h"
#include "ec200u.h"
#include "lc76g.h"
#include "persistence.h"

/* 功能：初始化可选模块；模块失败不改变升级安全状态和 App 三秒确认。
 * 上层：AppRuntimeStart；下层：板级串口/ADC、EC200U、LC76G、EEPROM 服务。 */
void AppModulesStart(void)
{
    AppSerialInit();
    AppStatusAdcStart();
    Ec200uStart();
    Lc76gStart();
    PersistenceStart();
}

/* 功能：统一非阻塞调度；模块不在线只反映诊断状态，不触发 MCU 回滚。
 * 上层：AppRuntimeTick；下层：各模块 Tick。 */
void AppModulesTick(void)
{
    AppStatusAdcTick();
    Ec200uTick();
    Lc76gTick();
    PersistenceTick();
}
