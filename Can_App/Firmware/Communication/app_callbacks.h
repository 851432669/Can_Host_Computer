#ifndef CAN_APP_APP_CALLBACKS_H
#define CAN_APP_APP_CALLBACKS_H

#include "app_types.h"

/* HAL 发送完成回调到 LED 事件的适配：供上层通过明确接口调用，不暴露模块静态状态。 */
void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *handle);
void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *handle);
void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *handle);

#endif
