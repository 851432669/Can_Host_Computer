#include "boot_transition.h"
#include "string.h"

/* 镜像生命周期的正向交换与回退编排 */

/* 功能：按 PENDING、SWAPPING、TESTING 顺序持久化并执行正向交换。
 * 上层：BootRuntimeStart、HandleFinish、HandleRollback。
 * 下层：BootSwapAppendState、BootSwapClearJournal、BootSwapRun。 */
uint8_t CompleteForwardSwap(BootContext *ctx)
{
    uint8_t status;
    if (ctx->image_state == BOOT_IMAGE_STATE_PENDING)
    {
        status = BootSwapAppendState(BOOT_IMAGE_STATE_SWAPPING);
        if (status != STATUS_OK)
            return status;
        ctx->image_state = BOOT_IMAGE_STATE_SWAPPING;
    }
    status = BootSwapRun(0U);
    if (status != STATUS_OK)
        return status;
    status = BootSwapAppendState(BOOT_IMAGE_STATE_TESTING);
    if (status != STATUS_OK)
        return status;
    ctx->image_state = BOOT_IMAGE_STATE_TESTING;
    (void)BootSwapClearJournal();
    return STATUS_OK;
}

/* 功能：持久化 REVERTING 并完成反向交换，恢复可回退状态。
 * 上层：BootRuntimeStart。
 * 下层：BootSwapAppendState、BootSwapClearJournal、BootSwapRun。 */
uint8_t CompleteRevertSwap(BootContext *ctx)
{
    uint8_t status;
    if (ctx->image_state != BOOT_IMAGE_STATE_REVERTING)
    {
        status = BootSwapAppendState(BOOT_IMAGE_STATE_REVERTING);
        if (status != STATUS_OK)
            return status;
        ctx->image_state = BOOT_IMAGE_STATE_REVERTING;
    }
    status = BootSwapRun(1U);
    if (status != STATUS_OK)
        return status;
    status = BootSwapAppendState(BOOT_IMAGE_STATE_CONFIRMED_BACKUP);
    if (status != STATUS_OK)
        return status;
    ctx->image_state = BOOT_IMAGE_STATE_CONFIRMED_BACKUP;
    (void)BootSwapClearJournal();
    return STATUS_OK;
}
