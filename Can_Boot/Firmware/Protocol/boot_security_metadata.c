#include "boot_security_metadata.h"
#include "boot_response.h"
#include "string.h"

/* Nonce 与 HMAC 分片的接收和续传身份校验 */

/* 功能：接收 Nonce/HMAC 分片，禁止活动任务身份被替换。
 * 上层：ProcessFrame。
 * 下层：SendResponse。 */
void HandleSecNonce(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];

    uint8_t offset;
    uint8_t count;
    uint8_t limit = (command == CMD_SEC_NONCE) ? 16U : 32U;
    uint8_t *destination = (command == CMD_SEC_NONCE) ? ctx->image_nonce : ctx->expected_hmac;
    uint32_t *mask = (command == CMD_SEC_NONCE) ? &ctx->nonce_received_mask : &ctx->tag_received_mask;
    uint8_t index;
    if (!ctx->update_selected || frame->header.DLC < 3U)
    {
        SendResponse(command, STATUS_BAD_STATE, 0U, 0U);
    }
    else
    {
        offset = frame->data[1];
        count = (uint8_t)frame->header.DLC - 2U;
        if ((uint32_t)offset + count > limit)
        {
            SendResponse(command, STATUS_BAD_SIZE, offset, count);
        }
        else
        {
            if (ctx->transfer_active && (memcmp(&destination[offset], &frame->data[2], count) != 0))
            {
                SendResponse(command, STATUS_CRYPTO, offset, 0U);
                return;
            }
            for (index = 0U; index < count; ++index)
            {
                destination[offset + index] = frame->data[2U + index];
                *mask |= (uint32_t)1U << (offset + index);
            }
            SendResponse(command, STATUS_OK, offset, *mask);
        }
    }
}
