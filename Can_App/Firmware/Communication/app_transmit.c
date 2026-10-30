#include "app_transmit.h"
#include "app_activity.h"

/* CAN 邮箱提交、状态应答及应用回显 */

/* 功能：原子提交 CAN 邮箱，并登记查询或普通帧的 LED 属性。
 * 上层：AppEchoFrame、AppSendDeviceInfo、AppSendInfo、AppSendStatus。
 * 下层：AppIndicatorsTxQueued、HAL_CAN_AddTxMessage。 */
void AppQueueTx(CAN_TxHeaderTypeDef *header, uint8_t *data, uint8_t indicate_led)
{
    uint32_t mailbox;
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    if (HAL_CAN_AddTxMessage(&hcan, header, data, &mailbox) == HAL_OK)
    {
        if (indicate_led)
            AppIndicatorsTxQueued(mailbox, 1U);
        else
            AppIndicatorsTxQueued(mailbox, 0U);
    }
    if (primask == 0U)
        __enable_irq();
}

/* 功能：发送两字节应用命令状态应答。
 * 上层：AppUpgradeTick。
 * 下层：AppQueueTx。 */
void AppSendStatus(uint8_t command, uint8_t status)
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

/* 功能：通过原应用应答 ID 回显普通帧，保留收发演示行为。
 * 上层：HAL_CAN_RxFifo0MsgPendingCallback。
 * 下层：AppQueueTx。 */
void AppEchoFrame(const uint8_t *rx_data, uint8_t length)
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
