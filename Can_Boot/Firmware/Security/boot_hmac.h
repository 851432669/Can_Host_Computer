#ifndef CAN_BOOT_BOOT_HMAC_H
#define CAN_BOOT_BOOT_HMAC_H

#include "boot_crypto.h"

/* HMAC-SHA256 内外层散列流式认证：供上层通过明确接口调用，不暴露模块静态状态。 */
void BootHmac256Init(Hmac256Ctx *c, const uint8_t *k, uint32_t n);
void BootHmac256Update(Hmac256Ctx *c, const uint8_t *d, uint32_t n);
void BootHmac256Final(Hmac256Ctx *c, uint8_t *d);

#endif
