#include "app_confirmation.h"

/* 读取试运行状态并追加 CONFIRM 记录 */

/* 功能：读取最后有效的镜像状态，不接受半写入记录。
 * 上层：AppConfirmImage、AppSendInfo、AppUpgradeStart。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t AppReadBootImageState(void)
{
    uint32_t address;
    uint8_t state = 0U;
    for (address = BOOT_IMAGE_STATE_ADDRESS; address < BOOT_IMAGE_STATE_ADDRESS + 0x400U; address += 4U)
    {
        uint16_t value = *(const uint16_t *)address;
        uint16_t inverse = *(const uint16_t *)(address + 2U);
        if ((value == 0xFFFFU) && (inverse == 0xFFFFU))
            break;
        if (((value & 0xFFF0U) == BOOT_STATE_PREFIX) && ((uint16_t)~value == inverse))
            state = (uint8_t)(value & 0x000FU);
    }
    return state;
}

/* 功能：把试运行状态追加确认成正式状态，写失败仍保持未确认。
 * 上层：AppUpgradeTick。
 * 下层：AppReadBootImageState、HAL_FLASH_Lock、HAL_FLASH_Program、HAL_FLASH_Unlock。 */
uint8_t AppConfirmImage(void)
{
    /* App完成时钟、GPIO、CAN初始化后才确认。写入采用值+反码，半条记录不会
     * 被Boot接受；状态页满时保持未确认，由Boot在下次复位自动回退。 */
    uint8_t state = AppReadBootImageState();
    uint8_t confirmed;
    uint16_t value;
    uint32_t address;

    if (state == BOOT_IMAGE_STATE_TESTING)
        confirmed = BOOT_IMAGE_STATE_CONFIRMED_BACKUP;
    else if (state == BOOT_IMAGE_STATE_MIGRATION_TESTING)
        confirmed = BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP;
    else
        return 0U;

    value = (uint16_t)(BOOT_STATE_PREFIX | confirmed);
    for (address = BOOT_IMAGE_STATE_ADDRESS; address < BOOT_IMAGE_STATE_ADDRESS + 0x400U; address += 4U)
    {
        if ((*(const uint16_t *)address == 0xFFFFU) && (*(const uint16_t *)(address + 2U) == 0xFFFFU))
        {
            HAL_FLASH_Unlock();
            if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, value) != HAL_OK) ||
                (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, (uint16_t)~value) != HAL_OK))
            {
                HAL_FLASH_Lock();
                return 4U;
            }
            HAL_FLASH_Lock();
            return 0U;
        }
    }
    return 4U;
}
