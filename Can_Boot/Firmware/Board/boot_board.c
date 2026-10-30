#include "boot_board.h"
#include "string.h"

/* 时钟 GPIO CAN 参数和故障停机 */
/* HAL 中断文件引用此唯一 CAN 句柄，句柄由板级模块持有。 */
CAN_HandleTypeDef hcan;

/* 功能：保持原 HSI 八兆赫时钟及总线分频，不修改 CAN 波特率。
 * 上层：BootRuntimeStart。
 * 下层：Error_Handler、HAL_RCC_ClockConfig、HAL_RCC_OscConfig。 */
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

/* 功能：初始化 CAN1 原一百二十五 kbps 参数及接收滤波器。
 * 上层：BootRuntimeStart。
 * 下层：Error_Handler、HAL_CAN_ConfigFilter、HAL_CAN_Init。 */
void BootBoardCanInit(void)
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

/* 功能：LED仅使用PA5/8/9，PA4保持模拟高阻，不向EC200U STATUS输出电平。
 * 上层：BootRuntimeStart。
 * 下层：HAL_GPIO_Init、HAL_GPIO_WritePin。 */
void BootBoardGpioInit(void)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5 | GPIO_PIN_8 | GPIO_PIN_9, GPIO_PIN_SET);
    gpio.Pin = GPIO_PIN_5 | GPIO_PIN_8 | GPIO_PIN_9;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOA, &gpio);
    gpio.Pin = GPIO_PIN_4;
    gpio.Mode = GPIO_MODE_ANALOG;
    gpio.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOA, &gpio);
}

/* 功能：初始化或持久化发生致命错误时关闭中断并停机。
 * 上层：BootBoardCanInit、BootRuntimeStart、SystemClock_Config。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void Error_Handler(void)
{
    __disable_irq();
    while (1)
    {
    }
}

#ifdef USE_FULL_ASSERT
/* 功能：保留 HAL 完整断言钩子，默认不增加运行期行为。
 * 上层：HAL 的 assert_param（启用完整断言时）。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void assert_failed(uint8_t *file, uint32_t line)
{
    (void)file;
    (void)line;
}

#endif
