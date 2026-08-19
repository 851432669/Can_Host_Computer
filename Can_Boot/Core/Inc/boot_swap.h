#ifndef BOOT_SWAP_H
#define BOOT_SWAP_H

#include <stdint.h>

/*
 * Primary/Secondary Swap 持久化状态。
 *
 * 状态记录采用“值 + 反码”的只追加格式。App 只需要认识 TESTING 和
 * MIGRATION_TESTING，并在自检通过后写入相应的 CONFIRMED 状态；页面交换、
 * 日志恢复和擦除操作全部由 Bootloader 负责。
 */
#define BOOT_IMAGE_STATE_EMPTY                0U
#define BOOT_IMAGE_STATE_LEGACY_A             1U
#define BOOT_IMAGE_STATE_LEGACY_B             2U
#define BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP  3U
#define BOOT_IMAGE_STATE_CONFIRMED_BACKUP     4U
#define BOOT_IMAGE_STATE_PENDING              5U
#define BOOT_IMAGE_STATE_SWAPPING             6U
#define BOOT_IMAGE_STATE_TESTING              7U
#define BOOT_IMAGE_STATE_REVERTING            8U
#define BOOT_IMAGE_STATE_MIGRATION_TESTING    9U

#define BOOT_SWAP_OK                          0U
#define BOOT_SWAP_FLASH_ERROR                 4U

uint8_t BootSwapStateIsInitialized(void);
uint8_t BootSwapReadState(void);
uint8_t BootSwapInitialize(uint8_t legacy_active_slot,
                           uint8_t primary_valid,
                           uint8_t legacy_secondary_valid);
uint8_t BootSwapNormalizeState(void);
uint8_t BootSwapAppendState(uint8_t state);
uint8_t BootSwapRun(uint8_t reverting);
uint8_t BootSwapClearJournal(void);

#endif /* BOOT_SWAP_H */
