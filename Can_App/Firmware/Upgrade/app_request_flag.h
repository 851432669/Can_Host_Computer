#ifndef CAN_APP_APP_REQUEST_FLAG_H
#define CAN_APP_APP_REQUEST_FLAG_H

#include "app_types.h"

/* 写入升级请求标志，Flash 操作仅在主循环执行：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t SetUpgradeFlag(void);

#endif
