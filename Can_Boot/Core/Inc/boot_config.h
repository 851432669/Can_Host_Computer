#ifndef BOOT_CONFIG_H
#define BOOT_CONFIG_H

#include <stdint.h>

/*
 * STM32F103CBT6 Flash 分区（总容量 128 KiB，擦除页大小 1 KiB）。
 *
 * 0x08000000..0x08007BFF  Boot 可执行代码（31 KiB）
 * 0x08007C00..0x08007FFF  Primary/Secondary 镜像状态页（1 KiB）
 * 0x08008000..0x08012FFF  Primary：唯一 App 运行地址（44 KiB）
 * 0x08013000..0x0801DFFF  Secondary：新固件及回退固件暂存区（44 KiB）
 * 0x0801E000..0x0801FFFF  安全、断点续传及系统记录区（8 KiB）
 *
 * 这些地址必须与Keil Primary Target和上位机protocol.py保持一致。
 * 只修改其中一处会导致向量表校验或Secondary下载地址错误。
 */
#define BOOT_CODE_ADDRESS          0x08000000U
#define BOOT_CODE_SIZE             0x00007C00U
#define BOOT_RECORD_ADDRESS        0x08007C00U

#define APP_PRIMARY_ADDRESS        0x08008000U
#define APP_SECONDARY_ADDRESS      0x08013000U
#define APP_SLOT_SIZE              0x0000B000U

/* 旧名称只用于首次从双Target A/B布局迁移，新增代码必须使用Primary/Secondary。 */
#define APP_SLOT_A_ADDRESS         APP_PRIMARY_ADDRESS
#define APP_SLOT_B_ADDRESS         APP_SECONDARY_ADDRESS

#define SECURITY_PRIMARY_ADDRESS   0x0801E000U /* 安全参数主页面 */
#define SECURITY_BACKUP_ADDRESS    0x0801E400U /* 安全参数备份页 */
#define UPGRADE_STATE_ADDRESS      0x0801E800U /* App请求进入Boot的标志页 */
#define RESUME_STATE_ADDRESS       0x0801EC00U /* 1 KiB Chunk下载断点 */
#define BOOT_RECORD_BACKUP_ADDRESS 0x0801F000U /* 镜像状态页压缩备份 */
#define ROLLBACK_STATE_ADDRESS     0x0801F400U /* Swap Page+Step日志 */
#define SYSTEM_PARAM_ADDRESS       0x0801F800U /* 系统参数与后续扩展 */
#define RESERVED_PAGE_ADDRESS      0x0801FC00U /* Swap Scratch临时页 */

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

/* 功能：仅把旧槽号换算为迁移读取地址，不决定新版下载目的区。
 * 上层：旧布局迁移辅助逻辑；下层：分区常量，无硬件写入。 */
static inline uint32_t BootSlotAddress(uint8_t slot)
{
  /* 仅供读取旧A/B固件的首次迁移辅助逻辑使用。 */
  return (slot == SLOT_B) ? APP_SLOT_B_ADDRESS : APP_SLOT_A_ADDRESS;
}

#endif
