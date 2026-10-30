#ifndef CAN_BOOT_BOOT_TRANSITION_H
#define CAN_BOOT_BOOT_TRANSITION_H

#include "boot_types.h"

/* 镜像生命周期的正向交换与回退编排：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t CompleteForwardSwap(BootContext *ctx);
uint8_t CompleteRevertSwap(BootContext *ctx);

#endif
