#ifndef CAN_BOOT_BOOT_SWAP_ENGINE_H
#define CAN_BOOT_BOOT_SWAP_ENGINE_H

#include "boot_types.h"

/* Primary Scratch Secondary 三步逐页交换：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t BootSwapRun(uint8_t reverting);

#endif
