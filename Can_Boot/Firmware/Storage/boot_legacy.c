#include "boot_legacy.h"
#include "string.h"

/* 首次升级时读取旧 A/B 启动记录 */

/* 功能：读取旧 A/B 页的成对互补活动槽标记，仅用于首次迁移。
 * 上层：ReadActiveSlot。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t ReadSlotPage(uint32_t page, uint8_t *found)
{
    /* 每条记录包含两个互补标记。只追加记录配合备份页，可保证主记录页换页期间
     * 仍能恢复之前的活动槽位。 */
    uint32_t address;
    uint8_t slot = 0U;
    *found = 0U;
    for (address = page; address < page + FLASH_PAGE_SIZE; address += 4U)
    {
        uint16_t first = *(const uint16_t *)address;
        uint16_t second = *(const uint16_t *)(address + 2U);
        if ((first == SLOT_A_MARK_1) && (second == SLOT_A_MARK_2))
        {
            slot = 0U;
            *found = 1U;
        }
        else if ((first == SLOT_B_MARK_1) && (second == SLOT_B_MARK_2))
        {
            slot = 1U;
            *found = 1U;
        }
    }
    return slot;
}

/* 功能：优先读取旧启动记录，缺失时读取其备份页。
 * 上层：BootRuntimeStart。
 * 下层：ReadSlotPage。 */
uint8_t ReadActiveSlot(void)
{
    uint8_t found;
    uint8_t slot = ReadSlotPage(BOOT_RECORD_PAGE, &found);
    if (!found)
        slot = ReadSlotPage(RECORD_BACKUP_PAGE, &found);
    return slot;
}
