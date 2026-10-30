#ifndef CAN_BOOT_BOOT_RESPONSE_H
#define CAN_BOOT_BOOT_RESPONSE_H

#include "boot_types.h"

/* CAN 应答编码与邮箱提交：供上层通过明确接口调用，不暴露模块静态状态。 */
void SendResponse(uint8_t command, uint8_t status, uint16_t sequence, uint32_t value);

#endif
