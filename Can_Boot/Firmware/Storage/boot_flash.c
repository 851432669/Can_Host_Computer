#include "boot_flash.h"
#include "string.h"

/* Flash 页擦除及半字写入 */

/* 功能：擦除指定 1 KB 页并返回 CAN Flash 状态码。
 * 上层：BootRuntimeStart、HandleAbort、HandleFinish、HandleJumpApp、HandleRollback、HandleStart、SaveResumeHeader。
 * 下层：HAL_FLASHEx_Erase、HAL_FLASH_Lock、HAL_FLASH_Unlock。 */
uint8_t ErasePage(uint32_t page)
{
    FLASH_EraseInitTypeDef erase = {0};
    uint32_t page_error = 0U;
    erase.TypeErase = FLASH_TYPEERASE_PAGES;
    erase.PageAddress = page;
    erase.NbPages = 1U;
    HAL_FLASH_Unlock();
    if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
    {
        HAL_FLASH_Lock();
        return STATUS_FLASH;
    }
    HAL_FLASH_Lock();
    return STATUS_OK;
}

/* 功能：执行独立页擦除并确保所有返回路径锁定 Flash。
 * 上层：EraseUpgradeRequest。
 * 下层：HAL_FLASHEx_Erase、HAL_FLASH_Lock、HAL_FLASH_Unlock。 */
uint8_t EraseFlashPage(uint32_t page)
{
    FLASH_EraseInitTypeDef erase = {0};
    uint32_t page_error = 0U;
    erase.TypeErase = FLASH_TYPEERASE_PAGES;
    erase.PageAddress = page;
    erase.NbPages = 1U;
    HAL_FLASH_Unlock();
    if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
    {
        HAL_FLASH_Lock();
        return STATUS_FLASH;
    }
    HAL_FLASH_Lock();
    return STATUS_OK;
}

/* 功能：在已解锁 Flash 上用两个半字保存一个 32 位值。
 * 上层：SaveResumeHeader、SaveResumeProgress。
 * 下层：HAL_FLASH_Program。 */
uint8_t ResumeWrite32(uint32_t address, uint32_t value)
{
    if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, (uint16_t)value) != HAL_OK) ||
        (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, (uint16_t)(value >> 16)) != HAL_OK))
        return STATUS_FLASH;
    return STATUS_OK;
}

/* 功能：把偶数字节的续传身份按半字写入已解锁 Flash。
 * 上层：SaveResumeHeader。
 * 下层：HAL_FLASH_Program。 */
uint8_t ResumeWriteBytes(uint32_t address, const uint8_t *data, uint32_t length)
{
    uint32_t index;
    uint16_t value;
    for (index = 0U; index < length; index += 2U)
    {
        value = data[index];
        value |= (uint16_t)data[index + 1U] << 8;
        if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + index, value) != HAL_OK)
            return STATUS_FLASH;
    }
    return STATUS_OK;
}
