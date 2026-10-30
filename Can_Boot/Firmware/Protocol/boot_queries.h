#ifndef CAN_BOOT_BOOT_QUERIES_H
#define CAN_BOOT_BOOT_QUERIES_H

#include "boot_types.h"

/* 状态查询、硬件查询、进度查询及终止会话：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleInfo(BootContext *ctx, const BootRxFrame *frame);
void HandleDeviceInfo(BootContext *ctx, const BootRxFrame *frame);
void HandleProgress(BootContext *ctx, const BootRxFrame *frame);
void HandleAbort(BootContext *ctx, const BootRxFrame *frame);

#endif
