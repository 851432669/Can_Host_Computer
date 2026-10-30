#ifndef BOOT_TYPES_H
#define BOOT_TYPES_H

#include "boot_config.h"
#include "boot_crypto.h"
#include "boot_swap.h"
#include "main.h"

/* 协议常量保持原值，Local 与 Cloud 共用同一 STM32 协议。 */
#define APP_A_ADDRESS APP_SLOT_A_ADDRESS
#define APP_B_ADDRESS APP_SLOT_B_ADDRESS
#define BOOT_RECORD_PAGE BOOT_RECORD_ADDRESS
#define UPGRADE_REQ_PAGE UPGRADE_STATE_ADDRESS
#define RECORD_BACKUP_PAGE BOOT_RECORD_BACKUP_ADDRESS
#define SLOT_A_MARK_1 0xA55AU
#define SLOT_A_MARK_2 0x5AA5U
#define SLOT_B_MARK_1 0x5AA5U
#define SLOT_B_MARK_2 0xA55AU
#define SLOT_STATE_BASE 0x6A50U
#define RESUME_MAGIC 0x52534D31U
/* 每个包4字节，256包正好组成1 KiB下载Chunk。只有完整Chunk才写断点记录。 */
#define RESUME_INTERVAL (FLASH_PAGE_BYTES / 4U)
#define BOOT_RECOVERY_WINDOW_MS 500U
#define BOOT_UPDATE_IDLE_TIMEOUT_MS 35000U
#define BOOT_LED_PERIOD_MS 500U
#define BOOT_LED_ON_TIME_MS 100U

#define CAN_ID_COMMAND 0x600U
#define CAN_ID_DATA 0x601U
#define CAN_ID_RESPONSE 0x580U
/* App诊断在模式切换竞态中抵达Boot时静默忽略，不占升级接收邮箱。 */
#define CAN_ID_APP_QUERY 0x602U
#define CMD_APP_DIAGNOSTIC 0x06U
#define CMD_APP_DIAGNOSTIC_ACTION 0x07U

#define CMD_JUMP_APP 0x01U
#define CMD_ENTER_UPDATE 0x02U
#define CMD_START 0x10U
#define CMD_DATA 0x11U
#define CMD_FINISH 0x12U
#define CMD_ABORT 0x13U
#define CMD_INFO 0x04U
#define CMD_DEVICE_INFO 0x05U
#define CMD_PROGRESS 0x14U
#define CMD_SEC_NONCE 0x15U
#define CMD_AUTH_TAG 0x16U
#define CMD_ROLLBACK 0x17U
#define INFO_SWAP_STATE_FLAG 0x0100U

#define STATUS_OK 0x00U
#define STATUS_BAD_CMD 0x01U
#define STATUS_BAD_STATE 0x02U
#define STATUS_BAD_SIZE 0x03U
#define STATUS_FLASH 0x04U
#define STATUS_SEQUENCE 0x05U
#define STATUS_CRC 0x06U
#define STATUS_NO_APP 0x07U
#define STATUS_AUTH 0x08U
#define STATUS_CRYPTO 0x09U

typedef void (*AppEntryType)(void);
typedef struct
{
    CAN_RxHeaderTypeDef header;
    uint8_t data[8];
} BootRxFrame;

/* 主循环拥有的升级会话；显式传给业务模块，禁止模块间共享散落的全局变量。
 * 中断邮箱及 LED 事件由 Communication/Indicators 分别私有持有。 */
typedef struct
{
    uint32_t app_jump_at;
    uint32_t update_idle_at;
    uint8_t update_selected;
    uint8_t transfer_active;
    uint32_t image_size;
    uint32_t image_crc;
    uint32_t received_size;
    uint16_t expected_sequence;
    uint8_t active_slot;
    uint8_t image_state;
    uint32_t target_address;
    uint8_t image_nonce[16];
    uint8_t expected_hmac[32];
    uint32_t nonce_received_mask;
    uint32_t tag_received_mask;
    Aes128Ctx aes_context;

} BootContext;

extern CAN_HandleTypeDef hcan;

#endif
