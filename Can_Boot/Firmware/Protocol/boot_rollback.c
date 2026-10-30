#include "boot_rollback.h"
#include "boot_flash.h"
#include "boot_jump.h"
#include "boot_response.h"
#include "boot_transition.h"
#include "boot_upgrade_flag.h"
#include "boot_vectors.h"
#include "string.h"

/* 管理员手动回滚指令 */

/* 功能：校验回退镜像并复用 Swap，启动上一版本试运行。
 * 上层：ProcessFrame。
 * 下层：AppInvalidVector、BootSwapAppendState、CompleteForwardSwap、ErasePage、EraseUpgradeRequest、HAL_Delay等接口，完整关系见函数体。 */
void HandleRollback(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];
    uint8_t status;

    if ((ctx->image_state != BOOT_IMAGE_STATE_CONFIRMED_BACKUP) || !PrimaryLinkedImageIsValid(APP_SECONDARY_ADDRESS))
    {
        SendResponse(command, STATUS_NO_APP, ctx->image_state, AppInvalidVector(APP_SECONDARY_ADDRESS));
        return;
    }

    /* 管理员手动回滚复用掉电安全Swap。旧镜像先进入TESTING，只有App自检
     * 确认后才成为新的正式Primary。 */
    status = ErasePage(RESUME_STATE_ADDRESS);
    if ((status == STATUS_OK) && UpgradeRequested())
        status = EraseUpgradeRequest();
    if (status == STATUS_OK)
        status = BootSwapAppendState(BOOT_IMAGE_STATE_PENDING);
    if (status == STATUS_OK)
    {
        ctx->image_state = BOOT_IMAGE_STATE_PENDING;
        status = CompleteForwardSwap(ctx);
    }
    if (status != STATUS_OK)
    {
        SendResponse(command, status, ctx->image_state, 0U);
        return;
    }

    ctx->update_selected = 0U;
    ctx->transfer_active = 0U;
    ctx->update_idle_at = 0U;
    SendResponse(command, STATUS_OK, (uint16_t)(INFO_SWAP_STATE_FLAG | ctx->image_state), APP_PRIMARY_ADDRESS);
    HAL_Delay(50U);
    JumpToApp(APP_PRIMARY_ADDRESS);
}
