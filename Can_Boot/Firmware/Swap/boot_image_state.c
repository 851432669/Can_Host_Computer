#include "boot_image_state.h"
#include "boot_record_io.h"
#include "boot_swap_layout.h"

/* 镜像生命周期状态读取及满页压缩 */

/* 功能：扫描完整互补记录并取得最后一个镜像生命周期状态。
 * 上层：BootSwapNormalizeState、BootSwapReadState、BootSwapStateIsInitialized。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t SwapReadStatePage(uint32_t page, uint8_t *found)
{
    uint32_t address;
    uint8_t state = BOOT_IMAGE_STATE_EMPTY;
    *found = 0U;
    for (address = page; address < page + FLASH_PAGE_BYTES; address += 4U)
    {
        uint16_t value = *(const uint16_t *)address;
        uint16_t inverse = *(const uint16_t *)(address + 2U);
        if (((value & 0xFFF0U) == SWAP_STATE_PREFIX) && ((uint16_t)~value == inverse))
        {
            state = (uint8_t)(value & 0x000FU);
            *found = 1U;
        }
    }
    return state;
}

/* 功能：检查状态页或备份页是否存在可识别 Swap 记录。
 * 上层：BootSwapInitialize。
 * 下层：SwapReadStatePage。 */
uint8_t BootSwapStateIsInitialized(void)
{
    uint8_t found;
    (void)SwapReadStatePage(SWAP_STATE_BACKUP, &found);
    if (found)
        return 1U;
    (void)SwapReadStatePage(SWAP_STATE_PAGE, &found);
    return found;
}

/* 功能：优先读取备份状态，避免压缩中途掉电回到旧状态。
 * 上层：BootRuntimeStart。
 * 下层：SwapReadStatePage。 */
uint8_t BootSwapReadState(void)
{
    uint8_t found;
    uint8_t state = SwapReadStatePage(SWAP_STATE_BACKUP, &found);
    if (found)
        return state;
    return SwapReadStatePage(SWAP_STATE_PAGE, &found);
}

/* 功能：追加新状态；页满时先备份再压缩，保留 App 确认槽。
 * 上层：BootRuntimeStart、BootSwapInitialize、CompleteForwardSwap、CompleteRevertSwap、HandleFinish、HandleRollback、HandleStart。
 * 下层：SwapAppendHalfwordRecord、SwapErasePage。 */
uint8_t BootSwapAppendState(uint8_t state)
{
    if ((state == BOOT_IMAGE_STATE_EMPTY) || (state > BOOT_IMAGE_STATE_MIGRATION_TESTING))
        return BOOT_SWAP_FLASH_ERROR;
    {
        uint16_t value = (uint16_t)(SWAP_STATE_PREFIX | state);
        uint8_t status = SwapAppendHalfwordRecord(SWAP_STATE_PAGE, value);
        uint32_t address;
        uint8_t has_free_record = 0U;
        if (status == BOOT_SWAP_OK)
        {
            for (address = SWAP_STATE_PAGE; address < SWAP_STATE_PAGE + FLASH_PAGE_BYTES; address += 4U)
            {
                if ((*(const uint16_t *)address == 0xFFFFU) && (*(const uint16_t *)(address + 2U) == 0xFFFFU))
                {
                    has_free_record = 1U;
                    break;
                }
            }
            if (has_free_record)
                return status;
            /* 刚好写满时也立即压缩，保证App始终至少有一个CONFIRM记录槽。 */
        }
        else
        {
            for (address = SWAP_STATE_PAGE; address < SWAP_STATE_PAGE + FLASH_PAGE_BYTES; address += 4U)
                if ((*(const uint16_t *)address == 0xFFFFU) && (*(const uint16_t *)(address + 2U) == 0xFFFFU))
                    return status;
        }

        /* 状态页满时先把“新状态”写入备份页。读取逻辑始终优先备份，因此主页面
         * 擦除或重建期间掉电也不会退回旧状态。 */
        status = SwapErasePage(SWAP_STATE_BACKUP);
        if (status == BOOT_SWAP_OK)
            status = SwapAppendHalfwordRecord(SWAP_STATE_BACKUP, value);
        if (status == BOOT_SWAP_OK)
            status = SwapErasePage(SWAP_STATE_PAGE);
        if (status == BOOT_SWAP_OK)
            status = SwapAppendHalfwordRecord(SWAP_STATE_PAGE, value);
        if (status == BOOT_SWAP_OK)
            (void)SwapErasePage(SWAP_STATE_BACKUP);
        return status;
    }
}
