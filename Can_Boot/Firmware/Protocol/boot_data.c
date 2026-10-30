#include "boot_data.h"
#include "boot_checkpoint.h"
#include "boot_response.h"
#include "boot_writer.h"
#include "string.h"

/* 包序号校验、解密写入及 Chunk 提交 */

/* 功能：校验顺序与重复包，解密写入并在 Chunk 边界提交断点。
 * 上层：ProcessFrame。
 * 下层：BootAes128Ctr、ProgramData、SaveResumeProgress、SendResponse。 */
void HandleData(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];
    uint8_t status;
    uint16_t sequence;
    uint8_t length;

    if (frame->header.DLC < 4U)
    {
        SendResponse(command, STATUS_BAD_SIZE, ctx->expected_sequence, ctx->received_size);
        return;
    }
    sequence = (uint16_t)frame->data[1] | ((uint16_t)frame->data[2] << 8);
    length = frame->data[3];
    if (!ctx->transfer_active)
        status = STATUS_BAD_STATE;
    else if ((ctx->expected_sequence != 0U) && (sequence == (uint16_t)(ctx->expected_sequence - 1U)))
    {
        /* 上一个应答可能丢失：对重复数据包再次应答，但不重复写入 Flash 半字。 */
        status = STATUS_OK;
    }
    else if (sequence != ctx->expected_sequence)
        status = STATUS_SEQUENCE;
    else if ((length == 0U) || (length > 4U) || (frame->header.DLC != (uint32_t)(4U + length)) ||
             (ctx->received_size + length > ctx->image_size))
        status = STATUS_BAD_SIZE;
    else
    {
        uint8_t plaintext[4];
        memcpy(plaintext, &frame->data[4], length);
        BootAes128Ctr(&ctx->aes_context, ctx->image_nonce, ctx->received_size, plaintext, length);
        status = ProgramData(ctx, plaintext, length);
        if ((status == STATUS_OK) && (sequence == ctx->expected_sequence))
        {
            ctx->received_size += length;
            ++ctx->expected_sequence;
            if (((ctx->expected_sequence % RESUME_INTERVAL) == 0U) || (ctx->received_size == ctx->image_size))
                status = SaveResumeProgress(ctx);
        }
    }
    SendResponse(command, status, sequence, ctx->received_size);
}
