#include "boot_startup.h"
#include "boot_board.h"
#include "boot_checkpoint.h"
#include "boot_flash.h"
#include "boot_indicators.h"
#include "boot_key.h"
#include "boot_legacy.h"
#include "boot_transition.h"
#include "boot_upgrade_flag.h"
#include "boot_vectors.h"
#include "string.h"

/* 上电迁移、交换恢复及启动等待窗口 */

/* 功能：初始化硬件与 AES，恢复迁移和交换，设置启动等待窗口。
 * 上层：main。
 * 下层：AppIsValid、BootAes128Init、BootBoardCanInit、BootBoardGpioInit、BootIndicatorsSelectUpdate、BootSwapAppendState等接口，完整关系见函数体。 */
void BootRuntimeStart(BootContext *ctx)
{
    uint8_t startup_status;
    uint8_t swap_completed_on_boot = 0U;

    HAL_Init();
    SystemClock_Config();
    BootAes128Init(&ctx->aes_context, BOOT_AES128_KEY);
    BootBoardGpioInit();
    BootBoardCanInit();
    if (HAL_CAN_Start(&hcan) != HAL_OK)
        Error_Handler();
    if (HAL_CAN_ActivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING | CAN_IT_TX_MAILBOX_EMPTY) != HAL_OK)
        Error_Handler();

    /* 首次安装新版Boot时，先读取旧A/B活动记录，再把0x08007C00重建为Swap
     * 状态页。后续启动完全由Primary/Secondary状态机决定。 */
    ctx->active_slot = ReadActiveSlot();
    startup_status =
        BootSwapInitialize(ctx->active_slot, AppIsValid(APP_PRIMARY_ADDRESS), AppIsValid(APP_SECONDARY_ADDRESS));
    if (startup_status != STATUS_OK)
        Error_Handler();
    startup_status = BootSwapNormalizeState();
    if (startup_status != STATUS_OK)
        Error_Handler();
    ctx->image_state = BootSwapReadState();

    /* Swap中任意Page/Step掉电，先完成原方向；新App在TESTING期间复位则立即
     * 反向交换恢复旧版本。迁移测试失败无需交换，直接恢复旧B运行状态。 */
    if ((ctx->image_state == BOOT_IMAGE_STATE_PENDING) || (ctx->image_state == BOOT_IMAGE_STATE_SWAPPING))
    {
        startup_status = CompleteForwardSwap(ctx);
        if (startup_status != STATUS_OK)
            Error_Handler();
        swap_completed_on_boot = 1U;
    }
    else if (ctx->image_state == BOOT_IMAGE_STATE_TESTING)
    {
        startup_status = CompleteRevertSwap(ctx);
        if (startup_status != STATUS_OK)
            Error_Handler();
        swap_completed_on_boot = 1U;
    }
    else if (ctx->image_state == BOOT_IMAGE_STATE_REVERTING)
    {
        startup_status = CompleteRevertSwap(ctx);
        if (startup_status != STATUS_OK)
            Error_Handler();
        swap_completed_on_boot = 1U;
    }
    else if (ctx->image_state == BOOT_IMAGE_STATE_MIGRATION_TESTING)
    {
        startup_status = BootSwapAppendState(BOOT_IMAGE_STATE_LEGACY_B);
        if (startup_status != STATUS_OK)
            Error_Handler();
        ctx->image_state = BOOT_IMAGE_STATE_LEGACY_B;
        swap_completed_on_boot = 1U;
    }

    ctx->target_address = (ctx->image_state == BOOT_IMAGE_STATE_LEGACY_B) ? APP_PRIMARY_ADDRESS : APP_SECONDARY_ADDRESS;
    if (swap_completed_on_boot)
    {
        /* FINISH后的交换若中途掉电，恢复完成后必须启动新App等待CONFIRM，不能
         * 因旧升级请求标志再次停留在下载模式。 */
        if ((EraseUpgradeRequest() != STATUS_OK) || (ErasePage(RESUME_STATE_ADDRESS) != STATUS_OK))
            Error_Handler();
    }
    if (UpgradeRequested())
        RestoreResumeState(ctx);

    if (UpgradeRequested())
    {
        ctx->update_selected = 1U;
        ctx->update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
        BootIndicatorsSelectUpdate();
    }
    else if (CurrentAppIsBootable(ctx))
    {
        /* 普通上电/复位后保留 500 ms CAN 恢复窗口，既可安装首个支持升级标志的
           App，也能在旧 App 仍存在时返回 Boot；存在待处理升级标志时不会启动此超时。 */
        ctx->app_jump_at = HAL_GetTick() + BOOT_RECOVERY_WINDOW_MS;
    }
}
