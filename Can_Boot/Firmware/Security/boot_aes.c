#include "boot_aes.h"
#include "string.h"

/* AES128 有限域运算、轮密钥及支持断点偏移的 CTR 加解密 */
static uint8_t sbox[256];
static uint8_t sbox_ready;

/* 功能：计算 AES 有限域乘法，不依赖大型常量表。
 * 上层：BootAes128Init、aesblock、spow。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
static uint8_t gm(uint8_t a, uint8_t b)
{
    uint8_t r = 0;
    while (b)
    {
        if (b & 1)
            r ^= a;
        a = (uint8_t)((a << 1) ^ ((a & 0x80) ? 0x1b : 0));
        b >>= 1;
    }
    return r;
}

/* 功能：通过平方乘算法计算有限域幂，供 S 盒构造使用。
 * 上层：sbcalc。
 * 下层：gm。 */
static uint8_t spow(uint8_t a, uint8_t n)
{
    uint8_t r = 1;
    while (n)
    {
        if (n & 1)
            r = gm(r, a);
        a = gm(a, a);
        n >>= 1;
    }
    return r;
}

/* 功能：计算 AES 逆元及仿射变换，生成一个 S 盒值。
 * 上层：BootAes128Init。
 * 下层：spow。 */
static uint8_t sbcalc(uint8_t x)
{
    uint8_t y = x ? spow(x, 254) : 0, r = (uint8_t)(y ^ 0x63), i;
    for (i = 1; i < 5; i++)
        r ^= (uint8_t)((y << i) | (y >> (8 - i)));
    return r;
}

/* 功能：首次生成 S 盒，并展开 128 位密钥为十轮轮密钥。
 * 上层：BootRuntimeStart。
 * 下层：gm、sbcalc。 */
void BootAes128Init(Aes128Ctx *ctx, const uint8_t key[16])
{
    /* 128 位密钥只扩展一次，生成的轮密钥保存在上下文中重复使用。 */
    uint16_t j;
    uint8_t i, t[4], rc = 1;
    if (!sbox_ready)
    {
        for (j = 0; j < 256; j++)
            sbox[j] = sbcalc((uint8_t)j);
        sbox_ready = 1;
    }
    memcpy(ctx->round_key, key, 16);
    for (j = 16; j < 176; j += 4)
    {
        memcpy(t, &ctx->round_key[j - 4], 4);
        if ((j & 15U) == 0U)
        {
            i = t[0];
            t[0] = (uint8_t)(sbox[t[1]] ^ rc);
            t[1] = sbox[t[2]];
            t[2] = sbox[t[3]];
            t[3] = sbox[i];
            rc = gm(rc, 2);
        }
        for (i = 0; i < 4; i++)
            ctx->round_key[j + i] = (uint8_t)(ctx->round_key[j + i - 16] ^ t[i]);
    }
}

/* 功能：执行 AES128 单块十轮加密，供 CTR 生成密钥流。
 * 上层：BootAes128Ctr。
 * 下层：gm。 */
static void aesblock(const Aes128Ctx *ctx, const uint8_t in[16], uint8_t out[16])
{
    uint8_t s[16], t[16], r, i, c, x;
    const uint8_t *rk = ctx->round_key;
    memcpy(s, in, 16);
    for (i = 0; i < 16; i++)
        s[i] ^= rk[i];
    for (r = 1; r <= 10; r++)
    {
        rk = &ctx->round_key[(uint16_t)r * 16U];
        for (i = 0; i < 16; i++)
            t[i] = sbox[s[i]];
        s[0] = t[0];
        s[1] = t[5];
        s[2] = t[10];
        s[3] = t[15];
        s[4] = t[4];
        s[5] = t[9];
        s[6] = t[14];
        s[7] = t[3];
        s[8] = t[8];
        s[9] = t[13];
        s[10] = t[2];
        s[11] = t[7];
        s[12] = t[12];
        s[13] = t[1];
        s[14] = t[6];
        s[15] = t[11];
        if (r < 10)
            for (c = 0; c < 4; c++)
            {
                i = (uint8_t)(c * 4);
                x = (uint8_t)(s[i] ^ s[i + 1] ^ s[i + 2] ^ s[i + 3]);
                t[0] = s[i];
                s[i] ^= (uint8_t)(x ^ gm((uint8_t)(s[i] ^ s[i + 1]), 2));
                s[i + 1] ^= (uint8_t)(x ^ gm((uint8_t)(s[i + 1] ^ s[i + 2]), 2));
                s[i + 2] ^= (uint8_t)(x ^ gm((uint8_t)(s[i + 2] ^ s[i + 3]), 2));
                s[i + 3] ^= (uint8_t)(x ^ gm((uint8_t)(s[i + 3] ^ t[0]), 2));
            }
        for (i = 0; i < 16; i++)
            s[i] ^= rk[i];
    }
    memcpy(out, s, 16);
}

/* 功能：按原大端计数器与字节偏移执行对称 CTR 处理，支持续传。
 * 上层：HandleData、ImageHmacIsValid。
 * 下层：aesblock。 */
void BootAes128Ctr(const Aes128Ctx *ctx, const uint8_t nonce[16], uint32_t off, uint8_t *d, uint32_t n)
{
    uint8_t ctr[16], ks[16], i;
    uint32_t block = off / 16, pos = off % 16;
    memcpy(ctr, nonce, 16);
    while (block--)
    {
        for (i = 16; i--;)
            if (++ctr[i])
                break;
    }
    while (n)
    {
        aesblock(ctx, ctr, ks);
        while (pos < 16 && n)
        {
            *d++ ^= ks[pos++];
            n--;
        }
        pos = 0;
        for (i = 16; i--;)
            if (++ctr[i])
                break;
    }
}
