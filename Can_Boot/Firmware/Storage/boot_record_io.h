#ifndef CAN_BOOT_BOOT_RECORD_IO_H
#define CAN_BOOT_BOOT_RECORD_IO_H

#include "boot_types.h"

/* 交换元数据页擦除及值反码记录追加：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t SwapErasePage(uint32_t address);
uint8_t SwapAppendHalfwordRecord(uint32_t page, uint16_t value);

#endif
