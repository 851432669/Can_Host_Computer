#include "boot_sha256.h"
#include "string.h"

/* SHA256 分块压缩、流式更新及尾部填充 */
static const uint32_t K[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
#define R(x, n) ((x >> n) | (x << (32 - n)))

/* 功能：扩展 SHA256 消息并执行六十四轮压缩。
 * 上层：BootSha256Update。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
static void shablock(Sha256Ctx *c, const uint8_t *p)
{
    uint32_t w[64], a, b, d, e, f, g, h, i, t1, t2, cc;
    for (i = 0; i < 16; i++)
        w[i] =
            ((uint32_t)p[i * 4] << 24) | ((uint32_t)p[i * 4 + 1] << 16) | ((uint32_t)p[i * 4 + 2] << 8) | p[i * 4 + 3];
    for (i = 16; i < 64; i++)
    {
        a = R(w[i - 15], 7) ^ R(w[i - 15], 18) ^ (w[i - 15] >> 3);
        b = R(w[i - 2], 17) ^ R(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + a + w[i - 7] + b;
    }
    a = c->h[0];
    b = c->h[1];
    cc = c->h[2];
    d = c->h[3];
    e = c->h[4];
    f = c->h[5];
    g = c->h[6];
    h = c->h[7];
    for (i = 0; i < 64; i++)
    {
        t1 = h + (R(e, 6) ^ R(e, 11) ^ R(e, 25)) + ((e & f) ^ ((~e) & g)) + K[i] + w[i];
        t2 = (R(a, 2) ^ R(a, 13) ^ R(a, 22)) + ((a & b) ^ (a & cc) ^ (b & cc));
        h = g;
        g = f;
        f = e;
        e = d + t1;
        d = cc;
        cc = b;
        b = a;
        a = t1 + t2;
    }
    c->h[0] += a;
    c->h[1] += b;
    c->h[2] += cc;
    c->h[3] += d;
    c->h[4] += e;
    c->h[5] += f;
    c->h[6] += g;
    c->h[7] += h;
}

/* 功能：初始化 SHA256 状态、长度与块缓存。
 * 上层：BootHmac256Final、BootHmac256Init。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void BootSha256Init(Sha256Ctx *c)
{
    static const uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    memcpy(c->h, h, 32);
    c->n = 0;
    c->used = 0;
}

/* 功能：按六十四字节块更新 SHA256，可多次分块调用。
 * 上层：BootHmac256Final、BootHmac256Init、BootHmac256Update、BootSha256Final。
 * 下层：shablock。 */
void BootSha256Update(Sha256Ctx *c, const uint8_t *p, uint32_t n)
{
    uint32_t z;
    c->n += n;
    while (n)
    {
        z = 64 - c->used;
        if (z > n)
            z = n;
        memcpy(c->b + c->used, p, z);
        c->used += (uint8_t)z;
        p += z;
        n -= z;
        if (c->used == 64)
        {
            shablock(c, c->b);
            c->used = 0;
        }
    }
}

/* 功能：追加长度及填充，输出三十二字节 SHA256 摘要。
 * 上层：BootHmac256Final、BootHmac256Init。
 * 下层：BootSha256Update。 */
void BootSha256Final(Sha256Ctx *c, uint8_t *d)
{
    uint64_t bits = c->n * 8;
    uint8_t p[72] = {0x80}, i;
    uint32_t n = (c->used < 56) ? (56 - c->used) : (120 - c->used);
    BootSha256Update(c, p, n);
    for (i = 0; i < 8; i++)
        p[i] = (uint8_t)(bits >> (56 - i * 8));
    BootSha256Update(c, p, 8);
    for (i = 0; i < 8; i++)
    {
        d[i * 4] = (uint8_t)(c->h[i] >> 24);
        d[i * 4 + 1] = (uint8_t)(c->h[i] >> 16);
        d[i * 4 + 2] = (uint8_t)(c->h[i] >> 8);
        d[i * 4 + 3] = (uint8_t)c->h[i];
    }
}
