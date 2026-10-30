#ifndef CAN_APP_APP_TRANSMIT_H
#define CAN_APP_APP_TRANSMIT_H

#include "app_types.h"

/* CAN 邮箱提交、状态应答及应用回显：供上层通过明确接口调用，不暴露模块静态状态。 */
void AppQueueTx(CAN_TxHeaderTypeDef *header, uint8_t *data, uint8_t indicate_led);
void AppSendStatus(uint8_t command, uint8_t status);
void AppEchoFrame(const uint8_t *rx_data, uint8_t length);

#endif
