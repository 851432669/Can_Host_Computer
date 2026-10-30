#include "boot_migration.h"
#include "boot_image_state.h"
#include "boot_record_io.h"
#include "boot_swap_layout.h"

/* 旧 A/B 初始化及掉电后的备份状态归一化 */

/* 功能：仅首次安装时把旧 A/B 启动语义迁移为 Swap 生命周期。
 * 上层：BootRuntimeStart。
 * 下层：BootSwapAppendState、BootSwapStateIsInitialized、SwapErasePage。 */
uint8_t BootSwapInitialize(uint8_t legacy_active_slot, uint8_t primary_valid, uint8_t legacy_secondary_valid)
{
    uint8_t initial_state;
    uint8_t status;

    if (BootSwapStateIsInitialized())
        return BOOT_SWAP_OK;

    /* 先在旧启动记录仍存在时由调用者读出活动槽，然后才重建本页。旧 B 固件
     * 仍按 B 地址链接，首次升级必须走迁移路径，不能参与普通 Swap。 */
    if ((legacy_active_slot == 1U) && legacy_secondary_valid)
        initial_state = BOOT_IMAGE_STATE_LEGACY_B;
    else if (primary_valid)
        initial_state = BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP;
    else
        initial_state = BOOT_IMAGE_STATE_LEGACY_A;

    status = SwapErasePage(SWAP_STATE_PAGE);
    if (status != BOOT_SWAP_OK)
        return status;
    return BootSwapAppendState(initial_state);
}

/* 功能：恢复状态压缩中断，避免备份遮蔽 App 后续 CONFIRM。
 * 上层：BootRuntimeStart。
 * 下层：SwapAppendHalfwordRecord、SwapErasePage、SwapReadStatePage。 */
uint8_t BootSwapNormalizeState(void)
{
    uint8_t found;
    uint8_t state = SwapReadStatePage(SWAP_STATE_BACKUP, &found);
    uint8_t status;
    uint16_t value;
    if (!found)
        return BOOT_SWAP_OK;

    /* 状态页压缩若在清除备份前掉电，先完成归一化再允许App运行。否则App写入
     * 主页面的CONFIRM可能被读取优先级更高的旧备份状态遮蔽。 */
    value = (uint16_t)(SWAP_STATE_PREFIX | state);
    status = SwapErasePage(SWAP_STATE_PAGE);
    if (status == BOOT_SWAP_OK)
        status = SwapAppendHalfwordRecord(SWAP_STATE_PAGE, value);
    if (status == BOOT_SWAP_OK)
        status = SwapErasePage(SWAP_STATE_BACKUP);
    return status;
}
