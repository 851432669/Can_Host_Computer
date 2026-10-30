#ifndef CAN_BOOT_BOOT_FINISH_H
#define CAN_BOOT_BOOT_FINISH_H

#include "boot_types.h"

/* 完整校验后激活镜像和启动试运行：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleFinish(BootContext *ctx, const BootRxFrame *frame);

#endif
