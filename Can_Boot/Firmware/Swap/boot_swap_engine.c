#include "boot_swap_engine.h"
#include "boot_page_copy.h"
#include "boot_record_io.h"
#include "boot_swap_journal.h"
#include "boot_swap_layout.h"
#include "boot_indicators.h"

/* Primary Scratch Secondary 三步逐页交换 */

/* 功能：通过 Scratch 逐页交换 Primary/Secondary，并在每步成功后提交日志。
 * 上层：CompleteForwardSwap、CompleteRevertSwap。
 * 下层：BootSwapClearJournal、SwapAppendHalfwordRecord、SwapCopyPage、SwapJournalValue、SwapReadProgress。 */
uint8_t BootSwapRun(uint8_t reverting)
{
    uint8_t page;
    uint8_t step;
    uint8_t status;
    uint32_t primary;
    uint32_t secondary;

    /* 改动：交换为同步关键操作，LED7常亮；不改变任何Page/Step恢复算法。 */
    BootIndicatorsSelectUpdate();

    if (!SwapReadProgress(reverting, &page, &step))
    {
        status = BootSwapClearJournal();
        if (status != BOOT_SWAP_OK)
            return status;
        status = SwapAppendHalfwordRecord(SWAP_JOURNAL_PAGE,
                                          (uint16_t)(SWAP_JOURNAL_HEADER | (reverting ? SWAP_DIRECTION_BIT : 0U)));
        if (status != BOOT_SWAP_OK)
            return status;
        page = 0U;
        step = 0U;
    }
    else if (step == 3U)
    {
        ++page;
        step = 0U;
    }

    while (page < SWAP_PAGE_COUNT)
    {
        primary = APP_PRIMARY_ADDRESS + ((uint32_t)page * FLASH_PAGE_BYTES);
        secondary = APP_SECONDARY_ADDRESS + ((uint32_t)page * FLASH_PAGE_BYTES);

        if (step < 1U)
        {
            status = SwapCopyPage(primary, SWAP_SCRATCH_PAGE);
            if (status != BOOT_SWAP_OK)
                return status;
            status = SwapAppendHalfwordRecord(SWAP_JOURNAL_PAGE, SwapJournalValue(page, 1U, reverting));
            if (status != BOOT_SWAP_OK)
                return status;
            step = 1U;
        }
        if (step < 2U)
        {
            status = SwapCopyPage(secondary, primary);
            if (status != BOOT_SWAP_OK)
                return status;
            status = SwapAppendHalfwordRecord(SWAP_JOURNAL_PAGE, SwapJournalValue(page, 2U, reverting));
            if (status != BOOT_SWAP_OK)
                return status;
            step = 2U;
        }
        if (step < 3U)
        {
            status = SwapCopyPage(SWAP_SCRATCH_PAGE, secondary);
            if (status != BOOT_SWAP_OK)
                return status;
            status = SwapAppendHalfwordRecord(SWAP_JOURNAL_PAGE, SwapJournalValue(page, 3U, reverting));
            if (status != BOOT_SWAP_OK)
                return status;
        }
        ++page;
        step = 0U;
    }
    return BOOT_SWAP_OK;
}
