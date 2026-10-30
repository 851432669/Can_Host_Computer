#include "boot_vectors.h"
#include "string.h"

/* 链接地址与向量表启动合法性 */

/* 功能：检查运行位置的 MSP 范围、对齐及 Thumb 复位入口。
 * 上层：BootRuntimeStart、CurrentAppIsBootable、JumpToApp。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t AppIsValid(uint32_t address)
{
    /* 此处只判断结构上是否可启动，不判断固件真实性；新槽位激活前还必须通过
     * HMAC 和 CRC 校验。 */
    uint32_t stack = *(const uint32_t *)address;
    uint32_t reset = *(const uint32_t *)(address + 4U);
    uint32_t reset_address = reset & ~1U;

    /* STM32F103CBT6 SRAM 范围为 0x20000000..0x20004FFF。MSP 可以合法指向
       RAM 末尾后一地址 0x20005000，但必须按字对齐。 */
    if ((stack < 0x20000000U) || (stack > 0x20005000U) || ((stack & 3U) != 0U))
        return 0U;
    if ((reset & 1U) == 0U)
        return 0U;
    if ((reset_address < address) || (reset_address >= address + APP_SLOT_SIZE))
        return 0U;
    return 1U;
}

/* 功能：返回无效栈顶或复位入口，供上位机定位向量表错误。
 * 上层：HandleFinish、HandleRollback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint32_t AppInvalidVector(uint32_t address)
{
    uint32_t stack = *(const uint32_t *)address;
    if ((stack < 0x20000000U) || (stack > 0x20005000U) || ((stack & 3U) != 0U))
        return stack;
    return *(const uint32_t *)(address + 4U);
}

/* 功能：按 Primary 链接地址检查 Secondary 内暂存的向量表。
 * 上层：HandleFinish、HandleRollback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint8_t PrimaryLinkedImageIsValid(uint32_t storage_address)
{
    /* Secondary中的镜像按Primary地址链接，因此不能用“复位入口位于存储区”判断。
     * 交换完成后它会位于Primary，复位入口必须落入Primary范围。 */
    uint32_t stack = *(const uint32_t *)storage_address;
    uint32_t reset = *(const uint32_t *)(storage_address + 4U);
    uint32_t reset_address = reset & ~1U;
    if ((stack < 0x20000000U) || (stack > 0x20005000U) || ((stack & 3U) != 0U))
        return 0U;
    if ((reset & 1U) == 0U)
        return 0U;
    return ((reset_address >= APP_PRIMARY_ADDRESS) && (reset_address < APP_PRIMARY_ADDRESS + APP_SLOT_SIZE)) ? 1U : 0U;
}

/* 功能：区分旧 B 迁移路径与固定 Primary 的正常运行路径。
 * 上层：BootRuntimeTick、CurrentAppIsBootable、HandleJumpApp、ReadDeviceInfoPart。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
uint32_t CurrentAppAddress(BootContext *ctx)
{
    /* 仅首次迁移阶段允许继续运行按旧B地址链接的固件。确认新固件后，运行地址
     * 永远固定为Primary。 */
    return (ctx->image_state == BOOT_IMAGE_STATE_LEGACY_B) ? APP_SECONDARY_ADDRESS : APP_PRIMARY_ADDRESS;
}

/* 功能：同时检查生命周期状态及运行镜像结构合法性。
 * 上层：BootRuntimeStart、BootRuntimeTick、HandleJumpApp。
 * 下层：AppIsValid、CurrentAppAddress。 */
uint8_t CurrentAppIsBootable(BootContext *ctx)
{
    uint32_t address = CurrentAppAddress(ctx);
    if ((ctx->image_state == BOOT_IMAGE_STATE_EMPTY) || (ctx->image_state == BOOT_IMAGE_STATE_PENDING) ||
        (ctx->image_state == BOOT_IMAGE_STATE_SWAPPING) || (ctx->image_state == BOOT_IMAGE_STATE_REVERTING))
        return 0U;
    return AppIsValid(address);
}
