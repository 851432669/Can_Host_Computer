#ifndef CAN_BOOT_BOOT_DATA_H
#define CAN_BOOT_BOOT_DATA_H

#include "boot_types.h"

/* 包序号校验、解密写入及 Chunk 提交：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleData(BootContext *ctx, const BootRxFrame *frame);

#endif
