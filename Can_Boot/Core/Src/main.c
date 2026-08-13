#include "main.h"
#include "boot_config.h"
#include "boot_crypto.h"
#include "boot_key.h"
#include <string.h>

/*
 * CAN Bootloader 执行流程概述：
 *   1. 读取带备份的活动槽位记录和升级请求标志。
 *   2. 有升级请求时进入升级模式；35 秒没有升级报文且活动 App 有效时，
 *      清除请求标志并返回活动 App。普通复位保留 500 ms CAN 恢复窗口。
 *   3. 接收每包 4 字节的密文，用 AES-CTR 解密后写入非活动 App 槽位。
 *   4. 依次校验 HMAC-SHA256、CRC32 和 Cortex-M3 向量表，全部通过后
 *      才切换活动槽位记录。
 *
 * Flash 写操作只允许在主循环中执行。CAN 中断只复制报文并设置事件标志，
 * 以缩短中断执行时间，同时避免 Flash 操作与接收回调产生竞争。
 */

CAN_HandleTypeDef hcan;

#define APP_A_ADDRESS      APP_SLOT_A_ADDRESS
#define APP_B_ADDRESS      APP_SLOT_B_ADDRESS
#define BOOT_RECORD_PAGE   BOOT_RECORD_ADDRESS
#define UPGRADE_REQ_PAGE   UPGRADE_STATE_ADDRESS
#define RECORD_BACKUP_PAGE BOOT_RECORD_BACKUP_ADDRESS
#define SLOT_A_MARK_1      0xA55AU
#define SLOT_A_MARK_2      0x5AA5U
#define SLOT_B_MARK_1      0x5AA5U
#define SLOT_B_MARK_2      0xA55AU
#define SLOT_STATE_BASE    0x6A50U
#define RESUME_MAGIC       0x52534D31U
/* 44 KiB / 每包 4 字节 = 11264 包。1 KiB 状态页可保存 126 条进度记录，
   因此每 128 包保存一次断点即可覆盖完整槽位。 */
#define RESUME_INTERVAL    128U
#define BOOT_RECOVERY_WINDOW_MS 500U
#define BOOT_UPDATE_IDLE_TIMEOUT_MS 35000U
#define BOOT_LED_PERIOD_MS      500U
#define BOOT_LED_ON_TIME_MS     100U

#define CAN_ID_COMMAND    0x600U
#define CAN_ID_DATA       0x601U
#define CAN_ID_RESPONSE   0x580U

#define CMD_JUMP_APP      0x01U
#define CMD_ENTER_UPDATE  0x02U
#define CMD_START         0x10U
#define CMD_DATA          0x11U
#define CMD_FINISH        0x12U
#define CMD_ABORT         0x13U
#define CMD_INFO          0x04U
#define CMD_DEVICE_INFO   0x05U
#define CMD_PROGRESS      0x14U
#define CMD_SEC_NONCE     0x15U
#define CMD_AUTH_TAG      0x16U
#define CMD_ROLLBACK      0x17U

#define STATUS_OK         0x00U
#define STATUS_BAD_CMD    0x01U
#define STATUS_BAD_STATE  0x02U
#define STATUS_BAD_SIZE   0x03U
#define STATUS_FLASH      0x04U
#define STATUS_SEQUENCE   0x05U
#define STATUS_CRC        0x06U
#define STATUS_NO_APP     0x07U
#define STATUS_AUTH       0x08U
#define STATUS_CRYPTO     0x09U

typedef void (*AppEntryType)(void);

typedef struct
{
  CAN_RxHeaderTypeDef header;
  uint8_t data[8];
} BootRxFrame;

/* 中断到主循环的报文交接，以及带频率限制的 LED 收发指示状态。 */
static volatile BootRxFrame rx_frame;
static volatile uint8_t rx_pending;
static volatile uint8_t led5_event;
static volatile uint8_t led6_event;
/* 每个置位bit对应一个需要触发LED5的CAN发送邮箱。状态查询应答不会置位。 */
static volatile uint32_t tx_led_mailboxes;
static uint32_t led5_off_at;
static uint32_t led6_off_at;
static uint32_t led5_next_at;
static uint32_t led6_next_at;
static uint32_t boot_led_off_at;
static uint32_t boot_led_next_at;
static uint32_t app_jump_at;
static uint32_t update_idle_at;
static uint8_t update_selected;
static uint8_t transfer_active;
static uint32_t image_size;
static uint32_t image_crc;
static uint32_t received_size;
static uint16_t expected_sequence;
static uint8_t active_slot;
static uint32_t target_address;
static uint8_t image_nonce[16];
static uint8_t expected_hmac[32];
static uint32_t nonce_received_mask;
static uint32_t tag_received_mask;
static Aes128Ctx aes_context;

/* 每次只擦除一个物理 1 KiB 页，返回值可直接作为 CAN 协议状态码。 */
static uint8_t ErasePage(uint32_t page)
{
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t page_error = 0U;
  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = page;
  erase.NbPages = 1U;
  HAL_FLASH_Unlock();
  if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
  { HAL_FLASH_Lock(); return STATUS_FLASH; }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static uint8_t ResumeWrite32(uint32_t address, uint32_t value)
{
  if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, (uint16_t)value) != HAL_OK) ||
      (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, (uint16_t)(value >> 16)) != HAL_OK))
    return STATUS_FLASH;
  return STATUS_OK;
}

static uint8_t ResumeWriteBytes(uint32_t address, const uint8_t *data, uint32_t length)
{
  uint32_t index;
  uint16_t value;
  for (index = 0U; index < length; index += 2U)
  {
    value = data[index];
    value |= (uint16_t)data[index + 1U] << 8;
    if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + index, value) != HAL_OK)
      return STATUS_FLASH;
  }
  return STATUS_OK;
}

