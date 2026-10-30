#include "app_activity.h"

/* LED5/6 百毫秒脉冲及五百毫秒事件合并 */
static volatile uint8_t led5_event;
static volatile uint8_t led6_event;
static volatile uint32_t tx_led_mailboxes;
static uint32_t led5_off_at;
static uint32_t led6_off_at;
static uint32_t led5_next_at;
static uint32_t led6_next_at;

/* 功能：普通帧亮一百毫秒，五百毫秒内多个事件合并。
 * 上层：AppRuntimeTick。
 * 下层：HAL_GPIO_WritePin、HAL_GetTick。 */
void AppIndicatorsTick(void)
{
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

/* 功能：登记接收事件，静默查询由接收模块过滤。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void AppIndicatorsRx(void)
{
    led6_event = 1U;
}

/* 功能：登记发送邮箱是否属于普通帧。
 * 上层：AppQueueTx。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void AppIndicatorsTxQueued(uint32_t mailbox, uint8_t indicate)
{
    if (indicate)
        tx_led_mailboxes |= mailbox;
    else
        tx_led_mailboxes &= ~mailbox;
}

/* 功能：已登记邮箱发送成功后触发 LED5 事件。
 * 上层：HAL_CAN_TxMailbox0CompleteCallback、HAL_CAN_TxMailbox1CompleteCallback、HAL_CAN_TxMailbox2CompleteCallback。
 * 下层：寄存器、内存或纯算术（无跨模块调用）。 */
void AppIndicatorsTxComplete(uint32_t mailbox)
{
    if ((tx_led_mailboxes & mailbox) != 0U)
    {
        tx_led_mailboxes &= ~mailbox;
        led5_event = 1U;
    }
}
