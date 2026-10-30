#include "boot_start.h"
#include "boot_checkpoint.h"
#include "boot_flash.h"
#include "boot_integrity.h"
#include "boot_response.h"
#include "boot_writer.h"
#include "string.h"

/* 新下载或恢复下载的安全启动条件 */

/* 功能：验证身份、大小和 CRC，选择续传或先擦除再创建新任务。
 * 上层：ProcessFrame。
 * 下层：BootSwapAppendState、EraseAppArea、ErasePage、ReadLe32、SaveResumeHeader、SendResponse。 */
void HandleStart(BootContext *ctx, const BootRxFrame *frame)
{
    uint8_t command = frame->data[0];
    uint8_t status;

    uint32_t requested_size = (uint32_t)frame->data[1] | ((uint32_t)frame->data[2] << 8);
    uint32_t requested_crc = ReadLe32(&frame->data[3]);
    if (!ctx->update_selected)
    {
        SendResponse(command, STATUS_BAD_STATE, 0U, 0U);
    }
    else if ((requested_size < 8U) || (requested_size > APP_SLOT_SIZE))
    {
        SendResponse(command, STATUS_BAD_SIZE, 0U, requested_size);
    }
    else if ((ctx->nonce_received_mask != 0x0000FFFFU) || (ctx->tag_received_mask != 0xFFFFFFFFU))
    {
        SendResponse(command, STATUS_CRYPTO, 0U, ctx->nonce_received_mask);
    }
    else if (ctx->transfer_active && (requested_size == ctx->image_size) && (requested_crc == ctx->image_crc))
    {
        /* 重连后的上位机发送的是同一固件：保留 Flash 内容，并返回下一包序号
           和已经提交的字节数。 */
        SendResponse(command, STATUS_OK, ctx->expected_sequence, ctx->received_size);
    }
    else
    {
        ctx->image_size = requested_size;
        ctx->image_crc = requested_crc;
        /* 开始新下载即意味着Secondary中的上一回退版本会被覆盖，先把
         * “存在可回退镜像”降级为无备份状态，避免管理员切换到半成品。 */
        status = STATUS_OK;
        if (ctx->image_state == BOOT_IMAGE_STATE_CONFIRMED_BACKUP)
        {
            status = BootSwapAppendState(BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP);
            if (status == STATUS_OK)
                ctx->image_state = BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP;
        }
        /* 先作废旧任务身份，再擦目标区。若擦除中途掉电，下次启动因没有有效
         * Header只能重新完整擦除，绝不会把旧进度套到半擦除的Flash上。 */
        if (status == STATUS_OK)
            status = ErasePage(RESUME_STATE_ADDRESS);
        if (status == STATUS_OK)
            status = EraseAppArea(ctx);
        ctx->received_size = 0U;
        ctx->expected_sequence = 0U;
        if (status == STATUS_OK)
            status = SaveResumeHeader(ctx);
        ctx->transfer_active = (status == STATUS_OK);
        SendResponse(command, status, 0U, ctx->received_size);
    }
}
