#ifndef CAN_BOOT_BOOT_SHA256_H
#define CAN_BOOT_BOOT_SHA256_H

#include "boot_crypto.h"

/* SHA256 分块压缩、流式更新及尾部填充：供上层通过明确接口调用，不暴露模块静态状态。 */
void BootSha256Init(Sha256Ctx *c);
void BootSha256Update(Sha256Ctx *c, const uint8_t *p, uint32_t n);
void BootSha256Final(Sha256Ctx *c, uint8_t *d);

#endif
