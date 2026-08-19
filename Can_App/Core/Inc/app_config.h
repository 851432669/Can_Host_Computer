#ifndef APP_CONFIG_H
#define APP_CONFIG_H

#include <stdint.h>

/* App只按Primary地址链接；Secondary仅由Bootloader用于下载、交换和回退。 */
#define APP_PRIMARY_ADDRESS   0x08008000U
#define APP_SECONDARY_ADDRESS 0x08013000U
#define APP_SLOT_SIZE         0x0000B000U
#define UPGRADE_STATE_ADDRESS 0x0801E800U
#define BOOT_IMAGE_STATE_ADDRESS 0x08007C00U
#define UPGRADE_MAGIC         0xB00710ADU

/* 暂时兼容旧Keil的APP_SLOT_A宏，APP_SLOT_B目标已不属于Swap生产构建。 */
#if defined(APP_SLOT_B)
#error "Primary/Secondary Swap requires the Primary-linked App target"
#endif
#define APP_COMPILED_SLOT     0U
#define APP_VECTOR_ADDRESS    APP_PRIMARY_ADDRESS

#define BOOT_STATE_PREFIX                    0xB500U
#define BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP 3U
#define BOOT_IMAGE_STATE_CONFIRMED_BACKUP    4U
#define BOOT_IMAGE_STATE_TESTING             7U
#define BOOT_IMAGE_STATE_MIGRATION_TESTING   9U

#endif
