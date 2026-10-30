#include "boot_queries.h"
#include "boot_flash.h"
#include "boot_info.h"
#include "boot_response.h"
#include "string.h"

/* 状态查询、硬件查询、进度查询及终止会话 */

/* 功能：静默上报 Swap 生命周期状态和下载物理地址。
 * 上层：ProcessFrame。
 * 下层：SendResponse。 */
void HandleInfo(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];

    SendResponse(command, STATUS_OK, (uint16_t)(INFO_SWAP_STATE_FLAG | ctx->image_state), ctx->target_address);
}

/* 功能：校验查询分片并上报硬件及固件信息。
 * 上层：ProcessFrame。
 * 下层：ReadDeviceInfoPart、SendResponse。 */
void HandleDeviceInfo(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];

    uint8_t part = frame->data[1];
    SendResponse(command, (part <= 5U) ? STATUS_OK : STATUS_BAD_SIZE, part, ReadDeviceInfoPart(ctx, part));
}

/* 功能：上报当前续传包序号和已提交字节数。
 * 上层：ProcessFrame。
 * 下层：SendResponse。 */
void HandleProgress(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];

    SendResponse(command, ctx->transfer_active ? STATUS_OK : STATUS_BAD_STATE, ctx->expected_sequence,
                 ctx->received_size);
}

/* 功能：终止会话并清除断点及安全元数据接收标记。
 * 上层：ProcessFrame。
 * 下层：ErasePage、SendResponse。 */
void HandleAbort(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];

    ctx->transfer_active = 0U;
    ctx->nonce_received_mask = 0U;
    ctx->tag_received_mask = 0U;
    (void)ErasePage(RESUME_STATE_ADDRESS);
    SendResponse(command, STATUS_OK, ctx->expected_sequence, ctx->received_size);
}
