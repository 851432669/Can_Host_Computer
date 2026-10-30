#include "boot_response.h"
#include "boot_indicators.h"
#include "string.h"

/* CAN 应答编码与邮箱提交 */

/* 功能：编码八字节 CAN 应答，原子提交邮箱并区分静默查询。
 * 上层：HandleAbort、HandleData、HandleDeviceInfo、HandleEnterUpdate、HandleFinish、HandleInfo、HandleJumpApp、HandleProgress、HandleRollback、HandleSecNonce、HandleStart、ProcessFrame。
 * 下层：BootIndicatorsTxQueued、HAL_CAN_AddTxMessage。 */
void SendResponse(uint8_t command, uint8_t status, uint16_t sequence, uint32_t value)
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

    /* 在关中断区间内提交邮箱并记录LED属性，避免发送完成回调早于属性写入。
     * GUI后台使用的INFO/DEVICE_INFO应答不触发LED5。 */
    {
        uint32_t primask = __get_PRIMASK();
        __disable_irq();
        if (HAL_CAN_AddTxMessage(&hcan, &header, data, &mailbox) == HAL_OK)
        {
            if ((command == CMD_INFO) || (command == CMD_DEVICE_INFO))
                BootIndicatorsTxQueued(mailbox, 0U);
            else
                BootIndicatorsTxQueued(mailbox, 1U);
        }
        if (primask == 0U)
            __enable_irq();
    }
}
