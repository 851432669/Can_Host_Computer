#ifndef CAN_APP_APP_INFO_H
#define CAN_APP_APP_INFO_H

#include "app_types.h"

/* 静默状态查询、UID 及版本上报：供上层通过明确接口调用，不暴露模块静态状态。 */
void AppSendInfo(void);
void AppSendDeviceInfo(uint8_t part);

#endif
