#ifndef CAN_BOOT_BOOT_SECURITY_METADATA_H
#define CAN_BOOT_BOOT_SECURITY_METADATA_H

#include "boot_types.h"

/* Nonce 与 HMAC 分片的接收和续传身份校验：供上层通过明确接口调用，不暴露模块静态状态。 */
void HandleSecNonce(BootContext *ctx, const BootRxFrame *frame);

#endif
