#include "main.h"
#include "boot_config.h"
#include "boot_crypto.h"
#include "boot_key.h"
#include <string.h>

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
#define RESUME_MAGIC       0x52534D31U
/* 44 KiB / 4-byte packets = 11264 packets.  A 1 KiB state page has room
   for 126 progress records, so 128 packets/checkpoint covers a full slot. */
#define RESUME_INTERVAL    128U
#define BOOT_RECOVERY_WINDOW_MS 8000U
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

static volatile BootRxFrame rx_frame;
static volatile uint8_t rx_pending;
static volatile uint8_t led5_event;
static volatile uint8_t led6_event;
static uint32_t led5_off_at;
static uint32_t led6_off_at;
static uint32_t led5_next_at;
static uint32_t led6_next_at;
static uint32_t boot_led_off_at;
static uint32_t boot_led_next_at;
static uint32_t app_jump_at;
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
    /* CTR is symmetric: encrypt the stored plaintext again to reconstruct
       the exact ciphertext authenticated by the host. */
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
  uint32_t stack = *(const uint32_t *)address;
  uint32_t reset = *(const uint32_t *)(address + 4U);
  uint32_t reset_address = reset & ~1U;

  /* STM32F103C8T6 SRAM: 0x20000000..0x20004FFF.  MSP may legally point
     one byte past the RAM end (0x20005000) and must be word aligned. */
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
  /* Journal full: back up the old active slot before erasing the dedicated
     Boot record page.  Startup falls back to this page if power is lost. */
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
  /* Remove every enabled/pending interrupt left by Boot.  Otherwise App can
     service a stale CAN IRQ immediately after __enable_irq(), before its own
     CAN handle has been initialized. */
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

  (void)HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox);
}

static uint8_t EraseAppArea(void)
{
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
  uint8_t command;
  uint8_t status;
  uint16_t sequence;
  uint8_t length;
  uint8_t reset_before_jump = 0U;

  if ((frame->header.IDE != CAN_ID_STD) || (frame->header.RTR != CAN_RTR_DATA) ||
      (frame->header.DLC == 0U))
  {
    return;
  }

  command = frame->data[0];
  if (frame->header.StdId == CAN_ID_COMMAND)
  {
    if ((command == CMD_JUMP_APP) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
    {
      if (!AppIsValid(SlotAddress(active_slot)))
      {
        SendResponse(command, STATUS_NO_APP, 0U, 0U);
        return;
      }
      if (UpgradeRequested())
      {
        /* "Run App without upgrading" explicitly abandons any saved
           transfer.  Clear resume state before clearing the request flag. */
        status = ErasePage(RESUME_STATE_ADDRESS);
        if (status == STATUS_OK)
          status = EraseUpgradeRequest();
        if (status != STATUS_OK)
        {
          SendResponse(command, status, 0U, 0U);
          return;
        }
        reset_before_jump = 1U;
      }
      SendResponse(command, STATUS_OK, 0U, 0U);
      HAL_Delay(50U);
      if (reset_before_jump)
        NVIC_SystemReset();
      JumpToApp(SlotAddress(active_slot));
    }
    else if ((command == CMD_ENTER_UPDATE) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
    {
      status = SetUpgradeRequest();
      if (status == STATUS_OK)
      {
        update_selected = 1U;
        target_address = SlotAddress((uint8_t)(active_slot ^ 1U));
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
        /* Reconnected host is sending the same image.  Keep Flash contents
           and return the next packet number plus committed byte count. */
        SendResponse(command, STATUS_OK, expected_sequence, received_size);
      }
      else
      {
        image_size = requested_size;
        image_crc = requested_crc;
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
      /* The previous ACK may have been lost.  Acknowledge the duplicate
         without programming the same Flash halfwords again. */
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
  if (!AppIsValid(SlotAddress(active_slot)) && AppIsValid(SlotAddress((uint8_t)(active_slot ^ 1U))))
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
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
  }
  else if (AppIsValid(SlotAddress(active_slot)))
  {
    /* Keep a short CAN recovery window.  It allows installation of the first
       flag-aware App and provides a way back into Boot when an older App is
       still present.  With a pending flag, this timeout is never started. */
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
    /* Before the host makes its choice, LED7 gives a 100 ms pulse every
       500 ms.  Once update mode is selected, LED7 remains continuously on. */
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
  /* LED5/LED6/LED7 are active-low; LED14 is active-high. */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5 | GPIO_PIN_8, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_RESET); /* LED14 off */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_SET);   /* LED7 off; waiting blink is in main */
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
    led6_event = 1U;
  }
}

void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *handle)
{
  (void)handle;
  led5_event = 1U;
}

void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *handle)
{
  (void)handle;
  led5_event = 1U;
}

void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *handle)
{
  (void)handle;
  led5_event = 1U;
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
