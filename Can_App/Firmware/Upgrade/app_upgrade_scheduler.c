#include "app_upgrade_scheduler.h"
#include "app_confirmation.h"
#include "app_request_flag.h"
#include "app_transmit.h"

/* 三秒试运行确认与升级复位调度 */
static volatile uint32_t reset_at;
static volatile uint8_t upgrade_requested;
static uint8_t confirm_pending;
static uint32_t confirm_at;

/* 功能：在初始化成功后为试运行镜像安排三秒后确认。
 * 上层：AppRuntimeStart。
 * 下层：AppReadBootImageState、HAL_GetTick。 */
void AppUpgradeStart(void)
{
    /* 新镜像至少稳定运行3秒再确认；此窗口内HardFault、看门狗复位或掉电都会
     * 保留TESTING，Boot下次启动自动REVERT。 */
    if ((AppReadBootImageState() == BOOT_IMAGE_STATE_TESTING) ||
        (AppReadBootImageState() == BOOT_IMAGE_STATE_MIGRATION_TESTING))
    {
        confirm_pending = 1U;
        confirm_at = HAL_GetTick() + APP_CONFIRM_DELAY_MS;
    }
}

/* 功能：确认失败延后重试，升级标志写入成功后延迟复位以发送应答。
 * 上层：AppRuntimeTick。
 * 下层：AppConfirmImage、AppSendStatus、HAL_GetTick、SetUpgradeFlag。 */
void AppUpgradeTick(void)
{
    if (confirm_pending && ((int32_t)(HAL_GetTick() - confirm_at) >= 0))
    {
        if (AppConfirmImage() == 0U)
            confirm_pending = 0U;
        else
            confirm_at = HAL_GetTick() + 1000U;
    }
    /* 收到请求后先保存标志，再发应答；复位放到本轮 LED 更新之后执行。 */
    if (upgrade_requested)
    {
        uint8_t status;
        upgrade_requested = 0U;
        status = SetUpgradeFlag();
        AppSendStatus(APP_CMD_RESET_BOOT, status);
        if (status == 0U)
            reset_at = HAL_GetTick() + 20U;
    }
}

/* 功能：在本轮收发 LED 更新后检查复位期限，保持原主循环执行顺序。
 * 上层：AppRuntimeTick；下层：HAL_GetTick 和 CMSIS 的 NVIC_SystemReset。 */
void AppUpgradeResetIfDue(void)
{
    if ((reset_at != 0U) && ((int32_t)(HAL_GetTick() - reset_at) >= 0))
        NVIC_SystemReset();
}

/* 功能：ISR 仅记录请求，禁止在 CAN 中断内擦写 Flash。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void AppUpgradeRequest(void)
{
    upgrade_requested = 1U;
}
