#ifndef CAN_BOOT_BOOT_MIGRATION_H
#define CAN_BOOT_BOOT_MIGRATION_H

#include "boot_types.h"

/* 旧 A/B 初始化及掉电后的备份状态归一化：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t BootSwapInitialize(uint8_t legacy_active_slot, uint8_t primary_valid, uint8_t legacy_secondary_valid);
uint8_t BootSwapNormalizeState(void);

#endif
