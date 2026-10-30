#ifndef CAN_BOOT_BOOT_INDICATORS_H
#define CAN_BOOT_BOOT_INDICATORS_H

#include "boot_types.h"

/* Boot 模式及收发 LED 的非阻塞事件指示：供上层通过明确接口调用，不暴露模块静态状态。 */
void BootIndicatorsTick(uint8_t update_mode);
void BootIndicatorsSelectUpdate(void);
void BootIndicatorsRx(void);
void BootIndicatorsTxQueued(uint32_t mailbox, uint8_t indicate);
void BootIndicatorsTxComplete(uint32_t mailbox);

#endif
