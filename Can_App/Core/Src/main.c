#include "main.h"
#include "app_config.h"
#include "app_version.h"

CAN_HandleTypeDef hcan;

#define CAN_ID_APP_COMMAND  0x602U
#define CAN_ID_APP_RESPONSE 0x581U
#define APP_CMD_RESET_BOOT  0x03U
#define APP_CMD_INFO        0x04U
#define APP_CMD_DEVICE_INFO 0x05U
#define APP_BASE_ADDRESS    APP_VECTOR_ADDRESS
#define APP_SLOT_NUMBER     APP_COMPILED_SLOT
#define PARAM_PAGE_ADDRESS  UPGRADE_STATE_ADDRESS

static volatile uint8_t led5_event;
static volatile uint8_t led6_event;
static uint32_t led5_off_at;
static uint32_t led6_off_at;
static uint32_t led5_next_at;
static uint32_t led6_next_at;
static volatile uint32_t reset_at;
static volatile uint8_t upgrade_requested;

static void MX_GPIO_Init(void);
static void MX_CAN_Init(void);
void SystemClock_Config(void);

static void AppSendStatus(uint8_t command, uint8_t status)
{
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[2] = {command, status};
  uint32_t mailbox;
  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = 2U;
  (void)HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox);
}

static void AppSendInfo(void)
{
  CAN_TxHeaderTypeDef header = {0};
  const uint32_t version = APP_VERSION_CODE;
  uint8_t data[8] = {
    APP_CMD_INFO,
    0U,
    APP_SLOT_NUMBER,
    1U, /* App information protocol version. */
    (uint8_t)version,
    (uint8_t)(version >> 8),
    (uint8_t)(version >> 16),
    (uint8_t)(version >> 24)
  };
  uint32_t mailbox;
  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = 8U;
  (void)HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox);
}

static void AppSendDeviceInfo(uint8_t part)
{
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[8] = {APP_CMD_DEVICE_INFO, 0U, part, 0U, 0U, 0U, 0U, 0U};
  uint32_t value = 0U;
  uint32_t mailbox;
  if (part == 0U)
  {
    uint32_t flash_kb = *(const uint16_t *)0x1FFFF7E0U;
    if (flash_kb > 255U) flash_kb = 255U;
    value = 1U | (1U << 8) | (flash_kb << 24);
  }
  else if ((part >= 1U) && (part <= 3U))
    value = *(const uint32_t *)(0x1FFFF7E8U + ((uint32_t)(part - 1U) * 4U));
  else if (part == 4U)
    value = APP_VERSION_CODE;
  else
    data[1] = 3U;
  data[4] = (uint8_t)value;
  data[5] = (uint8_t)(value >> 8);
  data[6] = (uint8_t)(value >> 16);
  data[7] = (uint8_t)(value >> 24);
  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = 8U;
  (void)HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox);
}

static void AppEchoFrame(const uint8_t *rx_data, uint8_t length)
{
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[8] = {0};
  uint32_t mailbox;
  uint8_t i;

  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = length;
  for (i = 0U; i < length; ++i)
    data[i] = rx_data[i];
  (void)HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox);
}

static uint8_t SetUpgradeFlag(void)
{
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t page_error = 0U;

  if (*(const uint32_t *)PARAM_PAGE_ADDRESS != 0xFFFFFFFFU)
    return 0U;

  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = PARAM_PAGE_ADDRESS;
  erase.NbPages = 1U;
  HAL_FLASH_Unlock();
  if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS,
                        (uint16_t)UPGRADE_MAGIC) != HAL_OK ||
      HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, PARAM_PAGE_ADDRESS + 2U,
                        (uint16_t)(UPGRADE_MAGIC >> 16)) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return 4U;
  }
  HAL_FLASH_Lock();
  return 0U;
}

int main(void)
{
  SCB->VTOR = APP_BASE_ADDRESS;
  HAL_Init();
  /* Bootloader disables global interrupts before changing MSP and jumping.
     They must be enabled again by the application. */
  __enable_irq();
  SystemClock_Config();
  MX_GPIO_Init();
  MX_CAN_Init();
  if (HAL_CAN_Start(&hcan) != HAL_OK)
    Error_Handler();
  if (HAL_CAN_ActivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING |
                                          CAN_IT_TX_MAILBOX_EMPTY) != HAL_OK)
    Error_Handler();

  while (1)
  {
    if (upgrade_requested)
    {
      uint8_t status;
      upgrade_requested = 0U;
      status = SetUpgradeFlag();
      AppSendStatus(APP_CMD_RESET_BOOT, status);
      if (status == 0U)
        reset_at = HAL_GetTick() + 20U;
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
    if ((reset_at != 0U) && ((int32_t)(HAL_GetTick() - reset_at) >= 0))
    {
      NVIC_SystemReset();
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
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5 | GPIO_PIN_8 | GPIO_PIN_9, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);   /* LED14 on: App */
}

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle)
{
  CAN_RxHeaderTypeDef header;
  uint8_t data[8];
  if (HAL_CAN_GetRxMessage(handle, CAN_RX_FIFO0, &header, data) == HAL_OK)
  {
    led6_event = 1U;
    if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
        (header.StdId == CAN_ID_APP_COMMAND) && (header.DLC >= 2U) &&
        (data[0] == APP_CMD_RESET_BOOT) && (data[1] == 0xA5U))
    {
      /* Flash erase/program is done in the main loop, not in this ISR. */
      upgrade_requested = 1U;
    }
    else if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
             (header.StdId == CAN_ID_APP_COMMAND) && (header.DLC >= 1U) &&
             (data[0] == APP_CMD_INFO))
    {
      AppSendInfo();
    }
    else if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
             (header.StdId == CAN_ID_APP_COMMAND) && (header.DLC >= 2U) &&
             (data[0] == APP_CMD_DEVICE_INFO))
    {
      AppSendDeviceInfo(data[1]);
    }
    else if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA))
    {
      /* Echo ordinary standard data frames on 0x581 so CAN RX and TX can
         both be verified while the application is running. */
      AppEchoFrame(data, (uint8_t)header.DLC);
    }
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
