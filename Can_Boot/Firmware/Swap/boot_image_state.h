#ifndef CAN_BOOT_BOOT_IMAGE_STATE_H
#define CAN_BOOT_BOOT_IMAGE_STATE_H

#include "boot_types.h"

/* 镜像生命周期状态读取及满页压缩：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t SwapReadStatePage(uint32_t page, uint8_t *found);
uint8_t BootSwapStateIsInitialized(void);
uint8_t BootSwapReadState(void);
uint8_t BootSwapAppendState(uint8_t state);

#endif
