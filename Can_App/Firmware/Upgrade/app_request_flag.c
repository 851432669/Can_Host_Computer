#include "app_request_flag.h"

/* 写入升级请求标志，Flash 操作仅在主循环执行 */

/* 功能：主循环写入持久化升级请求，失败不安排复位。
 * 上层：AppUpgradeTick。
 * 下层：HAL_FLASHEx_Erase、HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock。 */
uint8_t SetUpgradeFlag(void)
{
    /* 其余升级状态由 Boot 管理。App 只写入单向升级请求标志并复位，Boot 接受
     * 升级模式后负责擦除该标志。 */
    FLASH_EraseInitTypeDef erase = {0};
    uint32_t page_error = 0U;

    if (*(const uint32_t *)PARAM_PAGE_ADDRESS != 0xFFFFFFFFU)
        return 0U;

    erase.TypeErase = FLASH_TYPEERASE_PAGES;
    erase.PageAddress = PARAM_PAGE_ADDRESS;
    erase.NbPages = 1U;
    HAL_FLASH_Unlock();
    if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK ||
        HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS, (uint16_t)UPGRADE_MAGIC) != HAL_OK ||
        HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS + 2U, (uint16_t)(UPGRADE_MAGIC >> 16)) !=
            HAL_OK)
    {
        HAL_FLASH_Lock();
        return 4U;
    }
    HAL_FLASH_Lock();
    return 0U;
}
