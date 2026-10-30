#ifndef CAN_BOOT_BOOT_LEGACY_H
#define CAN_BOOT_BOOT_LEGACY_H

#include "boot_types.h"

/* 首次升级时读取旧 A/B 启动记录：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t ReadSlotPage(uint32_t page, uint8_t *found);
uint8_t ReadActiveSlot(void);

#endif
