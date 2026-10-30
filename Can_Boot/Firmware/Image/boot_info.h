#ifndef CAN_BOOT_BOOT_INFO_H
#define CAN_BOOT_BOOT_INFO_H

#include "boot_types.h"

/* 固件版本描述符与 STM32 硬件信息：供上层通过明确接口调用，不暴露模块静态状态。 */
uint32_t ReadAppVersion(uint32_t slot_address);
uint32_t ReadDeviceInfoPart(BootContext *ctx, uint8_t part);

#endif
