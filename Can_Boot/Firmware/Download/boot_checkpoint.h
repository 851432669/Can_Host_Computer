#ifndef CAN_BOOT_BOOT_CHECKPOINT_H
#define CAN_BOOT_BOOT_CHECKPOINT_H

#include "boot_types.h"

/* 下载身份与 Chunk 断点持久化：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t SaveResumeHeader(BootContext *ctx);
uint8_t SaveResumeProgress(BootContext *ctx);
void RestoreResumeState(BootContext *ctx);

#endif
