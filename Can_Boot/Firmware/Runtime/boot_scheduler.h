#ifndef CAN_BOOT_BOOT_SCHEDULER_H
#define CAN_BOOT_BOOT_SCHEDULER_H

#include "boot_types.h"

/* 主循环报文处理与恢复倒计时调度：供上层通过明确接口调用，不暴露模块静态状态。 */
void BootRuntimeTick(BootContext *ctx);

#endif
