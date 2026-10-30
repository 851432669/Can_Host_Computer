#include "boot_writer.h"
#include "string.h"

/* 目标镜像擦除及幂等半字写入 */

/* 功能：仅擦除下载目标区，不改当前正式镜像。
 * 上层：HandleStart。
 * 下层：HAL_FLASHEx_Erase、HAL_FLASH_Lock、HAL_FLASH_Unlock。 */
uint8_t EraseAppArea(BootContext *ctx)
{
    /* 正常模式只擦除Secondary；旧B迁移模式擦除空闲Primary。无论哪种情况，
     * 当前正在运行的旧App在下载校验完成前始终保持不变。 */
    FLASH_EraseInitTypeDef erase = {0};
    uint32_t page_error = 0U;

    erase.TypeErase = FLASH_TYPEERASE_PAGES;
    erase.PageAddress = ctx->target_address;
    erase.NbPages = APP_SLOT_SIZE / FLASH_PAGE_SIZE;
    HAL_FLASH_Unlock();
    if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
    {
        HAL_FLASH_Lock();
        return STATUS_FLASH;
    }
    HAL_FLASH_Lock();
    return STATUS_OK;
}

/* 功能：跳过已写相同半字，拒绝覆盖不相同的非擦除数据。
 * 上层：HandleData。
 * 下层：HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock。 */
uint8_t ProgramData(BootContext *ctx, const uint8_t *data, uint8_t length)
{
    /* 每个 CAN 数据包最多携带 4 字节固件密文。AES-CTR 无需填充，并支持从任意
     * 断点偏移继续解密。 */
    uint8_t i;
    uint16_t halfword;
    uint32_t address = ctx->target_address + ctx->received_size;

    HAL_FLASH_Unlock();
    for (i = 0U; i < length; i += 2U)
    {
        halfword = data[i];
        halfword |= (uint16_t)((i + 1U < length) ? data[i + 1U] : 0xFFU) << 8;
        if (*(const uint16_t *)(address + i) == halfword)
            continue;
        if (*(const uint16_t *)(address + i) != 0xFFFFU)
        {
            HAL_FLASH_Lock();
            return STATUS_FLASH;
        }
        if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + i, halfword) != HAL_OK)
        {
            HAL_FLASH_Lock();
            return STATUS_FLASH;
        }
    }
    HAL_FLASH_Lock();
    return STATUS_OK;
}
