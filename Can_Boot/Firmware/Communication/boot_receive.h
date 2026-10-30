#ifndef CAN_BOOT_BOOT_RECEIVE_H
#define CAN_BOOT_BOOT_RECEIVE_H

#include "boot_types.h"

/* CAN 中断到主循环的单邮箱交接：供上层通过明确接口调用，不暴露模块静态状态。 */
void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *handle);
uint8_t BootCanTakeFrame(BootRxFrame *frame);

#endif
