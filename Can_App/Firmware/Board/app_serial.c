#include "app_serial.h"
#include "app_module_config.h"
#include <string.h>

#define RX_SIZE 512U
#define TX_SIZE 128U
typedef struct {
    volatile uint16_t head, tail;
    volatile uint32_t errors;
    uint8_t bytes[RX_SIZE];
} RxRing;
static RxRing rx[2];
static uint8_t tx[TX_SIZE];
static volatile uint16_t tx_head, tx_tail;

/* 功能：仅搬运中断字节，错误帧丢弃、溢出计数，不在中断解析协议。
 * 上层：USART2/3_IRQHandler；下层：USART 寄存器及静态环形缓冲区。 */
static void SerialIrq(USART_TypeDef *uart, uint8_t port)
{
    uint32_t status = uart->SR;
    if (status & (USART_SR_RXNE | USART_SR_ORE | USART_SR_FE | USART_SR_NE | USART_SR_PE))
    {
        uint8_t byte = (uint8_t)uart->DR;
        uint16_t next = (rx[port].head + 1U) % RX_SIZE;
        if ((status & (USART_SR_ORE | USART_SR_FE | USART_SR_NE | USART_SR_PE)) ||
            next == rx[port].tail)
            ++rx[port].errors;
        else if (status & USART_SR_RXNE)
        {
            rx[port].bytes[rx[port].head] = byte;
            rx[port].head = next;
        }
    }
    if (port == 0U && (status & USART_SR_TXE) && (uart->CR1 & USART_CR1_TXEIE))
    {
        if (tx_head != tx_tail)
        {
            uart->DR = tx[tx_tail];
            tx_tail = (tx_tail + 1U) % TX_SIZE;
        }
        else
            uart->CR1 &= ~USART_CR1_TXEIE;
    }
}

/* 功能：初始化两路 8N1 UART；串口中断优先级低于 CAN，不更改 CAN 时钟。
 * 上层：AppModulesStart；下层：HAL_GPIO_Init、NVIC、CMSIS 外设寄存器。 */
void AppSerialInit(void)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();
    __HAL_RCC_USART3_CLK_ENABLE();
    gpio.Mode = GPIO_MODE_AF_PP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    gpio.Pin = GPIO_PIN_2;
    HAL_GPIO_Init(GPIOA, &gpio);
    /* LC76G第一阶段只接收NMEA，PB10保持高阻，避免ST-Link单独供电时反灌模块。 */
    gpio.Pin = GPIO_PIN_10;
    gpio.Mode = GPIO_MODE_ANALOG;
    HAL_GPIO_Init(GPIOB, &gpio);
    gpio.Mode = GPIO_MODE_INPUT;
    gpio.Pull = GPIO_NOPULL;
    gpio.Pin = GPIO_PIN_3;
    HAL_GPIO_Init(GPIOA, &gpio);
    gpio.Pin = GPIO_PIN_11;
    HAL_GPIO_Init(GPIOB, &gpio);
    USART2->CR1 = 0U;
    USART3->CR1 = 0U;
    USART2->BRR = (HAL_RCC_GetPCLK1Freq() + APP_MODEM_BAUD / 2U) / APP_MODEM_BAUD;
    USART3->BRR = (HAL_RCC_GetPCLK1Freq() + APP_GNSS_BAUD / 2U) / APP_GNSS_BAUD;
    USART2->CR2 = USART3->CR2 = 0U;
    USART2->CR3 = USART3->CR3 = 0U;
    USART2->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE | USART_CR1_RXNEIE;
    USART3->CR1 = USART_CR1_UE | USART_CR1_RE | USART_CR1_RXNEIE;
    HAL_NVIC_SetPriority(USART2_IRQn, 3U, 0U);
    HAL_NVIC_SetPriority(USART3_IRQn, 3U, 0U);
    HAL_NVIC_EnableIRQ(USART2_IRQn);
    HAL_NVIC_EnableIRQ(USART3_IRQn);
}

/* 功能：主循环取一个接收字节，空缓冲立即返回。
 * 上层：Ec200uTick、Lc76gTick；下层：中断写入的环形缓冲。 */
uint8_t AppSerialRead(uint8_t port, uint8_t *byte)
{
    if (port > 1U || rx[port].head == rx[port].tail)
        return 0U;
    *byte = rx[port].bytes[rx[port].tail];
    rx[port].tail = (rx[port].tail + 1U) % RX_SIZE;
    return 1U;
}

/* 功能：整条 AT 指令入队，由 TXE 中断发送，禁止部分入队导致指令截断。
 * 上层：Ec200uTick；下层：USART2 TXE 中断。 */
uint8_t AppSerialWrite(const char *text)
{
    uint16_t count = (uint16_t)strlen(text), i;
    if (count >= TX_SIZE || ((tx_tail + TX_SIZE - tx_head - 1U) % TX_SIZE) < count)
        return 0U;
    for (i = 0U; i < count; ++i)
    {
        tx[tx_head] = (uint8_t)text[i];
        tx_head = (tx_head + 1U) % TX_SIZE;
    }
    USART2->CR1 |= USART_CR1_TXEIE;
    return 1U;
}

/* 功能：供诊断读取溢出及硬件串口错误累计值。
 * 上层：AppDiagnostics；下层：静态错误计数。 */
uint32_t AppSerialErrors(uint8_t port)
{
    return port < 2U ? rx[port].errors : 0U;
}

/* 功能：EC200U 串口中断入口，仅交接收发数据。
 * 上层：CMSIS 中断向量；下层：SerialIrq。 */
void USART2_IRQHandler(void) { SerialIrq(USART2, 0U); }

/* 功能：定位串口中断入口，仅交接接收数据。
 * 上层：CMSIS 中断向量；下层：SerialIrq。 */
void USART3_IRQHandler(void) { SerialIrq(USART3, 1U); }