static uint8_t SaveResumeHeader(void)
{
  /* 新固件身份会使旧断点全部失效。先保存元数据，复位后才能在续传前判断
   * 上位机固件与目标固件是否仍然一致。 */
  uint8_t status = ErasePage(RESUME_STATE_ADDRESS);
  if (status != STATUS_OK) return status;
  HAL_FLASH_Unlock();
  status = ResumeWrite32(RESUME_STATE_ADDRESS, RESUME_MAGIC);
  if (status == STATUS_OK) status = ResumeWrite32(RESUME_STATE_ADDRESS + 4U, image_size);
  if (status == STATUS_OK) status = ResumeWrite32(RESUME_STATE_ADDRESS + 8U, image_crc);
  if (status == STATUS_OK) status = ResumeWrite32(RESUME_STATE_ADDRESS + 12U, target_address);
  if (status == STATUS_OK) status = ResumeWriteBytes(RESUME_STATE_ADDRESS + 16U, image_nonce, 16U);
  if (status == STATUS_OK) status = ResumeWriteBytes(RESUME_STATE_ADDRESS + 32U, expected_hmac, 32U);
  HAL_FLASH_Lock();
  return status;
}

static uint8_t SaveResumeProgress(void)
{
  /* 进度记录采用只追加格式（字节数、序号、序号反码），利用反码识别掉电造成的
   * 半写入记录。 */
  uint32_t address;
  for (address = RESUME_STATE_ADDRESS + 64U;
       address < RESUME_STATE_ADDRESS + FLASH_PAGE_BYTES; address += 8U)
    if (*(const uint32_t *)address == 0xFFFFFFFFU) break;
  if (address >= RESUME_STATE_ADDRESS + FLASH_PAGE_BYTES) return STATUS_FLASH;
  HAL_FLASH_Unlock();
  if (ResumeWrite32(address, received_size) != STATUS_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 4U, expected_sequence) != HAL_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 6U, (uint16_t)~expected_sequence) != HAL_OK)
  { HAL_FLASH_Lock(); return STATUS_FLASH; }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static void RestoreResumeState(void)
{
  /* 扫描到第一个擦除态或半写入断点为止，只信任最后一条完整记录。 */
  uint32_t address;
  uint16_t seq, inv;
  if (*(const uint32_t *)RESUME_STATE_ADDRESS != RESUME_MAGIC) return;
  image_size = *(const uint32_t *)(RESUME_STATE_ADDRESS + 4U);
  image_crc = *(const uint32_t *)(RESUME_STATE_ADDRESS + 8U);
  if (*(const uint32_t *)(RESUME_STATE_ADDRESS + 12U) != target_address ||
      image_size < 8U || image_size > APP_SLOT_SIZE) return;
  memcpy(image_nonce, (const void *)(RESUME_STATE_ADDRESS + 16U), 16U);
  memcpy(expected_hmac, (const void *)(RESUME_STATE_ADDRESS + 32U), 32U);
  nonce_received_mask = 0x0000FFFFU;
  tag_received_mask = 0xFFFFFFFFU;
  received_size = 0U; expected_sequence = 0U;
  for (address = RESUME_STATE_ADDRESS + 64U;
       address < RESUME_STATE_ADDRESS + FLASH_PAGE_BYTES; address += 8U)
  {
    seq = *(const uint16_t *)(address + 4U); inv = *(const uint16_t *)(address + 6U);
    if ((uint16_t)~seq != inv) break;
    received_size = *(const uint32_t *)address; expected_sequence = seq;
  }
  transfer_active = 1U;
}

static void MX_GPIO_Init(void);
static void MX_CAN_Init(void);
void SystemClock_Config(void);

static uint32_t ReadLe32(const uint8_t *data)
{
  return ((uint32_t)data[0]) | ((uint32_t)data[1] << 8) |
         ((uint32_t)data[2] << 16) | ((uint32_t)data[3] << 24);
}

static uint32_t Crc32Flash(uint32_t address, uint32_t length)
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

static void WriteLe32(uint8_t *data, uint32_t value)
{
  data[0] = (uint8_t)value;
  data[1] = (uint8_t)(value >> 8);
  data[2] = (uint8_t)(value >> 16);
  data[3] = (uint8_t)(value >> 24);
}

static uint8_t ImageHmacIsValid(void)
{
  /* 按照上位机相同的“域标识 + 元数据 + 密文字节流”计算认证值。Flash 中保存
   * 的是明文，因此再次执行 CTR 还原密文，避免申请整幅镜像大小的缓冲区。 */
  static const uint8_t domain[6] = {'C','A','N','F','W','1'};
  Hmac256Ctx context;
  uint8_t metadata[28];
  uint8_t block[32];
  uint8_t digest[32];
  uint32_t offset;
  uint32_t count;
  uint8_t difference = 0U;
  uint8_t index;

  WriteLe32(&metadata[0], target_address);
  WriteLe32(&metadata[4], image_size);
  WriteLe32(&metadata[8], image_crc);
  memcpy(&metadata[12], image_nonce, 16U);
  BootHmac256Init(&context, BOOT_HMAC_KEY, sizeof(BOOT_HMAC_KEY));
  BootHmac256Update(&context, domain, sizeof(domain));
  BootHmac256Update(&context, metadata, sizeof(metadata));
  for (offset = 0U; offset < image_size; offset += sizeof(block))
  {
    count = image_size - offset;
    if (count > sizeof(block)) count = sizeof(block);
    memcpy(block, (const void *)(target_address + offset), count);
    /* CTR 加解密对称：再次处理 Flash 明文即可还原上位机参与认证的原始密文。 */
    BootAes128Ctr(&aes_context, image_nonce, offset, block, count);
    BootHmac256Update(&context, block, count);
  }
  BootHmac256Final(&context, digest);
  for (index = 0U; index < sizeof(digest); ++index)
    difference |= (uint8_t)(digest[index] ^ expected_hmac[index]);
  return (difference == 0U) ? 1U : 0U;
}

