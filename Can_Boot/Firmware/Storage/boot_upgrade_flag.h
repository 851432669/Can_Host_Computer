#ifndef CAN_BOOT_BOOT_UPGRADE_FLAG_H
#define CAN_BOOT_BOOT_UPGRADE_FLAG_H

#include "boot_types.h"

/* App 到 Boot 的升级请求标志：供上层通过明确接口调用，不暴露模块静态状态。 */
uint8_t UpgradeRequested(void);
uint8_t EraseUpgradeRequest(void);
uint8_t SetUpgradeRequest(void);

#endif
