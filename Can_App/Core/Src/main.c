#include "main.h"
#include "app_config.h"
#include "app_version.h"

/*
 * 与 Primary/Secondary Swap CAN Bootloader 配套的最小功能演示 App。
 *
 * App始终链接并运行在Primary，Secondary地址不参与链接。初始化成功后把
 * TESTING状态确认成CONFIRMED，Boot才能在后续复位时保留新版本。
 */

CAN_HandleTypeDef hcan;

#define CAN_ID_BOOT_COMMAND 0x600U
#define CAN_ID_APP_COMMAND  0x602U
#define CAN_ID_APP_RESPONSE 0x581U
#define APP_CMD_RESET_BOOT  0x03U
#define APP_CMD_INFO        0x04U
#define APP_CMD_DEVICE_INFO 0x05U
#define APP_CONFIRM_DELAY_MS 3000U
#define APP_BASE_ADDRESS    APP_VECTOR_ADDRESS
#define APP_SLOT_NUMBER     APP_COMPILED_SLOT
#define PARAM_PAGE_ADDRESS  UPGRADE_STATE_ADDRESS

static volatile uint8_t led5_event;
static volatile uint8_t led6_event;
static volatile uint32_t tx_led_mailboxes;
static uint32_t led5_off_at;
static uint32_t led6_off_at;
static uint32_t led5_next_at;
static uint32_t led6_next_at;
static volatile uint32_t reset_at;
static volatile uint8_t upgrade_requested;
static uint8_t confirm_pending;
static uint32_t confirm_at;

static void MX_GPIO_Init(void);
static void MX_CAN_Init(void);
void SystemClock_Config(void);
static uint8_t AppReadBootImageState(void);

static void AppQueueTx(CAN_TxHeaderTypeDef *header, uint8_t *data, uint8_t indicate_led)
{
  uint32_t mailbox;
  uint32_t primask = __get_PRIMASK();
  __disable_irq();
  if (HAL_CAN_AddTxMessage(&hcan, header, data, &mailbox) == HAL_OK)
  {
    if (indicate_led)
      tx_led_mailboxes |= mailbox;
    else
      tx_led_mailboxes &= ~mailbox;
  }
  if (primask == 0U)
    __enable_irq();
}

static void AppSendStatus(uint8_t command, uint8_t status)
{
  /* 向上位机状态机发送 2 字节命令应答。 */
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[2] = {command, status};
  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = 2U;
  AppQueueTx(&header, data, 1U);
}

static void AppSendInfo(void)
{
  /* 协议v2上报Primary角色；GUI不再把物理存储区误当成两个独立App。 */
  CAN_TxHeaderTypeDef header = {0};
  const uint32_t version = APP_VERSION_CODE;
  uint8_t data[8] = {
    APP_CMD_INFO,
    0U,
    AppReadBootImageState(),
    2U, /* Primary/Secondary Swap information protocol version. */
    (uint8_t)version,
    (uint8_t)(version >> 8),
    (uint8_t)(version >> 16),
    (uint8_t)(version >> 24)
  };
  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = 8U;
  AppQueueTx(&header, data, 0U);
}

static uint8_t AppReadBootImageState(void)
{
  uint32_t address;
  uint8_t state = 0U;
  for (address = BOOT_IMAGE_STATE_ADDRESS;
       address < BOOT_IMAGE_STATE_ADDRESS + 0x400U; address += 4U)
  {
    uint16_t value = *(const uint16_t *)address;
    uint16_t inverse = *(const uint16_t *)(address + 2U);
    if ((value == 0xFFFFU) && (inverse == 0xFFFFU))
      break;
    if (((value & 0xFFF0U) == BOOT_STATE_PREFIX) &&
        ((uint16_t)~value == inverse))
      state = (uint8_t)(value & 0x000FU);
  }
  return state;
}

static uint8_t AppConfirmImage(void)
{
  /* App完成时钟、GPIO、CAN初始化后才确认。写入采用值+反码，半条记录不会
   * 被Boot接受；状态页满时保持未确认，由Boot在下次复位自动回退。 */
  uint8_t state = AppReadBootImageState();
  uint8_t confirmed;
  uint16_t value;
  uint32_t address;

  if (state == BOOT_IMAGE_STATE_TESTING)
    confirmed = BOOT_IMAGE_STATE_CONFIRMED_BACKUP;
  else if (state == BOOT_IMAGE_STATE_MIGRATION_TESTING)
    confirmed = BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP;
  else
    return 0U;

  value = (uint16_t)(BOOT_STATE_PREFIX | confirmed);
  for (address = BOOT_IMAGE_STATE_ADDRESS;
       address < BOOT_IMAGE_STATE_ADDRESS + 0x400U; address += 4U)
  {
    if ((*(const uint16_t *)address == 0xFFFFU) &&
        (*(const uint16_t *)(address + 2U) == 0xFFFFU))
    {
      HAL_FLASH_Unlock();
      if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, value) != HAL_OK) ||
          (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U,
                             (uint16_t)~value) != HAL_OK))
      {
        HAL_FLASH_Lock();
        return 4U;
      }
      HAL_FLASH_Lock();
      return 0U;
    }
  }
  return 4U;
}