static uint8_t AppIsValid(uint32_t address)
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

static uint32_t AppInvalidVector(uint32_t address)
{
  uint32_t stack = *(const uint32_t *)address;
  if ((stack < 0x20000000U) || (stack > 0x20005000U) || ((stack & 3U) != 0U))
    return stack;
  return *(const uint32_t *)(address + 4U);
}

static uint8_t ReadSlotValidation(uint8_t slot, uint8_t *found)
{
  /* 回退状态页采用只追加记录：低两位依次表示“槽位”和“认证有效”。
   * 第二个半字必须是第一个半字的反码，掉电造成的半条记录不会生效。 */
  uint32_t address;
  uint8_t valid = 0U;
  *found = 0U;
  for (address = ROLLBACK_STATE_ADDRESS;
       address < ROLLBACK_STATE_ADDRESS + FLASH_PAGE_BYTES; address += 4U)
  {
    uint16_t value = *(const uint16_t *)address;
    uint16_t inverse = *(const uint16_t *)(address + 2U);
    if ((value == 0xFFFFU) && (inverse == 0xFFFFU))
      break;
    if (((value & 0xFFFCU) == SLOT_STATE_BASE) &&
        ((uint16_t)~value == inverse) &&
        (((value >> 1) & 1U) == slot))
    {
      valid = (uint8_t)(value & 1U);
      *found = 1U;
    }
  }
  return valid;
}

static uint8_t AppSlotIsBootable(uint8_t slot)
{
  uint8_t found;
  uint8_t authenticated = ReadSlotValidation(slot, &found);

  /* 新版Boot只启动有认证记录且向量表合法的镜像。首次启动的迁移函数会把
   * 当前可运行槽登记为可信，把另一槽登记为不可切换。 */
  if (!found || !authenticated)
    return 0U;
  return AppIsValid(BootSlotAddress(slot));
}

static uint8_t AppendSlotValidation(uint8_t slot, uint8_t valid)
{
  uint32_t address;
  uint16_t value = (uint16_t)(SLOT_STATE_BASE |
                              ((uint16_t)(slot & 1U) << 1) |
                              (valid ? 1U : 0U));
  uint16_t inverse = (uint16_t)~value;

  for (address = ROLLBACK_STATE_ADDRESS;
       address < ROLLBACK_STATE_ADDRESS + FLASH_PAGE_BYTES; address += 4U)
  {
    if ((*(const uint16_t *)address == 0xFFFFU) &&
        (*(const uint16_t *)(address + 2U) == 0xFFFFU))
    {
      HAL_FLASH_Unlock();
      if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, value) != HAL_OK) ||
          (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, inverse) != HAL_OK))
      {
        HAL_FLASH_Lock();
        return STATUS_FLASH;
      }
      HAL_FLASH_Lock();
      return STATUS_OK;
    }
  }

  /* 一页可保存256次状态变化。页满时宁可拒绝继续升级，也不能擦除唯一的
   * 认证历史并让失败槽重新退化为“只看向量表”的不安全状态。 */
  return STATUS_FLASH;
}

static uint8_t InitializeSlotValidation(uint8_t current_slot)
{
  /* 兼容从旧Boot升级：当前活动App结构合法时只信任当前槽，另一槽即使向量表
   * 看起来正常也必须重新完整烧录。若当前槽已经损坏，则允许结构合法的另一槽
   * 作为唯一迁移来源，避免两个槽同时被判死。 */
  uint8_t found_a, found_b;
  uint8_t valid_a = ReadSlotValidation(SLOT_A, &found_a);
  uint8_t valid_b = ReadSlotValidation(SLOT_B, &found_b);
  uint8_t preferred = SLOT_NONE;
  uint8_t status;

  (void)valid_a;
  (void)valid_b;
  if (found_a || found_b)
  {
    if (!found_a && (AppendSlotValidation(SLOT_A, 0U) != STATUS_OK))
      return STATUS_FLASH;
    if (!found_b && (AppendSlotValidation(SLOT_B, 0U) != STATUS_OK))
      return STATUS_FLASH;
    return STATUS_OK;
  }

  if (AppIsValid(BootSlotAddress(current_slot)))
    preferred = current_slot;
  else if (AppIsValid(BootSlotAddress((uint8_t)(current_slot ^ 1U))))
    preferred = (uint8_t)(current_slot ^ 1U);

  /* 先写唯一可信槽，确保两条初始化记录之间掉电时仍至少保留一个可启动App。 */
  if (preferred != SLOT_NONE)
  {
    status = AppendSlotValidation(preferred, 1U);
    if (status != STATUS_OK) return status;
    return AppendSlotValidation((uint8_t)(preferred ^ 1U), 0U);
  }
  status = AppendSlotValidation(SLOT_A, 0U);
  if (status != STATUS_OK) return status;
  return AppendSlotValidation(SLOT_B, 0U);
}

static uint32_t SlotAddress(uint8_t slot)
{
  return slot ? APP_B_ADDRESS : APP_A_ADDRESS;
}

static uint32_t ReadAppVersion(uint32_t slot_address)
{
  uint32_t address;
  for (address = slot_address; address <= slot_address + APP_SLOT_SIZE - 16U;
       address += 4U)
  {
    const uint32_t *record = (const uint32_t *)address;
    if ((record[0] == APP_VERSION_DESCRIPTOR_MAGIC) &&
        (record[2] == ~record[1]) &&
        (record[3] == APP_VERSION_DESCRIPTOR_TRAILER))
      return record[1];
  }
  return 0U;
}

