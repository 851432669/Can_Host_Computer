#ifndef CAN_BOOT_BOOT_AES_H
#define CAN_BOOT_BOOT_AES_H

#include "boot_crypto.h"

/* AES128 有限域运算、轮密钥及支持断点偏移的 CTR 加解密：供上层通过明确接口调用，不暴露模块静态状态。 */
void BootAes128Init(Aes128Ctx *ctx, const uint8_t key[16]);
void BootAes128Ctr(const Aes128Ctx *ctx, const uint8_t nonce[16], uint32_t off, uint8_t *d, uint32_t n);

#endif
