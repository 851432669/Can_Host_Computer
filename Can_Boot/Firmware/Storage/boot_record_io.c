#include "boot_record_io.h"
#include "boot_swap_layout.h"

/* 交换元数据页擦除及值反码记录追加 */

/* 功能：擦除交换状态或目标页，返回交换层 Flash 状态。
 * 上层：BootSwapAppendState、BootSwapClearJournal、BootSwapInitialize、BootSwapNormalizeState、SwapCopyPage。
 * 下层：HAL_FLASHEx_Erase、HAL_FLASH_Lock、HAL_FLASH_Unlock。 */
uint8_t SwapErasePage(uint32_t address)
{
    FLASH_EraseInitTypeDef erase = {0};
    uint32_t page_error = 0U;
    erase.TypeErase = FLASH_TYPEERASE_PAGES;
    erase.PageAddress = address;
    erase.NbPages = 1U;
    HAL_FLASH_Unlock();
    if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
    {
        HAL_FLASH_Lock();
        return BOOT_SWAP_FLASH_ERROR;
    }
    HAL_FLASH_Lock();
    return BOOT_SWAP_OK;
}

/* 功能：在空记录槽依次追加值和反码，不覆盖既有记录。
 * 上层：BootSwapAppendState、BootSwapNormalizeState、BootSwapRun。
 * 下层：HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock。 */
uint8_t SwapAppendHalfwordRecord(uint32_t page, uint16_t value)
{
    uint32_t address;
    uint16_t inverse = (uint16_t)~value;
    for (address = page; address < page + FLASH_PAGE_BYTES; address += 4U)
    {
        if ((*(const uint16_t *)address == 0xFFFFU) && (*(const uint16_t *)(address + 2U) == 0xFFFFU))
        {
            HAL_FLASH_Unlock();
            if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, value) != HAL_OK) ||
                (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, inverse) != HAL_OK))
            {
                HAL_FLASH_Lock();
                return BOOT_SWAP_FLASH_ERROR;
            }
            HAL_FLASH_Lock();
            return BOOT_SWAP_OK;
        }
    }
    return BOOT_SWAP_FLASH_ERROR;
}