static uint32_t ReadDeviceInfoPart(uint8_t part)
{
  if (part == 0U)
  {
    uint32_t flash_kb = *(const uint16_t *)STM32_FLASH_SIZE_REGISTER;
    if (flash_kb > 255U) flash_kb = 255U;
    return DEVICE_INFO_PROTOCOL_VERSION |
           (HARDWARE_VERSION_MAJOR << 8) |
           (HARDWARE_VERSION_MINOR << 16) |
           (flash_kb << 24);
  }
  if ((part >= 1U) && (part <= 3U))
    return *(const uint32_t *)(STM32_UID_BASE_ADDRESS + ((uint32_t)(part - 1U) * 4U));
  if (part == 4U)
    return ReadAppVersion(SlotAddress(active_slot));
  if (part == 5U)
    return BOOT_VERSION_CODE;
  return 0U;
}

static uint8_t ReadSlotPage(uint32_t page, uint8_t *found)
{
  /* 每条记录包含两个互补标记。只追加记录配合备份页，可保证主记录页换页期间
   * 仍能恢复之前的活动槽位。 */
  uint32_t address;
  uint8_t slot = 0U;
  *found = 0U;
  for (address = page; address < page + FLASH_PAGE_SIZE; address += 4U)
  {
    uint16_t first = *(const uint16_t *)address;
    uint16_t second = *(const uint16_t *)(address + 2U);
    if ((first == SLOT_A_MARK_1) && (second == SLOT_A_MARK_2))
    {
      slot = 0U;
      *found = 1U;
    }
    else if ((first == SLOT_B_MARK_1) && (second == SLOT_B_MARK_2))
    {
      slot = 1U;
      *found = 1U;
    }
  }
  return slot;
}

static uint8_t ReadActiveSlot(void)
{
  uint8_t found;
  uint8_t slot = ReadSlotPage(BOOT_RECORD_PAGE, &found);
  if (!found)
    slot = ReadSlotPage(RECORD_BACKUP_PAGE, &found);
  return slot;
}

static uint8_t EraseFlashPage(uint32_t page)
{
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t page_error = 0U;
  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = page;
  erase.NbPages = 1U;
  HAL_FLASH_Unlock();
  if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return STATUS_FLASH;
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static uint8_t ProgramSlotRecord(uint32_t address, uint8_t slot)
{
  uint16_t first = slot ? SLOT_B_MARK_1 : SLOT_A_MARK_1;
  uint16_t second = slot ? SLOT_B_MARK_2 : SLOT_A_MARK_2;
  HAL_FLASH_Unlock();
  if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, first) != HAL_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, second) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return STATUS_FLASH;
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static uint8_t AppendActiveSlot(uint8_t slot)
{
  /* 不能擦除唯一有效副本：先把最新槽位写入备份页，再重建主记录页，最后清除
   * 临时备份。 */
  uint32_t address;
  uint8_t status;

  for (address = BOOT_RECORD_PAGE; address < BOOT_RECORD_PAGE + FLASH_PAGE_SIZE; address += 4U)
  {
    if ((*(const uint16_t *)address == 0xFFFFU) &&
        (*(const uint16_t *)(address + 2U) == 0xFFFFU))
    {
      return ProgramSlotRecord(address, slot);
    }
  }
  /* 日志页已满：擦除 Boot 主记录页前先备份旧活动槽位；如果此时掉电，
     下次启动会从备份页恢复。 */
  status = EraseFlashPage(RECORD_BACKUP_PAGE);
  if (status == STATUS_OK)
    status = ProgramSlotRecord(RECORD_BACKUP_PAGE, active_slot);
  if (status == STATUS_OK)
    status = EraseFlashPage(BOOT_RECORD_PAGE);
  if (status == STATUS_OK)
    status = ProgramSlotRecord(BOOT_RECORD_PAGE, slot);
  if (status == STATUS_OK)
    (void)EraseFlashPage(RECORD_BACKUP_PAGE);
  return status;
}

static uint8_t UpgradeRequested(void)
{
  return (*(const uint32_t *)UPGRADE_REQ_PAGE != 0xFFFFFFFFU);
}

static uint8_t EraseUpgradeRequest(void)
{
  return EraseFlashPage(UPGRADE_REQ_PAGE);
}

static uint8_t SetUpgradeRequest(void)
{
  uint8_t status;

  if (UpgradeRequested())
    return STATUS_OK;
  status = EraseUpgradeRequest();
  if (status != STATUS_OK)
    return status;

  HAL_FLASH_Unlock();
  if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, UPGRADE_REQ_PAGE,
                        (uint16_t)UPGRADE_MAGIC) != HAL_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, UPGRADE_REQ_PAGE + 2U,
                        (uint16_t)(UPGRADE_MAGIC >> 16)) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return STATUS_FLASH;
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static void JumpToApp(uint32_t address)
{
  /* 跳转前必须关闭外设和中断。替换 MSP 后，由 App 重新配置自己的向量表、
   * 时钟和 CAN。 */
  uint32_t app_stack;
  uint32_t app_reset;
  uint32_t index;
  AppEntryType app_entry;

  if (!AppIsValid(address))
  {
    return;
  }

  app_stack = *(const uint32_t *)address;
  app_reset = *(const uint32_t *)(address + 4U);
  app_entry = (AppEntryType)app_reset;

  (void)HAL_CAN_DeactivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING |
                                               CAN_IT_TX_MAILBOX_EMPTY);
  HAL_CAN_Stop(&hcan);
  HAL_CAN_DeInit(&hcan);
  __HAL_RCC_CAN1_FORCE_RESET();
  __HAL_RCC_CAN1_RELEASE_RESET();
  HAL_DeInit();
  __disable_irq();
  SysTick->CTRL = 0U;
  SysTick->LOAD = 0U;
  SysTick->VAL = 0U;
  /* 清除 Boot 遗留的全部使能和待处理中断，防止 App 重新开中断后，在自己的
     CAN 句柄尚未初始化时立即响应旧 CAN 中断。 */
  for (index = 0U; index < 8U; ++index)
  {
    NVIC->ICER[index] = 0xFFFFFFFFU;
    NVIC->ICPR[index] = 0xFFFFFFFFU;
  }
  SCB->VTOR = address;
  __set_CONTROL(0U);
  __set_MSP(app_stack);
  __DSB();
  __ISB();
  app_entry();
}

