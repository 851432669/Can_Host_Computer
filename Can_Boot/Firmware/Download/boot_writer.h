#ifndef CAN_BOOT_BOOT_WRITER_H
#define CAN_BOOT_BOOT_WRITER_H

#include "boot_types.h"

/* 目标镜像擦除及幂等半字写入：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t EraseAppArea(BootContext *ctx);
uint8_t ProgramData(BootContext *ctx, const uint8_t *data, uint8_t length);

#endif
