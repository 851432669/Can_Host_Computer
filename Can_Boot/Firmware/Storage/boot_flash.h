#ifndef CAN_BOOT_BOOT_FLASH_H
#define CAN_BOOT_BOOT_FLASH_H

#include "boot_types.h"

/* Flash 页擦除及半字写入：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t ErasePage(uint32_t page);
uint8_t EraseFlashPage(uint32_t page);
uint8_t ResumeWrite32(uint32_t address, uint32_t value);
uint8_t ResumeWriteBytes(uint32_t address, const uint8_t *data, uint32_t length);

#endif
