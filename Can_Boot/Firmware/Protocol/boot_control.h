#ifndef CAN_BOOT_BOOT_CONTROL_H
#define CAN_BOOT_BOOT_CONTROL_H

#include "boot_types.h"

/* 进入升级和直接运行 App：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleJumpApp(BootContext *ctx, const BootRxFrame *frame);
void HandleEnterUpdate(BootContext *ctx, const BootRxFrame *frame);

#endif