static void SendResponse(uint8_t command, uint8_t status, uint16_t sequence, uint32_t value)
{
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[8];
  uint32_t mailbox;

  header.StdId = CAN_ID_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = 8U;
  data[0] = command;
  data[1] = status;
  data[2] = (uint8_t)sequence;
  data[3] = (uint8_t)(sequence >> 8);
  data[4] = (uint8_t)value;
  data[5] = (uint8_t)(value >> 8);
  data[6] = (uint8_t)(value >> 16);
  data[7] = (uint8_t)(value >> 24);

  /* 在关中断区间内提交邮箱并记录LED属性，避免发送完成回调早于属性写入。
   * GUI后台使用的INFO/DEVICE_INFO应答不触发LED5。 */
  {
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    if (HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox) == HAL_OK)
    {
      if ((command == CMD_INFO) || (command == CMD_DEVICE_INFO))
        tx_led_mailboxes &= ~mailbox;
      else
        tx_led_mailboxes |= mailbox;
    }
    if (primask == 0U)
      __enable_irq();
  }
}

static uint8_t EraseAppArea(void)
{
  /* 只擦除非活动目标槽位；完整镜像通过结束阶段全部校验前，当前活动 App
   * 始终保持不变。 */
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t page_error = 0U;

  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = target_address;
  erase.NbPages = APP_SLOT_SIZE / FLASH_PAGE_SIZE;
  HAL_FLASH_Unlock();
  if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return STATUS_FLASH;
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static uint8_t ProgramData(const uint8_t *data, uint8_t length)
{
  /* 每个 CAN 数据包最多携带 4 字节固件密文。AES-CTR 无需填充，并支持从任意
   * 断点偏移继续解密。 */
  uint8_t i;
  uint16_t halfword;
  uint32_t address = target_address + received_size;

  HAL_FLASH_Unlock();
  for (i = 0U; i < length; i += 2U)
  {
    halfword = data[i];
    halfword |= (uint16_t)((i + 1U < length) ? data[i + 1U] : 0xFFU) << 8;
    if (*(const uint16_t *)(address + i) == halfword)
      continue;
    if (*(const uint16_t *)(address + i) != 0xFFFFU)
    {
      HAL_FLASH_Lock();
      return STATUS_FLASH;
    }
    if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + i, halfword) != HAL_OK)
    {
      HAL_FLASH_Lock();
      return STATUS_FLASH;
    }
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static void ProcessFrame(const BootRxFrame *frame)
{
  /* 在此严格执行“安全元数据 -> START -> 顺序 DATA -> FINISH”状态机；
   * 乱序或非预期命令不会推进 Flash 写入状态。 */
  uint8_t command;
  uint8_t status;
  uint16_t sequence;
  uint8_t length;

  if ((frame->header.IDE != CAN_ID_STD) || (frame->header.RTR != CAN_RTR_DATA) ||
      (frame->header.DLC == 0U))
  {
    return;
  }

  command = frame->data[0];
  /* 仅真正参与升级的报文刷新35秒空闲计时。GUI的CMD_INFO状态轮询不能让
   * STM32永久停留在Boot模式。 */
  if (update_selected &&
      (((frame->header.StdId == CAN_ID_DATA) && (command == CMD_DATA)) ||
       ((frame->header.StdId == CAN_ID_COMMAND) &&
        ((command == CMD_PROGRESS) || (command == CMD_SEC_NONCE) ||
         (command == CMD_AUTH_TAG) || (command == CMD_START) ||
         (command == CMD_FINISH) || (command == CMD_ABORT)))))
  {
    update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
  }
  if (frame->header.StdId == CAN_ID_COMMAND)
  {
    if ((command == CMD_JUMP_APP) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
    {
      if (!AppSlotIsBootable(active_slot))
      {
        SendResponse(command, STATUS_NO_APP, 0U, 0U);
        return;
      }
      if (UpgradeRequested())
      {
        /* “不升级，运行 App”表示明确放弃已保存任务；先清除续传状态，
           再清除升级请求标志。 */
        status = ErasePage(RESUME_STATE_ADDRESS);
        if (status == STATUS_OK)
          status = EraseUpgradeRequest();
        if (status != STATUS_OK)
        {
          SendResponse(command, status, 0U, 0U);
          return;
        }
      }
      SendResponse(command, STATUS_OK, 0U, 0U);
      HAL_Delay(50U);
      /* 升级请求已经清除，可直接跳转活动App，不再复位并重复等待8秒。 */
      JumpToApp(SlotAddress(active_slot));
    }
    else if ((command == CMD_ROLLBACK) && (frame->header.DLC >= 2U) &&
             (frame->data[1] == 0xA5U))
    {
      uint8_t rollback_slot = (uint8_t)(active_slot ^ 1U);
      if (!AppSlotIsBootable(rollback_slot))
      {
        SendResponse(command, STATUS_NO_APP, rollback_slot,
                     AppInvalidVector(SlotAddress(rollback_slot)));
        return;
      }

      /* 回退表示明确放弃当前升级任务。先清除断点和升级请求，再切换活动槽；
       * 任一步失败都不会跳转到未经验证的镜像。 */
      status = ErasePage(RESUME_STATE_ADDRESS);
      if ((status == STATUS_OK) && UpgradeRequested())
        status = EraseUpgradeRequest();
      if (status == STATUS_OK)
        status = AppendActiveSlot(rollback_slot);
      if (status != STATUS_OK)
      {
        SendResponse(command, status, rollback_slot, 0U);
        return;
      }

      active_slot = rollback_slot;
      update_selected = 0U;
      transfer_active = 0U;
      update_idle_at = 0U;
      SendResponse(command, STATUS_OK, active_slot, SlotAddress(active_slot));
      HAL_Delay(50U);
      JumpToApp(SlotAddress(active_slot));
    }
    else if ((command == CMD_ENTER_UPDATE) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
    {
      status = SetUpgradeRequest();
      if (status == STATUS_OK)
      {
        update_selected = 1U;
        target_address = SlotAddress((uint8_t)(active_slot ^ 1U));
        update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
        boot_led_off_at = 0U;
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
      }
      SendResponse(command, status, 0U, 0U);
    }
    else if (command == CMD_INFO)
    {
      SendResponse(command, STATUS_OK, active_slot, target_address);
    }
    else if ((command == CMD_DEVICE_INFO) && (frame->header.DLC >= 2U))
    {
      uint8_t part = frame->data[1];
      SendResponse(command, (part <= 5U) ? STATUS_OK : STATUS_BAD_SIZE,
                   part, ReadDeviceInfoPart(part));
    }
    else if (command == CMD_PROGRESS)
    {
      SendResponse(command, transfer_active ? STATUS_OK : STATUS_BAD_STATE,
                   expected_sequence, received_size);
    }
    else if ((command == CMD_SEC_NONCE) || (command == CMD_AUTH_TAG))
    {
      uint8_t offset;
      uint8_t count;
      uint8_t limit = (command == CMD_SEC_NONCE) ? 16U : 32U;
      uint8_t *destination = (command == CMD_SEC_NONCE) ? image_nonce : expected_hmac;
      uint32_t *mask = (command == CMD_SEC_NONCE) ? &nonce_received_mask : &tag_received_mask;
      uint8_t index;
      if (!update_selected || frame->header.DLC < 3U)
      {
        SendResponse(command, STATUS_BAD_STATE, 0U, 0U);
      }
      else
      {
        offset = frame->data[1];
        count = (uint8_t)frame->header.DLC - 2U;
        if ((uint32_t)offset + count > limit)
        {
          SendResponse(command, STATUS_BAD_SIZE, offset, count);
        }
        else
        {
          if (transfer_active &&
              (memcmp(&destination[offset], &frame->data[2], count) != 0))
          {
            SendResponse(command, STATUS_CRYPTO, offset, 0U);
            return;
          }
          for (index = 0U; index < count; ++index)
          {
            destination[offset + index] = frame->data[2U + index];
            *mask |= (uint32_t)1U << (offset + index);
          }
          SendResponse(command, STATUS_OK, offset, *mask);
        }
      }
    }
    else if ((command == CMD_START) && (frame->header.DLC == 7U))
    {
      uint32_t requested_size = (uint32_t)frame->data[1] | ((uint32_t)frame->data[2] << 8);
      uint32_t requested_crc = ReadLe32(&frame->data[3]);
      if (!update_selected)
      {
        SendResponse(command, STATUS_BAD_STATE, 0U, 0U);
      }
      else if ((requested_size < 8U) || (requested_size > APP_SLOT_SIZE))
      {
        SendResponse(command, STATUS_BAD_SIZE, 0U, requested_size);
      }
      else if ((nonce_received_mask != 0x0000FFFFU) ||
               (tag_received_mask != 0xFFFFFFFFU))
      {
        SendResponse(command, STATUS_CRYPTO, 0U, nonce_received_mask);
      }
      else if (transfer_active && (requested_size == image_size) &&
               (requested_crc == image_crc))
      {
        /* 重连后的上位机发送的是同一固件：保留 Flash 内容，并返回下一包序号
           和已经提交的字节数。 */
        SendResponse(command, STATUS_OK, expected_sequence, received_size);
      }
      else
      {
        image_size = requested_size;
        image_crc = requested_crc;
        /* 擦除非活动槽之前先持久化“未认证”。即使写完向量表后断电，
         * App切换也不会把半成品误认为可启动镜像。 */
        status = AppendSlotValidation((uint8_t)(active_slot ^ 1U), 0U);
        if (status == STATUS_OK)
          status = EraseAppArea();
        received_size = 0U;
        expected_sequence = 0U;
        if (status == STATUS_OK)
          status = SaveResumeHeader();
        transfer_active = (status == STATUS_OK);
        SendResponse(command, status, 0U, received_size);
      }
    }
    else if (command == CMD_FINISH)
    {
      if (!transfer_active || (received_size != image_size))
      {
        SendResponse(command, STATUS_BAD_STATE, expected_sequence, received_size);
      }
      else if (!ImageHmacIsValid())
      {
        transfer_active = 0U;
        SendResponse(command, STATUS_AUTH, expected_sequence, 0U);
      }
      else if (Crc32Flash(target_address, image_size) != image_crc)
      {
        transfer_active = 0U;
        SendResponse(command, STATUS_CRC, expected_sequence, Crc32Flash(target_address, image_size));
      }
      else if (!AppIsValid(target_address))
      {
        transfer_active = 0U;
        SendResponse(command, STATUS_NO_APP, expected_sequence, AppInvalidVector(target_address));
      }
      else
      {
        /* 只有HMAC、CRC和向量表全部通过后才恢复目标槽的认证状态。 */
        status = AppendSlotValidation((uint8_t)(active_slot ^ 1U), 1U);
        if (status == STATUS_OK)
          status = AppendActiveSlot((uint8_t)(active_slot ^ 1U));
        if (status != STATUS_OK)
        {
          SendResponse(command, status, expected_sequence, 0U);
        }
        else
        {
          active_slot ^= 1U;
          status = EraseUpgradeRequest();
          if (status != STATUS_OK)
          {
            SendResponse(command, status, expected_sequence, 0U);
            return;
          }
          transfer_active = 0U;
          update_selected = 0U;
          (void)ErasePage(RESUME_STATE_ADDRESS);
          SendResponse(command, STATUS_OK, expected_sequence, image_crc);
          HAL_Delay(50U);
          JumpToApp(SlotAddress(active_slot));
        }
      }
    }
    else if (command == CMD_ABORT)
    {
      transfer_active = 0U;
      nonce_received_mask = 0U;
      tag_received_mask = 0U;
      (void)ErasePage(RESUME_STATE_ADDRESS);
      SendResponse(command, STATUS_OK, expected_sequence, received_size);
    }
    else
    {
      SendResponse(command, STATUS_BAD_CMD, 0U, 0U);
    }
  }
  else if ((frame->header.StdId == CAN_ID_DATA) && (command == CMD_DATA))
  {
    if (frame->header.DLC < 4U)
    {
      SendResponse(command, STATUS_BAD_SIZE, expected_sequence, received_size);
      return;
    }
    sequence = (uint16_t)frame->data[1] | ((uint16_t)frame->data[2] << 8);
    length = frame->data[3];
    if (!transfer_active)
      status = STATUS_BAD_STATE;
    else if ((expected_sequence != 0U) && (sequence == (uint16_t)(expected_sequence - 1U)))
    {
      /* 上一个应答可能丢失：对重复数据包再次应答，但不重复写入 Flash 半字。 */
      status = STATUS_OK;
    }
    else if (sequence != expected_sequence)
      status = STATUS_SEQUENCE;
    else if ((length == 0U) || (length > 4U) || (frame->header.DLC != (uint32_t)(4U + length)) ||
             (received_size + length > image_size))
      status = STATUS_BAD_SIZE;
    else
    {
      uint8_t plaintext[4];
      memcpy(plaintext, &frame->data[4], length);
      BootAes128Ctr(&aes_context, image_nonce, received_size, plaintext, length);
      status = ProgramData(plaintext, length);
      if ((status == STATUS_OK) && (sequence == expected_sequence))
      {
        received_size += length;
        ++expected_sequence;
        if (((expected_sequence % RESUME_INTERVAL) == 0U) || (received_size == image_size))
          status = SaveResumeProgress();
      }
    }
    SendResponse(command, status, sequence, received_size);
  }
}

int main(void)
{
  BootRxFrame frame;

  HAL_Init();
  SystemClock_Config();
  BootAes128Init(&aes_context, BOOT_AES128_KEY);
  MX_GPIO_Init();
  MX_CAN_Init();
  if (HAL_CAN_Start(&hcan) != HAL_OK)
    Error_Handler();
  if (HAL_CAN_ActivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING |
                                          CAN_IT_TX_MAILBOX_EMPTY) != HAL_OK)
    Error_Handler();

  active_slot = ReadActiveSlot();
  (void)InitializeSlotValidation(active_slot);
  if (!AppSlotIsBootable(active_slot) && AppSlotIsBootable((uint8_t)(active_slot ^ 1U)))
  {
    active_slot ^= 1U;
    (void)AppendActiveSlot(active_slot);
  }
  target_address = SlotAddress((uint8_t)(active_slot ^ 1U));
  if (UpgradeRequested())
    RestoreResumeState();

  if (UpgradeRequested())
  {
    update_selected = 1U;
    update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
  }
  else if (AppSlotIsBootable(active_slot))
  {
    /* 普通上电/复位后保留 500 ms CAN 恢复窗口，既可安装首个支持升级标志的
       App，也能在旧 App 仍存在时返回 Boot；存在待处理升级标志时不会启动此超时。 */
    app_jump_at = HAL_GetTick() + BOOT_RECOVERY_WINDOW_MS;
  }

  while (1)
  {
    if (rx_pending)
    {
      __disable_irq();
      frame = rx_frame;
      rx_pending = 0U;
      __enable_irq();
      ProcessFrame(&frame);
    }
    if ((app_jump_at != 0U) && !update_selected &&
        ((int32_t)(HAL_GetTick() - app_jump_at) >= 0))
    {
      app_jump_at = 0U;
      JumpToApp(SlotAddress(active_slot));
    }
    if (update_selected && (update_idle_at != 0U) &&
        AppSlotIsBootable(active_slot) &&
        ((int32_t)(HAL_GetTick() - update_idle_at) >= 0))
    {
      /* 活动槽从未在升级过程中擦除，因此超时后可安全返回旧App。只清除升级
       * 请求，保留RESUME_STATE断点；下次App再次请求升级时仍可继续传输。 */
      if (EraseUpgradeRequest() == STATUS_OK)
      {
        update_selected = 0U;
        update_idle_at = 0U;
        JumpToApp(SlotAddress(active_slot));
      }
      else
      {
        /* Flash偶发失败时延后重试，避免主循环连续执行擦除。 */
        update_idle_at = HAL_GetTick() + BOOT_UPDATE_IDLE_TIMEOUT_MS;
      }
    }
    /* 上位机作出选择前，LED7 每 500 ms 点亮 100 ms；选定升级模式后 LED7 常亮。 */
    if (!update_selected && (boot_led_off_at == 0U) &&
        ((int32_t)(HAL_GetTick() - boot_led_next_at) >= 0))
    {
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
      boot_led_off_at = HAL_GetTick() + BOOT_LED_ON_TIME_MS;
      boot_led_next_at = HAL_GetTick() + BOOT_LED_PERIOD_MS;
    }
    if (!update_selected && (boot_led_off_at != 0U) &&
        ((int32_t)(HAL_GetTick() - boot_led_off_at) >= 0))
    {
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_SET);
      boot_led_off_at = 0U;
    }
    if (led5_event && ((int32_t)(HAL_GetTick() - led5_next_at) >= 0))
    {
      led5_event = 0U;
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_8, GPIO_PIN_RESET);
      led5_off_at = HAL_GetTick() + 100U;
      led5_next_at = HAL_GetTick() + 500U;
    }
    if ((led5_off_at != 0U) && ((int32_t)(HAL_GetTick() - led5_off_at) >= 0))
    {
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_8, GPIO_PIN_SET);
      led5_off_at = 0U;
    }
    if (led6_event && ((int32_t)(HAL_GetTick() - led6_next_at) >= 0))
    {
      led6_event = 0U;
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET);
      led6_off_at = HAL_GetTick() + 100U;
      led6_next_at = HAL_GetTick() + 500U;
    }
    if ((led6_off_at != 0U) && ((int32_t)(HAL_GetTick() - led6_off_at) >= 0))
    {
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);
      led6_off_at = 0U;
    }
  }
}

