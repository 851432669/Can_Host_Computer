#include "boot_integrity.h"
#include "boot_key.h"
#include "string.h"

/* 字节编解码与镜像 CRC/HMAC 校验 */

/* 功能：从 CAN 载荷读取小端 32 位数值。
 * 上层：HandleStart。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint32_t ReadLe32(const uint8_t *data)
{
    return ((uint32_t)data[0]) | ((uint32_t)data[1] << 8) | ((uint32_t)data[2] << 16) | ((uint32_t)data[3] << 24);
}

/* 功能：编码 HMAC 元数据的小端数值。
 * 上层：ImageHmacIsValid。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void WriteLe32(uint8_t *data, uint32_t value)
{
    data[0] = (uint8_t)value;
    data[1] = (uint8_t)(value >> 8);
    data[2] = (uint8_t)(value >> 16);
    data[3] = (uint8_t)(value >> 24);
}

/* 功能：按原 CRC32 多项式逐字节校验 Flash 镜像或 Chunk。
 * 上层：HandleFinish、RestoreResumeState、SaveResumeProgress。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint32_t Crc32Flash(uint32_t address, uint32_t length)
{
    uint32_t crc = 0xFFFFFFFFU;
    uint32_t i;
    uint8_t bit;

    for (i = 0; i < length; ++i)
    {
        crc ^= *(const uint8_t *)(address + i);
        for (bit = 0; bit < 8U; ++bit)
        {
            crc = (crc >> 1) ^ ((crc & 1U) ? 0xEDB88320U : 0U);
        }
    }
    return crc ^ 0xFFFFFFFFU;
}

/* 功能：把 Flash 明文重建为 CTR 密文并流式验证固件 HMAC。
 * 上层：HandleFinish。
 * 下层：BootAes128Ctr、BootHmac256Final、BootHmac256Init、BootHmac256Update、WriteLe32。 */
uint8_t ImageHmacIsValid(BootContext *ctx)
{
    /* 按照上位机相同的“域标识 + 元数据 + 密文字节流”计算认证值。Flash 中保存
     * 的是明文，因此再次执行 CTR 还原密文，避免申请整幅镜像大小的缓冲区。 */
    static const uint8_t domain[6] = {'C', 'A', 'N', 'F', 'W', '1'};
    Hmac256Ctx context;
    uint8_t metadata[28];
    uint8_t block[32];
    uint8_t digest[32];
    uint32_t offset;
    uint32_t count;
    uint8_t difference = 0U;
    uint8_t index;

    WriteLe32(&metadata[0], ctx->target_address);
    WriteLe32(&metadata[4], ctx->image_size);
    WriteLe32(&metadata[8], ctx->image_crc);
    memcpy(&metadata[12], ctx->image_nonce, 16U);
    BootHmac256Init(&context, BOOT_HMAC_KEY, sizeof(BOOT_HMAC_KEY));
    BootHmac256Update(&context, domain, sizeof(domain));
    BootHmac256Update(&context, metadata, sizeof(metadata));
    for (offset = 0U; offset < ctx->image_size; offset += sizeof(block))
    {
        count = ctx->image_size - offset;
        if (count > sizeof(block))
            count = sizeof(block);
        memcpy(block, (const void *)(ctx->target_address + offset), count);
        /* CTR 加解密对称：再次处理 Flash 明文即可还原上位机参与认证的原始密文。 */
        BootAes128Ctr(&ctx->aes_context, ctx->image_nonce, offset, block, count);
        BootHmac256Update(&context, block, count);
    }
    BootHmac256Final(&context, digest);
    for (index = 0U; index < sizeof(digest); ++index)
        difference |= (uint8_t)(digest[index] ^ ctx->expected_hmac[index]);
    return (difference == 0U) ? 1U : 0U;
}
