#ifndef CAN_APP_APP_ACTIVITY_H
#define CAN_APP_APP_ACTIVITY_H

#include "app_types.h"

/* LED5/6 百毫秒脉冲及五百毫秒事件合并：供上层通过明确接口调用，不暴露模块静态状态。 */
void AppIndicatorsTick(void);
void AppIndicatorsRx(void);
void AppIndicatorsTxQueued(uint32_t mailbox, uint8_t indicate);
void AppIndicatorsTxComplete(uint32_t mailbox);

#endif
