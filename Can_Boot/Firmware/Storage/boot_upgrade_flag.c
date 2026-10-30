#include "boot_upgrade_flag.h"
#include "boot_flash.h"
#include "string.h"

/* App 到 Boot 的升级请求标志 */

/* 功能：按原规则判断升级请求页是否非擦除态。
 * 上层：BootRuntimeStart、HandleJumpApp、HandleRollback、SetUpgradeRequest。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t UpgradeRequested(void)
{
    return (*(const uint32_t *)UPGRADE_REQ_PAGE != 0xFFFFFFFFU);
}

/* 功能：清除 App 请求进入 Boot 的持久化标志。
 * 上层：BootRuntimeStart、BootRuntimeTick、HandleFinish、HandleJumpApp、HandleRollback、SetUpgradeRequest。
 * 下层：EraseFlashPage。 */
uint8_t EraseUpgradeRequest(void)
{
    return EraseFlashPage(UPGRADE_REQ_PAGE);
}

/* 功能：幂等写入升级请求魔数，失败时返回 Flash 错误。
 * 上层：HandleEnterUpdate。
 * 下层：EraseUpgradeRequest、HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock、UpgradeRequested。 */
uint8_t SetUpgradeRequest(void)
{
    uint8_t status;

    if (UpgradeRequested())
        return STATUS_OK;
    status = EraseUpgradeRequest();
    if (status != STATUS_OK)
        return status;

    HAL_FLASH_Unlock();
    if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, UPGRADE_REQ_PAGE, (uint16_t)UPGRADE_MAGIC) != HAL_OK ||
        HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, UPGRADE_REQ_PAGE + 2U, (uint16_t)(UPGRADE_MAGIC >> 16)) != HAL_OK)
    {
        HAL_FLASH_Lock();
        return STATUS_FLASH;
    }
    HAL_FLASH_Lock();
    return STATUS_OK;
}
