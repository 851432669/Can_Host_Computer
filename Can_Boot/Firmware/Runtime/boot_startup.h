#ifndef CAN_BOOT_BOOT_STARTUP_H
#define CAN_BOOT_BOOT_STARTUP_H

#include "boot_types.h"

/* 上电迁移、交换恢复及启动等待窗口：供上层通过明确接口调用，不暴露模块静态状态。 */
void BootRuntimeStart(BootContext *ctx);

#endif
