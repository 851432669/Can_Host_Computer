#include "boot_finish.h"
#include "boot_flash.h"
#include "boot_integrity.h"
#include "boot_jump.h"
#include "boot_response.h"
#include "boot_transition.h"
#include "boot_upgrade_flag.h"
#include "boot_vectors.h"
#include "string.h"

/* 完整校验后激活镜像和启动试运行 */

/* 功能：依次执行 HMAC、CRC、向量表校验后激活并启动新镜像。
 * 上层：ProcessFrame。
 * 下层：AppInvalidVector、BootSwapAppendState、CompleteForwardSwap、Crc32Flash、ErasePage、EraseUpgradeRequest等接口，完整关系见函数体。 */
void HandleFinish(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];
    uint8_t status;

    if (!ctx->transfer_active || (ctx->received_size != ctx->image_size))
    {
        SendResponse(command, STATUS_BAD_STATE, ctx->expected_sequence, ctx->received_size);
    }
    else if (!ImageHmacIsValid(ctx))
    {
        ctx->transfer_active = 0U;
        SendResponse(command, STATUS_AUTH, ctx->expected_sequence, 0U);
    }
    else if (Crc32Flash(ctx->target_address, ctx->image_size) != ctx->image_crc)
    {
        ctx->transfer_active = 0U;
        SendResponse(command, STATUS_CRC, ctx->expected_sequence, Crc32Flash(ctx->target_address, ctx->image_size));
    }
    else if (!PrimaryLinkedImageIsValid(ctx->target_address))
    {
        ctx->transfer_active = 0U;
        SendResponse(command, STATUS_NO_APP, ctx->expected_sequence, AppInvalidVector(ctx->target_address));
    }
    else
    {
        /* 旧B固件的首次升级直接把按Primary链接的新镜像写到Primary，旧B仍可
         * 作为迁移失败回退。正常模式则先写PENDING，再按Page+Step执行Swap。 */
        if (ctx->image_state == BOOT_IMAGE_STATE_LEGACY_B)
        {
            status = BootSwapAppendState(BOOT_IMAGE_STATE_MIGRATION_TESTING);
            if (status == STATUS_OK)
                ctx->image_state = BOOT_IMAGE_STATE_MIGRATION_TESTING;
        }
        else
        {
            status = BootSwapAppendState(BOOT_IMAGE_STATE_PENDING);
            if (status == STATUS_OK)
            {
                ctx->image_state = BOOT_IMAGE_STATE_PENDING;
                status = CompleteForwardSwap(ctx);
            }
        }
        if (status != STATUS_OK)
        {
            SendResponse(command, status, ctx->expected_sequence, 0U);
        }
        else
        {
            status = EraseUpgradeRequest();
            if (status != STATUS_OK)
            {
                SendResponse(command, status, ctx->expected_sequence, 0U);
                return;
            }
            ctx->transfer_active = 0U;
            ctx->update_selected = 0U;
            (void)ErasePage(RESUME_STATE_ADDRESS);
            SendResponse(command, STATUS_OK, ctx->expected_sequence, ctx->image_crc);
            HAL_Delay(50U);
            JumpToApp(APP_PRIMARY_ADDRESS);
        }
    }
}
