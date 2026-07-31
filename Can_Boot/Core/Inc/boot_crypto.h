#ifndef BOOT_CRYPTO_H
#define BOOT_CRYPTO_H
#include <stdint.h>
typedef struct { uint32_t h[8]; uint64_t n; uint8_t b[64]; uint8_t used; } Sha256Ctx;
typedef struct { Sha256Ctx inner; uint8_t outer[64]; } Hmac256Ctx;
typedef struct { uint8_t round_key[176]; } Aes128Ctx;
void BootAes128Init(Aes128Ctx *ctx, const uint8_t key[16]);
void BootAes128Ctr(const Aes128Ctx *ctx, const uint8_t nonce[16], uint32_t offset,
                   uint8_t *data, uint32_t length);
void BootHmac256Init(Hmac256Ctx *ctx, const uint8_t *key, uint32_t length);
void BootHmac256Update(Hmac256Ctx *ctx, const uint8_t *data, uint32_t length);
void BootHmac256Final(Hmac256Ctx *ctx, uint8_t digest[32]);
#endif
