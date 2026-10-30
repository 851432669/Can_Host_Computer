#ifndef CAN_BOOT_BOOT_DISPATCH_H
#define CAN_BOOT_BOOT_DISPATCH_H

#include "boot_types.h"

/* 协议帧校验及命令分发：供上层通过明确接口调用，不暴露模块静态状态。 */
void ProcessFrame(BootContext *ctx, const BootRxFrame *frame);

#endif
