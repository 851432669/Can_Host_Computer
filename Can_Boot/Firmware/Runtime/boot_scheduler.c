#include "boot_scheduler.h"
#include "boot_dispatch.h"
#include "boot_indicators.h"
#include "boot_jump.h"
#include "boot_receive.h"
#include "boot_upgrade_flag.h"
#include "boot_vectors.h"
#include "string.h"

/* 主循环报文处理与恢复倒计时调度 */

/* 功能：主循环消费 CAN 报文，并调度自动返回和 LED 非阻塞更新。
 * 上层：main。
 * 下层：BootCanTakeFrame、BootIndicatorsTick、CurrentAppAddress、CurrentAppIsBootable、EraseUpgradeRequest、HAL_GetTick等接口，完整关系见函数体。 */
void BootRuntimeTick(BootContext *ctx)
{
    BootRxFrame frame;
    if (BootCanTakeFrame(&frame))
        ProcessFrame(ctx, &frame);
    if ((ctx->app_jump_at != 0U) && !ctx->update_selected && ((int32_t)(HAL_GetTick() - ctx->app_jump_at) >= 0))
    {
        ctx->app_jump_at = 0U;
        JumpToApp(CurrentAppAddress(ctx));
    }
    if (ctx->update_selected && (ctx->update_idle_at != 0U) && CurrentAppIsBootable(ctx) &&
        ((int32_t)(HAL_GetTick() - ctx->update_idle_at) >= 0))
    {
        /* 当前正式App在下载过程中不会被擦除，因此超时后可安全返回。只清除升级
         * 请求，保留RESUME_STATE断点；下次App再次请求升级时仍可继续传输。 */
        if (EraseUpgradeRequest() == STATUS_OK)
        {
            ctx->update_selected = 0U;
            ctx->update_idle_at = 0U;
            JumpToApp(CurrentAppAddress(ctx));
        }
        else
        {
            /* Flash偶发失败时延后重试，避免主循环连续执行擦除。 */
            ctx->update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
        }
    }
    BootIndicatorsTick(ctx->update_selected);
}
