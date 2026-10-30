#ifndef CAN_BOOT_BOOT_ROLLBACK_H
#define CAN_BOOT_BOOT_ROLLBACK_H

#include "boot_types.h"

/* 管理员手动回滚指令：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleRollback(BootContext *ctx, const BootRxFrame *frame);

#endif
