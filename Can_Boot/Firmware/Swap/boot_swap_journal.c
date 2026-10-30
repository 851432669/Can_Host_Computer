#include "boot_swap_journal.h"
#include "boot_record_io.h"
#include "boot_swap_layout.h"

/* 交换方向与 Page/Step 日志恢复 */

/* 功能：编码方向、页号和 Step，保持原持久化格式。
 * 上层：BootSwapRun。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint16_t SwapJournalValue(uint8_t page, uint8_t step, uint8_t reverting)
{
    return (uint16_t)(SWAP_JOURNAL_PREFIX | (reverting ? SWAP_DIRECTION_BIT : 0U) |
                      ((uint16_t)page << SWAP_PAGE_SHIFT) | step);
}

/* 功能：按原扫描边界恢复当前方向最后提交的 Page/Step。
 * 上层：BootSwapRun。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t SwapReadProgress(uint8_t reverting, uint8_t *page_out, uint8_t *step_out)
{
    uint32_t address;
    uint8_t header_found = 0U;
    uint8_t page = 0U;
    uint8_t step = 0U;
    uint16_t expected_header = (uint16_t)(SWAP_JOURNAL_HEADER | (reverting ? SWAP_DIRECTION_BIT : 0U));

    for (address = SWAP_JOURNAL_PAGE; address < SWAP_JOURNAL_PAGE + FLASH_PAGE_BYTES; address += 4U)
    {
        uint16_t value = *(const uint16_t *)address;
        uint16_t inverse = *(const uint16_t *)(address + 2U);
        if ((value == 0xFFFFU) && (inverse == 0xFFFFU))
            break;
        if ((uint16_t)~value != inverse)
            break;
        if (value == expected_header)
        {
            header_found = 1U;
            continue;
        }
        if (header_found && ((value & 0xFC00U) == SWAP_JOURNAL_PREFIX) &&
            (((value & SWAP_DIRECTION_BIT) != 0U) == (reverting != 0U)))
        {
            page = (uint8_t)((value >> SWAP_PAGE_SHIFT) & 0x3FU);
            step = (uint8_t)(value & SWAP_STEP_MASK);
            if ((page >= SWAP_PAGE_COUNT) || (step < 1U) || (step > 3U))
                break;
        }
    }
    *page_out = page;
    *step_out = step;
    return header_found;
}

/* 功能：清除交换日志，为下一次交换建立新方向记录。
 * 上层：BootSwapRun、CompleteForwardSwap、CompleteRevertSwap。
 * 下层：SwapErasePage。 */
uint8_t BootSwapClearJournal(void)
{
    return SwapErasePage(SWAP_JOURNAL_PAGE);
}
