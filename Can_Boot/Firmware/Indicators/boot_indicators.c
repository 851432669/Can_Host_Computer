#include "boot_indicators.h"
#include "string.h"

/* Boot 模式及收发 LED 的非阻塞事件指示 */
static volatile uint8_t led5_event;
static volatile uint8_t led6_event;
static volatile uint32_t tx_led_mailboxes;
static uint32_t led5_off_at;
static uint32_t led6_off_at;
static uint32_t led5_next_at;
static uint32_t led6_next_at;
static uint32_t boot_led_off_at;
static uint32_t boot_led_next_at;
static uint8_t boot_led_mode;

/* 功能：维持 LED7 模式指示和 LED5/6 原有脉冲与合并节奏。
 * 上层：BootRuntimeTick。
 * 下层：HAL_GPIO_WritePin、HAL_GetTick。 */
void BootIndicatorsTick(uint8_t update_mode)
{ /* 等待500ms一闪，接收升级200ms一闪；交换期间主循环不调度且LED保持常亮。 */
    if (boot_led_mode != update_mode)
    {
        boot_led_mode = update_mode;
        boot_led_off_at = boot_led_next_at = 0U;
    }
    if ((boot_led_off_at == 0U) && ((int32_t)(HAL_GetTick() - boot_led_next_at) >= 0))
    {
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
        boot_led_off_at = HAL_GetTick() + BOOT_LED_ON_TIME_MS;
        boot_led_next_at = HAL_GetTick() + (update_mode ? 200U : BOOT_LED_PERIOD_MS);
    }
    if ((boot_led_off_at != 0U) && ((int32_t)(HAL_GetTick() - boot_led_off_at) >= 0))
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

/* 功能：选择升级状态时先点亮LED7，后续主循环改为快速闪烁。
 * 上层：BootRuntimeStart、HandleEnterUpdate。
 * 下层：HAL_GPIO_WritePin。 */
void BootIndicatorsSelectUpdate(void)
{
    boot_led_off_at = 0U;
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);
}

/* 功能：合并普通接收事件，查询报文由通信层排除。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void BootIndicatorsRx(void)
{
    led6_event = 1U;
}

/* 功能：在提交邮箱临界区内登记是否需要发送 LED 指示。
 * 上层：SendResponse。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void BootIndicatorsTxQueued(uint32_t mailbox, uint8_t indicate)
{
    if (indicate)
        tx_led_mailboxes |= mailbox;
    else
        tx_led_mailboxes &= ~mailbox;
}

/* 功能：仅对登记的邮箱发送完成事件触发 LED5。
 * 上层：HAL_CAN_TxMailbox0CompleteCallback、HAL_CAN_TxMailbox1CompleteCallback、HAL_CAN_TxMailbox2CompleteCallback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void BootIndicatorsTxComplete(uint32_t mailbox)
{
    if ((tx_led_mailboxes & mailbox) != 0U)
    {
        tx_led_mailboxes &= ~mailbox;
        led5_event = 1U;
    }
}
