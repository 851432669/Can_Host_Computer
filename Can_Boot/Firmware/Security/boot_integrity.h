#ifndef CAN_BOOT_BOOT_INTEGRITY_H
#define CAN_BOOT_BOOT_INTEGRITY_H

#include "boot_types.h"

/* 字节编解码与镜像 CRC/HMAC 校验：供上层通过明确接口调用，不暴露模块静态状态。 */
uint32_t ReadLe32(const uint8_t *data);
void WriteLe32(uint8_t *data, uint32_t value);
uint32_t Crc32Flash(uint32_t address, uint32_t length);
uint8_t ImageHmacIsValid(BootContext *ctx);

#endif
