#include "app_callbacks.h"
#include "app_activity.h"

/* HAL 发送完成回调到 LED 事件的适配 */

/* 功能：把 HAL 发送完成回调转交至 LED 事件接口。
 * 上层：HAL_CAN_IRQHandler（中断适配入口）。
 * 下层：AppIndicatorsTxComplete。 */
void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *handle)
{
    (void)handle;
    AppIndicatorsTxComplete(CAN_TX_MAILBOX0);
}

/* 功能：把 HAL 发送完成回调转交至 LED 事件接口。
 * 上层：HAL_CAN_IRQHandler（中断适配入口）。
 * 下层：AppIndicatorsTxComplete。 */
void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *handle)
{
    (void)handle;
    AppIndicatorsTxComplete(CAN_TX_MAILBOX1);
}

/* 功能：把 HAL 发送完成回调转交至 LED 事件接口。
 * 上层：HAL_CAN_IRQHandler（中断适配入口）。
 * 下层：AppIndicatorsTxComplete。 */
void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *handle)
{
    (void)handle;
    AppIndicatorsTxComplete(CAN_TX_MAILBOX2);
}
