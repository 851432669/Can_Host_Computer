#include "boot_hmac.h"
#include "boot_sha256.h"
#include "string.h"

/* HMAC-SHA256 内外层散列流式认证 */

/* 功能：处理密钥并初始化 HMAC 的内外层填充。
 * 上层：ImageHmacIsValid。
 * 下层：BootSha256Final、BootSha256Init、BootSha256Update。 */
void BootHmac256Init(Hmac256Ctx *c, const uint8_t *k, uint32_t n)
{
    uint8_t b[64] = {0}, i;
    if (n > 64)
    {
        Sha256Ctx s;
        BootSha256Init(&s);
        BootSha256Update(&s, k, n);
        BootSha256Final(&s, b);
    }
    else
        memcpy(b, k, n);
    for (i = 0; i < 64; i++)
    {
        c->outer[i] = (uint8_t)(b[i] ^ 0x5c);
        b[i] ^= 0x36;
    }
    BootSha256Init(&c->inner);
    BootSha256Update(&c->inner, b, 64);
}

/* 功能：向 HMAC 内层追加固件或认证元数据。
 * 上层：ImageHmacIsValid。
 * 下层：BootSha256Update。 */
void BootHmac256Update(Hmac256Ctx *c, const uint8_t *d, uint32_t n)
{
    BootSha256Update(&c->inner, d, n);
}

/* 功能：合并内层摘要与外层填充，输出 HMAC-SHA256。
 * 上层：ImageHmacIsValid。
 * 下层：BootSha256Final、BootSha256Init、BootSha256Update。 */
void BootHmac256Final(Hmac256Ctx *c, uint8_t *d)
{
    uint8_t x[32];
    Sha256Ctx s;
    BootSha256Final(&c->inner, x);
    BootSha256Init(&s);
    BootSha256Update(&s, c->outer, 64);
    BootSha256Update(&s, x, 32);
    BootSha256Final(&s, d);
}
