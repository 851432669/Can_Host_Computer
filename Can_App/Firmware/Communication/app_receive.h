#ifndef CAN_APP_APP_RECEIVE_H
#define CAN_APP_APP_RECEIVE_H

#include "app_types.h"

/* HAL 接收回调、静默查询与升级请求分发：供上层通过明确接口调用，不暴露模块静态状态。 */
void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle);

#endif