static void AppSendDeviceInfo(uint8_t part)
{
  /* 经典 CAN 每帧只有 8 字节，因此 96 位 UID 分为第 1～3 片返回；
   * 第 4 片返回当前编译的 App 版本码。 */
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[8] = {APP_CMD_DEVICE_INFO, 0U, part, 0U, 0U, 0U, 0U, 0U};
  uint32_t value = 0U;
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
  AppQueueTx(&header, data, 0U);
}

static void AppEchoFrame(const uint8_t *rx_data, uint8_t length)
{
  /* 未识别的应用报文原样回显，用于当前通信和 LED 收发指示演示。 */
  CAN_TxHeaderTypeDef header = {0};
  uint8_t data[8] = {0};
  uint8_t i;

  header.StdId = CAN_ID_APP_RESPONSE;
  header.IDE = CAN_ID_STD;
  header.RTR = CAN_RTR_DATA;
  header.DLC = length;
  for (i = 0U; i < length; ++i)
    data[i] = rx_data[i];
  AppQueueTx(&header, data, 1U);
}

static uint8_t SetUpgradeFlag(void)
{
  /* 其余升级状态由 Boot 管理。App 只写入单向升级请求标志并复位，Boot 接受
   * 升级模式后负责擦除该标志。 */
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
  /* Bootloader 在修改 MSP 并跳转前会关闭全局中断，App 必须重新开启。 */
  __enable_irq();
  SystemClock_Config();
  MX_GPIO_Init();
  MX_CAN_Init();
  if (HAL_CAN_Start(&hcan) != HAL_OK)
    Error_Handler();
  if (HAL_CAN_ActivateNotification(&hcan, CAN_IT_RX_FIFO0_MSG_PENDING |
                                          CAN_IT_TX_MAILBOX_EMPTY) != HAL_OK)
    Error_Handler();
  /* 新镜像至少稳定运行3秒再确认；此窗口内HardFault、看门狗复位或掉电都会
   * 保留TESTING，Boot下次启动自动REVERT。 */
  if ((AppReadBootImageState() == BOOT_IMAGE_STATE_TESTING) ||
      (AppReadBootImageState() == BOOT_IMAGE_STATE_MIGRATION_TESTING))
  {
    confirm_pending = 1U;
    confirm_at = HAL_GetTick() + APP_CONFIRM_DELAY_MS;
  }

  while (1)
  {
    if (confirm_pending && ((int32_t)(HAL_GetTick() - confirm_at) >= 0))
    {
      if (AppConfirmImage() == 0U)
        confirm_pending = 0U;
      else
        confirm_at = HAL_GetTick() + 1000U;
    }
    /* LED5/LED6 每次点亮 100 ms，并限制为每 500 ms 最多触发一次；
     * 间隔内到达的多个事件会合并为一次指示。 */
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
  /* LED5、LED6、LED7 为低电平点亮，LED14 为高电平点亮。
   * Primary App运行时LED14保持常亮。 */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5 | GPIO_PIN_8 | GPIO_PIN_9, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
}

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle)
{
  CAN_RxHeaderTypeDef header;
  uint8_t data[8];
  if (HAL_CAN_GetRxMessage(handle, CAN_RX_FIFO0, &header, data) == HAL_OK)
  {
    /* GUI后台的模式/设备信息查询保持静默，其余CAN接收仍触发LED6。 */
    if (!((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
          ((header.StdId == CAN_ID_BOOT_COMMAND) ||
           (header.StdId == CAN_ID_APP_COMMAND)) && (header.DLC >= 1U) &&
          ((data[0] == APP_CMD_INFO) || (data[0] == APP_CMD_DEVICE_INFO))))
      led6_event = 1U;
    /* GUI总是先用0x600探测Boot。App运行时必须静默忽略该状态查询，不能把它
     * 当普通帧回显到0x581，否则会同时触发LED6和LED5。 */
    if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
        (header.StdId == CAN_ID_BOOT_COMMAND) && (header.DLC >= 1U) &&
        ((data[0] == APP_CMD_INFO) || (data[0] == APP_CMD_DEVICE_INFO)))
    {
      return;
    }
    if ((header.IDE == CAN_ID_STD) && (header.RTR == CAN_RTR_DATA) &&
        (header.StdId == CAN_ID_APP_COMMAND) && (header.DLC >= 2U) &&
        (data[0] == APP_CMD_RESET_BOOT) && (data[1] == 0xA5U))
    {
      /* Flash 擦除和写入由主循环执行，不能放在本中断服务函数中。 */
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
      /* 普通标准数据帧通过 0x581 原样回显，使 App 运行时仍可验证 CAN 收发。 */
      AppEchoFrame(data, (uint8_t)header.DLC);
    }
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
