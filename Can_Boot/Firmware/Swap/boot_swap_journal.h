#ifndef CAN_BOOT_BOOT_SWAP_JOURNAL_H
#define CAN_BOOT_BOOT_SWAP_JOURNAL_H

#include "boot_types.h"

/* 交换方向与 Page/Step 日志恢复：供上层通过明确接口调用，不暴露模块静态状态。 */
uint16_t SwapJournalValue(uint8_t page, uint8_t step, uint8_t reverting);
uint8_t SwapReadProgress(uint8_t reverting, uint8_t *page_out, uint8_t *step_out);
uint8_t BootSwapClearJournal(void);

#endif
