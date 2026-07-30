#include "main.h"

CAN_HandleTypeDef hcan;

#define APP_ADDRESS       0x08008000U
#define APP_MAX_SIZE      0x00007C00U
#define APP_END_ADDRESS   (APP_ADDRESS + APP_MAX_SIZE)
#define PARAM_PAGE_ADDRESS 0x0800FC00U
#define UPGRADE_MAGIC      0xB00710ADU
#define UPGRADE_IN_PROGRESS 0xA55AU
#define BOOT_RECOVERY_WINDOW_MS 8000U

#define CAN_ID_COMMAND    0x600U
#define CAN_ID_DATA       0x601U
#define CAN_ID_RESPONSE   0x580U

#define CMD_JUMP_APP      0x01U
#define CMD_ENTER_UPDATE  0x02U
#define CMD_START         0x10U
#define CMD_DATA          0x11U
#define CMD_FINISH        0x12U
#define CMD_ABORT         0x13U

#define STATUS_OK         0x00U
#define STATUS_BAD_CMD    0x01U
#define STATUS_BAD_STATE  0x02U
#define STATUS_BAD_SIZE   0x03U
#define STATUS_FLASH      0x04U
#define STATUS_SEQUENCE   0x05U
#define STATUS_CRC        0x06U
#define STATUS_NO_APP     0x07U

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

static uint8_t AppIsValid(void)
{
  uint32_t stack = *(const uint32_t *)APP_ADDRESS;
  uint32_t reset = *(const uint32_t *)(APP_ADDRESS + 4U);
  return (((stack & 0x2FFE0000U) == 0x20000000U) &&
          (reset >= APP_ADDRESS) && (reset < APP_END_ADDRESS) && ((reset & 1U) != 0U));
}

static uint8_t UpgradeFlagIsSet(void)
{
  /* Any programmed value means "upgrade pending".  This is deliberately
     stricter than checking only the full magic value: if power is lost while
     the magic is being programmed, the partially written word still keeps
     the board safely in Bootloader. */
  return (*(const uint32_t *)PARAM_PAGE_ADDRESS != 0xFFFFFFFFU);
}

static uint8_t UpgradeCanBeCancelled(void)
{
  return ((*(const uint32_t *)PARAM_PAGE_ADDRESS == UPGRADE_MAGIC) &&
          (*(const uint16_t *)(PARAM_PAGE_ADDRESS + 4U) == 0xFFFFU));
}

static uint8_t MarkUpgradeInProgress(void)
{
  if (*(const uint16_t *)(PARAM_PAGE_ADDRESS + 4U) == UPGRADE_IN_PROGRESS)
    return STATUS_OK;
  HAL_FLASH_Unlock();
  if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS + 4U,
                        UPGRADE_IN_PROGRESS) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return STATUS_FLASH;
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static uint8_t EraseParameterPage(void)
{
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t page_error = 0U;

  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = PARAM_PAGE_ADDRESS;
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

static uint8_t SetUpgradeFlag(void)
{
  uint8_t status;

  if (UpgradeFlagIsSet())
    return STATUS_OK;
  status = EraseParameterPage();
  if (status != STATUS_OK)
    return status;

  HAL_FLASH_Unlock();
  if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS,
                        (uint16_t)UPGRADE_MAGIC) != HAL_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS + 2U,
                        (uint16_t)(UPGRADE_MAGIC >> 16)) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return STATUS_FLASH;
  }
  HAL_FLASH_Lock();
  return STATUS_OK;
}

