#ifndef BOOT_CONFIG_H
#define BOOT_CONFIG_H

#include <stdint.h>

/* STM32F103CBT6, 128 KiB Flash, 1 KiB erase pages. */
#define BOOT_CODE_ADDRESS          0x08000000U
#define BOOT_CODE_SIZE             0x00007C00U
#define BOOT_RECORD_ADDRESS        0x08007C00U

#define APP_SLOT_A_ADDRESS         0x08008000U
#define APP_SLOT_B_ADDRESS         0x08013000U
#define APP_SLOT_SIZE              0x0000B000U

#define SECURITY_PRIMARY_ADDRESS   0x0801E000U
#define SECURITY_BACKUP_ADDRESS    0x0801E400U
#define UPGRADE_STATE_ADDRESS      0x0801E800U
#define RESUME_STATE_ADDRESS       0x0801EC00U
#define BOOT_RECORD_BACKUP_ADDRESS 0x0801F000U
#define ROLLBACK_STATE_ADDRESS     0x0801F400U
#define SYSTEM_PARAM_ADDRESS       0x0801F800U
#define RESERVED_PAGE_ADDRESS      0x0801FC00U

#define FLASH_PAGE_BYTES           0x400U
#define UPGRADE_MAGIC              0xB00710ADU
#define UPGRADE_IN_PROGRESS        0xA55AU

#define SLOT_A                     0U
#define SLOT_B                     1U
#define SLOT_NONE                  0xFFU

static inline uint32_t BootSlotAddress(uint8_t slot)
{
  return (slot == SLOT_B) ? APP_SLOT_B_ADDRESS : APP_SLOT_A_ADDRESS;
}

#endif
