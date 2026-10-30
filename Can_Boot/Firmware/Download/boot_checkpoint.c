#include "boot_checkpoint.h"
#include "boot_flash.h"
#include "boot_integrity.h"
#include "string.h"

/* 下载身份与 Chunk 断点持久化 */

/* 功能：先作废旧任务，再保存大小、CRC、目标地址、Nonce 和 HMAC。
 * 上层：HandleStart。
 * 下层：ErasePage、HAL_FLASH_Lock、HAL_FLASH_Unlock、ResumeWrite32、ResumeWriteBytes。 */
uint8_t SaveResumeHeader(BootContext *ctx)
{
    /* 新固件身份会使旧断点全部失效。先保存元数据，复位后才能在续传前判断
     * 上位机固件与目标固件是否仍然一致。 */
    uint8_t status = ErasePage(RESUME_STATE_ADDRESS);
    if (status != STATUS_OK)
        return status;
    HAL_FLASH_Unlock();
    status = ResumeWrite32(RESUME_STATE_ADDRESS, RESUME_MAGIC);
    if (status == STATUS_OK)
        status = ResumeWrite32(RESUME_STATE_ADDRESS + 4U, ctx->image_size);
    if (status == STATUS_OK)
        status = ResumeWrite32(RESUME_STATE_ADDRESS + 8U, ctx->image_crc);
    if (status == STATUS_OK)
        status = ResumeWrite32(RESUME_STATE_ADDRESS + 12U, ctx->target_address);
    if (status == STATUS_OK)
        status = ResumeWriteBytes(RESUME_STATE_ADDRESS + 16U, ctx->image_nonce, 16U);
    if (status == STATUS_OK)
        status = ResumeWriteBytes(RESUME_STATE_ADDRESS + 32U, ctx->expected_hmac, 32U);
    HAL_FLASH_Lock();
    return status;
}

/* 功能：仅在 Chunk 提交边界追加字节数、包序号反码和 Chunk CRC。
 * 上层：HandleData。
 * 下层：Crc32Flash、HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock、ResumeWrite32。 */
uint8_t SaveResumeProgress(BootContext *ctx)
{
    /* 每条记录对应一个已提交Chunk，保存字节数、序号反码及本Chunk CRC。
     * Chunk CRC最后写入；掉电产生的半记录或Flash内容不一致都不会被恢复。 */
    uint32_t address;
    uint32_t chunk_start;
    uint32_t chunk_length;
    uint32_t chunk_crc;
    for (address = RESUME_STATE_ADDRESS + 64U; address + 12U <= RESUME_STATE_ADDRESS + FLASH_PAGE_BYTES; address += 12U)
        if (*(const uint32_t *)address == 0xFFFFFFFFU)
            break;
    if (address + 12U > RESUME_STATE_ADDRESS + FLASH_PAGE_BYTES)
        return STATUS_FLASH;
    chunk_start = ((ctx->received_size - 1U) / FLASH_PAGE_BYTES) * FLASH_PAGE_BYTES;
    chunk_length = ctx->received_size - chunk_start;
    chunk_crc = Crc32Flash(ctx->target_address + chunk_start, chunk_length);
    HAL_FLASH_Unlock();
    if (ResumeWrite32(address, ctx->received_size) != STATUS_OK ||
        HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 4U, ctx->expected_sequence) != HAL_OK ||
        HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 6U, (uint16_t)~ctx->expected_sequence) != HAL_OK ||
        ResumeWrite32(address + 8U, chunk_crc) != STATUS_OK)
    {
        HAL_FLASH_Lock();
        return STATUS_FLASH;
    }
    HAL_FLASH_Lock();
    return STATUS_OK;
}

/* 功能：校验下载身份及 Chunk CRC，恢复最后可信的续传进度。
 * 上层：BootRuntimeStart。
 * 下层：Crc32Flash。 */
void RestoreResumeState(BootContext *ctx)
{
    /* 扫描到第一个擦除态或半写入断点为止，只信任最后一条完整记录。 */
    uint32_t address;
    uint32_t saved_size;
    uint32_t chunk_start;
    uint32_t chunk_length;
    uint16_t seq, inv;
    if (*(const uint32_t *)RESUME_STATE_ADDRESS != RESUME_MAGIC)
        return;
    ctx->image_size = *(const uint32_t *)(RESUME_STATE_ADDRESS + 4U);
    ctx->image_crc = *(const uint32_t *)(RESUME_STATE_ADDRESS + 8U);
    if (*(const uint32_t *)(RESUME_STATE_ADDRESS + 12U) != ctx->target_address || ctx->image_size < 8U ||
        ctx->image_size > APP_SLOT_SIZE)
        return;
    memcpy(ctx->image_nonce, (const void *)(RESUME_STATE_ADDRESS + 16U), 16U);
    memcpy(ctx->expected_hmac, (const void *)(RESUME_STATE_ADDRESS + 32U), 32U);
    ctx->nonce_received_mask = 0x0000FFFFU;
    ctx->tag_received_mask = 0xFFFFFFFFU;
    ctx->received_size = 0U;
    ctx->expected_sequence = 0U;
    for (address = RESUME_STATE_ADDRESS + 64U; address + 12U <= RESUME_STATE_ADDRESS + FLASH_PAGE_BYTES; address += 12U)
    {
        saved_size = *(const uint32_t *)address;
        if (saved_size == 0xFFFFFFFFU)
            break;
        seq = *(const uint16_t *)(address + 4U);
        inv = *(const uint16_t *)(address + 6U);
        if ((uint16_t)~seq != inv)
            continue;
        if ((saved_size == 0U) || (saved_size > ctx->image_size) || (seq != (uint16_t)((saved_size + 3U) / 4U)))
            break;
        chunk_start = ((saved_size - 1U) / FLASH_PAGE_BYTES) * FLASH_PAGE_BYTES;
        chunk_length = saved_size - chunk_start;
        if (Crc32Flash(ctx->target_address + chunk_start, chunk_length) != *(const uint32_t *)(address + 8U))
            break;
        ctx->received_size = saved_size;
        ctx->expected_sequence = seq;
    }
    ctx->transfer_active = 1U;
}