static void JumpToApp(void)
{
  uint32_t app_stack;
  uint32_t app_reset;
  AppEntryType app_entry;

  if (!AppIsValid())
  {
    return;
  }

  app_stack = *(const uint32_t *)APP_ADDRESS;
  app_reset = *(const uint32_t *)(APP_ADDRESS + 4U);
  app_entry = (AppEntryType)app_reset;

  HAL_CAN_Stop(&hcan);
  HAL_CAN_DeInit(&hcan);
  HAL_DeInit();
  SysTick->CTRL = 0U;
  SysTick->LOAD = 0U;
  SysTick->VAL = 0U;
  __disable_irq();
  SCB->VTOR = APP_ADDRESS;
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
  erase.PageAddress = APP_ADDRESS;
  erase.NbPages = APP_MAX_SIZE / FLASH_PAGE_SIZE;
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
  uint32_t address = APP_ADDRESS + received_size;

  HAL_FLASH_Unlock();
  for (i = 0U; i < length; i += 2U)
  {
    halfword = data[i];
    halfword |= (uint16_t)((i + 1U < length) ? data[i + 1U] : 0xFFU) << 8;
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
      if (UpgradeFlagIsSet())
      {
        if (!UpgradeCanBeCancelled())
        {
          SendResponse(command, STATUS_BAD_STATE, 0U, 0U);
          return;
        }
        if (!AppIsValid())
        {
          SendResponse(command, STATUS_NO_APP, 0U, 0U);
          return;
        }
        status = EraseParameterPage();
        if (status != STATUS_OK)
        {
          SendResponse(command, status, 0U, 0U);
          return;
        }
      }
      if (!AppIsValid())
      {
        SendResponse(command, STATUS_NO_APP, 0U, 0U);
        return;
      }
      SendResponse(command, STATUS_OK, 0U, 0U);
      HAL_Delay(20U);
      JumpToApp();
    }
    else if ((command == CMD_ENTER_UPDATE) && (frame->header.DLC >= 2U) && (frame->data[1] == 0xA5U))
    {
      status = SetUpgradeFlag();
      if (status == STATUS_OK)
      {
        update_selected = 1U;
        transfer_active = 0U;
        boot_led_off_at = 0U;
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
      }
      SendResponse(command, status, 0U, 0U);
    }
    else if ((command == CMD_START) && (frame->header.DLC == 7U))
    {
      image_size = (uint32_t)frame->data[1] | ((uint32_t)frame->data[2] << 8);
      image_crc = ReadLe32(&frame->data[3]);
      if (!update_selected)
      {
        SendResponse(command, STATUS_BAD_STATE, 0U, 0U);
      }
      else if ((image_size < 8U) || (image_size > APP_MAX_SIZE))
      {
        SendResponse(command, STATUS_BAD_SIZE, 0U, image_size);
      }
      else
      {
        status = MarkUpgradeInProgress();
        if (status == STATUS_OK)
          status = EraseAppArea();
        received_size = 0U;
        expected_sequence = 0U;
        transfer_active = (status == STATUS_OK);
        SendResponse(command, status, 0U, image_size);
      }
    }
    else if (command == CMD_FINISH)
    {
      if (!transfer_active || (received_size != image_size))
      {
        SendResponse(command, STATUS_BAD_STATE, expected_sequence, received_size);
      }
      else if (Crc32Flash(APP_ADDRESS, image_size) != image_crc)
      {
        transfer_active = 0U;
        SendResponse(command, STATUS_CRC, expected_sequence, Crc32Flash(APP_ADDRESS, image_size));
      }
      else if (!AppIsValid())
      {
        transfer_active = 0U;
        SendResponse(command, STATUS_NO_APP, expected_sequence, 0U);
      }
      else
      {
        status = EraseParameterPage();
        if (status != STATUS_OK)
        {
          SendResponse(command, status, expected_sequence, 0U);
        }
        else
        {
          transfer_active = 0U;
          update_selected = 0U;
          SendResponse(command, STATUS_OK, expected_sequence, image_crc);
          HAL_Delay(20U);
          JumpToApp();
        }
      }
    }
    else if (command == CMD_ABORT)
    {
      transfer_active = 0U;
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
      status = ProgramData(&frame->data[4], length);
      if ((status == STATUS_OK) && (sequence == expected_sequence))
      {
        received_size += length;
        ++expected_sequence;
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
  MX_GPIO_Init();
  MX_CAN_Init();
  if (HAL_CAN_Start(&hcan) != HAL_OK)
    Error_Handler();
  if (HAL_CAN_ActivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING |
                                          CAN_IT_TX_MAILBOX_EMPTY) != HAL_OK)
    Error_Handler();

  if (UpgradeFlagIsSet())
  {
    update_selected = 1U;
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
  }
  else if (AppIsValid())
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
      JumpToApp();
    }
    /* Before the host makes its choice, LED7 gives a 100 ms pulse every
       500 ms.  Once update mode is selected, LED7 remains continuously on. */
    if (!update_selected && (boot_led_off_at == 0U) &&
        ((int32_t)(HAL_GetTick() - boot_led_next_at) >= 0))
    {
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
      boot_led_off_at = HAL_GetTick() + 100U;
      boot_led_next_at = HAL_GetTick() + 500U;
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
