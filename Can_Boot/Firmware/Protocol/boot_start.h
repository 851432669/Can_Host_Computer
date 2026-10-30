#ifndef CAN_BOOT_BOOT_START_H
#define CAN_BOOT_BOOT_START_H

#include "boot_types.h"

/* 新下载或恢复下载的安全启动条件：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleStart(BootContext *ctx, const BootRxFrame *frame);

#endif
