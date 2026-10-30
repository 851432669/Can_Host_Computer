#ifndef CAN_BOOT_BOOT_PAGE_COPY_H
#define CAN_BOOT_BOOT_PAGE_COPY_H

#include "boot_types.h"

/* 逐页复制及半字核对：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t SwapCopyPage(uint32_t source, uint32_t destination);

#endif
