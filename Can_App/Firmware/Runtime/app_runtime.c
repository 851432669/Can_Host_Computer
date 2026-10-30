#include "app_runtime.h"
#include "app_activity.h"
#include "app_board.h"
#include "app_mode.h"
#include "app_modules.h"
#include "app_diagnostics.h"
#include "app_upgrade_scheduler.h"
#include "app_version.h"

/* App 主循环运行编排，无阻塞闪烁延时 */

/* 功能：恢复向量表及全局中断，初始化硬件并启动升级和 LED 调度。
 * 上层：main。
 * 下层：AppBoardCanInit、AppBoardGpioInit、AppModeStart、AppModulesStart、AppUpgradeStart、HAL CAN接口。 */
void AppRuntimeStart(void)
{
    SCB->VTOR = APP_BASE_ADDRESS;
    HAL_Init();
    /* Bootloader 在修改 MSP 并跳转前会关闭全局中断，App 必须重新开启。 */
    __enable_irq();
    SystemClock_Config();
    AppBoardGpioInit();
    AppBoardCanInit();
    if (HAL_CAN_Start(&hcan) != HAL_OK)
        Error_Handler();
    if (HAL_CAN_ActivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING | CAN_IT_TX_MAILBOX_EMPTY) != HAL_OK)
        Error_Handler();
    AppUpgradeStart();
    AppModeStart();
    AppModulesStart();
}

/* 功能：升级优先，再分时调度LED7及可选模块，最后执行到期复位。
 * 上层：main。
 * 下层：AppUpgradeTick、AppIndicatorsTick、AppModeTick、AppModulesTick、AppDiagnosticsTick、AppUpgradeResetIfDue。 */
void AppRuntimeTick(void)
{
    AppUpgradeTick();
    AppIndicatorsTick();
    AppModeTick();
    AppModulesTick();
    AppDiagnosticsTick();
    AppUpgradeResetIfDue();
}
