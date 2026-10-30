#include "boot_info.h"
#include "boot_vectors.h"
#include "string.h"

/* 固件版本描述符与 STM32 硬件信息 */

/* 功能：扫描版本描述符，并核对版本反码及尾标记。
 * 上层：ReadDeviceInfoPart。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint32_t ReadAppVersion(uint32_t slot_address)
{
    uint32_t address;
    for (address = slot_address; address <= slot_address + APP_SLOT_SIZE - 16U; address += 4U)
    {
        const uint32_t *record = (const uint32_t *)address;
        if ((record[0] == APP_VERSION_DESCRIPTOR_MAGIC) && (record[2] == ~record[1]) &&
            (record[3] == APP_VERSION_DESCRIPTOR_TRAILER))
            return record[1];
    }
    return 0U;
}

/* 功能：分片返回 STM32 UID、Flash 容量及当前 App 版本。
 * 上层：HandleDeviceInfo。
 * 下层：CurrentAppAddress、ReadAppVersion。 */
uint32_t ReadDeviceInfoPart(BootContext *ctx, uint8_t part)
{
    if (part == 0U)
    {
        uint32_t flash_kb = *(const uint16_t *)STM32_FLASH_SIZE_REGISTER;
        if (flash_kb > 255U)
            flash_kb = 255U;
        return DEVICE_INFO_PROTOCOL_VERSION | (HARDWARE_VERSION_MAJOR << 8) | (HARDWARE_VERSION_MINOR << 16) |
               (flash_kb << 24);
    }
    if ((part >= 1U) && (part <= 3U))
        return *(const uint32_t *)(STM32_UID_BASE_ADDRESS + ((uint32_t)(part - 1U) * 4U));
    if (part == 4U)
        return ReadAppVersion(CurrentAppAddress(ctx));
    /* 第 5 片保留为零值，兼容旧上位机查询，不再维护 Boot 软件版本。 */
    return 0U;
}