void SystemClock_Config(void)
{
  RCC_OscInitTypeDef osc = {0};
  RCC_ClkInitTypeDef clk = {0};
  osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  osc.HSIState = RCC_HSI_ON;
  osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  osc.PLL.PLLState = RCC_PLL_NONE;
  if (HAL_RCC_OscConfig(&osc) != HAL_OK)
    Error_Handler();
  clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
  clk.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
  clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
  clk.APB1CLKDivider = RCC_HCLK_DIV1;
  clk.APB2CLKDivider = RCC_HCLK_DIV1;
  if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_0) != HAL_OK)
    Error_Handler();
}

static void MX_CAN_Init(void)
{
  CAN_FilterTypeDef filter = {0};
  hcan.Instance = CAN1;
  hcan.Init.Prescaler = 4;
  hcan.Init.Mode = CAN_MODE_NORMAL;
  hcan.Init.SyncJumpWidth = CAN_SJW_1TQ;
  hcan.Init.TimeSeg1 = CAN_BS1_13TQ;
  hcan.Init.TimeSeg2 = CAN_BS2_2TQ;
  hcan.Init.TimeTriggeredMode = DISABLE;
  hcan.Init.AutoBusOff = ENABLE;
  hcan.Init.AutoWakeUp = DISABLE;
  hcan.Init.AutoRetransmission = ENABLE;
  hcan.Init.ReceiveFifoLocked = DISABLE;
  hcan.Init.TransmitFifoPriority = DISABLE;
  if (HAL_CAN_Init(&hcan) != HAL_OK)
    Error_Handler();
  filter.FilterBank = 0;
  filter.FilterMode = CAN_FILTERMODE_IDMASK;
  filter.FilterScale = CAN_FILTERSCALE_32BIT;
  filter.FilterFIFOAssignment = CAN_FILTER_FIFO0;
  filter.FilterActivation = CAN_FILTER_ENABLE;
  filter.SlaveStartFilterBank = 14;
  if (HAL_CAN_ConfigFilter(&hcan, &filter) != HAL_OK)
    Error_Handler();
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef gpio = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  gpio.Pin = GPIO_PIN_4 | GPIO_PIN_5 | GPIO_PIN_8 | GPIO_PIN_9;
  gpio.Mode = GPIO_MODE_OUTPUT_PP;
  gpio.Pull = GPIO_NOPULL;
  gpio.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOA, &gpio);
  /* LED5、LED6、LED7 为低电平点亮，LED14 为高电平点亮。 */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5 | GPIO_PIN_8, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_RESET); /* 熄灭 LED14 */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_SET);   /* 先熄灭 LED7，等待闪烁由主循环控制 */
}

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle)
{
  CAN_RxHeaderTypeDef header;
  uint8_t data[8];
  uint8_t i;
  if (HAL_CAN_GetRxMessage(handle, CAN_RX_FIFO0, &header, data) == HAL_OK)
  {
    if (!rx_pending)
    {
      rx_frame.header = header;
      for (i = 0U; i < 8U; ++i)
        rx_frame.data[i] = data[i];
      rx_pending = 1U;
    }
    /* GUI周期发送的模式/设备信息查询不触发LED6，其余CAN报文保持原指示。 */
    if (!((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
          (header.StdId == CAN_ID_COMMAND) && (header.DLC >= 1U) &&
          ((data[0] == CMD_INFO) || (data[0] == CMD_DEVICE_INFO))))
      led6_event = 1U;
  }
}

void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *handle)
{
  (void)handle;
  if ((tx_led_mailboxes & CAN_TX_MAILBOX0) != 0U)
  {
    tx_led_mailboxes &= ~CAN_TX_MAILBOX0;
    led5_event = 1U;
  }
}

void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *handle)
{
  (void)handle;
  if ((tx_led_mailboxes & CAN_TX_MAILBOX1) != 0U)
  {
    tx_led_mailboxes &= ~CAN_TX_MAILBOX1;
    led5_event = 1U;
  }
}

void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *handle)
{
  (void)handle;
  if ((tx_led_mailboxes & CAN_TX_MAILBOX2) != 0U)
  {
    tx_led_mailboxes &= ~CAN_TX_MAILBOX2;
    led5_event = 1U;
  }
}

void Error_Handler(void)
{
  __disable_irq();
  while (1) { }
}

#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line)
{
  (void)file;
  (void)line;
}
#endif
