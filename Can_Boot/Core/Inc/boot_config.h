#ifndef BOOT_CONFIG_H
#define BOOT_CONFIG_H

#include <stdint.h>
#include "boot_version_generated.h"

/*
 * STM32F103CBT6 Flash 分区（总容量 128 KiB，擦除页大小 1 KiB）。
 *
 * 0x08000000..0x08007BFF  Boot 可执行代码（31 KiB）
 * 0x08007C00..0x08007FFF  A/B 主启动记录页（1 KiB）
 * 0x08008000..0x08012FFF  App A（44 KiB）
 * 0x08013000..0x0801DFFF  App B（44 KiB）
 * 0x0801E000..0x0801FFFF  安全、断点续传及系统记录区（8 KiB）
 *
 * 这些地址必须与 Keil Target 的 IROM 配置及 CanPython/main.py 保持一致。
 * 只修改其中一处会导致向量表校验或 A/B 固件选择失败。
 */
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

/* 写入 Flash 的标志值特意避开全零和擦除态，防止半字写入中断后被误认为
 * 一条完整有效的升级请求。 */
#define FLASH_PAGE_BYTES           0x400U
#define UPGRADE_MAGIC              0xB00710ADU
#define UPGRADE_IN_PROGRESS        0xA55AU

#define DEVICE_INFO_PROTOCOL_VERSION 1U
#define HARDWARE_VERSION_MAJOR        1U
#define HARDWARE_VERSION_MINOR        0U
#define STM32_FLASH_SIZE_REGISTER     0x1FFFF7E0U
#define STM32_UID_BASE_ADDRESS        0x1FFFF7E8U
#define APP_VERSION_DESCRIPTOR_MAGIC   0x31565041U
#define APP_VERSION_DESCRIPTOR_TRAILER 0xC35AA53CU

#define SLOT_A                     0U
#define SLOT_B                     1U
#define SLOT_NONE                  0xFFU

static inline uint32_t BootSlotAddress(uint8_t slot)
{
  /* 非 B 值默认返回 A；来自外部报文的槽位值必须在调用本函数前完成校验。 */
  return (slot == SLOT_B) ? APP_SLOT_B_ADDRESS : APP_SLOT_A_ADDRESS;
}

#endif
