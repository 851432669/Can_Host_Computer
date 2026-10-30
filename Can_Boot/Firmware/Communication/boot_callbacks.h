#ifndef CAN_BOOT_BOOT_CALLBACKS_H
#define CAN_BOOT_BOOT_CALLBACKS_H

#include "boot_types.h"

/* HAL 发送完成回调适配：供上层通过明确接口调用，不暴露模块静态状态。 */
void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *handle);
void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *handle);
void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *handle);

#endif
