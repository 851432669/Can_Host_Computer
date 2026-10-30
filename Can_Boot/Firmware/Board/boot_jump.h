#ifndef CAN_BOOT_BOOT_JUMP_H
#define CAN_BOOT_BOOT_JUMP_H

#include "boot_types.h"

/* 清理中断及外设后跳转 App：供上层通过明确接口调用，不暴露模块静态状态。 */
void JumpToApp(uint32_t address);

#endif
