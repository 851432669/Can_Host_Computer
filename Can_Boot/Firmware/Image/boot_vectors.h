#ifndef CAN_BOOT_BOOT_VECTORS_H
#define CAN_BOOT_BOOT_VECTORS_H

#include "boot_types.h"

/* 链接地址与向量表启动合法性：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t AppIsValid(uint32_t address);
uint32_t AppInvalidVector(uint32_t address);
uint8_t PrimaryLinkedImageIsValid(uint32_t storage_address);
uint32_t CurrentAppAddress(BootContext *ctx);
uint8_t CurrentAppIsBootable(BootContext *ctx);

#endif
