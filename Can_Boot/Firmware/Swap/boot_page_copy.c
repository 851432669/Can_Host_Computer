#include "boot_page_copy.h"
#include "boot_record_io.h"
#include "boot_swap_layout.h"

/* 逐页复制及半字核对 */

/* 功能：擦除目标页、复制非空半字并逐项核对完整的一页。
 * 上层：BootSwapRun。
 * 下层：HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock、SwapErasePage。 */
uint8_t SwapCopyPage(uint32_t source, uint32_t destination)
{
    uint32_t offset;
    uint16_t value;
    uint8_t status = SwapErasePage(destination);
    if (status != BOOT_SWAP_OK)
        return status;

    HAL_FLASH_Unlock();
    for (offset = 0U; offset < FLASH_PAGE_BYTES; offset += 2U)
    {
        value = *(const uint16_t *)(source + offset);
        if ((value != 0xFFFFU) &&
            (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, destination + offset, value) != HAL_OK))
        {
            HAL_FLASH_Lock();
            return BOOT_SWAP_FLASH_ERROR;
        }
    }
    HAL_FLASH_Lock();

    /* 每一步写入后逐半字核对。只有核对成功才提交 Step 记录。 */
    for (offset = 0U; offset < FLASH_PAGE_BYTES; offset += 2U)
        if (*(const uint16_t *)(source + offset) != *(const uint16_t *)(destination + offset))
            return BOOT_SWAP_FLASH_ERROR;
    return BOOT_SWAP_OK;
}
