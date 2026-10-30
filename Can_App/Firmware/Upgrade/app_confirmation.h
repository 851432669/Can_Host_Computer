#ifndef CAN_APP_APP_CONFIRMATION_H
#define CAN_APP_APP_CONFIRMATION_H

#include "app_types.h"

/* 读取试运行状态并追加 CONFIRM 记录：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t AppReadBootImageState(void);
uint8_t AppConfirmImage(void);

#endif
